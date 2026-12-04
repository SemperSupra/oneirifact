package capability

// This standalone experiment has no product operation identifiers or source access.
// A decision is advisory and never grants authority or changes a document.
type Request struct {
	Audience, Tier, Operation                      string
	Device, Implemented, Entitled, Rights, Consent bool
	Cost, Budget                                   int64
}

func Decide(r Request) string {
	switch r.Audience {
	case "human", "automation", "agent":
	default:
		return "UNKNOWN_AUDIENCE"
	}
	switch r.Tier {
	case "browser", "mobile", "studio", "provider":
	default:
		return "UNKNOWN_TIER"
	}
	switch r.Operation {
	case "inspect", "edit", "derive":
	default:
		return "UNKNOWN_OPERATION"
	}
	if r.Tier == "provider" && r.Operation == "edit" {
		return "PROVIDER_CANNOT_EDIT"
	}
	if !r.Implemented || !r.Device || !r.Entitled || !r.Rights {
		return "UNAVAILABLE"
	}
	if r.Cost < 0 || r.Budget < 0 || r.Cost > r.Budget {
		return "BUDGET_DENIED"
	}
	if r.Cost > 0 && !r.Consent {
		return "CONSENT_REQUIRED"
	}
	return "AVAILABLE"
}
