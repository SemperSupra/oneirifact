/* Oneirifact MotionScore v0: a deterministic semantic plan, not a physics solver.
 * Source refs and native rigs remain authoritative. No library entry promotes
 * a planned contact, organ deformation or prop interaction to physical PASS.
 */
export const MOTION_SCHEMA='oneirifact.motion-score/v0';
export const PRIMITIVES=Object.freeze({
 body:['hold','translate','step','weight-shift','turn','pivot','plié','rise','squat','jump','land','sit','lean','counterbalance','mount-follow','brace','recover'],
 arms:['reach','swing','guard','windup','follow-through','lead','frame','port-de-bras','reins','steer','parry'],
 hands:['open','close','pinch','grasp','release','catch','point','touch','blade-grip','reins-grip','steering-grip'],
 feet:['plant','lift','roll','point','flex','relevé','tendu','strike','stair-tread'],
 face:['neutral','smile','frown','jaw-open','brow-raise','blink','squint'],
 eyes:['fixate','saccade','track','look-away','converge'],
 breath:['inhale','exhale','hold-breath','recover-breath'],
 anatomy:['rig-follow','tissue-solve','organ-contact','inertial-response']
});
export const STYLE_PRESETS=Object.freeze({
 neutral:{speed:1,weight:0,time:0,space:0,flow:0,precision:1},
 slow:{speed:.6,weight:0,time:-.5,space:0,flow:0,precision:1},
 speedy:{speed:1.5,weight:0,time:.65,space:.3,flow:0,precision:.9},
 graceful:{speed:.9,weight:-.45,time:-.6,space:-.25,flow:.6,precision:.95},
 abrupt:{speed:1.1,weight:.5,time:.95,space:.6,flow:-.6,precision:.85},
 robotic:{speed:1,weight:0,time:.5,space:.9,flow:-1,precision:1},
 clumsy:{speed:.85,weight:.25,time:.45,space:-.4,flow:.35,precision:.6},
 gentle:{speed:.75,weight:-.8,time:-.7,space:.1,flow:.5,precision:.95},
 forceful:{speed:1.1,weight:.85,time:.45,space:.7,flow:-.5,precision:.9}
});
export const CHANNELS=Object.freeze(['body','arms.L','arms.R','hand.L','hand.R','foot.L','foot.R','face','eyes','breath','anatomy']);
const primitives=new Set(Object.values(PRIMITIVES).flat());
const finite=(n,a,b)=>typeof n==='number'&&Number.isFinite(n)&&n>=a&&n<=b;
function requireValid(ok,message){if(!ok)throw Error('MotionScore: '+message)}
export const action=(actor,channel,primitive,target=null)=>({actor,channel,primitive,...(target?{target}:{})});
export const phrase=(id,duration_s,actions=[],events=[])=>({op:'phrase',id,duration_s,actions,events});
export const sequence=(...children)=>({op:'sequence',children});
export const parallel=(...children)=>({op:'parallel',children});
export const repeat=(count,child)=>({op:'repeat',count,child});
const A=action,P=phrase,S=sequence,X=parallel;
const study=(id,title,actors,props,score,requirements)=>Object.freeze({
 schema:MOTION_SCHEMA,id,title,actors,props,score,
 style:'neutral',requirements,
 acceptance:{kinematics:'PLANNED_NOT_BAKED',contacts:'NOT_SOLVED',props:'NOT_CONSTRUCTED',tissue:'NOT_SOLVED'}
});
export const MOTION_STUDIES=Object.freeze([
 study('partner-dance','Partner dance · traveling turn',['lead','follow'],[],
  S(P('establish-frame',1.2,[A('lead','arms.L','frame','follow'),A('follow','arms.R','frame','lead'),A('lead','eyes','fixate','follow'),A('follow','eyes','fixate','lead')]),
    X(P('lead-step',2.4,[A('lead','body','step'),A('lead','foot.L','plant'),A('lead','arms.L','lead')]),
      P('follow-step',2.4,[A('follow','body','step'),A('follow','foot.R','plant'),A('follow','arms.R','frame')])),
    P('turn-together',2,[A('lead','body','turn'),A('follow','body','turn'),A('lead','foot.L','plant'),A('follow','foot.R','plant')]),
    P('separate',1,[A('lead','hand.L','release','follow'),A('follow','hand.R','release','lead')], [{type:'CONTACT_RELEASE',at_s:.2,roles:['lead','follow']}])
  ),['partner-space','two-actor-constraint','foot-floor-contact']),
 study('ballet-phrase','Ballet · plié, relevé, turn, arabesque',['dancer'],[],
  S(P('preparation',1.4,[A('dancer','body','plié'),A('dancer','arms.L','port-de-bras'),A('dancer','arms.R','port-de-bras')]),
    P('rise',1.1,[A('dancer','foot.L','relevé'),A('dancer','foot.R','relevé'),A('dancer','body','rise')]),
    P('turn',1.6,[A('dancer','body','pivot'),A('dancer','eyes','fixate','spot')]),
    P('arabesque-hold',1.5,[A('dancer','body','counterbalance'),A('dancer','foot.R','point'),A('dancer','arms.L','reach')]),
    P('recover',1.2,[A('dancer','body','recover'),A('dancer','foot.R','plant')])
  ),['balance','pointed-foot','muscle-tendon-response']),
 study('football-throw','Football · windup and throw',['thrower'],['football'],
  S(P('grasp-and-aim',1,[A('thrower','hand.R','grasp','football'),A('thrower','eyes','fixate','target')], [{type:'CONTACT_BEGIN',at_s:.25,roles:['thrower','football']}]),
    P('windup',1.2,[A('thrower','arms.R','windup'),A('thrower','body','weight-shift')]),
    P('accelerate-release',.65,[A('thrower','arms.R','swing'),A('thrower','hand.R','release','football')], [{type:'OBJECT_RELEASE',at_s:.52,roles:['thrower','football']}]),
    P('follow-through',1.4,[A('thrower','arms.R','follow-through'),A('thrower','body','recover')])
  ),['ball-mass','grip','release-velocity','ballistics']),
 study('football-catch','Football · track and catch',['receiver'],['football'],
  S(P('track',1.25,[A('receiver','eyes','track','football'),A('receiver','body','step')]),
    P('reach',1,[A('receiver','arms.L','reach','football'),A('receiver','arms.R','reach','football'),A('receiver','hand.L','open'),A('receiver','hand.R','open')]),
    P('receive',.6,[A('receiver','hand.L','catch','football'),A('receiver','hand.R','catch','football'),A('receiver','body','brace')], [{type:'CONTACT_BEGIN',at_s:.3,roles:['receiver','football']}]),
    P('secure',1.15,[A('receiver','hand.L','grasp','football'),A('receiver','hand.R','grasp','football'),A('receiver','body','recover')])
  ),['trajectory','impact-impulse','two-hand-grasp']),
 study('sword-fight','Sword fight · guard, parry, retreat',['left','right'],['sword.left','sword.right'],
  S(X(P('guard-left',1,[A('left','arms.R','guard','sword.left'),A('left','foot.L','plant')]),
      P('guard-right',1,[A('right','arms.R','guard','sword.right'),A('right','foot.R','plant')])),
    X(P('attack',1.3,[A('left','body','step'),A('left','arms.R','swing','sword.left')]),
      P('parry',1.3,[A('right','body','brace'),A('right','arms.R','parry','sword.right')])),
    P('retreat-and-reset',1.8,[A('left','body','recover'),A('right','body','step'),A('left','arms.R','guard'),A('right','arms.R','guard')])
  ),['weapon-envelopes','sword-sword-contact','continuous-separation','safe-performance']),
 study('horseback-riding','Horseback · seat and rein follow',['rider'],['horse','reins'],
  S(P('settle-seat',1,[A('rider','body','sit'),A('rider','hand.L','reins-grip','reins'),A('rider','hand.R','reins-grip','reins')]),
    repeat(3,P('gait-follow',1,[A('rider','body','mount-follow','horse'),A('rider','foot.L','flex'),A('rider','arms.L','reins'),A('rider','arms.R','reins')]))),
  ['articulated-horse','saddle','reins','dynamic-seat-contact']),
 study('car-driving','Car · steer and brake',['driver'],['car','seat','wheel','pedals'],
  S(P('seated-hold',1,[A('driver','body','sit'),A('driver','hand.L','steering-grip','wheel'),A('driver','hand.R','steering-grip','wheel'),A('driver','eyes','fixate','road')]),
    P('steer-left',1.25,[A('driver','arms.L','steer','wheel'),A('driver','arms.R','steer','wheel'),A('driver','body','lean')]),
    P('brake',.65,[A('driver','foot.R','strike','pedals'),A('driver','body','brace')], [{type:'PEDAL_CONTACT',at_s:.35,roles:['driver','pedals']}]),
    P('straighten',1.1,[A('driver','arms.L','steer','wheel'),A('driver','arms.R','steer','wheel'),A('driver','foot.R','lift')])
  ),['car-cabin','seat-contact','wheel-contact','pedal-constraints']),
 study('ledge-jump','Ledge · jump and land',['jumper'],['ledge','landing'],
  S(P('approach',1,[A('jumper','body','step'),A('jumper','eyes','fixate','landing')]),
    P('takeoff',.6,[A('jumper','body','jump'),A('jumper','foot.L','lift'),A('jumper','foot.R','lift')], [{type:'CONTACT_RELEASE',at_s:.5,roles:['jumper','ledge']}]),
    P('flight',1.05,[A('jumper','body','translate'),A('jumper','arms.L','reach'),A('jumper','arms.R','reach')]),
    P('landing',.8,[A('jumper','body','land'),A('jumper','foot.L','plant'),A('jumper','foot.R','plant')], [{type:'GROUND_IMPACT',at_s:.65,roles:['jumper','landing']}]),
    P('recover',.8,[A('jumper','body','rise')])
  ),['ledge-height','gravity','impact-absorption','fall-risk']),
 study('stairs-up','Stairs · ascend',['walker'],['stairs'],
  repeat(2,sequence(
    phrase('left-lift',.45,[action('walker','foot.L','lift'),action('walker','body','weight-shift')]),
    phrase('left-plant',.55,[action('walker','foot.L','stair-tread','stairs'),action('walker','body','rise')],[{type:'FOOT_PLANT',at_s:.42,roles:['walker','stairs']}]),
    phrase('right-lift',.45,[action('walker','foot.R','lift'),action('walker','body','weight-shift')]),
    phrase('right-plant',.55,[action('walker','foot.R','stair-tread','stairs'),action('walker','body','rise')],[{type:'FOOT_PLANT',at_s:.42,roles:['walker','stairs']}])
  )),['step-rise','tread-depth','alternating-foot-contact','balance']),
 study('stairs-down','Stairs · descend',['walker'],['stairs'],
  repeat(2,sequence(
    phrase('left-over',.55,[action('walker','foot.L','lift'),action('walker','body','weight-shift')]),
    phrase('left-lower',.45,[action('walker','foot.L','stair-tread','stairs'),action('walker','body','lean')],[{type:'FOOT_PLANT',at_s:.40,roles:['walker','stairs']}]),
    phrase('right-over',.55,[action('walker','foot.R','lift'),action('walker','body','weight-shift')]),
    phrase('right-lower',.45,[action('walker','foot.R','stair-tread','stairs'),action('walker','body','lean')],[{type:'FOOT_PLANT',at_s:.40,roles:['walker','stairs']}])
  )),['step-drop','tread-depth','alternating-foot-contact','balance'])
]);
function validateAction(x,actors,props){
 requireValid(x&&typeof x==='object'&&!Array.isArray(x),'action must be an object');
 requireValid(actors.has(x.actor),'unknown actor '+x.actor);
 requireValid(CHANNELS.includes(x.channel),'unknown body channel '+x.channel);
 requireValid(primitives.has(x.primitive),'unknown primitive '+x.primitive);
 if(x.target!=null)requireValid(actors.has(x.target)||props.has(x.target)||['target','spot','road','landing'].includes(x.target),'unbound target '+x.target);
 const domain=x.channel.split('.')[0];
 const expected={body:'body',arms:'arms',hand:'hands',foot:'feet',face:'face',eyes:'eyes',breath:'breath',anatomy:'anatomy'}[domain];
 requireValid(PRIMITIVES[expected].includes(x.primitive),'primitive '+x.primitive+' incompatible with '+x.channel);
}

