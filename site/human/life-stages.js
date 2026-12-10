/* Source-backed life-stage morphology. Modeling age, chronological age and
 * functional capability are independent values. This is not an age estimator.
 * The adult release remains unchanged; the supplementary source adds actual
 * baby/child targets with the same visible/helper vertex identities.
 */
const freeze=value=>{if(value&&typeof value==='object'){for(const v of Object.values(value))freeze(v);Object.freeze(value);}return value;};
const require=(ok,code)=>{if(!ok){const e=new Error(code);e.code=code;throw e;}};
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));
const finite=(value,lo,hi)=>typeof value==='number'&&Number.isFinite(value)&&value>=lo&&value<=hi;
const clone=value=>JSON.parse(JSON.stringify(value));
const bytesOf=value=>value instanceof ArrayBuffer?new Uint8Array(value):ArrayBuffer.isView(value)?new Uint8Array(value.buffer,value.byteOffset,value.byteLength):null;
const digest=async data=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),v=>v.toString(16).padStart(2,'0')).join('');
const sourceData=new WeakMap();
let loadPromise;

export const LIFE_STAGE_ASSET=freeze({
  release:'life-stage-basis-r260-v1',path:'data/life-stage-basis.bin',bytes:3678336,
  sha256:'0880b16df5ed09274872ea3aff543fa46afe672f2bf3dbfd0370d3d48f249a6d',
  sourceRepository:'makehumancommunity/makehuman',sourceRevision:'a8bc2d54ff0ac92e78ff71431b1023eda42bf482',license:'CC0-1.0',
  vertices:19158,visibleVertices:13380,basisArrays:16,adultBasisRelease:'shared-design-r237-v1'
});
export const LIFE_STAGE_REGIONS=freeze(['shoulder','upper_arm','thigh','calf','back','pectoral','abdomen','hip_width','hip_depth','upper_leg_length','lower_leg_length']);
export const ADULT_ANATOMY_REFERENCE_MIN_AGE=18;
export const LIFE_STAGE_BOUNDS=freeze({age_years:[1,90],height_m:[.45,2.2],muscularity:[0,1],mass_morph:[0,1],torso_depth:[0,1],torso_width:[0,1],torso_length:[0,1],torso_vshape:[0,1],spine_flexion_deg:[-10,20]});
export const FUNCTIONAL_CAPABILITIES=freeze(['unspecified','independent','limited_mobility','assisted_mobility']);
// These are navigation bins. WHO adolescence is 10–19 inclusive; the other
// boundaries are product authoring bins, not universal developmental cutoffs.
export const LIFE_STAGES=freeze([
  {id:'infancy',label:'Infancy',min:0,max:1,sourceSupported:false},
  {id:'toddlerhood',label:'Toddlerhood',min:1,max:3,defaultMorphologyAge:1},
  {id:'early_childhood',label:'Early childhood',min:3,max:6,defaultMorphologyAge:4},
  {id:'middle_childhood',label:'Middle childhood',min:6,max:10,defaultMorphologyAge:8},
  {id:'adolescence',label:'Adolescence',min:10,max:20,defaultMorphologyAge:15},
  {id:'early_adulthood',label:'Early adulthood',min:20,max:40,defaultMorphologyAge:25},
  {id:'middle_adulthood',label:'Middle adulthood',min:40,max:65,defaultMorphologyAge:50},
  {id:'late_adulthood',label:'Late adulthood',min:65,max:131,defaultMorphologyAge:75}
]);

export function lifeStageForAge(age){
  if(age===null||age===undefined)return {id:'unspecified',label:'Chronological age unspecified'};
  require(finite(age,0,130),'CHRONOLOGICAL_AGE');
  return clone(LIFE_STAGES.find(stage=>age>=stage.min&&age<stage.max));
}

