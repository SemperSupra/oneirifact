package tiermatrix

import (
	"bytes"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

// Actual single-process ledger, real filesystem and committed snapshot chain.
// Damage is injected before the operation; no concurrent tampering is modeled.
func TestFreshTransitionSourceCustody(t *testing.T) {
	for _, operation := range []string{"claim", "reclaim", "complete"} {
		for _, damage := range []string{"intact", "missing", "corrupt"} {
			t.Run(operation+"/"+damage, func(t *testing.T) {
				root := t.TempDir()
				l, err := OpenLocalLedger(root)
				if err != nil {
					t.Fatal(err)
				}
				req, candidates, src := localFixture("fresh")
				if _, err := l.Submit(req, candidates, src); err != nil {
					t.Fatal(err)
				}
				var epoch uint64
				if operation != "claim" {
					job, err := l.Claim(req.ID, 10, 10)
					if err != nil {
						t.Fatal(err)
					}
					epoch = job.LeaseEpoch
				}
				path := l.objectPath(req.SourceSHA256)
				wantBytes := src
				switch damage {
				case "missing":
					err = os.Remove(path)
				case "corrupt":
					wantBytes = []byte("damaged-source")
					err = os.WriteFile(path, wantBytes, 0600)
				}
				if err != nil {
					t.Fatal(err)
				}
				before, _ := l.Get(req.ID)
				rev := l.Revision()
				snapshots := func() map[string]string {
					t.Helper()
					names, err := filepath.Glob(filepath.Join(root, "snapshot-*.json"))
					if err != nil {
						t.Fatal(err)
					}
					result := make(map[string]string)
					for _, name := range names {
						b, err := os.ReadFile(name)
						if err != nil {
							t.Fatal(err)
						}
						result[name] = localDigest(b)
					}
					return result
				}
				oldSnapshots := snapshots()
				output := []byte("original-fresh-transition-output")
				var got LocalJob
				switch operation {
				case "claim":
					got, err = l.Claim(req.ID, 10, 10)
				case "reclaim":
					got, err = l.Claim(req.ID, 20, 10)
				case "complete":
					got, err = l.Complete(req.ID, epoch, 11, output)
				}
				if damage == "intact" {
					if err != nil || l.Revision() != rev+1 {
						t.Fatalf("intact transition rejected: %v %v", got, err)
					}
					if operation == "complete" {
						if got.State != JobComplete || got.OutputSHA256 != localDigest(output) {
							t.Fatal("invalid completed job", got)
						}
						b, err := l.ReadObject(got.OutputSHA256)
						if err != nil || !bytes.Equal(b, output) {
							t.Fatal("invalid output custody", err)
						}
					} else if got.State != JobRunning || got.LeaseEpoch != epoch+1 {
						t.Fatal("invalid lease", got)
					}
					reopened, err := OpenLocalLedger(root)
					if err != nil {
						t.Fatal(err)
					}
					persisted, ok := reopened.Get(req.ID)
					if !ok || persisted != got || reopened.Revision() != rev+1 {
						t.Fatal("intact transition not persisted")
					}
					return
				}
				if err == nil {
					t.Error("damaged source acknowledged")
				}
				if l.Revision() != rev || !reflect.DeepEqual(oldSnapshots, snapshots()) {
					t.Error("refused transition changed persisted revision or snapshot bytes")
				}
				after, ok := l.Get(req.ID)
				if !ok || after != before {
					t.Error("refused transition changed job")
				}
				if _, err := os.Stat(l.objectPath(localDigest(output))); !os.IsNotExist(err) {
					t.Errorf("refused transition created output or failed output absence check: %v", err)
				}
				raw, readErr := os.ReadFile(path)
				if damage == "missing" {
					if !os.IsNotExist(readErr) {
						t.Errorf("source unexpectedly repaired: %v", readErr)
					}
				} else if readErr != nil || !bytes.Equal(raw, wantBytes) {
					t.Errorf("damaged source changed: %v", readErr)
				}
			})
		}
	}
}
