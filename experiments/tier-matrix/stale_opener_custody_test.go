package tiermatrix

import (
	"reflect"
	"testing"
)

// Two sequential openers of the same original experimental journal. The
// winner has already returned before the stale call starts. This is not a
// concurrent-writer or authenticated root test.
func TestStaleOpenerSubmitPreservesObjectCustody(t *testing.T) {
	root := t.TempDir()
	winner, err := OpenLocalLedger(root)
	if err != nil {
		t.Fatal(err)
	}
	stale, err := OpenLocalLedger(root)
	if err != nil {
		t.Fatal(err)
	}
	r, c, src := localFixture("winner")
	want, err := winner.Submit(r, c, src)
	if err != nil {
		t.Fatal(err)
	}
	before := budgetCustodyInventory(t, root)
	s, sc, _ := localFixture("stale")
	payload := []byte("distinct-stale-submission-source")
	s.SourceSHA256 = localDigest(payload)
	if _, err := stale.Submit(s, sc, payload); err == nil {
		t.Error("stale submission acknowledged")
	}
	if stale.Revision() != 0 || len(stale.jobs) != 0 {
		t.Error("stale submission changed cached authority")
	}
	if !reflect.DeepEqual(before, budgetCustodyInventory(t, root)) {
		t.Error("stale submission changed disk inventory")
	}
	reopened, err := OpenLocalLedger(root)
	if err != nil {
		t.Fatal(err)
	}
	if got, ok := reopened.Get(r.ID); !ok || got != want || reopened.Revision() != 1 {
		t.Fatal("winner lost", got)
	}
	if _, ok := reopened.Get(s.ID); ok {
		t.Fatal("stale job committed")
	}
}

func TestStaleOpenerCompletionPreservesObjectCustody(t *testing.T) {
	root := t.TempDir()
	winner, err := OpenLocalLedger(root)
	if err != nil {
		t.Fatal(err)
	}
	r, c, src := localFixture("running")
	if _, err := winner.Submit(r, c, src); err != nil {
		t.Fatal(err)
	}
	claim, err := winner.Claim(r.ID, 10, 20)
	if err != nil {
		t.Fatal(err)
	}
	stale, err := OpenLocalLedger(root)
	if err != nil {
		t.Fatal(err)
	}
	want, err := winner.Cancel(r.ID)
	if err != nil {
		t.Fatal(err)
	}
	before := budgetCustodyInventory(t, root)
	if _, err := stale.Complete(r.ID, claim.LeaseEpoch, 11, []byte("distinct-stale-completion-output")); err == nil {
		t.Error("stale completion acknowledged")
	}
	if got, ok := stale.Get(r.ID); !ok || got != claim || stale.Revision() != 2 {
		t.Error("stale completion changed cached authority")
	}
	if !reflect.DeepEqual(before, budgetCustodyInventory(t, root)) {
		t.Error("stale completion changed disk inventory")
	}
	reopened, err := OpenLocalLedger(root)
	if err != nil {
		t.Fatal(err)
	}
	if got, ok := reopened.Get(r.ID); !ok || got != want || reopened.Revision() != 3 {
		t.Fatal("winner cancellation lost", got)
	}
}
