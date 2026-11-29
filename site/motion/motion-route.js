/** Canonical, explicit Motion deep-link state. Never propagate unrelated URL data.
 * A single validated local design handoff marker must survive clip selection;
 * only the saved design JSON is authoritative, not a query-supplied body.
 */
export function motionRouteQuery(packageId,clipId,currentSearch='') {
  if(typeof packageId!=='string'||!packageId||typeof clipId!=='string'||!clipId)throw Error('Motion requires named package and clip');
  const result=new URLSearchParams({package:packageId,clip:clipId});
  const original=new URLSearchParams(currentSearch);
  if(original.getAll('design').length===1 && original.get('design')==='local')result.set('design','local');
  return '?'+result.toString();
}
