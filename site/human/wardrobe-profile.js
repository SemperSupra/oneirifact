/* Default styling is explicit product policy, not an inference of identity.
 * Geometry and source licenses are supplied by wardrobe-geometry.js. Selecting
 * a garment explicitly always takes precedence over activity/profile defaults.
 */
const freeze=value=>{if(value&&typeof value==='object'){for(const v of Object.values(value))freeze(v);Object.freeze(value);}return value;};
const require=(ok,code)=>{if(!ok){const e=new Error(code);e.code=code;throw e;}};
const clone=value=>JSON.parse(JSON.stringify(value));
const garment=(id,components)=>({id,...(components?{components}:{})});
const top=()=>garment('male_casualsuit04',[0]);
const trunks=()=>garment('mindfront_male_swimming_trunks_01');

export const WARDROBE_OUTFITS=freeze([
  {id:'auto',label:'Activity and presentation default'},
  {id:'none',label:'Anatomical exterior',garments:[]},
  {id:'casual_masculine',label:'T-shirt and trousers · masculine source',garments:[garment('male_casualsuit04')]},
  {id:'casual_feminine',label:'T-shirt and trousers · feminine source',garments:[garment('female_casualsuit01')]},
  {id:'sport_covered',label:'T-shirt and shorts',garments:[top(),trunks()]},
  {id:'sport_feminine',label:'Cropped T-shirt and leggings',garments:[garment('female_sportsuit01')]},
  {id:'swim_trunks',label:'Swimming trunks',garments:[trunks()]},
  {id:'swim_onepiece',label:'One-piece swimsuit',garments:[garment('mindfront_f_one-piece_swimsuit_01')]},
  {id:'swim_covered',label:'T-shirt and swim shorts',garments:[top(),trunks()]}
]);
export const WARDROBE_FOOTWEAR=freeze([
  {id:'auto',label:'Activity default'}, {id:'source',label:'Keep source footwear study',garments:[]},
  {id:'barefoot',label:'Barefoot',garments:[]},
  {id:'casual_flats',label:'Casual flat shoes and socks',garments:[garment('shoes01')]},
  {id:'sneakers',label:'Sneakers and socks',garments:[garment('shoes05')]}
]);
export const WARDROBE_ACTIVITIES=freeze(['casual','fitness','floor','swim','footwear_study']);

export function wardrobeActivity(name=''){
  require(typeof name==='string','WARDROBE_ACTIVITY_NAME');
  const id=name.toLowerCase();
  if(WARDROBE_ACTIVITIES.includes(id))return id;
  if(/heel.?break|stiletto/.test(id))return 'footwear_study';
  if(/swim|freestyle|breaststroke|backstroke|butterfly|shower|bath|wash/.test(id))return 'swim';
  if(/cartwheel|handstand|somersault|roll|wrestl|grappl|gymnastic|yoga|floor/.test(id))return 'floor';
  if(/squat|push.?up|sit.?up|burpee|lunge|jump|jog|run|exercise|dance|boxing|kick|fitness/.test(id))return 'fitness';
  return 'casual';
}

export function resolveWardrobeProfile({design,activity='casual',outfit='auto',footwear='auto',sourceFootwear=null}={}){
  require(design&&['man','woman','nonbinary','unspecified'].includes(design.gender)&&['masculine','feminine','blended'].includes(design.presentation),'WARDROBE_EXPLICIT_PROFILE');
  const age=design.shape?.common?.age_years;
  require(Number.isFinite(age)&&age>=1&&age<=90,'WARDROBE_MORPHOLOGY_AGE');
  require(WARDROBE_ACTIVITIES.includes(activity),'WARDROBE_ACTIVITY');
  require(WARDROBE_OUTFITS.some(x=>x.id===outfit)&&WARDROBE_FOOTWEAR.some(x=>x.id===footwear),'WARDROBE_SELECTION');
  require(sourceFootwear===null||typeof sourceFootwear==='string','WARDROBE_SOURCE_FOOTWEAR');
  const chronologicalAge=design.life_profile?.chronological_age_years??null;
  require(chronologicalAge===null||(Number.isFinite(chronologicalAge)&&chronologicalAge>=0&&chronologicalAge<=130),'WARDROBE_CHRONOLOGICAL_AGE');
  const requested={outfit,footwear},younger=age<18||(chronologicalAge!==null&&chronologicalAge<18),feminine=design.presentation==='feminine',neutral=design.presentation==='blended';
  if(outfit==='auto'){
    if(activity==='swim')outfit=younger||neutral?'swim_covered':feminine?'swim_onepiece':'swim_trunks';
    else if(['fitness','floor'].includes(activity))outfit=feminine&&!younger?'sport_feminine':'sport_covered';
    else outfit=feminine?'casual_feminine':'casual_masculine';
  }
  if(footwear==='auto')footwear=activity==='footwear_study'?(feminine&&!younger?'source':'casual_flats'):['swim','floor'].includes(activity)?'barefoot':activity==='fitness'?'sneakers':'casual_flats';
  const garments=[...WARDROBE_OUTFITS.find(x=>x.id===outfit).garments,...WARDROBE_FOOTWEAR.find(x=>x.id===footwear).garments];
  const receipt={schema:'oneirifact.wardrobe-profile/v1',activity,presentation:design.presentation,gender:design.gender,morphology_age_years:age,chronological_age_years:chronologicalAge,
    outfit_choice:requested.outfit==='auto'?'ACTIVITY_PROFILE_DEFAULT':'EXPLICIT',footwear_choice:requested.footwear==='auto'?'ACTIVITY_PROFILE_DEFAULT':'EXPLICIT',
    selected_outfit:outfit,selected_footwear:footwear,source_footwear:sourceFootwear,
    child_pattern_fit:younger?'ADULT_AUTHORED_GARMENTS_MAPPED_TO_YOUNGER_SOURCE_BODY; NOT_CHILD_AUTHORED_PATTERNS':'NOT_APPLICABLE',
    source_materials:'PLAIN_DISPLAY_MATERIALS; NO_TEXTILE_PERFORMANCE_CLAIM',
    contact_and_cloth_physics:'NOT_REQUALIFIED; NO_CLOTH_SIMULATION',
    notes:[...(outfit==='sport_covered'?['The shorts retain their swimming-trunks source identity.']:[]),...(outfit==='swim_covered'?['The added top is the original T-shirt geometry, not a qualified rashguard.']:[]),...(sourceFootwear&&/stiletto|heel/i.test(sourceFootwear)&&footwear!=='source'?['The source clip used a heel support study; changing display footwear does not correct its contacts.']:[])]};
  return {schema:'oneirifact.wardrobe-selection/v1',outfit,footwear,garments:clone(garments),preserveSourceFootwear:footwear==='source',receipt};
}
