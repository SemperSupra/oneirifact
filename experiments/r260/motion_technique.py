"""Source-rig technique studies: corrected supports and four swimming strokes.

Contract: metres, seconds, radians; canonical +Y up, +Z body anterior at rest.
R, foot_R and hand_R are proper world-space rotations of ORIGINAL REST vectors,
not local joint quaternions. The admitted exterior, bind and weights are immutable.
These authored cycles are kinematics, not motion capture or force simulation.
"""
import math
import numpy as np

SIDES = (("L", 1), ("R", -1))
PUSHUPS = ("push_up", "push_up_fists", "push_up_fingertips")
SWIMMING = ("swimming_front_crawl", "swimming_backstroke", "swimming_breaststroke", "swimming_butterfly")
ACTIVITIES = PUSHUPS + SWIMMING
GROUPS = {"technique-exercise": list(PUSHUPS), "swimming-strokes": list(SWIMMING)}
PERIOD = {"push_up": 2., "push_up_fists": 2., "push_up_fingertips": 2.,
          "swimming_front_crawl": 2.4, "swimming_backstroke": 2.4,
          "swimming_breaststroke": 2.8, "swimming_butterfly": 2.4}
DURATION = {name: 2 * period for name, period in PERIOD.items()}
NOTES = {
    "push_up": "Standard palm-down push-up; forward fingers, articulated extended toes and fixed hand/forefoot support intents. Geometry and technique are measured separately from loads.",
    "push_up_fists": "Curled-fist push-up study with actual source knuckle support intent and bounded thumb opposition. Complete fist closure, hand soft-tissue deformation, wrist loading and safe technique remain unaccepted.",
    "push_up_fingertips": "Explicit fingertip support variant with raised palm; not the standard palm-down exercise. Finger loads and safety are not simulated.",
    "swimming_front_crawl": "Alternating crawl: forward entry, underwater catch/pull/push, bent-elbow aerial recovery and alternating six-beat kick. Authored kinematics; no fluid propulsion.",
    "swimming_backstroke": "Supine alternating backstroke: straight aerial recovery, shoulder-line entry and bent underwater pull with alternating six-beat kick. Authored kinematics; no fluid propulsion.",
    "swimming_breaststroke": "Simultaneous out-sweep/in-sweep, separated forward recovery anterior to the face, outward foot kick and explicit glide. Source palm length sets the hand separation; authored kinematics, without fluid propulsion or contact acceptance.",
    "swimming_butterfly": "Simultaneous underwater pull and wide aerial recovery with two coordinated dolphin kicks per arm cycle. Authored kinematics; no fluid propulsion.",
}
SOURCES = [
    {"url": "https://www.acefitness.org/resources/everyone/exercise-library/41/push-up/", "publisher": "American Council on Exercise", "use": "Standard flat palms, forward fingers, straight body and dorsiflexed ankles."},
    {"url": "https://www.swimming.org/masters/improving-front-crawl-technique/", "publisher": "Swim England", "use": "Forward entry, underwater pull/push and bent-elbow aerial recovery."},
    {"url": "https://www.swimming.org/members/backstroke-arm-technique/", "publisher": "Swim England", "use": "Alternating straight recovery, little-finger entry and bent underwater pull."},
    {"url": "https://www.swimming.org/masters/improving-your-breaststroke-technique/", "publisher": "Swim England", "use": "Simultaneous sweep, recovery, kick and glide ordering."},
    {"url": "https://www.swimming.org/masters/advanced-butterfly-stroke-technique/", "publisher": "Swim England", "use": "Simultaneous aerial recovery and two dolphin kicks per arm cycle."},
]


def unit(value):
    value = np.asarray(value, dtype=float)
    if value.shape != (3,) or not np.isfinite(value).all() or np.linalg.norm(value) < 1e-9:
        raise ValueError("Expected a finite nonzero direction")
    return value / np.linalg.norm(value)


def rot(axis, angle):
    if not np.isfinite(angle):
        raise ValueError("Rotation angle must be finite")
    x, y, z = unit(axis); c = math.cos(angle); s = math.sin(angle); d = 1 - c
    return np.array([[c+x*x*d, x*y*d-z*s, x*z*d+y*s],
                     [y*x*d+z*s, c+y*y*d, y*z*d-x*s],
                     [z*x*d-y*s, z*y*d+x*s, c+z*z*d]])


