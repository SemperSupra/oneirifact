/* R272 cross-life-stage coverage critic. Exterior age interpolation does NOT manufacture internal organs. */
import {LIFE_STAGES,LIFE_STAGE_BOUNDS} from '../human/life-stages.js';
export function buildStageCoverage(stages=LIFE_STAGES,bounds=LIFE_STAGE_BOUNDS){
  if(!Array.isArray(stages)||stages.length!==8||!Array.isArray(bounds?.age_years)||bounds.age_years.length!==2)throw Error('Unverified life-stage source');
  const [min,max]=bounds.age_years;
  if(min!==1||max!==90)throw Error('Life-stage source range drift');
  const ids=new Set(),rows=[];
  for(const x of stages){
    if(!x||typeof x.id!=='string'||ids.has(x.id)||!Number.isFinite(x.min)||!Number.isFinite(x.max)||x.max<=x.min)throw Error('Unverified stage');
    ids.add(x.id);
    const a=Math.max(x.min,min),b=Math.min(x.max,max);
    const exterior=x.id==='infancy'?'NOT_SOURCE_SUPPORTED':a<=b?'PARAMETRIC_AUTHORING_ONLY':'OUTSIDE_MORPHOLOGY_RANGE';
    const adult=x.id.includes('adulthood');
    rows.push({id:x.id,label:x.label,stage_start:x.min,stage_end_exclusive:x.max,exterior_state:exterior,exterior_overlap:a<=b?[a,b]:null,adult_donor_reference:adult?'PARTIAL_UNREGISTERED_ADULT_REFERENCE':'OPTIONAL_EXPLICIT_ADULT_COMPARISON_ONLY',age_qualified_internal_atlas:'NOT_AVAILABLE',qualified_internal_systems:0,sex_characteristic_interpolation:'NOT_QUALIFIED'});
  }
  if(rows[0].id!=='infancy'||rows.at(-1).id!=='late_adulthood'||rows.filter(x=>x.exterior_state==='PARAMETRIC_AUTHORING_ONLY').length!==7)throw Error('Life-stage ordering changed');
  return rows;
}
