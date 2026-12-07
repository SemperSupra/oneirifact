package provider

import (
	"bytes"
	"os"
	"path/filepath"
	"testing"

	tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

func installReplacementFixture(t *testing.T, path, input string) {
	t.Helper()
	payload, err := os.ReadFile(input)
	if err != nil {
		t.Fatal(err)
	}
	staged := path + ".staged"
	if err := os.WriteFile(staged, payload, 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.Rename(staged, path); err != nil {
		t.Fatal(err)
	}
}

func TestProviderReplacementSupervisorRestart(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "active-provider")
	originalPin := os.Getenv("TD06_WORKER_SHA256")
	replacementPin := os.Getenv("TD06_REPLACEMENT_SHA256")
	if originalPin == "" || replacementPin == "" || originalPin == replacementPin {
		t.Fatal("two distinct executable pins required")
	}
	installReplacementFixture(t, path, os.Getenv("TD06_WORKER"))
	journal := filepath.Join(root, "journal")
	if err := os.Mkdir(journal, 0o700); err != nil {
		t.Fatal(err)
	}
	ledger, err := tm.OpenLocalLedger(journal)
	if err != nil {
		t.Fatal(err)
	}
	source := []byte("[7,-1,13]")
	sourcePin := digest(source)
	expected := []byte(sourcePin + ":3:19\n")
	request := tm.Request{
		ID: "replace", Operation: "sum", SourceSHA256: sourcePin,
		Units: 3, Entitled: true, Rights: true, LocalOnly: true,
	}
	candidate := tm.Candidate{
		ID: "local-sum", Tier: tm.StudioFull, Location: "local",
		Qualified: true, Probed: true, Operations: []string{"sum"}, CapacityUnits: 64,
	}
	if _, err := ledger.Submit(request, []tm.Candidate{candidate}, source); err != nil {
		t.Fatal(err)
	}
	first, err := ledger.Claim(request.ID, 100, 10)
	if err != nil {
		t.Fatal(err)
	}
	oldOutput, err := execute(path, originalPin, source)
	if err != nil || !bytes.Equal(oldOutput, expected) {
		t.Fatalf("original executable produced %q, err=%v", oldOutput, err)
	}

	installReplacementFixture(t, path, os.Getenv("TD06_REPLACEMENT"))
	durableRevision := ledger.Revision()
	for _, attempt := range []struct {
		name string
		run  func() error
	}{
		{"probe", func() error { return probe(path, originalPin) }},
		{"derive", func() error { _, err := execute(path, originalPin, source); return err }},
	} {
		if err := attempt.run(); err == nil || err.Error() != "provider identity mismatch" {
			t.Fatalf("%s under old pin: %v", attempt.name, err)
		}
	}
	ledger, err = tm.OpenLocalLedger(journal)
	if err != nil || ledger.Revision() != durableRevision {
		t.Fatalf("denied replacement changed durable state: %v", err)
	}
	second, err := ledger.Claim(request.ID, 110, 10)
	if err != nil || second.LeaseEpoch != first.LeaseEpoch+1 {
		t.Fatalf("restart did not advance epoch: %+v, %v", second, err)
	}
	fencedRevision := ledger.Revision()
	if _, err := ledger.Complete(request.ID, first.LeaseEpoch, 111, oldOutput); err == nil ||
		ledger.Revision() != fencedRevision {
		t.Fatal("late old-epoch completion changed ledger")
	}
	t.Log("PASS same path and valid protocol rejected under old pin; supervisor restart fenced prior completion")

	newOutput, err := execute(path, replacementPin, source)
	if err != nil || !bytes.Equal(newOutput, expected) {
		t.Fatalf("repinned executable produced %q, err=%v", newOutput, err)
	}
	done, err := ledger.Complete(request.ID, second.LeaseEpoch, 111, newOutput)
	if err != nil || done.OutputSHA256 != digest(expected) {
		t.Fatalf("completion receipt mismatch: %+v, %v", done, err)
	}
	ledger, err = tm.OpenLocalLedger(journal)
	if err != nil {
		t.Fatal(err)
	}
	stored, ok := ledger.Get(request.ID)
	if !ok || stored.LeaseEpoch != second.LeaseEpoch || stored.OutputSHA256 != done.OutputSHA256 {
		t.Fatalf("reopened completion mismatch: %+v", stored)
	}
	savedSource, err := ledger.ReadObject(sourcePin)
	if err != nil || !bytes.Equal(savedSource, source) {
		t.Fatalf("reopened source mismatch: %v", err)
	}
	savedOutput, err := ledger.ReadObject(done.OutputSHA256)
	if err != nil || !bytes.Equal(savedOutput, expected) {
		t.Fatalf("reopened output mismatch: %v", err)
	}
	t.Logf("PASS actual repinned executable and durable evidence: epochs %d -> %d, source %s, output %s",
		first.LeaseEpoch, second.LeaseEpoch, sourcePin, done.OutputSHA256)
}
