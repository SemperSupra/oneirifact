/* Source-bound subtle whole-body response. This is an authored, deterministic
 * skeletal proxy. It does not model diaphragm mechanics, airway pressure,
 * respiratory physiology, muscle volume, skin tissue or organ displacement.
 * The same reference is shared by all R262 generated activity families.
 */
export const SECONDARY_MOTION_SCHEMA='oneirifact.secondary-motion-intent/v1';
const profiles=Object.freeze({
 Support:.48,Swimming:.42,Partners:.65,Locomotion:.80,Hygiene:.65
});
function finite(v,a,b){return typeof v==='number'&&Number.isFinite(v)&&v>=a&&v<=b;}
export function secondaryMotionIntent({family,normalizedTime,duration_s,control=0}){
 if(!Object.hasOwn(profiles,family))throw Error('Unknown secondary motion family');
 if(!finite(normalizedTime,0,1)||!finite(duration_s,2,12)||!finite(control,0,1))throw Error('Invalid secondary phase, duration or control strength');
 // 2 complete quiet breaths for an 8 s hygiene phrase; otherwise one cycle.
 // The chosen rates are authoring defaults, NOT measured respiration.
 const cycles=Math.max(1,Math.round(duration_s/4)),phase=2*Math.PI*normalizedTime*cycles;
 const quiet=Math.sin(phase),response=profiles[family]*(1-.85*control),amplitude=response*quiet;
 const channels=[
  {node:'spine01',axis:[1,0,0],angle_deg:.25*amplitude,role:'chest-expansion-skeletal-proxy'},
  {node:'neck01',axis:[1,0,0],angle_deg:-.12*amplitude,role:'throat-pose-skeletal-proxy'},
  {node:'jaw',axis:[1,0,0],angle_deg:.075*amplitude,role:'subtle-facial-pose-skeletal-proxy'}
 ];
 return Object.freeze({schema:SECONDARY_MOTION_SCHEMA,family,phase,cycles,style_control:control,channels,physical_status:'NOT_SIMULATED',
  unresolved:['rib-cage tissue expansion','diaphragm excursion and pressure','airway and laryngeal tissue','face skin and soft-tissue response','heart/lung/organ inertia and volume','mass-coupled breathing']});
}
