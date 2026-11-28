"""Derive fixed camera frames from unchanged admitted anatomical display GLBs.

Visibility is not a geometry operation. A system shares its donor's target,
metric camera distance and field of view even when the exterior is hidden.
Unregistered references retain explicitly separate frames; no anatomical
registration is inferred from a sex label or from overlapping bounding boxes.
"""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

IDENTITY = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def multiply(a, b):
    return tuple(sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4))


def local_matrix(node):
    if 'matrix' in node:
        require(not any(k in node for k in ('translation', 'rotation', 'scale')), 'matrix with TRS')
        matrix = tuple(node['matrix'])
        require(len(matrix) == 16 and all(math.isfinite(x) for x in matrix), 'invalid node matrix')
        require(matrix[3] == matrix[7] == matrix[11] == 0 and matrix[15] == 1, 'non-affine node matrix')
        return matrix
    t = node.get('translation', [0, 0, 0])
    s = node.get('scale', [1, 1, 1])
    q = node.get('rotation', [0, 0, 0, 1])
    require(len(t) == len(s) == 3 and len(q) == 4 and all(math.isfinite(v) for v in (*t, *s, *q)), 'invalid TRS')
    x, y, z, w = q
    require(abs(sum(v * v for v in q) - 1) < 1e-5, 'non-unit node quaternion')
    return (
        (1 - 2 * (y*y + z*z)) * s[0], 2 * (x*y + z*w) * s[0], 2 * (x*z - y*w) * s[0], 0,
        2 * (x*y - z*w) * s[1], (1 - 2 * (x*x + z*z)) * s[1], 2 * (y*z + x*w) * s[1], 0,
        2 * (x*z + y*w) * s[2], 2 * (y*z - x*w) * s[2], (1 - 2 * (x*x + y*y)) * s[2], 0,
        *t, 1
    )


def glb_bounds(raw):
    require(len(raw) >= 28 and raw[:4] == b'glTF', 'not GLB')
    require(struct.unpack_from('<II', raw, 4) == (2, len(raw)), 'GLB version/length')
    n, kind = struct.unpack_from('<II', raw, 12)
    require(kind == 0x4E4F534A and 20 + n + 8 <= len(raw), 'GLB JSON chunk')
    doc = json.loads(raw[20:20 + n])
    size, kind = struct.unpack_from('<II', raw, 20 + n)
    require(kind == 0x004E4942 and 28 + n + size == len(raw), 'GLB BIN chunk')
    binary = memoryview(raw)[28 + n:]
    require(len(doc.get('buffers', [])) == 1 and 'uri' not in doc['buffers'][0], 'external GLB buffer')
    require(not doc.get('skins') and not doc.get('animations'), 'static reference required')
    require(not doc.get('extensionsRequired'), 'required GLB extension')
    require(doc['buffers'][0]['byteLength'] <= len(binary), 'buffer length')
    lo, hi, count = [math.inf] * 3, [-math.inf] * 3, 0
    visiting, seen = set(), set()

    def visit(index, parent):
        nonlocal count
        require(isinstance(index, int) and 0 <= index < len(doc.get('nodes', [])), 'node index')
        require(index not in visiting and index not in seen, 'node cycle or multiple parents')
        visiting.add(index)
        node = doc['nodes'][index]
        world = multiply(parent, local_matrix(node))
        if 'mesh' in node:
            for primitive in doc['meshes'][node['mesh']]['primitives']:
                a = doc['accessors'][primitive['attributes']['POSITION']]
                require(a['type'] == 'VEC3' and a['componentType'] == 5126 and 'sparse' not in a and not a.get('normalized'), 'position encoding')
                view = doc['bufferViews'][a['bufferView']]
                require(view.get('buffer', 0) == 0, 'position buffer')
                offset = view.get('byteOffset', 0) + a.get('byteOffset', 0)
                stride = view.get('byteStride', 12)
                require(a['count'] > 0 and stride >= 12 and stride % 4 == 0, 'position stride/count')
                require(a.get('byteOffset', 0) + (a['count'] - 1) * stride + 12 <= view['byteLength'], 'position accessor overflow')
                require(offset + (a['count'] - 1) * stride + 12 <= len(binary), 'position buffer overflow')
                for i in range(a['count']):
                    p = struct.unpack_from('<fff', binary, offset + i * stride)
                    require(all(math.isfinite(v) for v in p), 'nonfinite position')
                    v = [sum(world[k * 4 + r] * p[k] for k in range(3)) + world[12 + r] for r in range(3)]
                    for axis in range(3):
                        lo[axis] = min(lo[axis], v[axis])
                        hi[axis] = max(hi[axis], v[axis])
                    count += 1
        for child in node.get('children', []):
            visit(child, world)
        visiting.remove(index)
        seen.add(index)

    require(doc.get('scenes'), 'missing scene')
    for node in doc['scenes'][doc.get('scene', 0)].get('nodes', []):
        visit(node, IDENTITY)
    require(count > 0 and max(hi[i] - lo[i] for i in range(3)) > 0, 'empty reference')
    return [lo, hi], count


