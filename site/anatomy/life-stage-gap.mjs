/* R272 cross-life-stage coverage critic. Exterior age interpolation does NOT manufacture internal organs. */
import {LIFE_STAGES,LIFE_STAGE_BOUNDS,ADULT_ANATOMY_REFERENCE_MIN_AGE} from '../human/life-stages.js';
export function buildStageCoverage(stages=LIFE_STAGES,bounds=LIFE_STAGE_BOUNDS){
  if(!Array.isArray(stages)||stages.length!==8||!Array.isArray(bounds?.age_years)||bounds.age_years.length!==2)throw Error('Unverified life-stage source');
  const [min,max]=bounds.age_years;
  if(min!==1||max!==90)throw Error('Life-stage source range drift');
  const ids=new Set(),rows=[];
  for(const x of stages){
    if(!x||typeof x.id!=='string'||ids.has(x.id)||!Number.isFinite(x.min)||!Number.isFinite(x.max)||x.max<=x.min)throw Error('Unverified stage');
    ids.add(x.id);
    const a=Math.max(x.min,min),b=Math.min(x.max,max);
    const hasOverlap=a<=b && a<x.max;
    const upperInclusive=hasOverlap && b<x.max;
    const exterior=hasOverlap?'PARAMETRIC_AUTHORING_ONLY':x.id==='infancy'?'NOT_SOURCE_SUPPORTED':'OUTSIDE_MORPHOLOGY_RANGE';
    const adultAge=ADULT_ANATOMY_REFERENCE_MIN_AGE;
    let reference='NO_SUPPORTED_EXTERIOR';
    if(hasOverlap){
      if(a>=adultAge) reference='PARTIAL_UNREGISTERED_ADULT_REFERENCE';
      else if(b>adultAge || (b===adultAge && upperInclusive)) reference='MIXED_EXPLICIT_COMPARISON_AND_ADULT_REFERENCE';
      else reference='OPTIONAL_EXPLICIT_ADULT_COMPARISON_ONLY';
    }
    rows.push({id:x.id,label:x.label,stage_start:x.min,stage_end_exclusive:x.max,exterior_state:exterior,exterior_overlap:hasOverlap?[a,b]:null,exterior_upper_inclusive:upperInclusive,adult_donor_reference:reference,age_qualified_internal_atlas:'NOT_AVAILABLE',qualified_internal_systems:0,sex_characteristic_interpolation:'NOT_QUALIFIED'});
  }
  if(rows[0].id!=='infancy'||rows.at(-1).id!=='late_adulthood'||rows.filter(x=>x.exterior_state==='PARAMETRIC_AUTHORING_ONLY').length!==7)throw Error('Life-stage ordering changed');
  return rows;
}
