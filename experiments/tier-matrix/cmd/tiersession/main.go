// tiersession executes an ORIGINAL single-process synthetic local journal proof.
// It creates no network, remote service, entitlement, product or real engine.
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
	"os"
	"path/filepath"
)

func main() {
	dir, e := os.MkdirTemp("", "oneirifact-local-tier-")
	if e != nil {
		panic(e)
	}
	defer os.RemoveAll(dir)
	ledger, e := tm.OpenLocalLedger(filepath.Join(dir, "ledger"))
	if e != nil {
		panic(e)
	}
	source := []byte(`{"schema":"synthetic.source/v1","name":"Original cross-tier demonstration"}`)
	hash := sha256.Sum256(source)
	r := tm.Request{ID: "local-rig-001", SourceSHA256: hex.EncodeToString(hash[:]), Operation: "render", Units: 2, Entitled: true, Rights: true, LocalOnly: true}
	c := tm.Candidate{ID: "desktop-local", Tier: tm.StudioFull, Location: "local", Qualified: true, Probed: true, Operations: []string{"render"}, CapacityUnits: 3}
	if _, e = ledger.Submit(r, []tm.Candidate{c}, source); e != nil {
		panic(e)
	}
	first, e := ledger.Claim(r.ID, 100, 10)
	if e != nil {
		panic(e)
	}
	second, e := ledger.Claim(r.ID, 110, 10)
	if e != nil {
		panic(e)
	}
	oldRejected := false
	if _, e = ledger.Complete(r.ID, first.LeaseEpoch, 111, []byte("stale")); e != nil {
		oldRejected = true
	}
	output := []byte("original public-safe derived output")
	done, e := ledger.Complete(r.ID, second.LeaseEpoch, 115, output)
	if e != nil {
		panic(e)
	}
	reopened, e := tm.OpenLocalLedger(filepath.Join(dir, "ledger"))
	if e != nil {
		panic(e)
	}
	state, ok := reopened.Get(r.ID)
	if !ok {
		panic("missing job")
	}
	retrieved, e := reopened.ReadObject(state.OutputSHA256)
	if e != nil {
		panic(e)
	}
	report := map[string]any{
		"schema":                 "oneirifact.synthetic-local-session/v1",
		"scope":                  "SYNTHETIC_SINGLE_PROCESS_ONLY_NOT_PRODUCT_OR_REMOTE",
		"source_digest":          r.SourceSHA256,
		"source_bound":           state.SourceSHA256 == r.SourceSHA256,
		"stale_worker_rejected":  oldRejected,
		"epoch_increased":        second.LeaseEpoch > first.LeaseEpoch,
		"output_digest":          done.OutputSHA256,
		"output_roundtrip_equal": string(retrieved) == string(output),
		"restart_state":          state.State,
		"journal_revision":       reopened.Revision(),
	}
	if !report["source_bound"].(bool) || !oldRejected || !report["output_roundtrip_equal"].(bool) {
		panic("invalid witness")
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	if e = enc.Encode(report); e != nil {
		panic(e)
	}
}
