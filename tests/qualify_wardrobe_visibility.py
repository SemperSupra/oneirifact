"""Execute pinned native layer/mask methods as an independent source witness.

The original application code remains in the test cache. AST-selected methods
run with minimal mesh adapters; no original application code is redistributed.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
import types
import urllib.request
import numpy as np

REVISION = 'a8bc2d54ff0ac92e78ff71431b1023eda42bf482'
PINS = {
    'proxy.py': (39830, 'a83091c0677eb714b04f32e0be5e870241f135ecaf27ab935629319a6204a5ff'),
    'plugins__3_libraries_clothes_chooser.py': (8220, '9abb82b06b47a2acdf4aa71c38b8fe887eb792b9666bde35e3a3195049b6d2d8'),
    'core__module3d.py': (46446, '37ec490fa8380d60b3f4997451d9c90f0405e52582b665143417309088d89a60')
}


def method(cache, filename, name, namespace):
    path = cache / filename; size, sha = PINS[filename]
    if not path.exists():
        relative = filename.replace('__', '/') if '__' in filename else 'shared/' + filename
        with urllib.request.urlopen(f'https://raw.githubusercontent.com/makehumancommunity/makehuman/{REVISION}/makehuman/{relative}', timeout=45) as response:
            raw = response.read(size + 1)
        assert len(raw) == size and hashlib.sha256(raw).hexdigest() == sha, 'native method acquisition identity'
        cache.mkdir(parents=True, exist_ok=True); path.write_bytes(raw)
    raw = path.read_bytes()
    assert len(raw) == size and hashlib.sha256(raw).hexdigest() == sha, 'native method identity'
    functions = [n for n in ast.walk(ast.parse(raw)) if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(functions) == 1
    exec(compile(ast.fix_missing_locations(ast.Module(body=functions, type_ignores=[])), str(cache / filename), 'exec'), namespace)
    return namespace[name]


def source(cache, asset):
    files = {}
    for pin in asset['files']:
        raw = (cache / pin['name']).read_bytes()
        assert len(raw) == pin['bytes'] and hashlib.sha256(raw).hexdigest() == pin['sha256']
        files[Path(pin['name']).suffix] = raw.decode()
    obj = files['.obj'].splitlines()
    count = sum(line.startswith('v ') for line in obj)
    faces = np.asarray([[int(v.split('/')[0]) - 1 for v in line.split()[1:]] for line in obj if line.startswith('f ')])
    assert faces.shape[1] == 4
    text = files['.mhclo']; first, rest = text.split('\nverts 0\n', 1)
    mapping, deletion = rest.split('\ndelete_verts\n', 1)
    rows = [line.split() for line in mapping.splitlines() if line.strip() and line.lstrip()[0].isdigit()]
    refs = np.asarray([[int(row[0]), 0, 0] if len(row) == 1 else list(map(int, row[:3])) for row in rows], dtype=np.uint32)
    weights = np.asarray([[1., 0., 0.] if len(row) == 1 else list(map(float, row[3:6])) for row in rows], dtype=np.float32)
    assert len(refs) == count
    covered = np.zeros(19158, dtype=bool)
    for line in deletion.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        for a, b in re.findall(r'(\d+)(?:\s+-\s+(\d+))?', line):
            covered[int(a):int(b or a) + 1] = True
    return {'id': asset['id'], 'count': count, 'faces': faces, 'refs': refs, 'weights': weights, 'covered': covered,
            'z_depth': int(re.search(r'^z_depth (\d+)', first, re.M)[1]),
            'uuid': re.search(r'^uuid (\S+)', first, re.M)[1]}


def qualify(cache, fixture_path, destination):
    cache = Path(cache); fixture = json.loads(Path(fixture_path).read_text())
    lock = json.loads((Path(__file__).parents[1] / 'gallery/wardrobe-source-lock.json').read_text())
    namespace = {'np': np, 'log': types.SimpleNamespace(debug=lambda *a: None)}
    transfer = method(cache, 'proxy.py', 'transferVertexMaskToProxy', namespace)
    order = method(cache, 'plugins__3_libraries_clothes_chooser.py', 'getClothesByRenderOrder', namespace)
    update = method(cache, 'plugins__3_libraries_clothes_chooser.py', 'updateFaceMasks', namespace)
    face_mask = method(cache, 'core__module3d.py', 'getFaceMaskForVertices', namespace)
    sys.modules['proxy'] = types.SimpleNamespace(transferVertexMaskToProxy=transfer)
    original = {a['id']: source(cache, a) for a in lock['assets']}
    records, boundary_controls = [], 0
    for case in fixture['cases']:
        proxies, objects = [], {}
        for selected in case['selection']['garments']:
            data = original[selected['id']]; faces = data['faces']; count = data['count']
            adjacency = [[] for _ in range(count)]
            for i, quad in enumerate(faces):
                for vertex in quad:
                    adjacency[vertex].append(i)
            max_faces = max(map(len, adjacency)); vface = np.zeros((count, max_faces), dtype=int)
            for i, row in enumerate(adjacency):
                vface[i, :len(row)] = row
            mesh = types.SimpleNamespace(fvert=faces, MAX_FACES=max_faces, nfaces=np.asarray(list(map(len, adjacency))), vface=vface)
            obj = types.SimpleNamespace()
            def change(mask, obj=obj, mesh=mesh, faces=faces):
                obj.visible_vertices = mask.copy()
                obj.visible_faces = face_mask(mesh, np.argwhere(mask)[..., 0])
                assert np.array_equal(obj.visible_faces, np.any(mask[faces], axis=1))
            obj.changeVertexMask = change
            covered = data['covered'].copy()
            if selected.get('components') is not None:
                # Only the separately reviewed top partition is admitted.
                assert selected['id'] == 'male_casualsuit04' and selected['components'] == [0]
                covered[:] = False
                for a, b in fixture['component_delete_vertex_ranges']:
                    covered[a:b + 1] = True
                assert np.all(~covered | data['covered']), 'partial component mask expanded beyond original source'
            proxy = types.SimpleNamespace(uuid=data['uuid'], z_depth=data['z_depth'], name=data['id'],
                                          ref_vIdxs=data['refs'], weights=data['weights'], deleteVerts=covered, object=obj)
            proxies.append(proxy); objects[data['id']] = obj
        human = types.SimpleNamespace(meshData=types.SimpleNamespace(getVertexCount=lambda: 19158, getFacesForVertices=lambda ids: []), clothesProxies={p.uuid: p for p in proxies})
        human.changeVertexMask = lambda mask: setattr(human, 'visible_vertices', mask.copy())
        owner = types.SimpleNamespace(human=human, blockFaceMasking=False, getSelection=lambda: proxies)
        owner.getClothesByRenderOrder = types.MethodType(order, owner)
        update(owner)
        assert fixture['source_revision'] == REVISION
        assert np.array_equal(np.argwhere(~human.visible_vertices[:13380])[..., 0], case['covered_body_vertices'])
        hidden_count = 0
        for actual in case['meshes']:
            data = original[actual['source_id']]; obj = objects[actual['source_id']]
            vertex_ids = set(actual['source_vertex_ids'])
            use = np.asarray([all(int(v) in vertex_ids for v in quad) for quad in data['faces']])
            quads = data['faces'][use]; visible = obj.visible_faces[use]
            original_triangles = quads[:, [0, 1, 2, 0, 2, 3]].ravel()
            expected = quads[visible][:, [0, 1, 2, 0, 2, 3]].ravel()
            assert np.array_equal(original_triangles, actual['original_source_indices']), 'original source topology changed'
            assert np.array_equal(expected, actual['display_source_indices']), 'native display topology mismatch'
            hidden_count += int(np.count_nonzero(~visible))
            # Boundary witness falsifies per-triangle ALL and per-quad ANY.
            states = obj.visible_vertices[quads]
            boundary_controls += int(np.count_nonzero(np.sum(~states, axis=1) == 3))
        records.append({'id': case['id'], 'source_meshes': len(case['meshes']), 'hidden_source_quads': hidden_count,
                        'native_display_indices_exact': True, 'source_topology_unchanged': True})
    assert boundary_controls > 0, 'native boundary negative control must be exercised'
    report = {'schema': 'oneirifact.upstream-wardrobe-visibility-witness/v1', 'status': 'PASS', 'source_revision': REVISION,
              'native_methods': ['transferVertexMaskToProxy', 'getClothesByRenderOrder', 'updateFaceMasks', 'getFaceMaskForVertices'],
              'native_source_pins': {name: {'bytes': size, 'sha256': sha} for name, (size, sha) in PINS.items()},
              'cases': records, 'three_of_four_covered_boundary_faces_retained': boundary_controls,
              'physics': 'SOURCE_DISPLAY_COVERAGE; NOT_COLLISION_OR_CLOTH_PHYSICS'}
    Path(destination).write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_cache'); parser.add_argument('fixture_json'); parser.add_argument('report_json')
    args = parser.parse_args(); qualify(args.source_cache, args.fixture_json, args.report_json)
