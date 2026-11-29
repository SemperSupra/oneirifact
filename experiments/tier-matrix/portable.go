package tiermatrix

import (
	"bytes"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"strings"
	"unicode"
	"unicode/utf8"
)

const maxEnvelopeBytes = 512 << 10
const maxSourceBytes = 128 << 10
const PortableSchema = "oneirifact.synthetic-portable/v1"

type envelope struct {
	Schema      string   `json:"schema"`
	Encoding    string   `json:"encoding"`
	Source      string   `json:"source_b64"`
	SHA256      string   `json:"sha256"`
	RequiredOps []string `json:"required_ops"`
}

type OpenResult struct {
	State    string   `json:"state"`
	Reason   string   `json:"reason,omitempty"`
	Missing  []string `json:"missing,omitempty"`
	Source   []byte   `json:"-"`
	Original []byte   `json:"-"`
	Scope    string   `json:"scope"`
}

func foldKey(s string) string {
	return strings.Map(func(r rune) rune {
		m := r
		for q := unicode.SimpleFold(r); q != r; q = unicode.SimpleFold(q) {
			if q < m {
				m = q
			}
		}
		return m
	}, s)
}
func inspectLexical(raw []byte) error {
	decoder := json.NewDecoder(bytes.NewReader(raw))
	decoder.UseNumber()
	tokens := 0
	var parse func(depth int) error
	parse = func(depth int) error {
		tokens++
		if depth > 48 || tokens > 20000 {
			return errors.New("JSON_COMPLEXITY_LIMIT")
		}
		t, e := decoder.Token()
		if e != nil {
			return e
		}
		d, ok := t.(json.Delim)
		if !ok {
			return nil
		}
		switch d {
		case '{':
			keys := map[string]bool{}
			for decoder.More() {
				k, e := decoder.Token()
				if e != nil {
					return e
				}
				s, ok := k.(string)
				if !ok {
					return errors.New("INVALID_KEY")
				}
				f := foldKey(s)
				if keys[f] {
					return errors.New("AMBIGUOUS_KEYS")
				}
				keys[f] = true
				if e := parse(depth + 1); e != nil {
					return e
				}
			}
			t, e = decoder.Token()
			if e != nil || t != json.Delim('}') {
				return errors.New("BAD_OBJECT")
			}
		case '[':
			for decoder.More() {
				if e := parse(depth + 1); e != nil {
					return e
				}
			}
			t, e = decoder.Token()
			if e != nil || t != json.Delim(']') {
				return errors.New("BAD_ARRAY")
			}
		default:
			return errors.New("BAD_DELIMITER")
		}
		return nil
	}
	if e := parse(0); e != nil {
		return e
	}
	if _, e := decoder.Token(); e != io.EOF {
		return errors.New("TRAILING_JSON")
	}
	return nil
}
func validOps(ops []string) bool {
	if len(ops) > 128 {
		return false
	}
	seen := map[string]bool{}
	for _, op := range ops {
		if !nonEmpty(op) || seen[op] {
			return false
		}
		seen[op] = true
	}
	return true
}

// Encode stores source exactly as bytes, not a reserialized graph. This is a
// study envelope, not an accepted Oneirifact project serializer.
func Encode(source []byte, requiredOps []string) ([]byte, error) {
	if len(source) == 0 || len(source) > maxSourceBytes || !utf8.Valid(source) || !validOps(requiredOps) {
		return nil, errors.New("INVALID_SOURCE")
	}
	sum := sha256.Sum256(source)
	e := envelope{Schema: PortableSchema, Encoding: "base64", Source: base64.StdEncoding.EncodeToString(source), SHA256: hex.EncodeToString(sum[:]), RequiredOps: append([]string(nil), requiredOps...)}
	out, err := json.Marshal(e)
	if err != nil || len(out) > maxEnvelopeBytes {
		return nil, errors.New("ENCODE_LIMIT")
	}
	return out, nil
}

// Inspect preserves the exact envelope bytes for a read-only handoff when
// ops or schema are unsupported. EDIT_CANDIDATE is not CAS/commit authority.
func Inspect(raw []byte, tier Tier, supportedOps []string) OpenResult {
	result := OpenResult{State: "REJECTED", Reason: "INVALID_ENVELOPE", Scope: "SYNTHETIC_PORTABILITY_ONLY"}
	if !validTier(tier) || len(raw) == 0 || len(raw) > maxEnvelopeBytes || !utf8.Valid(raw) || !validOps(supportedOps) {
		return result
	}
	if err := inspectLexical(raw); err != nil {
		return result
	}
	var e envelope
	if err := json.Unmarshal(raw, &e); err != nil {
		return result
	}
	result.Original = append([]byte(nil), raw...)
	if e.Schema != PortableSchema {
		result.State = "READ_ONLY"
		result.Reason = "UNKNOWN_SCHEMA"
		return result
	}
	if e.Encoding != "base64" || !hexSHA(e.SHA256) || !validOps(e.RequiredOps) || len(e.Source) > 4*maxSourceBytes/3+8 {
		return result
	}
	// Fail closed on unknown wrapper fields before granting edit candidacy.
	d := json.NewDecoder(bytes.NewReader(raw))
	d.DisallowUnknownFields()
	var exact envelope
	if err := d.Decode(&exact); err != nil {
		return result
	}
	decoded, err := base64.StdEncoding.Strict().DecodeString(e.Source)
	if err != nil || len(decoded) == 0 || len(decoded) > maxSourceBytes || !utf8.Valid(decoded) {
		return result
	}
	sum := sha256.Sum256(decoded)
	if hex.EncodeToString(sum[:]) != e.SHA256 {
		return result
	}
	result.Source = decoded
	for _, op := range e.RequiredOps {
		if !setHas(supportedOps, op) {
			result.Missing = append(result.Missing, op)
		}
	}
	if len(result.Missing) > 0 {
		result.State = "READ_ONLY"
		result.Reason = "UNSUPPORTED_OPERATIONS"
		return result
	}
	if tier == ComputeOptional {
		result.State = "READ_ONLY"
		result.Reason = "COMPUTE_IS_NOT_SOURCE_AUTHORITY"
		return result
	}
	result.State = "EDIT_CANDIDATE"
	result.Reason = "REQUIRES_REAL_GRAPH_VALIDATE_AND_CAS"
	return result
}