export function ageWeights(years){
  require(finite(years,1,90),'MORPHOLOGY_AGE');
  if(years>=25){const old=(years-25)/65;return {baby:0,child:0,young:1-old,old};}
  // Independent implementation of the source's documented four-anchor blend.
  // 5.333 is deliberately retained from the pinned source, including its small
  // baby contribution at exactly 10 years; do not replace it with a rounded age.
  const value=(years-1)/48,young=Math.max(0,(value-.1875)*3.2);
  return {baby:Math.max(0,1-value*5.333),child:Math.max(0,Math.min(1,5.333*value)-young),young,old:0};
}

export function validateLifeProfile(profile){
  require(exact(profile,['schema','chronological_age_years','functional_capability'])&&profile.schema==='oneirifact.human-life-profile/v1','LIFE_PROFILE_SCHEMA');
  require(profile.chronological_age_years===null||finite(profile.chronological_age_years,0,130),'CHRONOLOGICAL_AGE');
  require(FUNCTIONAL_CAPABILITIES.includes(profile.functional_capability),'FUNCTIONAL_CAPABILITY');
  return profile;
}

export function validateLifeStageShape(shape){
  require(exact(shape,['schema','common','appearance_mix','regional','anatomical_configuration'])&&shape.schema==='oneirifact.shared-human-morphology/v2','LIFE_STAGE_SHAPE_SCHEMA');
  require(exact(shape.common,Object.keys(LIFE_STAGE_BOUNDS))&&exact(shape.regional,LIFE_STAGE_REGIONS),'LIFE_STAGE_SHAPE_FIELDS');
  for(const [key,[lo,hi]] of Object.entries(LIFE_STAGE_BOUNDS))require(finite(shape.common[key],lo,hi),'LIFE_STAGE_RANGE_'+key);
  for(const key of LIFE_STAGE_REGIONS)require(finite(shape.regional[key],0,1),'LIFE_STAGE_RANGE_'+key);
  require(finite(shape.appearance_mix,0,1),'LIFE_STAGE_APPEARANCE');
  require(['UNSPECIFIED','female_reference','male_reference'].includes(shape.anatomical_configuration),'LIFE_STAGE_ANATOMICAL_CONFIGURATION');
  return shape;
}

export function validateLifeStageDesign(design){
  require(exact(design,['schema','mode','gender','presentation','linked','shape','life_profile'])&&design.schema==='oneirifact.shared-human-design/v2','LIFE_STAGE_DESIGN_SCHEMA');
  require(['binary','advanced'].includes(design.mode)&&typeof design.linked==='boolean','LIFE_STAGE_DESIGN_MODE');
  validateLifeStageShape(design.shape);validateLifeProfile(design.life_profile);
  const genders=design.mode==='binary'?['man','woman']:['man','woman','nonbinary','unspecified'];
  const presentations=design.mode==='binary'?['masculine','feminine']:['masculine','feminine','blended'];
  require(genders.includes(design.gender)&&presentations.includes(design.presentation),'LIFE_STAGE_PRESENTATION');
  require(design.presentation==='blended'||design.shape.appearance_mix===(design.presentation==='masculine'?1:0),'LIFE_STAGE_APPEARANCE_LINK');
  require(!design.linked||(['man','woman'].includes(design.gender)&&design.presentation===(design.gender==='man'?'masculine':'feminine')),'LIFE_STAGE_GENDER_LINK');
  return design;
}

export async function decodeLifeStageBasis(input){
  // Snapshot before the asynchronous digest so a caller cannot race verification
  // and replace the geometry which is retained after that verification.
  const bytes=bytesOf(input)?.slice();
  require(bytes&&bytes.byteLength===LIFE_STAGE_ASSET.bytes&&await digest(bytes)===LIFE_STAGE_ASSET.sha256,'LIFE_STAGE_BASIS_IDENTITY');
  const token=freeze({schema:'oneirifact.verified-life-stage-basis/v1',release:LIFE_STAGE_ASSET.release,sourceRevision:LIFE_STAGE_ASSET.sourceRevision,assetSha256:LIFE_STAGE_ASSET.sha256,vertices:19158,basisArrays:16});
  const data=new Float32Array(bytes.slice().buffer);require(data.every(Number.isFinite),'NONFINITE_LIFE_STAGE_BASIS');sourceData.set(token,data);return token;
}

