package tiermatrix

import (
	"crypto/sha256"
	"encoding/hex"
	"testing"
)

func sha(s string) string { h := sha256.Sum256([]byte(s)); return hex.EncodeToString(h[:]) }
func req() Request {
	return Request{ID: "job-01", SourceSHA256: sha("original synthetic source"), Operation: "render", Units: 2, Entitled: true, Rights: true}
}
func local(t Tier) Candidate {
	return Candidate{ID: string(t), Tier: t, Location: "local", Qualified: true, Probed: true, Operations: []string{"render"}, Features: []string{"cpu"}, CapacityUnits: 8}
}
func remote() Candidate {
	return Candidate{ID: "cloud-sandbox", Tier: ComputeOptional, Location: "remote", Qualified: true, Probed: true, Operations: []string{"render"}, Features: []string{"cpu"}, CapacityUnits: 9, EstimatedCostMinor: 3, Currency: "EUR"}
}
func consent(r Request) *Consent {
	return &Consent{RequestID: r.ID, SourceSHA256: r.SourceSHA256, Operation: r.Operation, ProviderID: "cloud-sandbox", SourceTransfer: true, MaxUnits: 2, MaxCostMinor: 3, Currency: "EUR"}
}
func TestAllThreeLocalEditions(t *testing.T) {
	for _, tier := range []Tier{WebFree, MobileEnhanced, StudioFull} {
		t.Run(string(tier), func(t *testing.T) {
			p := Plan(req(), []Candidate{local(tier)})
			if p.State != "SUPPORTED" || p.Tier != tier {
				t.Fatal(p)
			}
		})
	}
}
func TestLocalPreferredOverRemoteRegardlessOfInputOrder(t *testing.T) {
	r := req()
	r.RemoteConsent = consent(r)
	p := Plan(r, []Candidate{remote(), local(WebFree)})
	if p.Candidate != "WEB_FREE" {
		t.Fatal(p)
	}
}
func TestFailsClosedForRightsEntitlementQualificationProbeAndBudget(t *testing.T) {
	base := req()
	for _, r := range []Request{func() Request { x := base; x.Rights = false; return x }(), func() Request { x := base; x.Entitled = false; return x }(), func() Request { x := base; x.Units = 0; return x }(), func() Request { x := base; x.SourceSHA256 = "invalid"; return x }()} {
		if x := Plan(r, []Candidate{local(StudioFull)}); x.State != "REJECTED" {
			t.Fatal(x)
		}
	}
	p := local(StudioFull)
	for _, x := range []Candidate{func() Candidate { q := p; q.Probed = false; return q }(), func() Candidate { q := p; q.Qualified = false; return q }(), func() Candidate { q := p; q.CapacityUnits = 1; return q }()} {
		if y := Plan(base, []Candidate{x}); y.State != "REJECTED" {
			t.Fatal(y)
		}
	}
}
func TestRuntimeFeaturesAndOperationNeverSilentlySubstituted(t *testing.T) {
	r := req()
	r.RequiredFeatures = []string{"stylus"}
	if x := Plan(r, []Candidate{local(MobileEnhanced)}); x.State != "REJECTED" {
		t.Fatal(x)
	}
	r.RequiredFeatures = nil
	r.Operation = "simulate"
	if x := Plan(r, []Candidate{local(StudioFull)}); x.State != "REJECTED" || x.Operation != "" {
		t.Fatal(x)
	}
}
func TestRemoteOptInExactBoundToRequestSourceCostAndProvider(t *testing.T) {
	r := req()
	p := remote()
	if x := Plan(r, []Candidate{p}); x.State != "REJECTED" {
		t.Fatal(x)
	}
	r.RemoteConsent = consent(r)
	if x := Plan(r, []Candidate{p}); x.State != "SUPPORTED" || x.Candidate != p.ID {
		t.Fatal(x)
	}
	cases := []func(*Consent){func(c *Consent) { c.RequestID = "another" }, func(c *Consent) { c.SourceSHA256 = sha("different") }, func(c *Consent) { c.ProviderID = "other" }, func(c *Consent) { c.MaxUnits = 1 }, func(c *Consent) { c.MaxCostMinor = 2 }, func(c *Consent) { c.Currency = "USD" }, func(c *Consent) { c.SourceTransfer = false }, func(c *Consent) { c.Operation = "other" }}
	for i, mut := range cases {
		a := req()
		a.RemoteConsent = consent(a)
		mut(a.RemoteConsent)
		if x := Plan(a, []Candidate{p}); x.State != "REJECTED" {
			t.Fatalf("case %d: %+v", i, x)
		}
	}
	r.LocalOnly = true
	if x := Plan(r, []Candidate{p}); x.State != "REJECTED" {
		t.Fatal(x)
	}
}
func TestRemoteAvailabilityDoesNotGrantAuthorityToExecute(t *testing.T) {
	r := req()
	r.RemoteConsent = consent(r)
	x := Plan(r, []Candidate{remote()})
	if x.Scope != "SYNTHETIC_POLICY_ONLY" {
		t.Fatal(x)
	}
}
func TestProviderSetFailClosed(t *testing.T) {
	p := local(WebFree)
	if x := Plan(req(), []Candidate{p, p}); x.Reason != "INVALID_INPUT" {
		t.Fatal(x)
	}
	p.Tier = "FUTURE"
	if x := Plan(req(), []Candidate{p}); x.Reason != "INVALID_INPUT" {
		t.Fatal(x)
	}
}
