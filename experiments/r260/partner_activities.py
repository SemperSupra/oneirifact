"""Five finite partner studies using measured original source rig morphology.

Canonical coordinates are metres, +Y up and +Z anterior at source rest. Shared
targets are authored contact *intent*. They never certify surface separation,
grip, support, force transfer, balance, or safe movement technique.
"""
import math
import numpy as np
from motion_technique import hand_rotation, rot

SIDES = (("L", 1), ("R", -1))
ACTIVITIES = ("partner_handshake", "partner_high_five", "partner_object_handoff",
              "partner_shared_carry", "partner_side_step_dance")
PAIRED = set(ACTIVITIES)
GROUPS = {"partner-contact-studies": list(ACTIVITIES)}
DURATION = {name: 6. for name in ACTIVITIES}
DURATION["partner_high_five"] = 4.
LABELS = {
    "partner_handshake": "Handshake approach study",
    "partner_high_five": "High-five approach study",
    "partner_object_handoff": "Box handoff approach study",
    "partner_shared_carry": "Shared-carry approach study",
    "partner_side_step_dance": "Partner side-step approach study",
}
NOTES = {
    "partner_handshake": "Open right-hand approach, two modest pumps and explicit release. Both actors' measured shoulders, arm reach and source palm envelopes define the paired pose; finger interlock, grip and surface contact remain unqualified.",
    "partner_high_five": "Raised right palms with approach, short contact intent and release; shared height adapts to both source actors. No impact or contact-force simulation.",
    "partner_object_handoff": "Box handoff approach study with sender-only, shared and receiver-only intent. Source-hand envelopes leave visible palm gaps. Ownership is authored; completed grip, friction and object support remain unqualified.",
    "partner_shared_carry": "Shared-carry approach study during staggered short steps. Source-hand envelopes leave visible palm gaps at the box. Actual surface crossings are audited separately; completed grip, load transfer and balance remain unqualified.",
    "partner_side_step_dance": "Facing partners make one side step and return with paired hand intent and alternating foot support. No named dance, captured motion or collision-response claim.",
}


def smooth(x):
    x = float(np.clip(x, 0., 1.))
    return x*x*(3.-2.*x)


def window(t, start, end):
    return smooth((t-start)/(end-start))


def contact_envelope(t, approach, arrive, release, leave):
    return window(t, approach, arrive) * (1.-window(t, release, leave))


def mix(a, b, amount):
    return (1.-amount)*np.asarray(a, float) + amount*np.asarray(b, float)


def interpolate_rotation(start, target, amount):
    """Shortest proper rotation between two orthonormal authored hand frames."""
    if amount <= 0.: return np.asarray(start).copy()
    if amount >= 1.: return np.asarray(target).copy()
    delta = target @ start.T
    angle = math.acos(float(np.clip((np.trace(delta)-1.)*.5, -1., 1.)))
    if angle < 1e-10: return np.asarray(start).copy()
    if abs(math.pi-angle) < 1e-6:
        values, vectors = np.linalg.eig(delta)
        axis = np.real(vectors[:, int(np.argmin(abs(values-1.)))])
        if axis[int(np.argmax(abs(axis)))] < 0.: axis = -axis
    else:
        axis = np.array([delta[2,1]-delta[1,2], delta[0,2]-delta[2,0], delta[1,0]-delta[0,1]])
    return rot(axis, angle*amount) @ start


def _validate(metas, activity, t):
    if len(metas) != 2 or activity not in ACTIVITIES:
        raise ValueError("Partner studies require exactly two source morphologies and a known activity")
    if not np.isfinite(t) or t < 0. or t > DURATION[activity] + 1e-8:
        raise ValueError("Time is outside the finite partner clip")
    for meta in metas:
        for key in ("stature_m", "shoulder_width_m"):
            if not np.isfinite(meta[key]) or meta[key] <= 0.:
                raise ValueError("Invalid measured morphology")
        for side, _ in SIDES:
            if not np.isfinite(meta["arm_lengths_m"][side]) or meta["arm_lengths_m"][side] <= 0.:
                raise ValueError("Measured source arm lengths are required")
            for point in (meta["shoulders_m"][side], meta["wrists_m"][side],
                          meta["hand_frames"][side]["palm_offset_m"]):
                if np.asarray(point).shape != (3,) or not np.isfinite(point).all():
                    raise ValueError("Invalid measured source hand or shoulder")
            extent=meta["hand_frames"][side]["palmar_surface_extent_m"]
            if not np.isfinite(extent) or extent<0.:
                raise ValueError("Measured source palm envelope is required")


