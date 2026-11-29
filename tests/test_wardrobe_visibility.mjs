import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {resolve,join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {decodeParametricBasis,preset,evaluateHumanShape} from '../site/human/parametric-human.js';
import {decodeWardrobeAssets,fitWardrobeAssets} from '../site/human/wardrobe-geometry.js';
import {resolveWardrobeProfile} from '../site/human/wardrobe-profile.js';
import {WARDROBE_SURFACE_SOURCES} from '../site/human/wardrobe-surface-metadata.js';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),site=resolve(process.argv[2]||join(root,'site')),out=resolve(process.argv[3]||join(root,'wardrobe-visibility-evidence')),cache=resolve(process.argv[4]||join(out,'source-cache'));
await mkdir(out,{recursive:true});
const files=Object.fromEntries(await Promise.all(['basis.bin','faces.bin','rig.json'].map(async n=>[n,await readFile(join(site,'morph/data',n))])));
const basis=await decodeParametricBasis(files),assets=await decodeWardrobeAssets(await readFile(join(site,'human/data/wardrobe-r260.bin'))),shape=evaluateHumanShape(preset('female'),basis),jointNames=JSON.parse(files['rig.json']).bones.map(b=>b.id);
const fixture={schema:'oneirifact.wardrobe-visibility-fixture/v1',source_revision:WARDROBE_SURFACE_SOURCES.source_revision,
  component_delete_vertex_ranges:WARDROBE_SURFACE_SOURCES.assets.male_casualsuit04.component_masks['0'].delete_vertex_ranges,cases:[]};
const cases=[
  {id:'feminine-casual-with-socks',outfit:'casual_feminine',footwear:'casual_flats'},
  {id:'masculine-casual-with-socks',outfit:'casual_masculine',footwear:'casual_flats'},
  {id:'feminine-sport-with-socks',outfit:'sport_feminine',footwear:'sneakers'},
  {id:'covered-sport-with-socks',outfit:'sport_covered',footwear:'sneakers'},
  {id:'covered-swim',outfit:'swim_covered',footwear:'barefoot'},
  {id:'onepiece-swim',outfit:'swim_onepiece',footwear:'barefoot'},
  {id:'trunks-swim',outfit:'swim_trunks',footwear:'barefoot'},
  {id:'shoes-only',outfit:'none',footwear:'casual_flats'},
  {id:'all-seven-programmatic-occlusion-control',garments:assets.assets.map(a=>({id:a.id}))}
];
for(const spec of cases){
  const selection=spec.garments?{garments:spec.garments}:resolveWardrobeProfile({design:preset('female'),outfit:spec.outfit,footwear:spec.footwear}),fit=fitWardrobeAssets(assets,{helpers:shape.helpers,jointNames,selection});
  const reversed=fitWardrobeAssets(assets,{helpers:shape.helpers,jointNames,selection:{...selection,garments:selection.garments.toReversed()}});
  for(const mesh of fit.meshes){
    const other=reversed.meshes.find(m=>m.sourceGarmentId===mesh.sourceGarmentId&&m.sourceComponent===mesh.sourceComponent);
    assert.deepEqual(mesh.position,other.position);assert.deepEqual(mesh.indices,other.indices);assert.deepEqual(mesh.joints,other.joints);assert.deepEqual(mesh.weights,other.weights);assert.deepEqual(mesh.displayIndices,other.displayIndices,'source layer order cannot depend on selection order');
    assert.equal(mesh.surfaceVisibility.original_geometry_retained,true);
    if(mesh.displayIndices){assert.ok(mesh.displayIndices.length<mesh.indices.length);assert.equal(mesh.displayIndices.length%6,0);assert.equal(mesh.surfaceVisibility.hidden_quads,(mesh.indices.length-mesh.displayIndices.length)/6);}
    if(spec.garments){if(mesh.displayIndices?.length===0){assert.equal(mesh.displayHidden,true);assert.equal(mesh.surfaceVisibility.fully_occluded_component,true);assert.ok(mesh.indices.length>0);}}
    else assert.ok((mesh.displayIndices||mesh.indices).length>0,'all eight supported selections retain nonempty source components');
  }
  if(spec.id==='feminine-casual-with-socks'||spec.id==='feminine-sport-with-socks'){
    const socks=fit.meshes.filter(m=>m.sourceGarmentId.startsWith('shoes')&&m.sourceComponent>=2);assert.equal(socks.length,2);
    for(const sock of socks)assert.equal(sock.surfaceVisibility.hidden_quads,53,'exact source trouser/sock overlap mask');
  }
  if(spec.id==='shoes-only')assert.ok(fit.meshes.every(m=>!m.displayIndices),'removing upper layers restores original footwear faces');
  if(spec.garments){assert.equal(fit.meshes.filter(m=>m.displayHidden).length,8);assert.ok(fit.receipt.surface_layers.export_geometry_scope.includes('VISIBLE_COMPONENTS'));}
  fixture.cases.push({id:spec.id,selection,covered_body_vertices:Array.from(fit.coveredBodyVertices),meshes:fit.meshes.map(m=>({source_id:m.sourceGarmentId,source_component:m.sourceComponent,source_vertex_ids:Array.from(m.sourceVertexIds),
    original_source_indices:Array.from(m.indices,i=>m.sourceVertexIds[i]),display_source_indices:Array.from(m.displayIndices||m.indices,i=>m.sourceVertexIds[i]),visibility:m.surfaceVisibility}))});
}
const fixturePath=join(out,'wardrobe-visibility-fixture.json'),reportPath=join(out,'wardrobe-visibility-native.json');await writeFile(fixturePath,JSON.stringify(fixture)+'\n');
const native=spawnSync('python3',[join(root,'tests/qualify_wardrobe_visibility.py'),cache,fixturePath,reportPath],{encoding:'utf8'});assert.equal(native.status,0,native.stdout+'\n'+native.stderr);
const report=JSON.parse(await readFile(reportPath));assert.equal(report.status,'PASS');console.log(JSON.stringify({status:'PASS',cases:report.cases,nativeBoundaryFacesRetained:report.three_of_four_covered_boundary_faces_retained},null,2));
