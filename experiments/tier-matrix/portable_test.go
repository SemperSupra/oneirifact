package tiermatrix

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"
)

func fixture() []byte {
	return []byte(`{ "schema":"oneirifact.graph/v0.1", "name":"Träume / ฝัน / Dreams", "unknown_future":{"x":12}, "source":["box","spline"] }`)
}
func TestProjectHandOffWebMobileStudioSameBytes(t *testing.T) {
	src := fixture()
	pkg, e := Encode(src, []string{"box", "spline"})
	if e != nil {
		t.Fatal(e)
	}
	a := Inspect(pkg, WebFree, []string{"box"})
	if a.State != "READ_ONLY" || !bytes.Equal(a.Source, src) || !bytes.Equal(a.Original, pkg) {
		t.Fatal(a.State, a.Reason)
	}
	b := Inspect(a.Original, MobileEnhanced, []string{"box", "spline"})
	if b.State != "EDIT_CANDIDATE" || !bytes.Equal(b.Source, src) {
		t.Fatal(b)
	}
	c := Inspect(b.Original, StudioFull, []string{"box", "spline"})
	if c.State != "EDIT_CANDIDATE" || !bytes.Equal(c.Original, pkg) {
		t.Fatal(c)
	}
	d := Inspect(pkg, ComputeOptional, []string{"box", "spline"})
	if d.State != "READ_ONLY" || d.Reason != "COMPUTE_IS_NOT_SOURCE_AUTHORITY" {
		t.Fatal(d)
	}
}
func TestUnknownSchemaReadOnlyExactPreservation(t *testing.T) {
	pkg, e := Encode(fixture(), []string{"box"})
	if e != nil {
		t.Fatal(e)
	}
	future := bytes.Replace(pkg, []byte(PortableSchema), []byte("oneirifact.future/v9"), 1)
	x := Inspect(future, WebFree, []string{"box"})
	if x.State != "READ_ONLY" || !bytes.Equal(x.Original, future) {
		t.Fatal(x)
	}
}
func TestNoUnauthorizedDownConversionOnMissingOperation(t *testing.T) {
	pkg, _ := Encode(fixture(), []string{"box", "spline"})
	x := Inspect(pkg, WebFree, []string{"box"})
	if x.State != "READ_ONLY" || len(x.Missing) != 1 || x.Missing[0] != "spline" || !bytes.Equal(x.Original, pkg) {
		t.Fatal(x)
	}
}
func TestTamperAndDuplicateFailClosed(t *testing.T) {
	pkg, _ := Encode(fixture(), []string{"box"})
	var doc map[string]any
	_ = json.Unmarshal(pkg, &doc)
	doc["sha256"] = sha("other")
	tamper, _ := json.Marshal(doc)
	if x := Inspect(tamper, MobileEnhanced, []string{"box"}); x.State != "REJECTED" {
		t.Fatal(x)
	}
	duplicate := bytes.Replace(pkg, []byte(`"schema":`), []byte(`"schema":"evil","schema":`), 1)
	for _, raw := range [][]byte{duplicate, bytes.Replace(pkg, []byte(`"schema":`), []byte(`"ſchema":"evil","schema":`), 1), append(pkg, []byte(`{"x":1}`)...), []byte(`{"schema":"x","schema":"y"}`)} {
		if x := Inspect(raw, StudioFull, nil); x.State != "REJECTED" {
			t.Fatalf("accepted ambiguity %s", x.State)
		}
	}
}
func TestEncodingAndLimits(t *testing.T) {
	if _, err := Encode([]byte{0xff}, nil); err == nil {
		t.Fatal("non-utf8 accepted")
	}
	if _, err := Encode(make([]byte, maxSourceBytes+1), nil); err == nil {
		t.Fatal("oversize accepted")
	}
	if _, err := Encode(fixture(), []string{"box", "box"}); err == nil {
		t.Fatal("duplicate ops")
	}
	pkg, _ := Encode(fixture(), []string{"box"})
	if x := Inspect(bytes.Repeat([]byte(" "), maxEnvelopeBytes+1), WebFree, nil); x.State != "REJECTED" {
		t.Fatal(x)
	}
	if x := Inspect(pkg, WebFree, []string{"box"}); x.State != "EDIT_CANDIDATE" {
		t.Fatal(x)
	}
}
func TestUnknownFieldsPreventEditCandidacy(t *testing.T) {
	pkg, _ := Encode(fixture(), []string{"box"})
	extra := strings.Replace(string(pkg), `"schema":`, `"extra":true,"schema":`, 1)
	x := Inspect([]byte(extra), MobileEnhanced, []string{"box"})
	if x.State != "REJECTED" {
		t.Fatal(x)
	}
}
