// Package tiermatrix is an original, source-free cross-tier contract experiment.
// It is NOT the Oneirifact production capability engine, a device probe,
// a scheduler, or authority to execute a remote task.
package tiermatrix

import (
	"fmt"
	"strings"
)

// Tier names are stable experiment identifiers, not commercial entitlements.
type Tier string

const (
	WebFree         Tier = "WEB_FREE"
	MobileEnhanced  Tier = "MOBILE_ENHANCED"
	StudioFull      Tier = "STUDIO_FULL"
	ComputeOptional Tier = "COMPUTE_OPTIONAL"
)

type Candidate struct {
	ID                 string   `json:"id"`
	Tier               Tier     `json:"tier"`
	Location           string   `json:"location"` // local or remote
	Qualified          bool     `json:"qualified"`
	Probed             bool     `json:"probed"`
	Operations         []string `json:"operations"`
	Features           []string `json:"features"`
	CapacityUnits      int64    `json:"capacity_units"`
	EstimatedCostMinor int64    `json:"estimated_cost_minor,omitempty"`
	Currency           string   `json:"currency,omitempty"`
}

type Consent struct {
	RequestID      string `json:"request_id"`
	SourceSHA256   string `json:"source_sha256"`
	Operation      string `json:"operation"`
	ProviderID     string `json:"provider_id"`
	SourceTransfer bool   `json:"source_transfer"`
	MaxUnits       int64  `json:"max_units"`
	MaxCostMinor   int64  `json:"max_cost_minor"`
	Currency       string `json:"currency"`
}

type Request struct {
	ID               string   `json:"id"`
	SourceSHA256     string   `json:"source_sha256"`
	Operation        string   `json:"operation"`
	RequiredFeatures []string `json:"required_features"`
	Units            int64    `json:"units"`
	Entitled         bool     `json:"entitled"`
	Rights           bool     `json:"rights"`
	LocalOnly        bool     `json:"local_only"`
	RemoteConsent    *Consent `json:"remote_consent,omitempty"`
}

type Reason struct {
	Candidate string `json:"candidate"`
	Code      string `json:"code"`
}

type Decision struct {
	State      string   `json:"state"`
	Reason     string   `json:"reason,omitempty"`
	Candidate  string   `json:"candidate,omitempty"`
	Tier       Tier     `json:"tier,omitempty"`
	Operation  string   `json:"operation,omitempty"`
	Units      int64    `json:"units,omitempty"`
	Considered []Reason `json:"considered,omitempty"`
	Scope      string   `json:"scope"`
}

func validTier(t Tier) bool {
	switch t {
	case WebFree, MobileEnhanced, StudioFull, ComputeOptional:
		return true
	}
	return false
}
func hexSHA(s string) bool {
	if len(s) != 64 {
		return false
	}
	for _, c := range s {
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'f') {
			return false
		}
	}
	return true
}
func setHas(xs []string, s string) bool {
	for _, x := range xs {
		if x == s {
			return true
		}
	}
	return false
}
func nonEmpty(s string) bool { return s != "" && !strings.ContainsAny(s, "\r\n\x00") }
func requestValid(r Request) bool {
	if !nonEmpty(r.ID) || !nonEmpty(r.Operation) || !hexSHA(r.SourceSHA256) || r.Units <= 0 {
		return false
	}
	for _, x := range r.RequiredFeatures {
		if !nonEmpty(x) {
			return false
		}
	}
	return true
}
func candidatesValid(xs []Candidate) bool {
	seen := map[string]struct{}{}
	for _, x := range xs {
		if !nonEmpty(x.ID) || !validTier(x.Tier) || (x.Location != "local" && x.Location != "remote") {
			return false
		}
		if x.Location == "remote" && x.Tier != ComputeOptional {
			return false
		}
		if x.Location == "local" && x.Tier == ComputeOptional {
			return false
		}
		if _, ok := seen[x.ID]; ok {
			return false
		}
		seen[x.ID] = struct{}{}
		for _, op := range x.Operations {
			if !nonEmpty(op) {
				return false
			}
		}
		for _, f := range x.Features {
			if !nonEmpty(f) {
				return false
			}
		}
	}
	return true
}
func consentValid(r Request, p Candidate) bool {
	c := r.RemoteConsent
	return c != nil && c.RequestID == r.ID && c.SourceSHA256 == r.SourceSHA256 &&
		c.Operation == r.Operation && c.ProviderID == p.ID && c.SourceTransfer &&
		c.MaxUnits >= r.Units && c.MaxUnits > 0 && c.MaxCostMinor >= 0 &&
		p.EstimatedCostMinor >= 0 && p.EstimatedCostMinor <= c.MaxCostMinor &&
		nonEmpty(p.Currency) && p.Currency == c.Currency
}

// Plan inspects immutable candidate metadata. It NEVER runs a job, uploads
// source, fetches hardware data, selects another operation or commits an edit.
// Qualified/Probed are caller assertions requiring separate actual evidence.
func Plan(r Request, xs []Candidate) Decision {
	fail := func(why string) Decision {
		return Decision{State: "REJECTED", Reason: why, Scope: "SYNTHETIC_POLICY_ONLY"}
	}
	if !requestValid(r) || !candidatesValid(xs) {
		return fail("INVALID_INPUT")
	}
	if !r.Entitled {
		return fail("ENTITLEMENT_REQUIRED")
	}
	if !r.Rights {
		return fail("RIGHTS_REQUIRED")
	}
	reasons := []Reason{}
	// Stable local-first selection without mutating the source or operation.
	for pass := 0; pass < 2; pass++ {
		for _, p := range xs {
			if (p.Location == "local") != (pass == 0) {
				continue
			}
			why := ""
			if !p.Qualified || !setHas(p.Operations, r.Operation) {
				why = "OPERATION_UNQUALIFIED"
			} else if !p.Probed {
				why = "RUNTIME_NOT_PROBED"
			} else if p.CapacityUnits <= 0 || p.CapacityUnits < r.Units {
				why = "CAPACITY_INSUFFICIENT_OR_UNKNOWN"
			} else {
				for _, feature := range r.RequiredFeatures {
					if !setHas(p.Features, feature) {
						why = "FEATURE_UNAVAILABLE"
						break
					}
				}
				if why == "" && p.Location == "remote" {
					if r.LocalOnly {
						why = "LOCAL_ONLY"
					} else if !consentValid(r, p) {
						why = "EXACT_REMOTE_CONSENT_REQUIRED"
					}
				}
			}
			if why == "" {
				return Decision{State: "SUPPORTED", Candidate: p.ID, Tier: p.Tier, Operation: r.Operation, Units: r.Units, Scope: "SYNTHETIC_POLICY_ONLY"}
			}
			reasons = append(reasons, Reason{Candidate: p.ID, Code: why})
		}
	}
	return Decision{State: "REJECTED", Reason: "NO_ADMITTED_CANDIDATE", Considered: reasons, Scope: "SYNTHETIC_POLICY_ONLY"}
}

func CheckTierNames() error {
	for _, t := range []Tier{WebFree, MobileEnhanced, StudioFull, ComputeOptional} {
		if !validTier(t) {
			return fmt.Errorf("invalid tier %s", t)
		}
	}
	return nil
}
