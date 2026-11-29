"""Bounded native visual witnesses of source anatomy, digits and stroke phases."""
import json,sys
from pathlib import Path
import numpy as np
import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'experiments/r260'))
from technique_runtime import Actor,cv,bv
from motion_technique import sample,PERIOD
from runtime import material

args=sys.argv[sys.argv.index('--')+1:];inputs=Path(args[0]);out=Path(args[1]);out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
actor=Actor(inputs/'female185flat','source-technique',(.24,.50,.60));scene=bpy.context.scene
scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=8;scene.cycles.max_bounces=3;scene.cycles.use_denoising=False
scene.render.resolution_x=768;scene.render.resolution_y=576;scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Technique review');scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.05,.075,.10,1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.65
scene.view_settings.view_transform='AgX'
def look(obj,target):obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.camera_add();camera=bpy.context.object;camera.data.type='ORTHO';scene.camera=camera
for offset,power in (([3,4,3],700),([-3,3,1],500),([1,3,-3],600)):
    bpy.ops.object.light_add(type='AREA',location=bv(offset));o=bpy.context.object;o.data.energy=power;o.data.size=4;look(o,bv([0,.8,0]))
bpy.ops.mesh.primitive_plane_add(size=200);floor=bpy.context.object;floor.data.materials.append(material('Review ground',(.12,.17,.21)))
specs=[('push_up',0.,'whole'),('push_up',.5,'whole'),('push_up',0.,'hands'),('push_up',0.,'feet'),
       ('push_up_fists',0.,'hands'),('push_up_fingertips',0.,'hands'),
       ('swimming_front_crawl',.0,'whole'),('swimming_front_crawl',.79,'whole'),
       ('swimming_backstroke',.0,'whole'),('swimming_backstroke',.75,'whole'),
       ('swimming_breaststroke',.43,'whole'),('swimming_breaststroke',.70,'whole'),
       ('swimming_butterfly',.36,'whole'),('swimming_butterfly',.70,'whole')]
if '--hands-only' in args:specs=[s for s in specs if s[2]=='hands']
observations=[]
for activity,phase,scope in specs:
    f=sample(actor.meta,activity,phase*PERIOD[activity]);actor.stage(f);row=actor.arms(record=False)
    canonical=actor.geometry()[:,[0,2,1]]*[1,1,-1]
    if scope=='hands':
        points=canonical[np.r_[actor.hand_ids['L'],actor.hand_ids['R']]]
        center=points.mean(0);offset=np.array([.75,.65,.9]);scale=.83
    elif scope=='feet':
        points=canonical[actor.foot_ids['L']];center=points.mean(0);offset=np.array([.6,.4,-.7]);scale=.45
    else:
        center=(canonical.min(0)+canonical.max(0))/2;offset=np.array([2.,2.2,1.6]);scale=max(2.,np.linalg.norm(np.ptp(canonical,axis=0))*1.05)
    camera.location=bv(center+offset);camera.data.ortho_scale=scale;look(camera,bv(center))
    floor.location.z=0. if activity.startswith('push_up') else .15
    name=f'{activity}-{phase:.2f}-{scope}.png';scene.render.filepath=str(out/name);bpy.ops.render.render(write_still=True)
    observations.append({'image':name,'activity':activity,'phase':phase,'scope':scope,'native_observation':row})
(out/'render-observations.json').write_text(json.dumps(observations,indent=2)+'\n')