def hand_frame(wrist, index, middle, little, side):
    """Anatomical chirality fixes the palmar side; global-Z is not a side test."""
    if side not in ("L", "R"):
        raise ValueError("Unknown anatomical hand side")
    forward = unit(np.asarray(middle) - wrist)
    across = unit(np.asarray(index) - little)
    normal = (1 if side == "L" else -1) * unit(np.cross(forward, across))
    return {"forward": forward.tolist(), "palmar_normal": normal.tolist(),
            "across": across.tolist(), "method": "named wrist/middle/index/little MCP chirality",
            "source_wrist_m": np.asarray(wrist, float).tolist(),
            "source_middle_m": np.asarray(middle, float).tolist(),
            "source_index_m": np.asarray(index, float).tolist(),
            "source_little_m": np.asarray(little, float).tolist()}


def hand_rotation(meta, side, forward, palmar_normal):
    """Map both anatomical finger direction and palm normal, retaining handedness."""
    source = meta["hand_frames"][side]
    f0 = unit(source["forward"]); n0 = unit(source["palmar_normal"])
    f = unit(forward); normal = np.asarray(palmar_normal, float)
    n = unit(normal - f * np.dot(normal, f))
    return np.column_stack((f, n, np.cross(f, n))) @ np.column_stack((f0, n0, np.cross(f0, n0))).T


def curve(phase, points):
    """Periodic, zero-tangent cubic phases; no velocity discontinuity at knots."""
    p = float(phase) % 1.
    for (a, x), (b, y) in zip(points[:-1], points[1:]):
        if a <= p <= b:
            u = (p-a)/(b-a); u = u*u*(3-2*u)
            return (1-u)*np.asarray(x, float) + u*np.asarray(y, float)
    raise ValueError("Stroke curve must span [0,1]")


def _blank(meta, activity, t, actor_index):
    if activity not in ACTIVITIES or not np.isfinite(t) or t < 0 or t > DURATION[activity] + 1e-8:
        raise ValueError("Unknown activity or time outside the finite clip")
    h = float(meta["stature_m"])
    if not np.isfinite(h) or h <= 0:
        raise ValueError("Invalid source stature")
    return {"activity": activity, "time_s": float(t), "actor_index": actor_index,
            "hip": np.asarray(meta["hip_center_m"], float).copy(), "R": np.eye(3),
            "torso": 0., "twist": 0., "head": 0., "fingers": 0., "diagnostic": None,
            "phase": t / DURATION[activity], "cycle_phase": (t / PERIOD[activity]) % 1.,
            "feet": {s: np.asarray(meta["ankles_m"][s], float).copy() for s, _ in SIDES},
            "foot_R": {s: np.eye(3) for s, _ in SIDES}, "stance": {s: False for s, _ in SIDES},
            "hand_mode": activity, "hand_overrides": {}, "knee_local": np.array([0., 0., .6*h]),
            "hand_R": {}, "finger_angles_rad": {}, "finger_spread_rad": {}, "toe_angles_rad": {}, "contacts": [],
            "technique": {"schema": "oneirifact.motion-technique-frame/v1", "activity": activity,
                          "units": "metres,seconds,radians", "physics": "NOT_SIMULATED"}}


