package main
import("encoding/json";"fmt";"io";"os";"oneirifact-rigvnext/core")
type Bundle struct {Source core.Rig `json:"source"`;Pose core.Pose `json:"pose"`}
func run()int{
 if len(os.Args)!=3{fmt.Fprintln(os.Stderr,"usage: rig revision|eval bundle.json");return 2}
 f,e:=os.Open(os.Args[2]);if e!=nil{fmt.Fprintln(os.Stderr,e);return 2};defer f.Close()
 dec:=json.NewDecoder(f);dec.DisallowUnknownFields();var b Bundle;if e=dec.Decode(&b);e!=nil{fmt.Fprintln(os.Stderr,e);return 2};var tail any;if dec.Decode(&tail)!=io.EOF{fmt.Fprintln(os.Stderr,"trailing data");return 2}
 if os.Args[1]=="revision"{v,e:=b.Source.Revision();if e!=nil{fmt.Fprintln(os.Stderr,e);return 2};fmt.Println(v);return 0}
 if os.Args[1]!="eval"{return 2};v,e:=core.Evaluate(b.Source,b.Pose);if e!=nil{fmt.Fprintln(os.Stderr,e);return 2};if e=json.NewEncoder(os.Stdout).Encode(v);e!=nil{return 2};if !v.Accepted{return 3};return 0
}
func main(){os.Exit(run())}