// A score is untrusted authoring input. Count *expanded work* before recursive
// execution: empty phrases emit no lanes/events and used to evade the v0 caps.
// This walk visits the source AST once; even nested 16x repeats cannot allocate
// exponentially many phrase invocations before the budget is applied.
function preflightExpansionBudget(root){
 const CAP={visits:1024,phrases:512,lanes:512,events:512};
 function within(cost){
  requireValid(cost.visits<=CAP.visits&&cost.phrases<=CAP.phrases&&cost.lanes<=CAP.lanes&&cost.events<=CAP.events,'expanded score budget exceeded');
  return cost;
 }
 function count(node,depth){
  requireValid(depth<=12,'composition too deep');
  requireValid(node&&typeof node==='object'&&!Array.isArray(node),'missing composition node');
  if(node.op==='phrase'){
   requireValid(Array.isArray(node.actions)&&Array.isArray(node.events),'invalid phrase lists');
   return within({visits:1,phrases:1,lanes:node.actions.length,events:node.events.length});
  }
  if(node.op==='repeat'){
   requireValid(Number.isInteger(node.count)&&node.count>=1&&node.count<=16,'repeat count outside bounds');
   const child=count(node.child,depth+1);
   return within({visits:1+node.count*child.visits,phrases:node.count*child.phrases,lanes:node.count*child.lanes,events:node.count*child.events});
  }
  requireValid(node.op==='sequence'||node.op==='parallel','unknown operator '+node.op);
  requireValid(Array.isArray(node.children)&&node.children.length>0&&node.children.length<=512,'invalid composite children');
  const cost={visits:1,phrases:0,lanes:0,events:0};
  for(const child of node.children){
   const c=count(child,depth+1);
   cost.visits+=c.visits;cost.phrases+=c.phrases;
   cost.lanes+=c.lanes;cost.events+=c.events;
   within(cost);
  }
  return cost;
 }
 return count(root,0);
}

