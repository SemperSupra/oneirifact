"""R260 explicit-pose adapter over the unchanged admitted R255 source Actor.

Only existing source bones are posed. Source triangles, all three skin attribute
sets, inverse binds and the original export/bake path are reused verbatim.
The hand sampler is injectable for the independently authored partner activities.
"""
import copy
import math
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parent / "r255" / "extensions"
sys.path.insert(0, str(LEGACY))
from runtime import Actor as SourceActor, B, C, CI, bv, cv, update, Matrix, Quaternion, Vector
sys.path.insert(0, str(HERE))
from motion_technique import SIDES, PUSHUPS, hand_frame, hand_rotation, sample, hands as default_hands, unit


class Actor(SourceActor):
    def __init__(self, folder, identity, color, hand_sampler=None):
        super().__init__(folder, identity, color)
        self.hand_sampler = hand_sampler or default_hands
        self.meta["elbows_m"] = {s: cv(self.rest["lowerarm01."+s].translation).tolist() for s, _ in SIDES}
        self.meta["arm_lengths_m"] = {s: sum(float((self.rest[a+"."+s].translation-self.rest[b+"."+s].translation).length)
            for a, b in (("upperarm01", "lowerarm01"), ("lowerarm01", "wrist"))) for s, _ in SIDES}
        self.meta["leg_lengths_m"] = {s: sum(float((self.rest[a+"."+s].translation-self.rest[b+"."+s].translation).length)
            for a, b in (("upperleg01", "lowerleg01"), ("lowerleg01", "foot"))) for s, _ in SIDES}
        self.meta["hand_frames"] = {}; self.digit_axes = {}; self.spread_axes={}; self.hand_regions = {};self.fingertip_ids={}
        for s, sign in SIDES:
            P = lambda n: cv(self.rest[n+"."+s].translation)
            frame = hand_frame(P("wrist"), P("finger2-1"), P("finger3-1"), P("finger5-1"), s)
            normal = np.asarray(frame["palmar_normal"]); forward = np.asarray(frame["forward"])
            wrist = P("wrist"); middle = P("finger3-1"); ids = self.hand_ids[s]
            # Correct the source-side selection as well as the orientation.
            center = wrist+.65*(middle-wrist)+normal*.007
            vid = int(ids[np.argmin(np.linalg.norm(self.verts[ids]-center, axis=1))])
            self.anchor_ids["palm."+s] = vid; self.palm_offsets[s] = self.verts[vid]-wrist
            self.palm_normals[s] = normal
            frame.update(palm_source_vertex_id=vid, palm_offset_m=self.palm_offsets[s].tolist(),
                         source_wrist_m=wrist.tolist(), source_middle_m=middle.tolist(),
                         palmar_surface_extent_m=float(((self.verts[ids]-self.verts[vid])@normal).max()),
                         palmar_surface_interval_m=[float(((self.verts[ids]-self.verts[vid])@normal).min()),float(((self.verts[ids]-self.verts[vid])@normal).max())])
            self.meta["hand_frames"][s] = frame
            thumb=unit(P("finger1-2")-P("finger1-1"));thumb=unit(thumb-normal*(thumb@normal))
            frame["thumb_adduction_rad"]=math.atan2(float(normal@np.cross(thumb,forward)),float(thumb@forward))
            rel = self.verts[ids]-wrist; along = rel@forward; side = (self.verts[ids]-middle)@normal
            wrist_weight=(self.weights*(self.joints==self.names.index("wrist."+s))).sum(axis=1)
            palm = ids[(along>0) & (along<1.05*np.linalg.norm(middle-wrist)) & (side>-.004) & (wrist_weight[ids]>.5)]
            if len(palm)<8:raise ValueError("Source has no sufficiently weighted palmar patch")
            knuckle = []
            for finger in (2, 3, 4, 5):
                center = P(f"finger{finger}-1")-normal*.009
                knuckle.extend(ids[np.argsort(np.linalg.norm(self.verts[ids]-center,axis=1))[:12]].tolist())
            tips = [];self.fingertip_ids[s]={}
            for finger in range(1,6):
                j = self.names.index(f"finger{finger}-3.{s}")
                weight = (self.weights*(self.joints==j)).sum(axis=1)
                self.fingertip_ids[s][finger]=np.flatnonzero(weight>.35)
                tips.extend(self.fingertip_ids[s][finger].tolist())
            self.hand_regions[s] = {"palm": np.asarray(palm, int), "knuckles": np.unique(knuckle), "fingertips": np.unique(tips)}
            for finger in range(1,6):
                for segment in range(1,4):
                    name = f"finger{finger}-{segment}.{s}"
                    if segment<3:
                        tangent = cv(self.rest[f"finger{finger}-{segment+1}.{s}"].translation-self.rest[name].translation)
                    else:
                        tangent = cv(self.rest[name].to_3x3()@Vector((0,1,0)))
                    axis = unit(np.cross(unit(tangent), normal))
                    self.digit_axes[name] = self.rest[name].to_3x3().inverted()@bv(axis)
                    self.spread_axes[name]=self.rest[name].to_3x3().inverted()@bv(normal)
            foot_forward = unit(P("toe3-1")-P("foot"))
            toe_axis = unit(np.cross([0.,1.,0.], foot_forward))
            for toe in range(1,6):
                for segment in range(1,3 if toe==1 else 4):
                    name = f"toe{toe}-{segment}.{s}"
                    self.digit_axes[name] = self.rest[name].to_3x3().inverted()@bv(toe_axis)
        self._calibrate_flat_fingers()
        self._calibrate_palm_fingers()
        self._calibrate_fingertips()
        self._calibrate_supports()

    def _clear(self):
        self.rig.animation_data_clear()
        for pb in self.rig.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        update()

    def _digits(self, field, side, angles, spread=None):
        a = np.asarray(angles, float)
        if field=="finger":
            if a.shape!=(5,3): raise ValueError("finger_angles_rad must be a 5x3 matrix for each hand")
        elif a.shape not in ((3,), (5,3)):
            raise ValueError("toe_angles_rad must have three segments or a 5x3 matrix")
        if not np.isfinite(a).all() or np.max(np.abs(a))>math.pi:
            raise ValueError("Non-finite or unbounded digit rotation")
        if spread is not None and (np.asarray(spread).shape!=(5,) or not np.isfinite(spread).all() or np.max(np.abs(spread))>math.pi):
            raise ValueError("Invalid finger spread")
        for digit in range(1,6):
            count = 2 if field=="toe" and digit==1 else 3
            for segment in range(1,count+1):
                name = f"{field}{digit}-{segment}.{side}"
                angle = a[digit-1,segment-1] if a.ndim==2 else a[segment-1]
                pb = self.rig.pose.bones[name]; pb.rotation_mode = "QUATERNION"
                q=Quaternion(self.digit_axes[name], float(angle))
                if field=="finger" and segment==1 and spread is not None:q=Quaternion(self.spread_axes[name],float(spread[digit-1]))@q
                pb.rotation_quaternion=q
        update()

    def _calibrate_flat_fingers(self):
        """Remove each admitted digit's actual rest curl, in joint space only."""
        self.meta["finger_flat_angles_rad"]={}
        for s,_ in SIDES:
            self._clear();angles=np.zeros((5,3));normal=bv(self.palm_normals[s]).normalized()
            for digit in range(1,6):
                for segment in range(1,4):
                    name=f"finger{digit}-{segment}.{s}";W=self.world(name)
                    tangent=(self.point(f"finger{digit}-{segment+1}.{s}")-self.point(name)).normalized() if segment<3 else (W.to_3x3()@Vector((0,1,0))).normalized()
                    axis=(W.to_3x3()@self.digit_axes[name]).normalized()
                    constant=normal.dot(axis)*axis.dot(tangent)
                    A=normal.dot(tangent)-constant;B=normal.dot(axis.cross(tangent));radius=math.hypot(A,B)
                    if radius<1e-8:raise ValueError("Degenerate source finger extension axis")
                    phi=math.atan2(B,A);angle=math.acos(float(np.clip(-constant/radius,-1,1)))
                    choices=[(phi+sign*angle+math.pi)%(2*math.pi)-math.pi for sign in (-1,1)]
                    angles[digit-1,segment-1]=min(choices,key=abs)
                    self._digits("finger",s,angles)
            self.meta["finger_flat_angles_rad"][s]=angles.tolist()
        self._clear()

    def _calibrate_fingertips(self):
        """Equalize five actual distal source patches using bounded MCP amounts.

        This is a static source-geometry pose fit, not compliance or contact
        physics. Each admitted finger retains its original vertices and weights.
        """
        self.meta["fingertip_support_angles_rad"]={};self.meta["fingertip_support_fit"]={}
        for s,_ in SIDES:
            self._clear();flat=np.asarray(self.meta["finger_flat_angles_rad"][s]);angles=flat+np.radians([45.,20.,10.])
            rotation=hand_rotation(self.meta,s,[0,0,1],[0,-1,0]);W=B(rotation)
            wrist=self.rest["wrist."+s].translation;W.translation=wrist-W.to_3x3()@wrist
            self.pose("wrist."+s,W@self.rest["wrist."+s]);update();origin=cv(self.point("wrist."+s))
            probes={};grid=np.radians([0,15,30,45,60,75,90])
            def height(digit,angle):
                angles[digit-1,0]=flat[digit-1,0]+angle;self._digits("finger",s,angles)
                skin=self.geometry()[:,[0,2,1]]*[1,1,-1]
                return float((skin[self.fingertip_ids[s][digit]]-origin)[:,1].min())
            for digit in range(1,6):probes[digit]=[height(digit,a) for a in grid]
            lo=max(min(v) for v in probes.values());hi=min(max(v) for v in probes.values())
            if lo>hi:raise ValueError("Source fingers have no shared bounded fingertip plane")
            target=min(hi,lo+.002)
            for digit in range(1,6):
                candidates=[(abs((grid[i]+grid[i+1])/2-math.radians(35)),i) for i in range(len(grid)-1) if (probes[digit][i]-target)*(probes[digit][i+1]-target)<=0]
                if not candidates:raise ValueError("Fingertip plane has no bracketed MCP pose")
                _,i=min(candidates);a=float(grid[i]);b=float(grid[i+1]);fa=probes[digit][i]-target
                for _ in range(16):
                    mid=(a+b)/2;fm=height(digit,mid)-target
                    if fa*fm<=0:b=mid
                    else:a=mid;fa=fm
                height(digit,(a+b)/2)
            self._digits("finger",s,angles);skin=self.geometry()[:,[0,2,1]]*[1,1,-1]
            actual=[float((skin[self.fingertip_ids[s][d]]-origin)[:,1].min()) for d in range(1,6)]
            whole=float((skin[self.hand_ids[s]]-origin)[:,1].min())
            if max(actual)-min(actual)>.0001 or whole<target-.002:raise ValueError("Fingertip fit produced another lower source contact")
            self.meta["fingertip_support_angles_rad"][s]=angles.tolist()
            self.meta["fingertip_support_fit"][s]={"status":"FIVE_SOURCE_DISTAL_PATCHES_COPLANAR", "maximum_patch_plane_spread_m":max(actual)-min(actual),"target_height_from_wrist_m":target,"MCP_search_range_rad":[0,math.pi/2],"physics":"NOT_SIMULATED"}
        self._clear()

    def _calibrate_palm_fingers(self):
        """Place thinner distal pads on the same plane as the real palm pads.

        A mathematically straight digit centreline leaves thin fingertip skin
        above the thicker palm surface. Small existing PIP rotations fit those
        actual distal source patches; the wrist/palm basis stays flat.
        """
        self.meta["palm_support_angles_rad"]={}
        for s,_ in SIDES:
            self._clear();flat=np.asarray(self.meta["finger_flat_angles_rad"][s]);angles=flat.copy()
            rotation=hand_rotation(self.meta,s,[0,0,1],[0,-1,0]);W=B(rotation)
            wrist=self.rest["wrist."+s].translation;W.translation=wrist-W.to_3x3()@wrist
            self.pose("wrist."+s,W@self.rest["wrist."+s]);update();origin=cv(self.point("wrist."+s))
            self._digits("finger",s,angles);skin=self.geometry()[:,[0,2,1]]*[1,1,-1]
            target=float((skin[self.hand_ids[s]]-origin)[:,1].min())
            for digit in range(1,6):
                def height(angle):
                    angles[digit-1,1]=flat[digit-1,1]+angle;self._digits("finger",s,angles)
                    skin=self.geometry()[:,[0,2,1]]*[1,1,-1]
                    return float((skin[self.fingertip_ids[s][digit]]-origin)[:,1].min())
                lo=0.;hi=math.radians(60);start=height(lo)-target;end=height(hi)-target
                if start*end>0:raise ValueError("Source distal pad cannot meet the palm plane within bounded PIP pose")
                for _ in range(16):
                    mid=(lo+hi)/2;value=height(mid)-target
                    if start*value<=0:hi=mid
                    else:lo=mid;start=value
                height((lo+hi)/2)
            self.meta["palm_support_angles_rad"][s]=angles.tolist()
        self._clear()

    def _calibrate_supports(self):
        """Actual source vertices determine support offsets, never a capsule hand."""
        self.meta["technique_support"] = {}
        for variant in PUSHUPS:
            f = sample(self.meta, variant, 0.)
            self._clear()
            for s, _ in SIDES:
                for part, R in (("wrist",f["hand_R"][s]),("foot",f["foot_R"][s])):
                    rest = self.rest[part+"."+s]; delta = B(R)
                    delta.translation = rest.translation-delta.to_3x3()@rest.translation
                    self.pose(part+"."+s,delta@rest); update()
                self._digits("finger",s,f["finger_angles_rad"][s],f.get("finger_spread_rad",{}).get(s)); self._digits("toe",s,f["toe_angles_rad"][s])
            skin = self.geometry()[:,[0,2,1]]*[1,1,-1]; out = {}
            for s, _ in SIDES:
                wrist = cv(self.point("wrist."+s)); ankle = cv(self.point("foot."+s))
                region = "palm" if variant=="push_up" else "knuckles" if variant=="push_up_fists" else "fingertips"
                region_ids=self.hand_regions[s][region];contact_id=int(region_ids[np.argmin(skin[region_ids,1])])
                out[s] = {"wrist_height_m": .002-float((skin[self.hand_ids[s]]-wrist)[:,1].min()),
                          "ankle_height_m": .002-float((skin[self.foot_ids[s]]-ankle)[:,1].min()),
                          "region_contact_offset_m":(skin[contact_id]-wrist).tolist(),"region_contact_source_vertex_id":contact_id,
                          "hand_region": region, "source_hand_vertices": len(self.hand_ids[s]),
                          "source_foot_vertices": len(self.foot_ids[s]),
                          "calibration": "evaluated complete admitted source skin, exact intended digit angles"}
            self.meta["technique_support"][variant] = out
        self._clear()

    def stage(self, f):
        # Reject malformed new fields before altering a previously usable rig.
        for field in ("hand_R","foot_R","elbow_poles_m","knee_poles_m","wrist_targets_m","finger_angles_rad","toe_angles_rad","finger_spread_rad"):
            if any(s not in ("L","R") for s in f.get(field,{})):raise ValueError("Unknown anatomical side")
        for field in ("R",):
            self._validate_rotation(f[field])
        for field in ("hand_R", "foot_R"):
            for value in f.get(field,{}).values(): self._validate_rotation(value)
        if "head_R" in f:self._validate_rotation(f["head_R"])
        for field in ("elbow_poles_m", "knee_poles_m", "wrist_targets_m"):
            for value in f.get(field,{}).values():
                if np.asarray(value).shape!=(3,) or not np.isfinite(value).all(): raise ValueError("Invalid world target")
        for field,shape in (("finger_angles_rad",(5,3)),("toe_angles_rad",None)):
            for value in f.get(field,{}).values():
                a=np.asarray(value,float)
                if (shape and a.shape!=shape) or (not shape and a.shape not in ((3,),(5,3))) or not np.isfinite(a).all() or np.max(np.abs(a))>math.pi:
                    raise ValueError("Invalid digit angles")
        for value in f.get("finger_spread_rad",{}).values():
            if np.asarray(value).shape!=(5,) or not np.isfinite(value).all() or np.max(np.abs(value))>math.pi:raise ValueError("Invalid finger spread")
        super().stage(f)
        if f.get("knee_poles_m"):
            R=B(f["R"]); hip=bv(f["hip"]); hip0=bv(self.meta["hip_center_m"])
            delta=Matrix.Translation(hip)@R@Matrix.Translation(-hip0)
            for s,_ in SIDES:
                solved,ankle=self.e["solve_control"]("leg",s,delta,bv(f["feet"][s]),bv(f["knee_poles_m"][s]))
                for prefix,control in (("upperleg","proximal"),("lowerleg","distal")):
                    for suffix in ("01","02"):
                        name=prefix+suffix+"."+s;self.pose(name,solved[control]@self.rest[name]);update()
                F=B(f["foot_R"][s]);F.translation=ankle-F.to_3x3()@self.rest["foot."+s].translation
                self.pose("foot."+s,F@self.rest["foot."+s]);update();self.foot_deltas[s]=F
                self.reach["ankle."+s]=float((ankle-bv(f["feet"][s])).length)
        for s,angles in f.get("toe_angles_rad",{}).items(): self._digits("toe",s,angles)
        if "head_R" in f:
            W=B(f["head_R"])@self.rest["head"]
            W.translation=self.point("head");self.pose("head",W);update()
        self.frame=f

    @staticmethod
    def _validate_rotation(value):
        R=np.asarray(value,float)
        if R.shape!=(3,3) or not np.isfinite(R).all() or not np.allclose(R.T@R,np.eye(3),atol=2e-6) or abs(np.linalg.det(R)-1)>2e-6:
            raise ValueError("Expected a finite proper rest-to-world rotation")

    def arms(self, partner=None, record=True):
        f=self.frame;shoulders={s:cv(self.point("upperarm01."+s)) for s,_ in SIDES}
        targets,palms,contacts=self.hand_sampler(self.meta,f,shoulders,partner=partner)
        self.contact_intents=copy.deepcopy(f["contacts"]+contacts)
        for s,sign in SIDES:
            shoulder=self.point("upperarm01."+s);S=self.world("upperarm01."+s)@self.rest_inv["upperarm01."+s]
            rotation=f.get("hand_R",{}).get(s)
            if s in palms:
                if rotation is None: raise ValueError("An explicit palm target requires its anatomical hand_R")
                target=bv(palms[s])-B(rotation).to_3x3()@bv(self.palm_offsets[s])
            else: target=bv(targets[s])
            if s in f.get("elbow_poles_m",{}): pole=bv(f["elbow_poles_m"][s])
            else:
                local=f.get("elbow_pole_offsets_body_m",{}).get(s,[sign*.4*self.meta["stature_m"],-.1*self.meta["stature_m"],-.15*self.meta["stature_m"]])
                pole=shoulder+B(f["R"]).to_3x3()@bv(local)
            solved,end=self.e["solve_control"]("arm",s,S,target,pole)
            # Constrain forearm roll to the imposed anatomical hand orientation.
            # The old independent wrist delta could twist the source skin across
            # the forearm even when the wrist target residual was tiny. A minimal
            # swing of the desired hand frame onto the ACTUAL elbow→wrist axis
            # gives the forearm's roll without changing either joint position.
            if rotation is not None:
                elbow=solved["distal"]@self.rest["lowerarm01."+s].translation
                actual_axis=(end-elbow).normalized()
                source_axis=(self.rest["wrist."+s].translation-self.rest["lowerarm01."+s].translation).normalized()
                if f.get("hand_forward_from_forearm",{}).get(s,False):
                    normal=np.asarray(rotation)@self.meta["hand_frames"][s]["palmar_normal"]
                    forward=cv(actual_axis)
                    if np.linalg.norm(normal-forward*(normal@forward))>1e-5:
                        rotation=hand_rotation(self.meta,s,forward,normal)
                desired=B(rotation).to_3x3()
                swing=(desired@source_axis).rotation_difference(actual_axis)
                aligned=(swing.to_matrix()@desired).to_4x4()
                aligned.translation=elbow-aligned.to_3x3()@self.rest["lowerarm01."+s].translation
                solved["distal"]=aligned
            for prefix,control in (("upperarm","proximal"),("lowerarm","distal")):
                for suffix in ("01","02"):
                    name=prefix+suffix+"."+s;self.pose(name,solved[control]@self.rest[name]);update()
            if rotation is not None:
                hand=B(rotation);hand.translation=end-hand.to_3x3()@self.rest["wrist."+s].translation
                self.pose("wrist."+s,hand@self.rest["wrist."+s])
            else:self.pose("wrist."+s,solved["distal"]@self.rest["wrist."+s])
            update();self.reach["wrist."+s]=float((self.point("wrist."+s)-target).length)
            if s in f.get("finger_angles_rad",{}):self._digits("finger",s,f["finger_angles_rad"][s],f.get("finger_spread_rad",{}).get(s))
        return self._observe(record)

    def _observe(self, record):
        f=self.frame;skin=self.geometry()[:,[0,2,1]]*[1,1,-1];contacts=[];hand_rows={}
        for s,sign in SIDES:
            P=lambda n:cv(self.point(n+"."+s))
            frame=hand_frame(P("wrist"),P("finger2-1"),P("finger3-1"),P("finger5-1"),s)
            upper=unit(P("upperarm01")-P("lowerarm01"));lower=unit(P("wrist")-P("lowerarm01"))
            hand_rows[s]={"forward":frame["forward"],"palmar_normal":frame["palmar_normal"],
                          "palmar_down_cosine":float(np.dot(frame["palmar_normal"],[0,-1,0])),
                          "elbow_flexion_rad":math.pi-math.acos(float(np.clip(upper@lower,-1,1))),
                          "wrist_m":P("wrist").tolist(),"elbow_m":P("lowerarm01").tolist(),"shoulder_m":P("upperarm01").tolist(),
                          "whole_hand_min_y_m":float(skin[self.hand_ids[s],1].min()),
                          "fingertip_min_y_m":{str(d):float(skin[ids,1].min()) for d,ids in self.fingertip_ids[s].items()},
                          "regions":{k:{"source_vertices":len(ids),"min_y_m":float(skin[ids,1].min()),"max_y_m":float(skin[ids,1].max()),"within_8mm_of_plane":int(np.sum(np.abs(skin[ids,1])<=.008))} for k,ids in self.hand_regions[s].items()}}
        for intent in self.contact_intents:
            r=copy.deepcopy(intent);part=r["actor_part"];s=part[-1]
            if part.startswith(("palm.","knuckles.","fingertips.")):
                region=part.split(".")[0];ids=self.hand_regions[s][region]
                if part.startswith("palm.") and r["kind"]!="ground_support_intent":
                    vid=self.anchor_ids["palm."+s]
                else:vid=int(ids[np.argmin(skin[ids,1])])
                r.update(source_vertex_id=int(vid),actual_point_m=skin[vid].tolist(),actual_hand_skin_min_y_m=float(skin[self.hand_ids[s],1].min()),
                         source_region=region,source_region_vertices=len(ids),plane_clearance_m=float(skin[vid,1]))
                if "point_m" in r:r["distance_m"]=float(np.linalg.norm(skin[vid]-r["point_m"]))
            elif part.startswith("foot."):
                r.update(source_vertex_subset_count=len(self.foot_ids[s]),actual_min_y_m=float(skin[self.foot_ids[s],1].min()),
                         source_contact_points={region:{"vertex_id":self.anchor_ids[region+"."+s],"point_m":skin[self.anchor_ids[region+"."+s]].tolist()} for region in ("heel","forefoot","toe")})
            contacts.append(r)
        lengths={};subdivision=0.
        for s,_ in SIDES:
            for a,b,c in (("upperleg","lowerleg","foot"),("upperarm","lowerarm","wrist")):
                for prefix,endname in ((a,b+"01"),(b,c)):
                    n=prefix+"01."+s;e=endname+"."+s
                    lengths[n]=float(abs((self.point(n)-self.point(e)).length-(self.rest[n].translation-self.rest[e].translation).length))
                    mid=prefix+"02."+s;parent=self.rig.data.bones[mid].parent.name
                    before=(self.rest[parent].inverted()@self.rest[mid]).to_quaternion();now=(self.world(parent).inverted()@self.world(mid)).to_quaternion()
                    subdivision=max(subdivision,float(before.rotation_difference(now).angle))
        row={"time_s":f["time_s"],"actor":self.id,"root_hip_m":np.asarray(f["hip"]).tolist(),
             "actual_hip_center_m":cv((self.point("upperleg01.L")+self.point("upperleg01.R"))/2).tolist(),
             "contacts":contacts,"hands":hand_rows,"target_errors_m":self.reach.copy(),"limb_length_drift_m":lengths,
             "actual_ankles_m":{s:cv(self.point("foot."+s)).tolist() for s,_ in SIDES},
             "intermediate_relative_rotation_error_rad":subdivision,"whole_skin_min_y_m":float(skin[:,1].min()),
             "diagnostic":f.get("diagnostic"),"technique":copy.deepcopy(f.get("technique",{}))}
        if record:
            self.rows.append(row);self.times.append(f["time_s"]);self.worlds.append(self.e["capture_source_world"]())
            self.poses.append([(self.rig.pose.bones[n].location.copy(),self.rig.pose.bones[n].rotation_quaternion.copy()) for n in self.names])
        return row
