package tiermatrix

// A bounded, original local-only job journal for cross-platform qualification.
// This is a SINGLE-PROCESS experiment. It is not an authenticated job service,
// a remote executor, a distributed lock, or the private Oneirifact engine.
// Ticks are caller-supplied logical milliseconds and are not a trusted clock.

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"unicode/utf8"
)

const (
	maxLocalJobs       = 128
	maxLocalRevisions  = 2048
	maxLocalObject     = 128 << 10
	maxLocalSnapshot   = 512 << 10
	maxLeaseTicks      = 3600000
	localJournalSchema = "oneirifact.synthetic-local-jobs/v1"
)

const (
	JobQueued    = "QUEUED"
	JobRunning   = "RUNNING"
	JobComplete  = "COMPLETE"
	JobCancelled = "CANCELLED"
)

type LocalJob struct {
	ID           string `json:"id"`
	Operation    string `json:"operation"`
	Provider     string `json:"provider"`
	SourceSHA256 string `json:"source_sha256"`
	Units        int64  `json:"units"`
	State        string `json:"state"`
	LeaseEpoch   uint64 `json:"lease_epoch"`
	LeaseUntil   int64  `json:"lease_until"`
	OutputSHA256 string `json:"output_sha256,omitempty"`
}

type localSnapshot struct {
	Schema     string     `json:"schema"`
	Revision   uint64     `json:"revision"`
	PrevSHA256 string     `json:"prev_sha256"`
	Tick       int64      `json:"tick"`
	Jobs       []LocalJob `json:"jobs"`
	SHA256     string     `json:"sha256"`
}

type LocalLedger struct {
	mu       sync.Mutex
	root     string
	rev      uint64
	previous string
	tick     int64
	jobs     map[string]LocalJob
}

func safeLocalID(s string) bool {
	if len(s) < 1 || len(s) > 64 {
		return false
	}
	for _, r := range s {
		if !(r >= 'a' && r <= 'z' || r >= 'A' && r <= 'Z' || r >= '0' && r <= '9' || r == '_' || r == '-') {
			return false
		}
	}
	return true
}

func localDigest(buf []byte) string { h := sha256.Sum256(buf); return hex.EncodeToString(h[:]) }

func makeLocalSnapshot(s localSnapshot) ([]byte, string, error) {
	s.SHA256 = ""
	plain, err := json.Marshal(s)
	if err != nil {
		return nil, "", err
	}
	digest := localDigest(plain)
	s.SHA256 = digest
	out, err := json.MarshalIndent(s, "", "  ")
	if err != nil {
		return nil, "", err
	}
	out = append(out, '\n')
	if len(out) > maxLocalSnapshot {
		return nil, "", errors.New("SNAPSHOT_LIMIT")
	}
	return out, digest, nil
}

func decodeLocalSnapshot(raw []byte) (localSnapshot, error) {
	var s localSnapshot
	if len(raw) == 0 || len(raw) > maxLocalSnapshot || !utf8.Valid(raw) {
		return s, errors.New("INVALID_SNAPSHOT")
	}
	if err := inspectLexical(raw); err != nil {
		return s, fmt.Errorf("INVALID_SNAPSHOT_LEXICAL: %w", err)
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.DisallowUnknownFields()
	if err := d.Decode(&s); err != nil {
		return s, err
	}
	if _, err := d.Token(); err != io.EOF {
		return s, errors.New("SNAPSHOT_TRAILING_DATA")
	}
	want := s.SHA256
	_, got, err := makeLocalSnapshot(s)
	if err != nil || got != want {
		return s, errors.New("SNAPSHOT_DIGEST_MISMATCH")
	}
	if s.Schema != localJournalSchema || len(s.Jobs) > maxLocalJobs || s.Tick < 0 {
		return s, errors.New("INVALID_SNAPSHOT_STATE")
	}
	prev := ""
	for _, j := range s.Jobs {
		if !safeLocalID(j.ID) || !safeLocalID(j.Operation) || !safeLocalID(j.Provider) || !hexSHA(j.SourceSHA256) || j.Units <= 0 || j.Units > 1000000 || j.ID <= prev {
			return s, errors.New("INVALID_JOB_IN_SNAPSHOT")
		}
		prev = j.ID
		if j.State != JobQueued && j.State != JobRunning && j.State != JobComplete && j.State != JobCancelled {
			return s, errors.New("INVALID_JOB_STATE")
		}
		if (j.State == JobComplete) != (j.OutputSHA256 != "") || (j.OutputSHA256 != "" && !hexSHA(j.OutputSHA256)) {
			return s, errors.New("INVALID_JOB_OUTPUT")
		}
		if j.State == JobRunning && (j.LeaseEpoch == 0 || j.LeaseUntil <= 0) {
			return s, errors.New("INVALID_JOB_LEASE")
		}
	}
	return s, nil
}

func requireLocalDir(path string) error {
	if err := os.MkdirAll(path, 0700); err != nil {
		return err
	}
	st, err := os.Lstat(path)
	if err != nil {
		return err
	}
	if !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
		return errors.New("UNSAFE_LOCAL_DIRECTORY")
	}
	return nil
}

