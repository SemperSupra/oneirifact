package tiermatrix

import (
	"bytes"
	"os"
	"testing"
)

// The cached record is not proof of continued object custody. Exercise only
// the documented single-process journal; no concurrent filesystem mutation.
func TestReplayReferencedObjectCustody(t *testing.T) {
	for _, operation := range []string{"submit", "complete"} {
		for _, object := range []string{"source", "output"} {
			for _, damage := range []string{"intact", "missing", "corrupt"} {
				t.Run(operation+"/"+object+"/"+damage, func(t *testing.T) {
					l, err := OpenLocalLedger(t.TempDir())
					if err != nil {
						t.Fatal(err)
					}
					req, candidates, src := localFixture("replay")
					if _, err = l.Submit(req, candidates, src); err != nil {
						t.Fatal(err)
					}
					claimed, err := l.Claim(req.ID, 10, 10)
					if err != nil {
						t.Fatal(err)
					}
					out := []byte("public-original-replay-output")
					done, err := l.Complete(req.ID, claimed.LeaseEpoch, 11, out)
					if err != nil {
						t.Fatal(err)
					}
					hash, expected := req.SourceSHA256, src
					if object == "output" {
						hash, expected = done.OutputSHA256, out
					}
					path := l.objectPath(hash)
					switch damage {
					case "missing":
						err = os.Remove(path)
					case "corrupt":
						expected = []byte("corrupt-object-bytes")
						err = os.WriteFile(path, expected, 0600)
					}
					if err != nil {
						t.Fatal(err)
					}
					revision := l.Revision()
					var replay LocalJob
					if operation == "submit" {
						replay, err = l.Submit(req, candidates, src)
					} else {
						replay, err = l.Complete(req.ID, claimed.LeaseEpoch, 11, out)
					}
					if damage == "intact" {
						if err != nil || replay != done {
							t.Errorf("valid replay rejected: %v %v", replay, err)
						}
					} else if err == nil {
						t.Errorf("damaged referenced object acknowledged: %s", damage)
					}
					if l.Revision() != revision {
						t.Error("replay changed revision")
					}
					got, ok := l.Get(req.ID)
					if !ok || got != done {
						t.Error("replay changed historical job")
					}
					raw, readErr := os.ReadFile(path)
					if damage == "missing" {
						if !os.IsNotExist(readErr) {
							t.Errorf("missing object silently repaired: %v", readErr)
						}
					} else if readErr != nil || !bytes.Equal(raw, expected) {
						t.Errorf("replay changed object: %v", readErr)
					}
				})
			}
		}
	}
}