export async function loadLifeStageBasis({assetURL}={}){
  const load=async()=>{const response=await fetch(assetURL||new URL(LIFE_STAGE_ASSET.path,import.meta.url));require(response.ok,'LIFE_STAGE_BASIS_UNAVAILABLE');return decodeLifeStageBasis(await response.arrayBuffer());};
  if(assetURL)return load();
  if(!loadPromise)loadPromise=load().catch(error=>{loadPromise=undefined;throw error;});
  return loadPromise;
}

/** Return unscaled R237-coordinate geometry including all helper vertices.
 * adultData must come from the existing hash-verified adult basis loader. The
 * caller applies stature/floor alignment and the established 163-joint refit.
 */
export function evaluateLifeStageRaw(shape,adultData,lifeBasis){
  validateLifeStageShape(shape);
  const youngData=sourceData.get(lifeBasis);require(youngData,'UNVERIFIED_LIFE_STAGE_BASIS');
  const L=19158*3;require(adultData instanceof Float32Array&&adultData.length===32*L,'ADULT_BASIS_LAYOUT');
  const c=shape.common,w=ageWeights(c.age_years),adultWeight=w.young+w.old;
  const macro=[1,c.muscularity*(1-c.mass_morph),c.muscularity*c.mass_morph,(1-c.muscularity)*(1-c.mass_morph)];
  const adult=[1],younger=[];
  for(const sex of [1-shape.appearance_mix,shape.appearance_mix]){
    for(const age of [w.young,w.old])for(const component of macro)adult.push(sex*age*component);
    for(const age of [w.baby,w.child])for(const component of macro)younger.push(sex*age*component);
  }
  adult.push(...[c.torso_depth,c.torso_width,c.torso_length,c.torso_vshape,...LIFE_STAGE_REGIONS.map(key=>shape.regional[key])].map(value=>value*adultWeight));
  const raw=new Float64Array(L);
  for(const [coefficients,data] of [[adult,adultData],[younger,youngData]])for(let k=0;k<coefficients.length;k++)if(coefficients[k])for(let i=0;i<L;i++)raw[i]+=coefficients[k]*data[k*L+i];
  require(raw.every(Number.isFinite),'NONFINITE_LIFE_STAGE_SHAPE');
  return {raw,ageWeights:w,coefficients:{adult,younger},receipt:{schema:'oneirifact.life-stage-morphology/v1',source_revision:LIFE_STAGE_ASSET.sourceRevision,source_asset_sha256:LIFE_STAGE_ASSET.sha256,morphology_age_years:c.age_years,source_age_weights:w,regional_adult_target_weight:adultWeight,geometry:'SOURCE_TARGET_MORPHOLOGY',age_interpretation:'APPROXIMATE_DESIGN_PARAMETER',functional_motion_effect:'NOT_INFERRED',pediatric_internal_anatomy:'NOT_GENERATED',growth_and_puberty_validation:'UNQUALIFIED'}};
}