// OpenLocalLedger only supports a single cooperating process for this root.
// It validates every immutable revision; it never silently skips corrupt state.
func OpenLocalLedger(root string) (*LocalLedger, error) {
	if root == "" {
		return nil, errors.New("EMPTY_LOCAL_ROOT")
	}
	if err := requireLocalDir(root); err != nil {
		return nil, err
	}
	if err := requireLocalDir(filepath.Join(root, "objects")); err != nil {
		return nil, err
	}
	l := &LocalLedger{root: root, jobs: map[string]LocalJob{}}
	ents, err := os.ReadDir(root)
	if err != nil {
		return nil, err
	}
	snapshots := []string{}
	for _, e := range ents {
		if strings.HasPrefix(e.Name(), "snapshot-") && strings.HasSuffix(e.Name(), ".json") {
			if e.Type() != 0 {
				return nil, errors.New("NONREGULAR_SNAPSHOT")
			}
			snapshots = append(snapshots, e.Name())
		}
	}
	sort.Strings(snapshots)
	if len(snapshots) > maxLocalRevisions {
		return nil, errors.New("TOO_MANY_REVISIONS")
	}
	for i, name := range snapshots {
		expected := fmt.Sprintf("snapshot-%016d.json", i+1)
		if name != expected {
			return nil, errors.New("SNAPSHOT_SEQUENCE_GAP")
		}
		raw, err := os.ReadFile(filepath.Join(root, name))
		if err != nil {
			return nil, err
		}
		s, err := decodeLocalSnapshot(raw)
		if err != nil {
			return nil, err
		}
		if s.Revision != uint64(i+1) || s.PrevSHA256 != l.previous || s.Tick < l.tick {
			return nil, errors.New("BROKEN_SNAPSHOT_CHAIN")
		}
		l.rev = s.Revision
		l.previous = s.SHA256
		l.tick = s.Tick
		l.jobs = map[string]LocalJob{}
		for _, j := range s.Jobs {
			l.jobs[j.ID] = j
		}
	}
	for _, j := range l.jobs {
		if _, err := l.ReadObject(j.SourceSHA256); err != nil {
			return nil, fmt.Errorf("SOURCE_OBJECT_INVALID: %w", err)
		}
		if j.State == JobComplete {
			if _, err := l.ReadObject(j.OutputSHA256); err != nil {
				return nil, fmt.Errorf("OUTPUT_OBJECT_INVALID: %w", err)
			}
		}
	}
	return l, nil
}

func (l *LocalLedger) objectPath(hash string) string { return filepath.Join(l.root, "objects", hash) }

