// Original, bounded derived-only worker fixture. No network or source writes.
package main
import("crypto/sha256";"encoding/hex";"encoding/json";"fmt";"io";"os";"time")
func main(){
 if len(os.Args)!=2 {os.Exit(2)}
 switch os.Args[1] {
 case "--probe": fmt.Println("local-sum/v1"); return
 case "--wait": fmt.Fprintln(os.Stderr,"READY"); time.Sleep(30*time.Second); os.Exit(3)
 case "--derive":
 default: os.Exit(2)
 }
 b,e:=io.ReadAll(io.LimitReader(os.Stdin,4097));if e!=nil||len(b)>4096{os.Exit(2)}
 var xs []int; if json.Unmarshal(b,&xs)!=nil||len(xs)==0||len(xs)>64{os.Exit(2)}
 sum:=0;for _,x:=range xs{if x < -1000||x>1000{os.Exit(2)};sum+=x}
 h:=sha256.Sum256(b)
 fmt.Printf("%s:%d:%d\n",hex.EncodeToString(h[:]),len(xs),sum)
}