def frame_group(dataset, layer):
    did, lid = dataset['id'], layer['id']
    if did in ('male', 'female') and not lid.endswith('-pregnancy-reference'):
        return did, 'full_donor', dataset['label'] + ' body frame'
    # Catalog provenance explicitly identifies R232 as an unchanged subset of
    # the same HRA female v1.10 source, unlike historical pelvis or CT digits.
    if did == 'mammary':
        require(dataset['source'] == 'HRA female reference v1.10, exact R232 source subset', 'mammary source provenance changed')
        return 'female', 'full_donor', 'Female reference body frame'
    if did == 'pineal':
        require(dataset.get('source') == 'R225 recovered male and female atlas mesh subregions'
                and dataset.get('source_archive_sha256') == '295d65c564c798e6f07ef63ee8e60449920ed62b8e6b42a300ad16c6631ec1ce', 'pineal source provenance changed')
        require(lid in ('pineal-male', 'pineal-female'), 'unknown pineal donor')
        return lid.removeprefix('pineal-'), 'full_donor', layer['label'] + ' body frame'
    if lid.endswith('-pregnancy-reference'):
        return lid, 'standalone_reference', 'Separate pregnancy reference'
    return did, 'standalone_reference', dataset['label'] + ' reference frame'


def build(data, output=None):
    data = Path(data)
    catalog_path = data / 'canonical-catalog.json'
    if not catalog_path.exists():
        catalog_path = data / 'catalog.json'
    raw_catalog = catalog_path.read_bytes()
    catalog = json.loads(raw_catalog)
    require(catalog['schema'] == 'oneirifact.reference-viewer/v1', 'catalog schema')
    groups, layers = {}, {}
    for dataset in catalog['datasets']:
        for layer in dataset['layers']:
            path = Path(layer['file'])
            require(len(path.parts) == 2 and path.parts[0] == 'data' and path.suffix == '.glb', 'unexpected reference path')
            raw = (data / path.name).read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            require(sha == layer['sha256'] and len(raw) == layer['bytes'], 'reference identity mismatch')
            bounds, count = glb_bounds(raw)
            group, kind, label = frame_group(dataset, layer)
            frame = groups.setdefault(group, {'id': group, 'kind': kind, 'label': label, 'bounds': [[math.inf] * 3, [-math.inf] * 3], 'layers': []})
            frame['layers'].append(layer['id'])
            for axis in range(3):
                frame['bounds'][0][axis] = min(frame['bounds'][0][axis], bounds[0][axis])
                frame['bounds'][1][axis] = max(frame['bounds'][1][axis], bounds[1][axis])
            layers[layer['id']] = {'frame': group, 'source_sha256': sha, 'source_bounds': bounds, 'world_vertices': count}
    for frame in groups.values():
        lo, hi = frame['bounds']
        frame['center'] = [(lo[i] + hi[i]) / 2 for i in range(3)]
        frame['radius'] = math.sqrt(sum((hi[i] - lo[i]) ** 2 for i in range(3))) / 2
        require(frame['radius'] > 0 and math.isfinite(frame['radius']), 'invalid frame radius')
        frame['geometry_transform'] = 'identity; original source coordinates retained'
    require('male' in groups and 'female' in groups, 'both full donor frames required')
    result = {
        'schema': 'oneirifact.anatomy-camera-frames/v1',
        'catalog': 'data/' + catalog_path.name,
        'catalog_sha256': hashlib.sha256(raw_catalog).hexdigest(),
        'units': 'metres',
        'field_of_view_degrees': 35,
        'frames': groups,
        'layers': layers,
        'scope': 'Display camera frames only. No source coordinates are edited and no anatomical registration or tissue mechanics are admitted.'
    }
    output = Path(output) if output else data.parent / 'frames.json'
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = build(args.data, args.output)
    print('ANATOMY_DONOR_FRAMES_PASS', len(result['frames']), len(result['layers']))