def _layout(metas, activity):
    arm = np.array([min(m["arm_lengths_m"].values()) for m in metas])
    shoulder_y = np.array([np.mean([m["shoulders_m"][s][1] for s, _ in SIDES]) for m in metas])
    h = min(m["stature_m"] for m in metas)
    # This is an authored starting distance from measured source reach, not a
    # bounding-box collision guarantee. The full surfaces are audited later.
    distance = .78*float(arm.sum())
    if activity == "partner_high_five": distance *= .78
    return {"arm_lengths_m": arm, "shoulder_y_m": shoulder_y,
            "minimum_stature_m": h, "root_distance_m": distance,
            "handshake_height_m": float(shoulder_y.mean()-.28*arm.min()),
            "high_five_height_m": float(shoulder_y.min()+.44*arm.min()),
            "carry_height_m": float(np.mean([m["hip_center_m"][1] for m in metas])+.14*h)}


def _blank(meta, activity, t, index):
    h = meta["stature_m"]
    return {"activity": activity, "time_s": float(t), "actor_index": index,
            "hip": np.asarray(meta["hip_center_m"], float).copy(), "R": np.eye(3),
            "torso": 0., "twist": 0., "head": 0., "fingers": 0., "diagnostic": None,
            "phase": t/DURATION[activity], "feet": {}, "foot_R": {}, "stance": {},
            "hand_mode": activity, "hand_overrides": {}, "knee_local": np.array([0., 0., .6*h]),
            "hand_R": {}, "finger_angles_rad": {}, "toe_angles_rad": {},
            "elbow_poles_m": {}, "palm_targets_m": {}, "wrist_targets_m": {},
            "contacts": [], "hand_contacts": [],
            "technique": {"schema": "oneirifact.partner-frame/v1", "physics": "NOT_SIMULATED",
                          "contact_acceptance": "UNQUALIFIED", "morphology_source": meta.get("id"),
                          "study_label": LABELS[activity],
                          "source_bind_sha256": meta.get("source_bind_sha256")}}


def _body(meta, frame, position, rotation, foot_offsets=None, stance=None):
    hip0 = np.asarray(meta["hip_center_m"], float)
    frame["hip"] = np.asarray(position, float)
    frame["R"] = rotation
    for side, sign in SIDES:
        frame["feet"][side] = frame["hip"]+rotation@(np.asarray(meta["ankles_m"][side])-hip0)
        if foot_offsets: frame["feet"][side] += foot_offsets[side]
        frame["foot_R"][side] = rotation.copy()
        frame["stance"][side] = True if stance is None else bool(stance[side])
        frame["toe_angles_rad"][side] = np.zeros(3)
    if foot_offsets:
        # Keep authored plantar targets fixed while lowering the pelvis just
        # enough for the source leg lengths. This is finite reach geometry,
        # not collision response, dynamic balance or a source-bone scale edit.
        original_y=frame["hip"][1];ceiling=original_y
        for side,_ in SIDES:
            local_hip=rotation@(np.asarray(meta["hips_m"][side])-hip0)
            joint=frame["hip"]+local_hip;ankle=frame["feet"][side]
            horizontal=float(np.sum((joint[[0,2]]-ankle[[0,2]])**2))
            reach=.992*meta["leg_lengths_m"][side]
            if horizontal>=reach*reach: raise ValueError("Authored step exceeds source leg reach")
            ceiling=min(ceiling,float(ankle[1]+math.sqrt(reach*reach-horizontal)-local_hip[1]))
        frame["hip"][1]=ceiling
        frame["technique"]["leg_reach_root_drop_m"]=float(original_y-ceiling)
        if original_y-ceiling>.12*meta["stature_m"]:
            raise ValueError("Partner step requires an excessive reach correction")
    for side, sign in SIDES:
        shoulder = frame["hip"]+rotation@(np.asarray(meta["shoulders_m"][side])-hip0)
        frame["elbow_poles_m"][side] = shoulder+rotation@np.array([sign*.24*meta["stature_m"], -.10*meta["stature_m"], -.12*meta["stature_m"]])
        if frame["stance"][side]:
            frame["contacts"].append({"actor_part": "foot."+side, "kind": "ground_support_intent",
                                      "world_plane_y_m": 0., "contact_semantics": "Source-surface proximity; force and balance unqualified"})