func (l *LocalLedger) ReadObject(hash string) ([]byte, error) {
	if !hexSHA(hash) {
		return nil, errors.New("INVALID_OBJECT_HASH")
	}
	path := l.objectPath(hash)
	st, err := os.Lstat(path)
	if err != nil {
		return nil, err
	}
	if !st.Mode().IsRegular() || st.Size() <= 0 || st.Size() > maxLocalObject {
		return nil, errors.New("INVALID_OBJECT_FILE")
	}
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	if len(b) == 0 || len(b) > maxLocalObject || localDigest(b) != hash {
		return nil, errors.New("OBJECT_DIGEST_MISMATCH")
	}
	return b, nil
}

func (l *LocalLedger) saveObject(value []byte) (string, error) {
	if len(value) == 0 || len(value) > maxLocalObject {
		return "", errors.New("OBJECT_SIZE_LIMIT")
	}
	hash := localDigest(value)
	if existing, err := l.ReadObject(hash); err == nil {
		if !bytes.Equal(existing, value) {
			return "", errors.New("OBJECT_COLLISION")
		}
		return hash, nil
	} else if !errors.Is(err, os.ErrNotExist) {
		return "", err
	}
	tmp, err := os.CreateTemp(filepath.Join(l.root, "objects"), ".pending-*")
	if err != nil {
		return "", err
	}
	tmpName := tmp.Name()
	defer os.Remove(tmpName)
	if err = tmp.Chmod(0600); err == nil {
		_, err = tmp.Write(value)
	}
	if err == nil {
		err = tmp.Sync()
	}
	closeErr := tmp.Close()
	if err != nil {
		return "", err
	}
	if closeErr != nil {
		return "", closeErr
	}
	// Publish without ever overwriting an existing content-addressed object.
	// Hard links are atomic and fail closed on filesystems that lack support.
	if err := os.Link(tmpName, l.objectPath(hash)); err != nil {
		if errors.Is(err, os.ErrExist) {
			existing, readErr := l.ReadObject(hash)
			if readErr == nil && bytes.Equal(existing, value) {
				return hash, nil
			}
			return "", errors.New("OBJECT_CONFLICT")
		}
		return "", err
	}
	return hash, nil
}

// A cached idempotency record is not proof that its referenced objects still
// exist and match their content addresses. Verify, never repair, on replay.
// This remains a single-cooperating-process journal, not a TOCTOU defense.
func (l *LocalLedger) verifyReplayObjects(job LocalJob) error {
	if _, err := l.ReadObject(job.SourceSHA256); err != nil {
		return fmt.Errorf("REPLAY_SOURCE_OBJECT_INVALID: %w", err)
	}
	if job.State == JobComplete {
		if _, err := l.ReadObject(job.OutputSHA256); err != nil {
			return fmt.Errorf("REPLAY_OUTPUT_OBJECT_INVALID: %w", err)
		}
	}
	return nil
}

func copyLocalJobs(src map[string]LocalJob) map[string]LocalJob {
	dst := make(map[string]LocalJob, len(src)+1)
	for k, v := range src {
		dst[k] = v
	}
	return dst
}

