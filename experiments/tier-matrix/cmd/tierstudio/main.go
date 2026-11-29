// tierstudio is a source-free native CLI custody probe, not a graph editor.
package main

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "errors"
 "flag"
 "fmt"
 "io"
 "os"
 "path/filepath"
 tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

const maxBytes = 512 << 10

type report struct {
 Scope string `json:"scope"`
 State string `json:"state"`
 Reason string `json:"reason,omitempty"`
 EnvelopeSHA256 string `json:"envelope_sha256,omitempty"`
 SourceSHA256 string `json:"source_sha256,omitempty"`
 Missing []string `json:"missing,omitempty"`
 Exported bool `json:"exported"`
 Renderer string `json:"renderer"`
 GraphCAS string `json:"graph_cas"`
}

func digest(b []byte) string {
 h := sha256.Sum256(b)
 return hex.EncodeToString(h[:])
}

func readBounded(path string) ([]byte,error) {
 st, err := os.Lstat(path)
 if err != nil { return nil,err }
 if !st.Mode().IsRegular() || st.Size() <= 0 || st.Size() > maxBytes { return nil,errors.New("INVALID_INPUT_FILE") }
 f,err:=os.Open(path)
 if err!=nil {return nil,err}
 defer f.Close()
 b,err:=io.ReadAll(io.LimitReader(f,maxBytes+1))
 if err!=nil{return nil,err}
 if len(b)==0||len(b)>maxBytes{return nil,errors.New("INPUT_SIZE_LIMIT")}
 return b,nil
}

// Publish exact original bytes; never overwrite an existing destination.
func saveNew(path string, b []byte) error {
 f,err:=os.CreateTemp(filepath.Dir(path),".tierstudio-pending-")
 if err!=nil{return err}
 name:=f.Name()
 defer os.Remove(name)
 if _,err=f.Write(b);err==nil{err=f.Sync()}
 closeErr:=f.Close()
 if err!=nil{return err}
 if closeErr!=nil{return closeErr}
 return os.Link(name,path)
}

func run(args []string) (report,error) {
 r:=report{Scope:"SYNTHETIC_NATIVE_SOURCE_CUSTODY_ONLY",State:"REJECTED",Renderer:"NOT_QUALIFIED",GraphCAS:"NOT_IMPLEMENTED"}
 fs:=flag.NewFlagSet("tierstudio",flag.ContinueOnError)
 fs.SetOutput(os.Stderr)
 input:=fs.String("input","","existing portable source envelope")
 output:=fs.String("export","","new path for unchanged envelope; never overwrites")
 if err:=fs.Parse(args);err!=nil{return r,err}
 if *input==""||fs.NArg()!=0{return r,errors.New("INPUT_REQUIRED")}
 b,err:=readBounded(*input)
 if err!=nil{return r,err}
 x:=tm.Inspect(b,tm.StudioFull,[]string{})
 if x.State=="REJECTED"{r.Reason=x.Reason;return r,errors.New("ENVELOPE_REJECTED")}
 r.State=x.State
 r.Reason=x.Reason
 // The CLI does not validate or edit graphs, even when the envelope is a candidate.
 if r.State=="EDIT_CANDIDATE"{r.State="READ_ONLY";r.Reason="NO_CANONICAL_GRAPH_AUTHORITY"}
 r.EnvelopeSHA256=digest(b)
 r.Missing=x.Missing
 if len(x.Source)>0{r.SourceSHA256=digest(x.Source)}
 if *output!=""{
  if err:=saveNew(*output,x.Original);err!=nil{return r,err}
  r.Exported=true
 }
 return r,nil
}

func main(){
 r,err:=run(os.Args[1:])
 if errors.Is(err,flag.ErrHelp){return}
 if err!=nil {r.State="REJECTED";r.Reason=err.Error()}
 if e:=json.NewEncoder(os.Stdout).Encode(r);e!=nil {fmt.Fprintln(os.Stderr,e);os.Exit(1)}
 if err!=nil{os.Exit(2)}
}
