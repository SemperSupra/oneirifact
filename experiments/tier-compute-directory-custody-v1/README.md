# Original directory custody witness

Standalone Linux read-only synthetic test. Bounds enumeration and bytes, opens objects relative to directory fd without symlink following, checks object digest and file/root identity at deterministic replacement checkpoints. No private source, deletion, product, root authentication, continuous race exclusion, crash/power loss, Windows/macOS or production guarantee. Run go vet and go test -race -v -count=2.