def _pushup(meta, f):
    h = meta["stature_m"]; variant = f["activity"]; hip0 = np.asarray(meta["hip_center_m"])
    depth = .5 - .5*math.cos(2*math.pi*f["cycle_phase"])
    pitch = math.radians(58)
    support = meta.get("technique_support", {}).get(variant, {})
    wrist_targets = {}; ankle_y = []
    hand_gap = .5*meta["shoulder_width_m"] + .015*h
    for s, sign in SIDES:
        normal = np.array([0., -1., 0.]); forward = np.array([0., 0., 1.])
        if variant == "push_up_fists":
            # Fingers curl around a transverse palm. The dorsal MCP region is
            # explicitly measured as knuckle support; palms are not relabelled.
            forward = np.array([0., -1., 0.]); normal = np.array([-sign, 0., 0.])
        f["hand_R"][s] = hand_rotation(meta, s, forward, normal)
        flat=np.asarray(meta.get("finger_flat_angles_rad",{}).get(s,np.zeros((5,3))),float)
        angles = np.asarray(meta.get("palm_support_angles_rad",{}).get(s,flat),float).copy()
        if variant == "push_up_fists":
            # The previous 90/80/35 curl plus .85 thumb adduction folded the
            # actual source thumb web and digits through themselves. Preserve
            # the source-calibrated MCP support patch with a bounded partial
            # curl; residual source skin folds remain explicitly unaccepted.
            angles = flat+np.radians([80., 45., 20.]); angles[0] = flat[0]+np.radians([25., 40., 25.])
            f["finger_spread_rad"][s]=np.array([.25*meta["hand_frames"][s].get("thumb_adduction_rad",0.),0.,0.,0.,0.])
        elif variant == "push_up_fingertips":
            angles = np.asarray(meta.get("fingertip_support_angles_rad",{}).get(s,flat+np.radians([45.,20.,10.])),float)
        f["finger_angles_rad"][s] = angles
        f["toe_angles_rad"][s] = np.array([-pitch, 0., 0.])
        f["foot_R"][s] = rot([1, 0, 0], pitch)
        side_support = support.get(s, {})
        # Native metadata supplies these from the complete admitted source hand
        # and toe geometry with this exact orientation/joint pose.
        wrist_y = float(side_support.get("wrist_height_m", .022*h))
        foot_y = float(side_support.get("ankle_height_m", .095*h))
        wrist_targets[s] = np.array([sign*hand_gap, wrist_y, .285*h])
        ankle_y.append(foot_y)
    lengths = {s: float(meta["leg_lengths_m"][s])*.995 for s, _ in SIDES}
    length = float(np.mean(list(lengths.values()))); ay = float(np.mean(ankle_y))
    foot_z = -.96*length
    target_reach = {s: meta["arm_lengths_m"][s] * (.995 - .275*depth) for s, _ in SIDES}

    def body(height):
        dy = height-ay; span = math.sqrt(max(.001, length*length-dy*dy))
        R = rot([1, 0, 0], math.atan2(span, dy))
        hip = np.array([0., height, foot_z+span])
        residual = np.mean([np.linalg.norm(hip+R@(np.asarray(meta["shoulders_m"][s])-hip0)-wrist_targets[s])-target_reach[s] for s, _ in SIDES])
        return residual, hip, R

    lo = ay+.015*h; hi = min(ay+.48*length, .34*h)
    for _ in range(36):
        mid = (lo+hi)/2
        if body(mid)[0] > 0: hi = mid
        else: lo = mid
    _, f["hip"], f["R"] = body((lo+hi)/2)
    f["wrist_targets_m"] = wrist_targets
    f["elbow_poles_m"] = {}
    for (s, sign), fy in zip(SIDES, ankle_y):
        f["feet"][s] = np.array([np.asarray(meta["hips_m"][s])[0]-hip0[0], fy, foot_z])
        f["stance"][s] = True
        shoulder = f["hip"]+f["R"]@(np.asarray(meta["shoulders_m"][s])-hip0)
        f["elbow_poles_m"][s] = shoulder + np.array([sign*.35*h, -.04*h, -.30*h])
        f["contacts"].append({"actor_part": "foot."+s, "kind": "ground_support_intent", "world_plane_y_m": 0., "support_region": "extended toe pads and forefoot", "contact_semantics": "Source-surface proximity only; forces not simulated"})
    f["technique"].update(support_variant=variant, body="straight source hip-to-shoulder axis", foot_pitch_rad=pitch,
                          toe_extension_rad=-pitch, fixed_support_targets=True)


# (phase, lateral/longitudinal/anterior wrist offset in arm-length units).
CRAWL = [(0., [.08,.985,-.015]),(.16,[.18,.72,.25]),(.36,[.12,.02,.56]),
         (.53,[.10,-.77,.20]),(.63,[.22,-.67,-.16]),(.79,[.45,-.05,-.52]),
         (.92,[.22,.72,-.20]),(1.,[.08,.985,-.015])]
FLY = [(0.,[.10,.98,.01]),(.17,[.34,.68,.23]),(.36,[.23,.02,.55]),
       (.55,[.10,-.77,.14]),(.70,[.78,-.37,-.38]),(.86,[.73,.49,-.35]),(1.,[.10,.98,.01])]


