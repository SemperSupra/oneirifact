package tiermatrix

import (
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

// Inventory all regular files in the real journal, including pending files.
func budgetCustodyInventory(t *testing.T, root string) map[string]string {
	t.Helper()
	out := map[string]string{}
	err := filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			return nil
		}
		if !d.Type().IsRegular() {
			return fmt.Errorf("unexpected file type: %s", path)
		}
		rel, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		data, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		out[rel] = localDigest(data)
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	return out
}

func budgetCustodyRefusal(t *testing.T, l *LocalLedger, run func() (LocalJob, error)) {
	t.Helper()
	before := budgetCustodyInventory(t, l.root)
	revision, previous, tick := l.rev, l.previous, l.tick
	jobs := copyLocalJobs(l.jobs)
	_, err := run()
	if err == nil || !strings.Contains(err.Error(), "JOURNAL_BUDGET_EXCEEDED") {
		t.Errorf("expected budget refusal, got %v", err)
	}
	if revision != l.rev || previous != l.previous || tick != l.tick || !reflect.DeepEqual(jobs, l.jobs) {
		t.Error("budget refusal changed in-memory journal authority")
	}
	if !reflect.DeepEqual(before, budgetCustodyInventory(t, l.root)) {
		t.Error("budget refusal changed disk inventory")
	}
}

func TestBudgetCustodyAtActualJobCapacity(t *testing.T) {
	l, err := OpenLocalLedger(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i < maxLocalJobs; i++ {
		req, candidates, src := localFixture(fmt.Sprintf("job-%03d", i))
		if _, err := l.Submit(req, candidates, src); err != nil {
			t.Fatal(i, err)
		}
	}
	if len(l.jobs) != maxLocalJobs || l.Revision() != maxLocalJobs {
		t.Fatal("actual job capacity not reached")
	}
	req, candidates, src := localFixture("job-000")
	before := budgetCustodyInventory(t, l.root)
	if got, err := l.Submit(req, candidates, src); err != nil || got.ID != req.ID {
		t.Fatal("existing submit replay at job capacity", got, err)
	}
	if !reflect.DeepEqual(before, budgetCustodyInventory(t, l.root)) {
		t.Fatal("replay changed disk")
	}
	for i := 0; i < 2; i++ {
		req, candidates, _ := localFixture(fmt.Sprintf("overflow-%d", i))
		source := []byte(fmt.Sprintf("distinct-original-overflow-source-%d", i))
		req.SourceSHA256 = localDigest(source)
		budgetCustodyRefusal(t, l, func() (LocalJob, error) {
			return l.Submit(req, candidates, source)
		})
	}
	// The job-count cap must not block an existing job from progressing.
	claimed, err := l.Claim("job-000", 10, 10)
	if err != nil {
		t.Fatal(err)
	}
	done, err := l.Complete("job-000", claimed.LeaseEpoch, 11, []byte("valid-capacity-output"))
	if err != nil || done.State != JobComplete {
		t.Fatal("completion at job-count cap", done, err)
	}
	reopened, err := OpenLocalLedger(l.root)
	if err != nil {
		t.Fatal(err)
	}
	if got, ok := reopened.Get("job-000"); !ok || got != done || reopened.Revision() != l.Revision() {
		t.Fatal("capacity completion did not persist")
	}
}

func TestBudgetCustodyAtInjectedRevisionBoundary(t *testing.T) {
	l, err := OpenLocalLedger(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	req, candidates, src := localFixture("running")
	if _, err := l.Submit(req, candidates, src); err != nil {
		t.Fatal(err)
	}
	claimed, err := l.Claim(req.ID, 10, 10)
	if err != nil {
		t.Fatal(err)
	}
	doneReq, doneCandidates, doneSrc := localFixture("done")
	if _, err := l.Submit(doneReq, doneCandidates, doneSrc); err != nil {
		t.Fatal(err)
	}
	doneClaim, err := l.Claim(doneReq.ID, 10, 10)
	if err != nil {
		t.Fatal(err)
	}
	doneOutput := []byte("intact-completed-replay")
	done, err := l.Complete(doneReq.ID, doneClaim.LeaseEpoch, 11, doneOutput)
	if err != nil {
		t.Fatal(err)
	}
	// Inject only the in-memory revision boundary. This does not claim
	// construction or reopening of a complete 2048-snapshot history.
	persistedRevision := l.Revision()
	l.rev = maxLocalRevisions
	before := budgetCustodyInventory(t, l.root)
	if got, err := l.Submit(doneReq, doneCandidates, doneSrc); err != nil || got != done {
		t.Fatal("submit replay at revision boundary", got, err)
	}
	if got, err := l.Complete(doneReq.ID, doneClaim.LeaseEpoch, 11, doneOutput); err != nil || got != done {
		t.Fatal("complete replay at revision boundary", got, err)
	}
	if !reflect.DeepEqual(before, budgetCustodyInventory(t, l.root)) {
		t.Fatal("revision boundary replay changed disk")
	}
	fresh, freshCandidates, _ := localFixture("overflow")
	freshSource := []byte("distinct-revision-overflow-source")
	fresh.SourceSHA256 = localDigest(freshSource)
	budgetCustodyRefusal(t, l, func() (LocalJob, error) {
		return l.Submit(fresh, freshCandidates, freshSource)
	})
	budgetCustodyRefusal(t, l, func() (LocalJob, error) {
		return l.Complete(req.ID, claimed.LeaseEpoch, 12, []byte("distinct-revision-overflow-output"))
	})
	l.rev = persistedRevision
	reopened, err := OpenLocalLedger(l.root)
	if err != nil {
		t.Fatal(err)
	}
	if reopened.Revision() != persistedRevision {
		t.Fatal("unexpected persisted revision")
	}
	if got, ok := reopened.Get(req.ID); !ok || got != claimed {
		t.Fatal("refused completion changed persisted running job")
	}
}