def _rest_hand(meta, frame, side, sign):
    shoulder = frame["hip"]+frame["R"]@(np.asarray(meta["shoulders_m"][side])-meta["hip_center_m"])
    wrist = shoulder+frame["R"]@np.array([sign*.105*meta["stature_m"], -.235*meta["stature_m"], .045*meta["stature_m"]])
    rotation = hand_rotation(meta, side, frame["R"]@np.array([0.,-1.,.10]), frame["R"]@np.array([-sign,0.,0.]))
    return wrist, rotation


def _hand(meta, frame, side, point, forward, normal, amount, intent=None, curl=0.):
    sign = 1 if side == "L" else -1
    wrist0, rotation0 = _rest_hand(meta, frame, side, sign)
    rotation1 = hand_rotation(meta, side, forward, normal)
    rotation = interpolate_rotation(rotation0, rotation1, amount)
    source_offset = np.asarray(meta["hand_frames"][side]["palm_offset_m"])
    palm0 = wrist0+rotation0@source_offset
    point = mix(palm0, point, amount)
    frame["hand_R"][side] = rotation
    frame["palm_targets_m"][side] = point
    frame["wrist_targets_m"][side] = point-rotation@source_offset
    angles = (1.-amount)*np.tile(np.radians([8., 10., 5.]), (5,1))
    angles += amount*curl*np.tile(np.radians([18., 24., 14.]), (5,1))
    angles[0] *= .5
    frame["finger_angles_rad"][side] = angles
    if intent is not None and amount >= 1.-1e-10:
        frame["hand_contacts"].append({"actor_part": "palm."+side, "point_m": point.tolist(),
                                      "contact_semantics": "Source palm target intent; actual triangle crossings and residuals audited separately",
                                      **intent})


def _idle_hands(meta, frame):
    for side, sign in SIDES:
        wrist, rotation = _rest_hand(meta, frame, side, sign)
        frame["hand_R"][side] = rotation
        frame["wrist_targets_m"][side] = wrist
        frame["finger_angles_rad"][side] = np.tile(np.radians([8.,10.,5.]),(5,1))


def _stepping(t, h, distance, dance=False):
    if dance:
        a = window(t,.7,1.7)-window(t,3.7,4.7)
        b = window(t,1.8,2.8)-window(t,4.8,5.8)
        intervals = (((.7,1.7),(3.7,4.7)), ((1.8,2.8),(4.8,5.8)))
        axis = np.array([1.,0.,0.])
    else:
        a, b = window(t,.8,2.6), window(t,2.3,4.5)
        intervals = (((.8,2.6),), ((2.3,4.5),))
        axis = np.array([0.,0.,1.])
    offsets=[]; supports=[]
    for progress, swings in zip((a,b), intervals):
        lift=0.; support=True
        for begin,end in swings:
            if begin < t < end:
                lift=.035*h*math.sin(math.pi*(t-begin)/(end-begin))
                support=False
        offsets.append(axis*(progress*distance)+[0.,lift,0.])
        supports.append(support)
    return axis*((a+b)*distance*.5), offsets, supports


