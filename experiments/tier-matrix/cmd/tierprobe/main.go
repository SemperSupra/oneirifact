// tierprobe prints synthetic cross-tier decisions as an executable receipt.
// Cross-compiling this binary is NOT proof of a native app, UI or device HIL.
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
	"os"
)

func main() {
	src := []byte(`{"graph":{"name":"Träume / ฝัน / Dreams","feature":"box"},"revision":"sample-only"}`)
	digest := sha256.Sum256(src)
	hexHash := hex.EncodeToString(digest[:])
	pkg, err := tm.Encode(src, []string{"box"})
	if err != nil {
		panic(err)
	}
	tiers := []tm.Tier{tm.WebFree, tm.MobileEnhanced, tm.StudioFull, tm.ComputeOptional}
	decisions := map[string]any{}
	for _, tier := range tiers {
		opened := tm.Inspect(pkg, tier, []string{"box"})
		decisions[string(tier)] = map[string]any{"project_state": opened.State, "project_reason": opened.Reason, "source_roundtrip_equal": string(opened.Source) == string(src), "source_digest": hexHash}
	}
	req := tm.Request{ID: "fixture-render", Operation: "render", SourceSHA256: hexHash, Units: 2, Entitled: true, Rights: true, LocalOnly: true}
	cap := tm.Candidate{ID: "synthetic-desktop", Tier: tm.StudioFull, Location: "local", Qualified: true, Probed: true, Operations: []string{"render"}, CapacityUnits: 2}
	decisions["local_plan"] = tm.Plan(req, []tm.Candidate{cap})
	decisions["remote_without_consent"] = tm.Plan(req, []tm.Candidate{{ID: "synthetic-remote", Tier: tm.ComputeOptional, Location: "remote", Qualified: true, Probed: true, Operations: []string{"render"}, CapacityUnits: 5, EstimatedCostMinor: 0, Currency: "EUR"}})
	out := map[string]any{"schema": "oneirifact.original-tier-study/v1", "scope": "SYNTHETIC_ONLY_NOT_PRODUCT_OR_HIL", "tiers": decisions}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	if err := enc.Encode(out); err != nil {
		os.Exit(1)
	}
}
