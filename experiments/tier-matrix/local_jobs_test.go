package tiermatrix

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

func localFixture(id string) (Request, []Candidate, []byte) {
	src := []byte(`{"schema":"synthetic/v1","graph":{"kind":"box","note":"ฝัน"}}`)
	r := Request{ID: id, Operation: "render", SourceSHA256: localDigest(src), Units: 2, Entitled: true, Rights: true, LocalOnly: true}
	c := Candidate{ID: "local-studio", Tier: StudioFull, Location: "local", Qualified: true, Probed: true, Operations: []string{"render"}, Features: []string{"cpu"}, CapacityUnits: 4}
	return r, []Candidate{c}, src
}
func TestLocalJournalReopenAndOutputObjectIntegrity(t *testing.T) {
	root := t.TempDir()
	l, e := OpenLocalLedger(root)
	if e != nil {
		t.Fatal(e)
	}
	req, c, source := localFixture("job-a")
	if _, e = l.Submit(req, c, source); e != nil {
		t.Fatal(e)
	}
	before := l.Revision()
	if _, e = l.Submit(req, c, source); e != nil || l.Revision() != before {
		t.Fatalf("repeat submit changed journal %v", e)
	}
	claimed, e := l.Claim(req.ID, 100, 10)
	if e != nil {
		t.Fatal(e)
	}
	out := []byte("derived-original-public-safe-output")
	done, e := l.Complete(req.ID, claimed.LeaseEpoch, 105, out)
	if e != nil {
		t.Fatal(e)
	}
	if done.State != JobComplete || done.OutputSHA256 != localDigest(out) {
		t.Fatal(done)
	}
	at := l.Revision()
	if _, e := l.Complete(req.ID, claimed.LeaseEpoch, 105, out); e != nil || l.Revision() != at {
		t.Fatalf("repeat completion changed journal %v", e)
	}
	re, e := OpenLocalLedger(root)
	if e != nil {
		t.Fatal(e)
	}
	got, ok := re.Get(req.ID)
	if !ok || got != done || re.Revision() != at {
		t.Fatal(got, at)
	}
	saved, e := re.ReadObject(done.OutputSHA256)
	if e != nil || !bytes.Equal(saved, out) {
		t.Fatal(e)
	}
	saved, e = re.ReadObject(req.SourceSHA256)
	if e != nil || !bytes.Equal(saved, source) {
		t.Fatal(e)
	}
	if _, e := re.Cancel(req.ID); e == nil {
		t.Fatal("cancelled committed output")
	}
}
func TestExpiredLeaseFenceAndCancel(t *testing.T) {
	l, e := OpenLocalLedger(t.TempDir())
	if e != nil {
		t.Fatal(e)
	}
	req, c, src := localFixture("fence")
	if _, e = l.Submit(req, c, src); e != nil {
		t.Fatal(e)
	}
	first, e := l.Claim(req.ID, 100, 10)
	if e != nil {
		t.Fatal(e)
	}
	if _, e := l.Claim(req.ID, 105, 10); e == nil {
		t.Fatal("overlapping claim")
	}
	second, e := l.Claim(req.ID, 110, 10)
	if e != nil || second.LeaseEpoch != first.LeaseEpoch+1 {
		t.Fatal(second, e)
	}
	if _, e := l.Complete(req.ID, first.LeaseEpoch, 111, []byte("stale")); e == nil {
		t.Fatal("stale worker result accepted")
	}
	if _, e := l.Complete(req.ID, second.LeaseEpoch, 120, []byte("expired")); e == nil {
		t.Fatal("boundary-expired result accepted")
	}
	if _, e := l.Claim(req.ID, 119, 2); e == nil {
		t.Fatal("rollback clock accepted")
	}
	cancelled, e := l.Cancel(req.ID)
	if e != nil || cancelled.State != JobCancelled {
		t.Fatal(cancelled, e)
	}
	if _, e := l.Cancel(req.ID); e != nil {
		t.Fatal(e)
	}
	if _, e := l.Complete(req.ID, second.LeaseEpoch, 119, []byte("late")); e == nil {
		t.Fatal("cancelled result accepted")
	}
	if _, e := l.Claim(req.ID, 120, 10); e == nil {
		t.Fatal("cancelled job reclaimed")
	}
}
func TestLocalJobRequiresExactSourceRightsAndLocalPlan(t *testing.T) {
	l, e := OpenLocalLedger(t.TempDir())
	if e != nil {
		t.Fatal(e)
	}
	req, c, src := localFixture("abc")
	invalid := []struct {
		r   Request
		c   []Candidate
		src []byte
	}{
		{func() Request { x := req; x.ID = "../escape"; return x }(), c, src},
		{func() Request { x := req; x.SourceSHA256 = localDigest([]byte("other")); return x }(), c, src},
		{func() Request { x := req; x.Rights = false; return x }(), c, src},
		{func() Request { x := req; x.Entitled = false; return x }(), c, src},
		{func() Request { x := req; x.LocalOnly = false; return x }(), []Candidate{{ID: "remote", Tier: ComputeOptional, Location: "remote", Qualified: true, Probed: true, Operations: []string{"render"}, CapacityUnits: 4}}, src},
		{req, []Candidate{{ID: "device", Tier: MobileEnhanced, Location: "local", Qualified: false, Probed: false, Operations: []string{"render"}, CapacityUnits: 4}}, src},
	}
	for i, x := range invalid {
		if _, e := l.Submit(x.r, x.c, x.src); e == nil {
			t.Fatalf("invalid %d admitted", i)
		}
	}
	if l.Revision() != 0 {
		t.Fatal("invalid source committed")
	}
	if _, e := l.Submit(req, c, src); e != nil {
		t.Fatal(e)
	}
	other := req
	other.Operation = "simulate"
	if _, e := l.Submit(other, c, src); e == nil {
		t.Fatal("same id rebound")
	}
}
func TestConcurrentDuplicateSubmissionIsIdempotent(t *testing.T) {
	l, e := OpenLocalLedger(t.TempDir())
	if e != nil {
		t.Fatal(e)
	}
	r, c, src := localFixture("parallel")
	var wg sync.WaitGroup
	errs := make(chan error, 24)
	for i := 0; i < 24; i++ {
		wg.Add(1)
		go func() { defer wg.Done(); _, e := l.Submit(r, c, src); errs <- e }()
	}
	wg.Wait()
	close(errs)
	for e := range errs {
		if e != nil {
			t.Fatal(e)
		}
	}
	if l.Revision() != 1 {
		t.Fatal("duplicate submit created multiple revisions", l.Revision())
	}
}
func TestCorruptAndInterruptedJournalFailClosed(t *testing.T) {
	root := t.TempDir()
	l, e := OpenLocalLedger(root)
	if e != nil {
		t.Fatal(e)
	}
	r, c, src := localFixture("bad")
	if _, e = l.Submit(r, c, src); e != nil {
		t.Fatal(e)
	}
	// A crash before the final rename may leave a pending file. It is not a commit.
	if e := os.WriteFile(filepath.Join(root, ".pending-dropped"), []byte("partial"), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e := OpenLocalLedger(root); e != nil {
		t.Fatal("ignored uncommitted temp incorrectly", e)
	}
	path := filepath.Join(root, "snapshot-0000000000000001.json")
	original, e := os.ReadFile(path)
	if e != nil {
		t.Fatal(e)
	}
	if e = os.WriteFile(path, bytes.Replace(original, []byte(`"QUEUED"`), []byte(`"COMPLETE"`), 1), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e := OpenLocalLedger(root); e == nil {
		t.Fatal("tamper accepted")
	}
	if e := os.WriteFile(path, original, 0600); e != nil {
		t.Fatal(e)
	}
	if _, e := OpenLocalLedger(root); e != nil {
		t.Fatal("recovery rejected restored source", e)
	}
	if e := os.Rename(path, filepath.Join(root, "snapshot-0000000000000002.json")); e != nil {
		t.Fatal(e)
	}
	if _, e := OpenLocalLedger(root); e == nil {
		t.Fatal("gap accepted")
	}
}
func TestObjectTamperSymlinkAndSnapshotUnknownFieldRejected(t *testing.T) {
	root := t.TempDir()
	l, e := OpenLocalLedger(root)
	if e != nil {
		t.Fatal(e)
	}
	r, c, src := localFixture("tamper")
	if _, e = l.Submit(r, c, src); e != nil {
		t.Fatal(e)
	}
	object := filepath.Join(root, "objects", r.SourceSHA256)
	if e := os.WriteFile(object, []byte("changed"), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e := OpenLocalLedger(root); e == nil {
		t.Fatal("changed object accepted")
	}
	if e := os.WriteFile(object, src, 0600); e != nil {
		t.Fatal(e)
	}
	snapshot := filepath.Join(root, "snapshot-0000000000000001.json")
	original, e := os.ReadFile(snapshot)
	if e != nil {
		t.Fatal(e)
	}
	var parsed map[string]any
	if e := json.Unmarshal(original, &parsed); e != nil {
		t.Fatal(e)
	}
	parsed["unknown"] = true
	bogus, e := json.Marshal(parsed)
	if e != nil {
		t.Fatal(e)
	}
	if e := os.WriteFile(snapshot, bogus, 0600); e != nil {
		t.Fatal(e)
	}
	if _, e := OpenLocalLedger(root); e == nil {
		t.Fatal("unknown field accepted")
	}
	if e := os.WriteFile(snapshot, original, 0600); e != nil {
		t.Fatal(e)
	}
	if e := os.Remove(object); e != nil {
		t.Fatal(e)
	}
	if e := os.Symlink(snapshot, object); e == nil {
		if _, e := OpenLocalLedger(root); e == nil {
			t.Fatal("symlink object accepted")
		}
	} else {
		t.Logf("symlink not permitted on host: %v", e)
	}
}
func TestNoRemoteExecutionOrServiceClaims(t *testing.T) {
	l, e := OpenLocalLedger(t.TempDir())
	if e != nil {
		t.Fatal(e)
	}
	r, _, src := localFixture("remote-only")
	r.LocalOnly = false
	cloud := Candidate{ID: "cloud", Tier: ComputeOptional, Location: "remote", Qualified: true, Probed: true, Operations: []string{"render"}, CapacityUnits: 10, EstimatedCostMinor: 0, Currency: "EUR"}
	r.RemoteConsent = &Consent{RequestID: r.ID, SourceSHA256: r.SourceSHA256, Operation: r.Operation, ProviderID: "cloud", SourceTransfer: true, MaxUnits: 2, MaxCostMinor: 0, Currency: "EUR"}
	if _, e := l.Submit(r, []Candidate{cloud}, src); e == nil || !strings.Contains(e.Error(), "LOCAL_ONLY") && !strings.Contains(e.Error(), "REMOTE_NOT_IMPLEMENTED") {
		t.Fatalf("remote runnable: %v", e)
	}
	if l.Revision() != 0 {
		t.Fatal("remote state mutated")
	}
}

func TestConcurrentOpenersCannotOverwriteSnapshot(t *testing.T) {
	root := t.TempDir()
	one, e := OpenLocalLedger(root)
	if e != nil {
		t.Fatal(e)
	}
	two, e := OpenLocalLedger(root)
	if e != nil {
		t.Fatal(e)
	}
	r, c, src := localFixture("first")
	if _, e = one.Submit(r, c, src); e != nil {
		t.Fatal(e)
	}
	r2, c2, s2 := localFixture("second")
	if _, e = two.Submit(r2, c2, s2); e == nil || !strings.Contains(e.Error(), "SNAPSHOT_ALREADY_EXISTS") {
		t.Fatalf("second opener clobbered revision: %v", e)
	}
	recovered, e := OpenLocalLedger(root)
	if e != nil {
		t.Fatal(e)
	}
	if recovered.Revision() != 1 {
		t.Fatal("wrong revision")
	}
	if _, ok := recovered.Get("first"); !ok {
		t.Fatal("first journal event lost")
	}
	if _, ok := recovered.Get("second"); ok {
		t.Fatal("second uncommitted event accepted")
	}
}