def props(metas, activity, t):
    """Visible object poses, shared by native export and the hand target sampler."""
    _validate(metas, activity, t)
    layout=_layout(metas, activity); h=layout["minimum_stature_m"]
    if activity == "partner_object_handoff":
        # Keep the approach object between the actors; moving the surface too
        # close to either torso while retaining a source-hand envelope pushes
        # the corresponding dorsal hand back into that actor's chest.
        z=.008*h*(2.*window(t,.6,3.3)-1.)
        position=np.array([0.,layout["handshake_height_m"]+.04*h,z])
        size=np.array([.18*h,.13*h,.14*h])
        phase="sender_only" if t<1.7 else "shared" if t<=2.8 else "receiver_only"
    elif activity == "partner_shared_carry":
        travel,_,_=_stepping(t,h,.28*h)
        spacing=max(m["shoulder_width_m"] for m in metas)*1.15
        position=np.array([0.,layout["carry_height_m"],.24*h])+travel
        # Both actors' outer hand targets must lie on the finite box face;
        # using only the shorter actor's stature undersized that face.
        half_width=spacing+.105*max(m["stature_m"] for m in metas)+.035*h
        size=np.array([2.*half_width,.12*h,.15*h]);phase="shared_for_entire_clip"
    else:
        return []
    return [{"id":"shared-box", "shape":"box", "position_m":position.tolist(),
             "rotation":np.eye(3).tolist(), "size_m":size.tolist(),
             "color":[.67,.44,.19,1.], "contact_phase":phase,
             "semantics":"Authored visual object and contact intent; no rigid-body or load solver"}]


