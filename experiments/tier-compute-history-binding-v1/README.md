# Historical reference and target binding

Original standalone Go filesystem experiment. No production journal or external dependencies. Two historical revisions, one pending target. Read-only classification protects historical-only references and verifies an externally supplied head and intended target digest. Fixture pins are not authenticated high-water marks; no deletion, real crash/power loss, multiwriter or product qualification. Run `GOPROXY=off GOSUMDB=off go test -race -v -count=2 ./...` and `go vet ./...`.