// Reject a known stale sequential opener before publishing a new object.
// This is only an early check: the final no-clobber publication is still
// required, and concurrent writers can race between these checks.
func (l *LocalLedger) checkNextSnapshotAbsent() error {
	final := filepath.Join(l.root, fmt.Sprintf("snapshot-%016d.json", l.rev+1))
	if _, err := os.Lstat(final); err == nil {
		return errors.New("SNAPSHOT_ALREADY_EXISTS")
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	return nil
}

func (l *LocalLedger) commit(next map[string]LocalJob, tick int64) error {
	if l.rev >= maxLocalRevisions || len(next) > maxLocalJobs {
		return errors.New("JOURNAL_BUDGET_EXCEEDED")
	}
	jobs := make([]LocalJob, 0, len(next))
	for _, j := range next {
		jobs = append(jobs, j)
	}
	sort.Slice(jobs, func(i, j int) bool { return jobs[i].ID < jobs[j].ID })
	frame := localSnapshot{Schema: localJournalSchema, Revision: l.rev + 1, PrevSHA256: l.previous, Tick: tick, Jobs: jobs}
	data, hash, err := makeLocalSnapshot(frame)
	if err != nil {
		return err
	}
	tmp, err := os.CreateTemp(l.root, ".pending-*")
	if err != nil {
		return err
	}
	tmpName := tmp.Name()
	defer os.Remove(tmpName)
	if err = tmp.Chmod(0600); err == nil {
		_, err = tmp.Write(data)
	}
	if err == nil {
		err = tmp.Sync()
	}
	closeErr := tmp.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	final := filepath.Join(l.root, fmt.Sprintf("snapshot-%016d.json", l.rev+1))
	if _, statErr := os.Lstat(final); statErr == nil {
		return errors.New("SNAPSHOT_ALREADY_EXISTS")
	} else if !errors.Is(statErr, os.ErrNotExist) {
		return statErr
	}
	// Never clobber a snapshot written by another opener/process: one must
	// lose and reopen the journal. We do not yet provide multiprocess leases.
	if err := os.Link(tmpName, final); err != nil {
		if errors.Is(err, os.ErrExist) {
			return errors.New("SNAPSHOT_ALREADY_EXISTS")
		}
		return err
	}
	// A directory Sync may not be supported on some host filesystems. We do
	// not claim cross-OS power-loss durability or multi-process atomicity.
	if dir, err := os.Open(l.root); err == nil {
		_ = dir.Sync()
		_ = dir.Close()
	}
	l.jobs = next
	l.rev++
	l.previous = hash
	l.tick = tick
	return nil
}

func (l *LocalLedger) Revision() uint64 { l.mu.Lock(); defer l.mu.Unlock(); return l.rev }

func (l *LocalLedger) Get(id string) (LocalJob, bool) {
	l.mu.Lock()
	defer l.mu.Unlock()
	j, ok := l.jobs[id]
	return j, ok
}

// Submit accepts only a synthetic caller-authorized LOCAL plan. The policy is
// NOT an entitlement verification and does not allow remote execution.
func (l *LocalLedger) Submit(r Request, candidates []Candidate, source []byte) (LocalJob, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	if !safeLocalID(r.ID) || !safeLocalID(r.Operation) || len(source) == 0 || len(source) > maxLocalObject || !utf8.Valid(source) || localDigest(source) != r.SourceSHA256 {
		return LocalJob{}, errors.New("INVALID_JOB_SOURCE")
	}
	decision := Plan(r, candidates)
	if decision.State != "SUPPORTED" {
		return LocalJob{}, fmt.Errorf("POLICY_REJECTED: %s", decision.Reason)
	}
	if decision.Tier == ComputeOptional || decision.Candidate == "" {
		return LocalJob{}, errors.New("LOCAL_ONLY_EXPERIMENT")
	}
	var found bool
	for _, c := range candidates {
		if c.ID == decision.Candidate && c.Location == "local" {
			found = true
		}
	}
	if !found {
		return LocalJob{}, errors.New("REMOTE_NOT_IMPLEMENTED")
	}
	record := LocalJob{ID: r.ID, Operation: r.Operation, Provider: decision.Candidate, SourceSHA256: r.SourceSHA256, Units: r.Units, State: JobQueued}
	if old, ok := l.jobs[r.ID]; ok {
		if old.SourceSHA256 != record.SourceSHA256 || old.Operation != record.Operation || old.Provider != record.Provider || old.Units != record.Units {
			return LocalJob{}, errors.New("IDEMPOTENCY_CONFLICT")
		}
		if err := l.verifyReplayObjects(old); err != nil {
			return LocalJob{}, err
		}
		return old, nil
	}
	// Refuse a deterministic capacity violation before publishing any object.
	// The commit check remains authoritative; this is not a stale-opener fence.
	if l.rev >= maxLocalRevisions || len(l.jobs) >= maxLocalJobs {
		return LocalJob{}, errors.New("JOURNAL_BUDGET_EXCEEDED")
	}
	if err := l.checkNextSnapshotAbsent(); err != nil {
		return LocalJob{}, err
	}
	if _, err := l.saveObject(source); err != nil {
		return LocalJob{}, err
	}
	next := copyLocalJobs(l.jobs)
	next[r.ID] = record
	if err := l.commit(next, l.tick); err != nil {
		return LocalJob{}, err
	}
	return record, nil
}

// Claim consumes an explicit monotone logical tick and returns a fencing token.
// An expired worker can be reclaimed with a larger token; its late results fail.
func (l *LocalLedger) Claim(id string, tick, ttl int64) (LocalJob, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	job, ok := l.jobs[id]
	if !ok || tick < l.tick || tick < 0 || ttl <= 0 || ttl > maxLeaseTicks || tick > (1<<63-1)-ttl {
		return LocalJob{}, errors.New("INVALID_CLAIM")
	}
	if job.State != JobQueued && !(job.State == JobRunning && tick >= job.LeaseUntil) {
		return LocalJob{}, errors.New("CLAIM_CONFLICT")
	}
	if job.LeaseEpoch == ^uint64(0) {
		return LocalJob{}, errors.New("LEASE_OVERFLOW")
	}
	if _, err := l.ReadObject(job.SourceSHA256); err != nil {
		return LocalJob{}, fmt.Errorf("TRANSITION_SOURCE_OBJECT_INVALID: %w", err)
	}
	job.State = JobRunning
	job.LeaseEpoch++
	job.LeaseUntil = tick + ttl
	next := copyLocalJobs(l.jobs)
	next[id] = job
	if err := l.commit(next, tick); err != nil {
		return LocalJob{}, err
	}
	return job, nil
}

func (l *LocalLedger) Complete(id string, epoch uint64, tick int64, output []byte) (LocalJob, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	job, ok := l.jobs[id]
	if !ok || tick < l.tick || tick < 0 || epoch == 0 || len(output) == 0 || len(output) > maxLocalObject {
		return LocalJob{}, errors.New("INVALID_COMPLETION")
	}
	hash := localDigest(output)
	if job.State == JobComplete && job.LeaseEpoch == epoch && job.OutputSHA256 == hash {
		if err := l.verifyReplayObjects(job); err != nil {
			return LocalJob{}, err
		}
		return job, nil
	}
	if job.State != JobRunning || epoch != job.LeaseEpoch || tick >= job.LeaseUntil {
		return LocalJob{}, errors.New("STALE_OR_EXPIRED_LEASE")
	}
	if _, err := l.ReadObject(job.SourceSHA256); err != nil {
		return LocalJob{}, fmt.Errorf("TRANSITION_SOURCE_OBJECT_INVALID: %w", err)
	}
	// Completion does not increase job count. Existing jobs may finish at capacity.
	// Preserve idempotent replay above and refuse before publishing new output.
	if l.rev >= maxLocalRevisions || len(l.jobs) > maxLocalJobs {
		return LocalJob{}, errors.New("JOURNAL_BUDGET_EXCEEDED")
	}
	if err := l.checkNextSnapshotAbsent(); err != nil {
		return LocalJob{}, err
	}
	if _, err := l.saveObject(output); err != nil {
		return LocalJob{}, err
	}
	job.State = JobComplete
	job.OutputSHA256 = hash
	next := copyLocalJobs(l.jobs)
	next[id] = job
	if err := l.commit(next, tick); err != nil {
		return LocalJob{}, err
	}
	return job, nil
}

func (l *LocalLedger) Cancel(id string) (LocalJob, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	job, ok := l.jobs[id]
	if !ok {
		return LocalJob{}, errors.New("UNKNOWN_JOB")
	}
	if job.State == JobCancelled {
		return job, nil
	}
	if job.State == JobComplete {
		return LocalJob{}, errors.New("COMPLETED_JOB_IMMUTABLE")
	}
	job.State = JobCancelled
	next := copyLocalJobs(l.jobs)
	next[id] = job
	if err := l.commit(next, l.tick); err != nil {
		return LocalJob{}, err
	}
	return job, nil
}
