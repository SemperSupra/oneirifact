package coupling
import(
 "bytes"
 "encoding/json"
 "fmt"
 "math"
 "os"
 "path/filepath"
 "testing"
 "github.com/SemperSupra/stable-character-pipeline/research/respiratory-vocal/behavior"
 "github.com/SemperSupra/stable-character-pipeline/research/respiratory-vocal/preview"
)
func TestRefinedPowerV1(t *testing.T){
 c:=config().Mechanics;c.OralResistancePaSPerM3=1e5
 // Isolated fixed 40ms source, RQ²=.001W, E=.00004J. Deliberately
 // retain authored fade only at actual event boundaries.
 p:=behavior.Performance{Schema:behavior.Schema,Classification:behavior.Classification,Action:behavior.Sing,SampleRateHz:behavior.Rate,Frames:[]behavior.Frame{{StartSample:0,EndSample:1920,Phase:behavior.Expiration,Route:behavior.Oral,OralFlowM3S:.0001,TotalFlowM3S:.0001,MouthFreeOpening:true,DevicePort:behavior.NoPort,Sources:[]behavior.Source{{Kind:behavior.GlottalVoiced,NominalHz:200,Amplitude:.7}}}}}
 type row struct{N int;OldGain,NewGain,OldRMS,NewRMS,OldEnergy,NewEnergy float64;OldSHA,NewSHA string}
 report:=[]row{};var first []byte;var baselinePreview []byte
 dir:=os.Getenv("RDTE_OUT");if dir==""{dir=t.TempDir()};if e:=os.MkdirAll(dir,0755);e!=nil{t.Fatal(e)}
 for _,n:=range []int{1,2,4,8}{
  rp,e:=RefineMechanicalGridV1(p,n);if e!=nil{t.Fatal(e)}
  old,or,e:=Render(rp,Config{Mechanics:c,NormalizationLossJ:.001});if e!=nil{t.Fatal(e)}
  raw,_,e:=preview.Render(rp);if e!=nil{t.Fatal(e)}
  want:=.2/math.Sqrt(float64(n));if math.Abs(or.Frames[0].NormalizedAmplitudeGain-want)>1e-12||math.Abs(or.Mechanics.ResistiveLossJ-.00004)>1e-12{t.Fatalf("expected old counterexample n=%d %+v",n,or)}
  now,nr,e:=RenderRefinedPowerV1(p,c,.025,n);if e!=nil{t.Fatal(e)}
  if math.Abs(nr.Gains[0]-.2)>1e-12||math.Abs(nr.Mechanics.ResistiveLossJ-.00004)>1e-12{t.Fatal("power or energy mismatch")}
  if n==1{first=now;baselinePreview=raw}else{
   if !bytes.Equal(first,now){t.Fatal("corrected PCM changed under pure numerical subdivision")}
   if bytes.Equal(baselinePreview,raw){t.Fatal("expected second donor frame-edge envelope defect")}
  }
  if n>1&&or.Audio.SHA256==report[0].OldSHA{t.Fatal("expected old PCM difference")}
  for name,w:=range map[string][]byte{"old":old,"power":now,"preview":raw}{if e:=os.WriteFile(filepath.Join(dir,fmt.Sprintf("%s-%d.wav",name,n)),w,0644);e!=nil{t.Fatal(e)}}
  report=append(report,row{n,or.Frames[0].NormalizedAmplitudeGain,nr.Gains[0],or.Audio.RMS,nr.Audio.RMS,or.Mechanics.ResistiveLossJ,nr.Mechanics.ResistiveLossJ,or.Audio.SHA256,nr.Audio.SHA256})
 }
 // Reuse every actual original source fixture and its exact renderer. The
 // candidate must preserve original inputs, unmodified preview and clicks.
 fixtures:=preview.Fixtures();if len(fixtures)!=17{t.Fatal("fixture drift")}
 fixturesPassed:=0
 for name,f:=range fixtures{cfg:=config().Mechanics
  original,_,e:=preview.Render(f);if e!=nil{t.Fatal(e)}
  before,_:=json.Marshal(f);var ref []byte
  for _,n:=range []int{1,2,4,8}{w,r,e:=RenderRefinedPowerV1(f,cfg,20,n);if e!=nil{t.Fatalf("%s/%d %v",name,n,e)}
   if n==1{ref=w}else if !bytes.Equal(ref,w){t.Fatalf("%s PCM differs under subdivision %d",name,n)}
   if r.Mechanics.MaxAbsEnergyResidualJ>1e-10||r.Audio.Peak>=.99{t.Fatalf("%s invalid receipt",name)}
   if name=="beatbox_nonpulmonary"&&!bytes.Equal(w,original){t.Fatal("nonpulmonary authored click lost")}
  }
  after,_:=json.Marshal(f);again,_,e:=preview.Render(f);if e!=nil||!bytes.Equal(before,after)||!bytes.Equal(original,again){t.Fatal("original donor mutated")}
  fixturesPassed++
 }
 for _,bad:=range []float64{0,-1,math.NaN(),math.Inf(1)}{if _,_,e:=RenderRefinedPowerV1(p,c,bad,2);e==nil{t.Fatal("invalid power reference accepted")}}
 if _,_,e:=RenderRefinedPowerV1(p,c,.025,0);e==nil{t.Fatal("invalid subdivision accepted")}
 bad:=p;bad.Classification="PRIVATE_PERSONAL_VOICE";if _,_,e:=RenderRefinedPowerV1(bad,c,.025,2);e==nil{t.Fatal("protected data admitted")}
 b,e:=json.MarshalIndent(map[string]any{"scope":"ACTUAL_DONOR_PURE_REFINEMENT_POWER_CANDIDATE","rows":report,"original_fixtures":fixturesPassed,"fixture_partition_trials":fixturesPassed*4,"limits":[]string{"Prescribed piecewise constant flow. Physical power-to-sound calibration, varying-power interpolation, dynamic tract and physiology unqualified.","Candidate retains authored acoustic frame boundaries. Does not reinterpret arbitrary source event segmentation."}}, "", "  ");if e!=nil{t.Fatal(e)}
 if e=os.WriteFile(filepath.Join(dir,"receipt.json"),b,0644);e!=nil{t.Fatal(e)}
 t.Log(string(b))
}
