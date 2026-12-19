// Isolated candidate: separate authored acoustic event clock from numerical refinement.
// Uses exact public SCP donor APIs. No protected source and no physiology claim.
package coupling
import (
 "errors"
 "fmt"
 "math"
 "github.com/SemperSupra/stable-character-pipeline/research/respiratory-vocal/behavior"
 "github.com/SemperSupra/stable-character-pipeline/research/respiratory-vocal/physics"
 "github.com/SemperSupra/stable-character-pipeline/research/respiratory-vocal/preview"
)
type RefinedPowerReceiptV1 struct{
 Validity string
 Mechanics physics.Receipt
 Audio preview.Receipt
 Gains []float64
 Partitions int
}
func RefineMechanicalGridV1(p behavior.Performance,n int)(behavior.Performance,error){
 if e:=p.Validate();e!=nil{return behavior.Performance{},e}
 if n<1||n>16||len(p.Frames)*n>256{return behavior.Performance{},errors.New("partition budget")}
 refined:=p;refined.Frames=nil
 for _,f:=range p.Frames{
  count:=f.EndSample-f.StartSample;if count<n{return behavior.Performance{},errors.New("subsample refinement")}
  for k:=0;k<n;k++{g:=f;g.StartSample=f.StartSample+count*k/n;g.EndSample=f.StartSample+count*(k+1)/n;refined.Frames=append(refined.Frames,g)}
 }
 return refined,refined.Validate()
}
func RenderRefinedPowerV1(p behavior.Performance,c physics.Config,referenceW float64,n int)([]byte,RefinedPowerReceiptV1,error){
 var empty RefinedPowerReceiptV1
 if math.IsNaN(referenceW)||math.IsInf(referenceW,0)||referenceW<1e-9||referenceW>1e6{return nil,empty,errors.New("invalid reference W")}
 refined,e:=RefineMechanicalGridV1(p,n);if e!=nil{return nil,empty,e}
 mr,e:=physics.Integrate(refined,c);if e!=nil{return nil,empty,e}
 if len(mr.Frames)!=len(p.Frames)*n{return nil,empty,errors.New("clock mismatch")}
 cp:=p;cp.Frames=append([]behavior.Frame(nil),p.Frames...)
 gains:=make([]float64,0,len(cp.Frames))
 for i,f:=range p.Frames{
  a,b:=mr.Frames[i*n],mr.Frames[(i+1)*n-1]
  if a.StartSample!=f.StartSample||b.EndSample!=f.EndSample{return nil,empty,errors.New("semantic clock mismatch")}
  // Independently use the prescribed flow and R per semantic event, not
  // integrated frame energy as amplitude. Require every native substep's
  // power to agree before rendering on the unchanged authored event grid.
  power:=c.NasalResistancePaSPerM3*f.NasalFlowM3S*f.NasalFlowM3S+c.OralResistancePaSPerM3*f.OralFlowM3S*f.OralFlowM3S+c.PortResistancePaSPerM3*f.ObjectFlowM3S*f.ObjectFlowM3S
  if power<0||math.IsNaN(power)||math.IsInf(power,0){return nil,empty,errors.New("nonfinite power")}
  for j:=0;j<n;j++{s:=mr.Frames[i*n+j];dt:=float64(s.EndSample-s.StartSample)/behavior.Rate;actual:=s.ResistiveLossJ/dt
   if s.FlowM3S!=f.TotalFlowM3S||math.Abs(actual-power)>1e-10*math.Max(1,power){return nil,empty,fmt.Errorf("nonconstant power at authored event %d",i)}
  }
  g:=math.Min(1,math.Sqrt(power/referenceW));gains=append(gains,g)
  sources:=append([]behavior.Source(nil),f.Sources...)
  for j:=range sources{if sources[j].Kind!=behavior.ArticulatoryClick{sources[j].Amplitude*=g}}
  cp.Frames[i].Sources=sources
 }
 wav,ar,e:=preview.Render(cp);if e!=nil{return nil,empty,e}
 return wav,RefinedPowerReceiptV1{"uncalibrated_power_gain_constant_within_authored_events_not_physiological",mr,ar,gains,n},nil
}