def _swim(meta, f):
    h = meta["stature_m"]; activity = f["activity"]; q = f["cycle_phase"]
    back = activity == "swimming_backstroke"; breast = activity == "swimming_breaststroke"; fly = activity == "swimming_butterfly"
    surface = .62*h; hip0 = np.asarray(meta["hip_center_m"])
    roll = 0. if breast or fly else (1 if back else -1)*math.radians(16)*math.sin(2*math.pi*q)
    f["R"] = rot([1,0,0], math.pi/2) @ rot([0,1,0], (math.pi if back else 0.)+roll)
    if fly:
        f["R"] = rot([1,0,0], .035*math.sin(4*math.pi*q)) @ f["R"]
        f["torso"] = .08*math.sin(4*math.pi*q-.4)
    f["hip"] = np.array([0., surface-.045*h+(.015*h*math.sin(4*math.pi*q) if fly else 0.), .16*h*f["time_s"]])
    if breast or fly:
        f["head"] = -.23*float(curve(q, [(0.,[0]),(.28,[1]),(.48,[.8]),(.65,[0]),(1.,[0])])[0])
    f["wrist_offsets_body_m"] = {}; f["elbow_pole_offsets_body_m"] = {}; f["knee_poles_m"] = {};f["hand_forward_from_forearm"]={}
    for s, sign in SIDES:
        phase = q if breast or fly or s == "L" else (q+.5)%1.
        L = meta["arm_lengths_m"][s]
        if back:
            if phase >= .55:
                angle = math.pi*(phase-.55)/.45
                offset = np.array([.035, -.994*math.cos(angle), .994*math.sin(angle)])
            else:
                offset = curve(phase, [(0.,[.035,.994,0.]),(.17,[.42,.64,-.25]),(.34,[.47,.02,-.40]),(.55,[.035,-.994,0.]),(1.,[.035,.994,0.])])
            forward = unit([0., offset[1], offset[2]])
            normal = np.array([sign, 0., 0.]) if phase < .12 or phase > .55 else np.array([0.,-1.,-.25])
            pole = np.array([sign*.9, .05, -.9 if phase < .55 else .5])
        else:
            if breast:
                # The former centreline target separated wrists by only .07L,
                # intersecting both actual hands; its recovery also passed
                # through the face. Keep two source-sized hand lanes and move
                # recovery anterior to the head, retaining the original rig.
                hand = meta["hand_frames"][s]
                palm_length = np.linalg.norm(np.asarray(hand["source_middle_m"])-hand["source_wrist_m"])
                half_gap = .8*palm_length
                inward = (half_gap-abs(np.asarray(meta["shoulders_m"][s])[0]-hip0[0]))/L
                anterior = .18
                reach = math.sqrt(.994**2-inward**2-anterior**2)
                points = [(0.,[inward,reach,anterior]),(.16,[.40,.72,.16]),(.31,[.40,.22,.35]),
                          (.43,[inward,-.02,.46]),(.57,[inward,.70,.22]),
                          (.68,[inward,reach,anterior]),(1.,[inward,reach,anterior])]
                offset = curve(phase, points)
            else:
                offset = curve(phase, FLY if fly else CRAWL)
            if breast:
                forward = curve(phase, [(0.,[0,1,0]),(.18,[sign*.25,.95,.15]),(.35,[0,.2,1]),(.48,[0,1,.2]),(.68,[0,1,0]),(1.,[0,1,0])])
                normal = curve(phase, [(0.,[0,0,1]),(.22,[sign*.4,-.6,.5]),(.40,[0,-1,.1]),(.58,[0,0,1]),(1.,[0,0,1])])
                pole = np.array([sign*.95,.05,.35])
            else:
                forward = curve(phase, [(0.,[0,1,0]),(.18,[0,.4,.9]),(.38,[0,0,1]),(.55,[0,-.8,.5]),(.70,[sign*.7,.7,0] if fly else [0,.4,.9]),(.88,[sign*.4,.9,0] if fly else [0,.8,.3]),(1.,[0,1,0])])
                normal = curve(phase, [(0.,[0,0,1]),(.18,[0,-.9,.4]),(.40,[0,-1,0]),(.57,[0,-.5,-.8]),(.72,[0,0,1] if fly else [-sign,0,0]),(.90,[0,0,1]),(1.,[0,0,1])])
                pole = np.array([sign*(.9 if fly else .7), .08, -.95 if phase > .58 else .12])
        offset[0] *= sign
        if np.linalg.norm(offset) > .995:
            offset *= .995/np.linalg.norm(offset)
        f["wrist_offsets_body_m"][s] = offset*L
        f["elbow_pole_offsets_body_m"][s] = pole*L
        f["hand_R"][s] = hand_rotation(meta, s, f["R"]@forward, f["R"]@normal)
        f["hand_forward_from_forearm"][s] = not breast and phase > (.55 if back else .60)
        f["finger_angles_rad"][s] = np.radians(np.tile([3., 4., 2.], (5,1)))
        f["toe_angles_rad"][s] = np.zeros(3)
        leg = meta["leg_lengths_m"][s]*.982
        hip_local = np.asarray(meta["hips_m"][s])-hip0
        if breast:
            foot = curve(q, [(0.,[.025,-.982,0.]),(.30,[.025,-.982,0.]),(.48,[.23,-.48,-.25]),(.60,[.40,-.58,-.12]),(.80,[.23,-.93,.04]),(.92,[.025,-.982,0.]),(1.,[.025,-.982,0.])])
            foot[0] *= sign
            f["feet"][s] = f["hip"] + f["R"] @ (hip_local + foot*leg)
            turnout = float(curve(q, [(0.,[0]),(.30,[0]),(.48,[1]),(.67,[1]),(.88,[0]),(1.,[0])])[0])
            f["foot_R"][s] = f["R"]@rot([0,0,1],sign*math.radians(58)*turnout)@rot([1,0,0],math.pi/2-math.radians(35)*turnout)
            knee_local = hip_local + np.array([sign*.20*h,-.18*h,.045*h])
        else:
            kick = math.sin((4 if fly else 6)*math.pi*q + (0 if fly or s=="L" else math.pi))
            anterior = (.065 if fly else .042)*h*kick
            lateral = -.55*hip_local[0] if fly else 0.
            dy = -math.sqrt(max(.001, leg*leg-anterior*anterior-lateral*lateral))
            f["feet"][s] = f["hip"]+f["R"]@(hip_local+np.array([lateral,dy,anterior]))
            f["foot_R"][s] = f["R"]@rot([1,0,0],math.pi/2+.10*kick)
            knee_local = hip_local+np.array([0.,-.25*h,.20*h])
        f["knee_poles_m"][s] = f["hip"]+f["R"]@knee_local
    f["technique"].update(water_surface_y_m=surface, cycle_period_s=PERIOD[activity],
                          arm_timing="simultaneous" if breast or fly else "half-cycle alternating",
                          kicks_per_arm_cycle=1 if breast else 2 if fly else 6,
                          glide_phase=[.68,1.] if breast else None,
                          water="static visual context; no contact or hydrodynamic claim")