export function compileMotion(program,{style=program.style||'neutral'}={}){
 requireValid(program?.schema===MOTION_SCHEMA,'unknown score schema');
 requireValid(typeof program.id==='string'&&/^[a-z][a-z0-9-]{2,60}$/.test(program.id),'invalid score ID');
 requireValid(Array.isArray(program.actors)&&program.actors.length>0&&program.actors.length<=8,'actor count outside 1–8');
 requireValid(Array.isArray(program.props),'props must be an array');
 const actorIds=new Set(program.actors),propIds=new Set(program.props);
 requireValid(actorIds.size===program.actors.length&&propIds.size===program.props.length,'duplicate identities');
 requireValid([...actorIds,...propIds].every(x=>typeof x==='string'&&/^[a-z][a-z0-9.-]*$/.test(x)),'malformed identity');
 requireValid([...actorIds].every(x=>!propIds.has(x)),'actor/prop identity collision');
 requireValid(Object.hasOwn(STYLE_PRESETS,style),'unknown expressive quality');
 preflightExpansionBudget(program.score);
 const lanes=[],events=[],MAX_EVENTS=512,MAX_DURATION=300,eps=1e-8;
 function walk(n,offset,depth){
  requireValid(depth<=12,'composition too deep');
  requireValid(n&&typeof n==='object','missing composition node');
  if(n.op==='phrase'){
   requireValid(typeof n.id==='string'&&n.id.length>0&&n.id.length<=64,'invalid phrase ID');
   requireValid(finite(n.duration_s,.001,MAX_DURATION),'invalid phrase duration');
   requireValid(Array.isArray(n.actions)&&Array.isArray(n.events),'invalid phrase lists');
   for(const a of n.actions){
    validateAction(a,actorIds,propIds);
    lanes.push({phrase:n.id,actor:a.actor,channel:a.channel,primitive:a.primitive,target:a.target??null,start_s:offset,end_s:offset+n.duration_s});
   }
   for(const e of n.events){requireValid(e&&typeof e.type==='string'&&/^[A-Z_]+$/.test(e.type),'invalid event type');requireValid(finite(e.at_s,0,n.duration_s),'event outside phrase');requireValid(Array.isArray(e.roles)&&e.roles.every(x=>actorIds.has(x)||propIds.has(x)),'event references unknown role');events.push({type:e.type,at_s:offset+e.at_s,roles:[...e.roles],phrase:n.id})}
   return n.duration_s;
  }
  requireValid(Array.isArray(n.children)||n.op==='repeat','invalid composite');
  if(n.op==='sequence'){let t=offset;for(const c of n.children)t+=walk(c,t,depth+1);return t-offset}
  if(n.op==='parallel'){requireValid(n.children.length>0,'empty parallel');return Math.max(...n.children.map(c=>walk(c,offset,depth+1)))}
  if(n.op==='repeat'){requireValid(Number.isInteger(n.count)&&n.count>=1&&n.count<=16,'repeat count outside bounds');let d=0;for(let k=0;k<n.count;k++)d+=walk(n.child,offset+d,depth+1);return d}
  throw Error('MotionScore: unknown operator '+n.op);
 }
 const duration_s=walk(program.score,0,0);
 requireValid(finite(duration_s,.001,MAX_DURATION),'total duration outside budget');
 requireValid(lanes.length<=512&&events.length<=MAX_EVENTS,'score too large');
 lanes.sort((a,b)=>a.start_s-b.start_s||a.actor.localeCompare(b.actor)||a.channel.localeCompare(b.channel)||a.primitive.localeCompare(b.primitive));
 // Concurrent writes to the same actor/channel require an explicit blend node
 // (not part of v0). Distinct channels may run concurrently.
 const last=new Map();for(const lane of lanes){const k=lane.actor+'/'+lane.channel;requireValid((last.get(k)??-1)<=lane.start_s+eps,'conflicting parallel channel '+k);last.set(k,lane.end_s)}
 events.sort((a,b)=>a.at_s-b.at_s||a.type.localeCompare(b.type));
 return Object.freeze({schema:'oneirifact.compiled-motion-score/v0',id:program.id,title:program.title,actors:[...program.actors],props:[...program.props],duration_s,style,style_axes:{...STYLE_PRESETS[style]},lanes,events,requirements:[...(program.requirements||[])],coverage:{body_motion:'SEMANTIC_ONLY',constraints:'NOT_SOLVED',internal_anatomy:'REQUIRES_KINEMATIC_BINDING_AND_TISSUE_SOLVER',rendered_animation:'NOT_PRODUCED'},source:MOTION_SCHEMA});
}
const clamp=x=>Math.min(1,Math.max(0,x));
function shapeProgress(p,style){const smooth=p*p*(3-2*p);const step=p<.5?0:1;const robotic=clamp((p-.12)/.76);const abruptly=style.time>0?smooth+(step-smooth)*style.time*.7:smooth;return clamp(abruptly+(style.flow<-.5?(robotic-abruptly)*(-style.flow-.5):0));}
export function sampleMotion(plan,time_s){
 requireValid(plan?.schema==='oneirifact.compiled-motion-score/v0','expected compiled score');
 requireValid(finite(time_s,0,plan.duration_s),'time outside score');
 const active=plan.lanes.filter(x=>time_s>=x.start_s&&time_s<x.end_s||time_s===plan.duration_s&&x.end_s===time_s).map(x=>({...x,progress:shapeProgress(clamp((time_s-x.start_s)/(x.end_s-x.start_s)),plan.style_axes)}));
 return {time_s,active,events_elapsed:plan.events.filter(e=>e.at_s<=time_s),physical_state:'NOT_SOLVED'};
}
export function scoreToJSON(plan){return JSON.stringify(plan,null,2)+'\n'}
