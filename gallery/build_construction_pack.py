"""Make a minimal browser pack from exact, previously qualified public CI products.

No engine code or geometry evaluator is copied. Binary geometry and rendered
posters remain byte-identical to the three public producer artifacts.
"""
import argparse
import hashlib
import json
import struct
import zipfile
from pathlib import Path

ARTIFACTS = {
    'brick_bridge': '76e0123d2e1e66943ded7d905b7466be5134fa3503e753272cf50338d7655c6c',
    'log_cabin': 'a240ee7268c4197118b813582669bd047ebb634a2dd8f48c51b68a426aba817e',
    'rod_hub_frame': 'c071a21ef742ee4fbee657dde881d04a03a19d496aa1c8667c5bb3752c8677b6',
}
LABELS = {'brick_bridge': 'Studded brick bridge', 'log_cabin': 'Notched beam cabin', 'rod_hub_frame': 'Rod and socket frame'}
DESCRIPTIONS = {
    'brick_bridge': 'Reusable hollow blocks, two piers and a spanning beam.',
    'log_cabin': 'Alternating half-lap courses with an open front and pitched roof.',
    'rod_hub_frame': 'A tetrahedral frame with four individually oriented socket hubs.',
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def glb_json(data):
    require(data[:4] == b'glTF' and struct.unpack_from('<II', data, 4) == (2, len(data)), 'GLB header')
    size, kind = struct.unpack_from('<II', data, 12)
    require(kind == 0x4e4f534a, 'GLB JSON chunk')
    return json.loads(data[20:20 + size])

def build(artifacts, fixtures, destination, archive, lock_path):
    require(not destination.exists(), 'Pack destination must not exist')
    source_lock = json.loads((fixtures.parent / 'compiled-lock.json').read_bytes())
    files, rows = {}, []
    for case, expected in ARTIFACTS.items():
        raw = (artifacts / (case + '.zip')).read_bytes()
        require(digest(raw) == expected, 'Public artifact digest mismatch: ' + case)
        with zipfile.ZipFile(artifacts / (case + '.zip')) as z:
            require(not z.testzip(), 'Public artifact CRC failure')
            scene_raw = (fixtures / case / 'spec.json').read_bytes()
            require(digest(scene_raw) == source_lock['files']['fixtures/' + case + '/spec.json'], 'Pinned public scene mismatch')
            scene = json.loads(scene_raw)
            components = {}
            for part in scene['instances']:
                identity = part['definition_id']
                component_raw = (fixtures / case / 'components' / (identity + '.json')).read_bytes()
                require(digest(component_raw) == source_lock['files']['fixtures/' + case + '/components/' + identity + '.json'], 'Pinned public component mismatch')
                components[identity] = json.loads(component_raw)
            model = z.read(case + '/render/assembly.glb')
            g = glb_json(model)
            actual = {n['extras']['oneirifact_instance_id']: n['extras'] for n in g['nodes']}
            require(set(actual) == {p['id'] for p in scene['instances']}, 'Public mesh inventory differs from scene')
            for p in scene['instances']:
                x = actual[p['id']]
                require(x['oneirifact_definition_id'] == p['definition_id'] and x['oneirifact_definition_hash'] == p['definition_hash'] and x['oneirifact_source_scene_sha256'] == digest(scene_raw), 'Public mesh identity or pin mismatch')
            replay = json.loads(z.read('replay-receipt.json'))
            require('compiler_source_commit' not in replay, 'Private compiler provenance must remain private')
            render = json.loads(z.read(case + '/render/render-receipt.json'))
            require(render['blender'] == '5.2.4 LTS', 'Unexpected qualified public Blender runtime')
            public_commit = z.read('public-source-commit.txt').decode().strip()
            require(public_commit == '87c7efaed752f6d0492e71805df72c7f180b94f5', 'Unexpected producer source')
            plan_raw = (fixtures / case / 'assembly-plan.json').read_bytes()
            require(digest(plan_raw) == source_lock['files']['fixtures/' + case + '/assembly-plan.json'], 'Pinned public assembly plan mismatch')
            plan = json.loads(plan_raw)
            baseline = {'schema': 'oneirifact.construction-baseline/v1', 'scene': scene, 'components': components,
                        'families': plan['families'], 'connection_scope': plan.get('connection_scope', ''),
                        'definition_pin_origin': 'Preserved canonical native component hashes; not recomputed from pretty JSON.',
                        'source_scene_sha256': digest(scene_raw)}
            files[case + '.glb'] = model
            files[case + '-assembled.png'] = z.read(case + '/render/assembled.png')
            files[case + '-exploded.png'] = z.read(case + '/render/exploded.png')
            files[case + '-source.json'] = encode(baseline)
            # Keep the original public receipts in full, including numeric limitations.
            files[case + '-mesh-receipt.json'] = encode(replay)
            files[case + '-render-receipt.json'] = encode(render)
            rows.append({'id': case, 'label': LABELS[case], 'description': DESCRIPTIONS[case],
                         'source': case + '-source.json', 'model': case + '.glb',
                         'poster': case + '-assembled.png', 'exploded_poster': case + '-exploded.png',
                         'mesh_receipt': case + '-mesh-receipt.json', 'render_receipt': case + '-render-receipt.json',
                         'producer': {'pull_request': 'https://github.com/SemperSupra/oneirifact/pull/106',
                                      'public_source_commit': public_commit, 'artifact_sha256': expected,
                                      'openscad': '2021.01', 'blender': render['blender']},
                         'qualification': {'source_definition_pins': 'PRESERVED', 'compiled_part_edge_closure': 'PASS',
                                           'native_sampling': 'REQUIRES_ASSESSMENT', 'assembly_collision': 'NOT_QUALIFIED',
                                           'physical_fit': 'NOT_QUALIFIED', 'structural_loads': 'NOT_QUALIFIED'},
                         'numerical_note': 'Apex hub contains 12 sliver faces that collapse at a 10 nm diagnostic grid; exact decoded float32 topology is closed.' if case == 'rod_hub_frame' else 'Closed compiled part edges do not establish dimensional fidelity or assembly clearance.'})
    inventory = {name: {'sha256': digest(data), 'bytes': len(data)} for name, data in sorted(files.items())}
    catalog = {'schema': 'oneirifact.construction-browser-catalog/v1', 'length_unit': 'm',
               'geometry_pipeline': 'Native-compatible canonical graphs → existing source-first compiler → OpenSCAD 2021.01 → Blender 5.2.4 LTS GLB',
               'render_scope': 'Public source-compiled mesh products, not native voxel-mesher output or a fit-certified kit.',
               'recipes': rows, 'files': inventory}
    files['catalog.json'] = encode(catalog)
    destination.mkdir(parents=True)
    for name, data in sorted(files.items()):
        (destination / name).write_bytes(data)
    # Stored members avoid zlib-version differences in the immutable pack hash.
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_STORED) as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    lock = {'schema': 'oneirifact.construction-browser-release/v1', 'repository': 'SemperSupra/oneirifact',
            'tag': 'construction-workbench-assets-v1', 'asset': 'construction-workbench-assets-v1.zip',
            'sha256': digest(archive.read_bytes()), 'bytes': archive.stat().st_size,
            'unpacked_bytes': sum(map(len, files.values())), 'files': len(files),
            'catalog_sha256': digest(files['catalog.json'])}
    lock_path.write_bytes(encode(lock))
    print('CONSTRUCTION_PACK_PASS', json.dumps(lock))

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--artifacts', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, required=True)
    p.add_argument('--dest', type=Path, required=True)
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--lock', type=Path, required=True)
    a = p.parse_args()
    build(a.artifacts, a.fixtures, a.dest, a.archive, a.lock)
