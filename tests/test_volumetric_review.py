"""Protect the reviewed human status snapshot. No assets are downloaded here."""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import unittest

SITE = Path(__file__).resolve().parents[1] / 'site'
REVIEW = SITE / 'review'
LAYERS = ('male-skeletal.glb', 'male-respiratory.glb', 'male-cardiac.glb')


class VolumetricReview(unittest.TestCase):
    def test_pins_and_snapshot(self):
        src = (REVIEW / 'volumetric.js').read_text(encoding='utf-8')
        pins = json.loads(re.search(r'const pins = (\{.*?\n\});', src, re.S)[1])
        self.assertEqual(set(pins), {
            'quality.json', 'anatomy-taxonomy.json', *LAYERS,
            'jaw-0.png', 'jaw-20.png', 'jaw-motion.mp4',
        })
        manifest = json.loads((REVIEW/'volumetric.json').read_bytes())
        self.assertEqual(manifest['assets'],pins)
        self.assertEqual(manifest['qualification'],{'revision':'R335','candidates':4,'admitted':0,'required_gates':8})
        self.assertEqual(manifest['views'][2]['outcomes'],dict(reverse='same',move='replaced',detach='lost'))
        status = REVIEW/'human-status.json'
        shared = json.loads(status.read_bytes())
        self.assertEqual(shared['links']['volumetric'],'volumetric.html')
        self.assertEqual(shared['next'],manifest['next'])
        for k,v in manifest['qualification'].items():
            self.assertEqual(shared['qualification'][k],v)
        review=(REVIEW/'volumetric.html').read_text(encoding='utf-8')
        self.assertIn(manifest['as_of'],review)
        for view in manifest['views']:
            self.assertIn('id="'+view['anchor']+'"',review)
        self.assertIn('href="volumetric.json"',review)
        for name, spec in pins.items():
            f = (REVIEW / spec['path']).resolve()
            self.assertTrue(f.is_relative_to(SITE))
            self.assertEqual(name, f.name)
            self.assertTrue(f.is_file(), f'Missing built asset: {name}')
            raw = f.read_bytes()
            self.assertEqual(len(raw), spec['bytes'], name)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), spec['sha256'], name)
        data = json.loads((REVIEW / 'quality.json').read_bytes())
        self.assertEqual((data['revision'],len(data['candidates']),len(data['required_gates'])), ('R335',4,8))
        for c in data['candidates']:
            for key in data['required_gates']:
                self.assertEqual(c['gates'][key]['status'], 'HOLD')
        obs = data['observations']
        self.assertEqual(obs['morphology']['cases'],22)
        self.assertEqual(obs['morphology']['age_defaults_below_broad_reference_p05'],4)
        for name, expected in [('skinning',(3,4)), ('wrist',(1,6))]:
            self.assertEqual((obs[name]['scoped_improvements'],obs[name]['cases']),expected)

    def test_atlas_counts_from_glb(self):
        manifest = json.loads((REVIEW / 'volumetric.json').read_bytes())
        mesh_nodes = triangles = 0
        for name in LAYERS:
            raw = (REVIEW / manifest['assets'][name]['path']).read_bytes()
            magic, version, size, length, kind = struct.unpack_from('<4sIII4s', raw)
            self.assertEqual((magic, version, size, kind), (b'glTF', 2, len(raw), b'JSON'), name)
            gltf = json.loads(raw[20:20 + length])
            # The viewer draws one indexed TRIANGLES primitive per mesh node.
            for node in gltf['nodes']:
                if 'mesh' not in node:
                    continue
                primitives = gltf['meshes'][node['mesh']]['primitives']
                self.assertEqual(len(primitives), 1, name)
                primitive = primitives[0]
                self.assertEqual(primitive.get('mode', 4), 4, name)
                indices = gltf['accessors'][primitive['indices']]
                self.assertEqual((indices['type'], indices['componentType']), ('SCALAR', 5125), name)
                self.assertEqual(indices['count'] % 3, 0, name)
                mesh_nodes += 1
                triangles += indices['count'] // 3
        atlas = manifest['views'][0]
        self.assertEqual((mesh_nodes, triangles), (atlas['mesh_nodes'], atlas['triangles']))

    def test_female_inventory(self):
        taxonomy = json.loads((SITE / 'human' / 'anatomy-taxonomy.json').read_bytes())
        female = taxonomy['datasets']['female']
        categories = female['source_category_counts']
        total = female['source_nodes']
        excluded = categories['pregnancy_reference']
        adult = female['adult_motion_source_nodes']
        self.assertEqual((total, excluded, adult), (956, 8, 948))
        self.assertEqual(sum(categories.values()), total)
        self.assertEqual(len(female['excluded_from_adult_motion']), excluded)
        self.assertEqual(len(set(female['excluded_from_adult_motion'])), excluded)
        self.assertEqual(total - excluded, adult)
        inventory = json.loads((REVIEW / 'human-status.json').read_bytes())['inventory']
        self.assertEqual(inventory['female_source_rows'], total)
        self.assertEqual(inventory['female_pregnancy_reference_rows'], excluded)
        self.assertEqual(inventory['female_adult_motion_rows'], adult)

    def test_coverage_projection(self):
        src = (REVIEW / 'volumetric.js').read_text(encoding='utf-8')
        labels = json.loads(re.search(r'const flagged=(\[.*?\]);',src)[1])
        script = """
import {summarizeCoverage,filterCoverage} from './anatomy/coverage-model.mjs';
import {readFileSync} from 'node:fs';
const audit=summarizeCoverage(JSON.parse(readFileSync('human/anatomy-taxonomy.json')));
console.log(JSON.stringify([audit.rows.length,filterCoverage(audit.rows,{view:'flagged'}).map(r=>r.system)]));
"""
        out = subprocess.check_output(['node','--input-type=module','-e',script],cwd=SITE)
        self.assertEqual(json.loads(out), [15,labels])
        self.assertEqual(len(labels),8)
        record=json.loads((REVIEW/'volumetric.json').read_bytes())
        self.assertEqual(record['views'][3]['flagged'],labels)

    def test_separate_diagnostics(self):
        page=(REVIEW/'volumetric.html').read_text(encoding='utf-8')
        for locator in ('id="atlas"', 'id="jaw"', 'id="contact"', 'id="evidence"'):
            self.assertIn(locator, page)
        status=REVIEW/'human-status.html'
        self.assertIn('href="volumetric.html"', status.read_text(encoding='utf-8'))
        self.assertIn('href="human-status.html"',page)
        latest=(REVIEW/'index.html').read_text(encoding='utf-8')
        self.assertIn('data-qualified-count="0"',latest)
        self.assertNotRegex(latest,r'<(?:video|img|canvas)\b')
        for path in [REVIEW/('volumetric.'+s) for s in ('js','css','html','json')]:
            self.assertNotRegex(path.read_text(encoding='utf-8'),r'[-]private|data:application|drive\.google\.com|/review/data/')

    def test_round_trip(self):
        src = (REVIEW / 'volumetric.js').read_text(encoding='utf-8')
        core = src.split('// Five-point round trip.', 1)[1].split('\n', 1)[1]
        core = core.split('// Display the result', 1)[0]
        script = core + """
const assert = require('node:assert/strict');
const results = {};
for (const key of ['clean','reorder','offset','redirect']) {
  results[key] = reopen(saveCase(key)).detected;
}
assert.deepEqual(results, {clean:[], reorder:[], offset:['absolute_coordinates'],
                           redirect:['changed_ids','absolute_coordinates']});
const changed = reference();
changed.edit[0].xyz[0] += 1;
assert.deepEqual(reopen(JSON.stringify(changed)).detected,
                 ['changed_count','changed_ids','absolute_coordinates']);
changed.rest[0].xyz[0] += 1;
assert.deepEqual(reopen(JSON.stringify(changed)).detected, ['absolute_coordinates']);
for (const change of [
  b => b.units = 'm', b => b.frame = 'other', b => b.rest.pop(),
  b => b.edit[1].id = 'A', b => b.rest[4].id = 'Z', b => b.edit[0].xyz.pop(),
  b => b.rest[1].xyz[1] = null, b => b.edit[1].xyz[2] = '4'
]) {
  const b = reference();
  change(b);
  assert.throws(() => reopen(JSON.stringify(b)));
}
assert.throws(() => reopen('{'));
console.log(JSON.stringify(results));
"""
        actual = subprocess.check_output(['node', '-e', script], cwd=SITE)
        record = json.loads((REVIEW / 'volumetric.json').read_bytes())
        view = next(v for v in record['views'] if v['anchor'] == 'reopen')
        self.assertEqual(json.loads(actual), view['detected'])