def sample_pair(metas, activity, t):
    """Return both frames together so shared goals use both actual morphologies."""
    t=float(t);_validate(metas,activity,t);layout=_layout(metas,activity)
    h=layout["minimum_stature_m"];distance=layout["root_distance_m"]
    frames=[_blank(m,activity,t,i) for i,m in enumerate(metas)]
    objects=props(metas,activity,t)
    for index,(meta,frame) in enumerate(zip(metas,frames)):
        facing=1 if index==0 else -1
        rotation=rot([0.,1.,0.],0. if index==0 else math.pi)
        hip=np.array(meta["hip_center_m"],float);hip[0]=0.;hip[2]=-facing*distance*.5
        offset=None;stance=None
        if activity=="partner_shared_carry":
            rotation=np.eye(3);spacing=max(m["shoulder_width_m"] for m in metas)*1.15
            hip[0]=(-1 if index==0 else 1)*spacing;hip[2]=0.
            travel,feet,supports=_stepping(t,h,.28*h)
            hip+=travel;offset={s:feet[i]-travel for i,(s,_) in enumerate(SIDES)}
            stance={s:supports[i] for i,(s,_) in enumerate(SIDES)}
        elif activity=="partner_side_step_dance":
            travel,feet,supports=_stepping(t,h,.13*h,True);hip+=travel
            ordering=(0,1) if index==0 else (1,0)
            offset={s:feet[ordering[i]]-travel for i,(s,_) in enumerate(SIDES)}
            stance={s:supports[ordering[i]] for i,(s,_) in enumerate(SIDES)}
        _body(meta,frame,hip,rotation,offset,stance);_idle_hands(meta,frame)
        frame["technique"].update(partner_source_id=metas[1-index].get("id"),
                                  root_distance_m=distance, source_arm_lengths_m=meta["arm_lengths_m"],
                                  contact_is_intent_only=True, props=objects)
        if activity=="partner_handshake":
            amount=contact_envelope(t,.35,1.15,4.25,5.4)
            pump=.014*h*math.sin(4.*math.pi*(t-1.15)/3.10)*window(t,1.15,1.45)*(1.-window(t,3.95,4.25))
            # The open-hand envelope comes from this exact source's skin.
            # Its 1 mm numerical margin is not a contact or tissue allowance.
            clearance=meta["hand_frames"]["R"]["palmar_surface_extent_m"]+.001
            point=np.array([-facing*clearance,layout["handshake_height_m"]+pump,0.])
            _hand(meta,frame,"R",point,[0.,0.,facing],[facing,0.,0.],amount,
                  {"kind":"partner_source_surface_intent","partner_actor_index":1-index,
                   "partner_anchor":"palm.R","phase":"contact_intent_1.15_to_4.25_s",
                   "release_semantics":"Explicit release starts at 4.25 s",
                   "source_rest_palm_envelope_m":clearance-.001},curl=0.)
        elif activity=="partner_high_five":
            amount=contact_envelope(t,.20,1.20,1.65,3.1)
            clearance=meta["hand_frames"]["R"]["palmar_surface_extent_m"]+.001
            point=np.array([0.,layout["high_five_height_m"],-facing*clearance])
            _hand(meta,frame,"R",point,[0.,1.,0.],[0.,0.,facing],amount,
                  {"kind":"partner_source_surface_intent","partner_actor_index":1-index,
                   "partner_anchor":"palm.R","phase":"contact_intent_1.20_to_1.65_s",
                   "release_semantics":"Explicit release starts at 1.65 s",
                   "source_rest_palm_envelope_m":clearance-.001})
        elif activity=="partner_object_handoff":
            obj=objects[0];center=np.asarray(obj["position_m"]);size=np.asarray(obj["size_m"])
            amount=(1.-window(t,2.8,4.0)) if index==0 else window(t,.6,1.7)
            for side,sign in SIDES:
                surface=center+np.array([facing*sign*size[0]*.35,0.,-facing*size[2]*.5])
                clearance=meta["hand_frames"][side]["palmar_surface_extent_m"]+.001
                point=surface-np.array([0.,0.,facing*clearance])
                _hand(meta,frame,side,point,[0.,1.,0.],[0.,0.,facing],amount,
                      {"kind":"object_surface_intent","object_id":"shared-box","object_face":"rear" if index==0 else "front",
                       "role":"sender" if index==0 else "receiver","phase":obj["contact_phase"],
                       "object_surface_point_m":surface.tolist(),"palm_proxy_offset_from_object_face_m":clearance,
                       "contact_semantics":"Open-hand envelope approach; visible palm gap retained, not completed grip",
                       "ownership_semantics":"Authored ownership sequence, not verified support or grip"},curl=0.)
        elif activity=="partner_shared_carry":
            obj=objects[0];center=np.asarray(obj["position_m"]);size=np.asarray(obj["size_m"])
            for side,sign in SIDES:
                surface=np.array([hip[0]+sign*.105*meta["stature_m"],center[1],center[2]-size[2]*.5])
                clearance=meta["hand_frames"][side]["palmar_surface_extent_m"]+.001
                point=surface-np.array([0.,0.,clearance])
                _hand(meta,frame,side,point,[0.,1.,0.],[0.,0.,1.],1.,
                      {"kind":"object_surface_intent","object_id":"shared-box","object_face":"rear",
                       "object_surface_point_m":surface.tolist(),"palm_proxy_offset_from_object_face_m":clearance,
                       "contact_semantics":"Open-hand envelope approach; visible palm gap retained, not completed grip",
                       "role":"left_carrier" if index==0 else "right_carrier","phase":obj["contact_phase"]},curl=0.)
        elif activity=="partner_side_step_dance":
            amount=contact_envelope(t,0.,.5,5.8,6.)
            for side,sign in SIDES:
                point=np.array([hip[0]+facing*sign*.105*h,
                                layout["handshake_height_m"]+.012*h*math.sin(2.*math.pi*t/6.),0.])
                clearance=meta["hand_frames"][side]["palmar_surface_extent_m"]+.001
                # Opposite anatomical hands meet (A.L with B.R). Their normals
                # must oppose in world space; multiplying by body heading here
                # incorrectly makes both palms face the same direction.
                normal=np.array([-sign,0.,0.]);point-=normal*clearance
                _hand(meta,frame,side,point,[0.,0.,facing],normal,amount,
                      {"kind":"partner_source_surface_intent","partner_actor_index":1-index,
                       "partner_anchor":"palm."+("R" if side=="L" else "L"),
                       "phase":"contact_intent_0.5_to_5.8_s","release_semantics":"Explicit release ends at 6 s",
                       "source_rest_palm_envelope_m":clearance-.001},curl=0.)
    return frames


def sample(meta, activity, t, actor_index=0, *, partner_meta):
    """Compatibility entry point; both real morphologies are always required."""
    if actor_index not in (0,1): raise ValueError("Actor index must be zero or one")
    metas=[meta,partner_meta] if actor_index==0 else [partner_meta,meta]
    return sample_pair(metas,activity,t)[actor_index]


def hands(meta, frame, shoulders, chest=None, partner=None):
    """The native wrapper resolves these palms using the exact source offset."""
    targets={s:np.asarray(frame["wrist_targets_m"][s]).copy() for s,_ in SIDES}
    palms={s:np.asarray(point).copy() for s,point in frame["palm_targets_m"].items()}
    contacts=[dict(c) for c in frame["hand_contacts"]]
    return targets,palms,contacts
