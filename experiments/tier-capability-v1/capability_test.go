package capability

import "testing"

func TestDecision(t *testing.T) {
	base := Request{Audience: "human", Tier: "browser", Operation: "edit", Device: true, Implemented: true, Entitled: true, Rights: true, Budget: 5}
	cases := []struct {
		name   string
		modify func(*Request)
		want   string
	}{
		{"baseline", func(r *Request) {}, "AVAILABLE"},
		{"tier", func(r *Request) { r.Tier = "unknown" }, "UNKNOWN_TIER"},
		{"operation", func(r *Request) { r.Operation = "unknown" }, "UNKNOWN_OPERATION"},
		{"implementation", func(r *Request) { r.Implemented = false }, "UNAVAILABLE"},
		{"device", func(r *Request) { r.Device = false }, "UNAVAILABLE"},
		{"entitlement", func(r *Request) { r.Entitled = false }, "UNAVAILABLE"},
		{"rights", func(r *Request) { r.Rights = false }, "UNAVAILABLE"},
		{"provider edit", func(r *Request) { r.Tier = "provider" }, "PROVIDER_CANNOT_EDIT"},
		{"provider derive", func(r *Request) { r.Tier = "provider"; r.Operation = "derive" }, "AVAILABLE"},
		{"budget", func(r *Request) { r.Cost = 6 }, "BUDGET_DENIED"},
		{"negative cost", func(r *Request) { r.Cost = -1 }, "BUDGET_DENIED"},
		{"negative budget", func(r *Request) { r.Budget = -1 }, "BUDGET_DENIED"},
		{"consent", func(r *Request) { r.Cost = 5 }, "CONSENT_REQUIRED"},
		{"boundary", func(r *Request) { r.Cost = 5; r.Consent = true }, "AVAILABLE"},
	}
	for _, c := range cases {
		for _, audience := range []string{"human", "automation", "agent"} {
			t.Run(c.name+"/"+audience, func(t *testing.T) {
				r := base
				r.Audience = audience
				c.modify(&r)
				if got := Decide(r); got != c.want {
					t.Fatalf("got %s, want %s", got, c.want)
				}
			})
		}
	}
	base.Audience = "unknown"
	if got := Decide(base); got != "UNKNOWN_AUDIENCE" {
		t.Fatalf("got %s", got)
	}
	if got := Decide(Request{}); got != "UNKNOWN_AUDIENCE" {
		t.Fatalf("zero request: %s", got)
	}
}