def sample(meta, activity, t, actor_index=0):
    f = _blank(meta, activity, float(t), actor_index)
    (_pushup if activity in PUSHUPS else _swim)(meta, f)
    return f


def hands(meta, frame, shoulders, chest=None, partner=None):
    """Actual observed shoulder positions resolve aquatic offsets, never target empties."""
    if frame["activity"] in SWIMMING:
        targets = {s: np.asarray(shoulders[s])+frame["R"]@frame["wrist_offsets_body_m"][s] for s, _ in SIDES}
        return targets, {}, []
    targets = {s: np.asarray(frame["wrist_targets_m"][s]).copy() for s, _ in SIDES}
    contacts = []
    variant = frame["activity"]
    region = "palm" if variant == "push_up" else "knuckles" if variant == "push_up_fists" else "fingertips"
    for s, _ in SIDES:
        offset=meta.get("technique_support",{}).get(variant,{}).get(s,{}).get("region_contact_offset_m",[0,0,0])
        contact=targets[s]+offset;contact[1]=0.
        contacts.append({"actor_part": region+"."+s, "kind": "ground_support_intent", "world_plane_y_m": 0.,
                         "point_m": contact.tolist(), "support_region": region,
                         "contact_semantics": "Independently observed complete source hand patch; not a force or load claim"})
    return targets, {}, contacts