export function createLifeStageDesign(baseDesign,options={}, {adultData,lifeBasis}={}){
  require(baseDesign&&['oneirifact.shared-human-design/v1','oneirifact.shared-human-design/v2'].includes(baseDesign.schema),'BASE_DESIGN_SCHEMA');
  const design=clone(baseDesign);
  if(design.schema.endsWith('/v1')){
    require(exact(design,['schema','mode','gender','presentation','linked','shape'])&&design.shape.schema==='oneirifact.shared-adult-morphology/v1','BASE_DESIGN_SCHEMA');
    require(finite(design.shape.common.age_years,25,90)&&finite(design.shape.common.height_m,1.45,2),'INVALID_LEGACY_DESIGN_RANGE');
    design.life_profile={schema:'oneirifact.human-life-profile/v1',chronological_age_years:null,functional_capability:'unspecified'};
  }
  design.schema='oneirifact.shared-human-design/v2';design.shape.schema='oneirifact.shared-human-morphology/v2';validateLifeStageDesign(design);
  const allowed=['stage','morphologyAgeYears','chronologicalAgeYears','functionalCapability','heightM'];
  require(options&&typeof options==='object'&&!Array.isArray(options)&&Object.keys(options).every(k=>allowed.includes(k)),'LIFE_STAGE_PRESET_OPTIONS');
  const stage=options.stage===undefined?null:LIFE_STAGES.find(s=>s.id===options.stage);
  if(options.stage!==undefined)require(stage&&Number.isFinite(stage.defaultMorphologyAge),'UNSUPPORTED_LIFE_STAGE_PRESET');
  design.shape.common.age_years=Object.hasOwn(options,'morphologyAgeYears')?options.morphologyAgeYears:stage?.defaultMorphologyAge??design.shape.common.age_years;
  if(Object.hasOwn(options,'chronologicalAgeYears'))design.life_profile.chronological_age_years=options.chronologicalAgeYears;
  if(Object.hasOwn(options,'functionalCapability'))design.life_profile.functional_capability=options.functionalCapability;
  validateLifeStageDesign(design);
  if(Object.hasOwn(options,'heightM'))design.shape.common.height_m=options.heightM;
  else{
    const {raw}=evaluateLifeStageRaw(design.shape,adultData,lifeBasis);let lo=Infinity,hi=-Infinity;
    for(let i=0;i<13380;i++){lo=Math.min(lo,raw[3*i+2]);hi=Math.max(hi,raw[3*i+2]);}
    design.shape.common.height_m=hi-lo;
  }
  return validateLifeStageDesign(design);
}

export function anatomyAgeCompatibility(morphologyAgeYears,{explicitAdultReference=false}={}){
  ageWeights(morphologyAgeYears);require(typeof explicitAdultReference==='boolean','ANATOMY_AGE_OPTION');
  const younger=morphologyAgeYears<ADULT_ANATOMY_REFERENCE_MIN_AGE;
  return {schema:'oneirifact.anatomy-age-compatibility/v1',morphology_age_years:morphologyAgeYears,source_age_scope:'ADULT_REFERENCE',automaticBindingAllowed:!younger,referenceDisplayAllowed:!younger||explicitAdultReference,
    status:younger?(explicitAdultReference?'EXPLICIT_ADULT_REFERENCE_NOT_PEDIATRIC':'HOLD_ADULT_REFERENCE_FOR_NONADULT'):'ADULT_REFERENCE_AGE_SPECIFIC_FIT_UNQUALIFIED',
    pediatric_geometry_available:false,age_specific_internal_geometry:'NOT_GENERATED',clinical_fit:'UNQUALIFIED',
    note:younger?'The available atlas depicts adult anatomy. It is not age-matched pediatric anatomy.':'The adult atlas remains a source reference; age-specific internal morphology is not generated.'};
}

export function lifeStageDesignReceipt(design){
  validateLifeStageDesign(design);
  return {schema:'oneirifact.human-life-design-receipt/v1',life_profile:clone(design.life_profile),chronological_stage:lifeStageForAge(design.life_profile.chronological_age_years),morphology_age_years:design.shape.common.age_years,
    source_age_weights:ageWeights(design.shape.common.age_years),functional_motion_effect:'METADATA_ONLY_NOT_AUTOMATICALLY_APPLIED',anatomy_age:anatomyAgeCompatibility(design.shape.common.age_years),biological_age:'NOT_ESTIMATED',growth_or_puberty_model:'NOT_VALIDATED'};
}
