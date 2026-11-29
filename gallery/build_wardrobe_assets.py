"""Compile pinned MHCLO graphical data; no third-party application code bundled.

The selected ZIP members are fetched with bounded byte ranges and pinned by
uncompressed SHA-256, size and CRC. An archive-wide content hash is not claimed.
Geometry coefficients retain their signs. Bone weights use all positive mapped
contributions without an influence-count cutoff; exact custom weights override
transfer where the garment supplies them.
"""
import argparse
from array import array
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import urllib.request
import urllib.error
import time
import zlib

LOCK = Path(__file__).with_name('wardrobe-source-lock.json')
N, V, SLOTS = 19158, 13380, 12


def require(value, message):
    if not value:
        raise ValueError(message)


def verify(raw, pin):
    require(len(raw) == pin['bytes'], 'source byte count: ' + pin.get('name', pin.get('path', '?')))
    require(hashlib.sha256(raw).hexdigest() == pin['sha256'], 'source SHA-256: ' + pin.get('name', pin.get('path', '?')))
    if 'crc32' in pin:
        require(zlib.crc32(raw) == pin['crc32'], 'source CRC')
    if 'git_blob_sha1' in pin:
        require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == pin['git_blob_sha1'], 'source Git blob')
    return raw


def pinned_range_read(request, archive, pin):
    # Respect provider throttling without broadening source rights or fetching
    # an unpinned whole archive. Only 429 is retried, with a bounded delay.
    # Deterministic per-member staggering prevents identical runner retries.
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                start, size = pin['local_offset'], pin['compressed_bytes']
                end = start + size + 4095
                require(response.status == 206 and response.headers.get('Content-Range') == f'bytes {start}-{end}/{archive["archive_bytes"]}', 'bounded source range')
                return response.read(size + 4097)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 3:
                raise
            retry_after = error.headers.get('Retry-After', '') if error.headers else ''
            wait = min(15, max(1, int(retry_after))) if retry_after.isdecimal() else 2 ** (attempt + 1)
            wait += (zlib.crc32(pin['name'].encode()) % 100) / 400
            time.sleep(wait)
    raise RuntimeError('unreachable bounded range retry')


def acquire_member(cache, archive, pin, download):
    path = cache / pin['name']
    if not path.exists():
        require(download, 'missing source ' + pin['name'])
        start, size = pin['local_offset'], pin['compressed_bytes']
        end = start + size + 4095
        request = urllib.request.Request(archive['url'], headers={'Range': f'bytes={start}-{end}'})
        packed = pinned_range_read(request, archive, pin)
        header = struct.unpack_from('<4s5H3I2H', packed)
        require(header[0] == b'PK\x03\x04' and header[3] == pin['method'], 'ZIP local header')
        require(packed[30:30 + header[-2]].decode() == pin['name'], 'ZIP member identity')
        offset = 30 + header[-2] + header[-1]
        compressed = packed[offset:offset + size]
        require(len(compressed) == size and pin['method'] in (0, 8), 'ZIP bounded member')
        raw = zlib.decompress(compressed, -15) if pin['method'] == 8 else compressed
        verify(raw, pin)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return verify(path.read_bytes(), pin)


def parse_obj(raw):
    positions, triangles, polygons = [], [], []
    for line in raw.decode().splitlines():
        fields = line.split()
        if not fields or fields[0].startswith('#'):
            continue
        if fields[0] == 'v':
            require(len(fields) == 4, 'OBJ position width')
            xyz = list(map(float, fields[1:]))
            require(all(map(math.isfinite, xyz)), 'OBJ finite position')
            positions.append(xyz)
        elif fields[0] == 'f':
            face = [int(item.split('/')[0]) - 1 for item in fields[1:]]
            require(len(face) in (3, 4) and len(set(face)) == len(face), 'OBJ triangle/quad')
            polygons.append(face)
            for i in range(1, len(face) - 1):
                triangles.extend((face[0], face[i], face[i + 1]))
    require(positions and polygons and max(triangles) < len(positions) and min(triangles) >= 0, 'OBJ topology')
    roots = list(range(len(positions)))

    def root(i):
        while roots[i] != i:
            roots[i] = roots[roots[i]]
            i = roots[i]
        return i

    for face in polygons:
        for i in face[1:]:
            roots[root(i)] = root(face[0])
    groups = {}
    component = []
    for i in range(len(positions)):
        key = root(i)
        if key not in groups:
            groups[key] = len(groups)
        component.append(groups[key])
    return positions, triangles, component


def parse_mhclo(raw, count):
    metadata, refs, coefficients, offsets, mask = {}, [], [], [], set()
    mode = None
    for line in raw.decode().splitlines():
        fields = line.split()
        if not fields or fields[0].startswith('#'):
            continue
        key = fields[0]
        if key == 'verts':
            require(fields == ['verts', '0'], 'MHCLO first vertex')
            mode = 'mapping'
        elif key == 'delete_verts':
            mode = 'mask'
        elif key[0].isdigit():
            if mode == 'mapping':
                require(len(fields) in (1, 9), 'MHCLO mapping width')
                if len(fields) == 1:
                    ids, weights, shift = [int(key), 0, 0], [1., 0., 0.], [0., 0., 0.]
                else:
                    ids, weights, shift = list(map(int, fields[:3])), list(map(float, fields[3:6])), list(map(float, fields[6:9]))
                require(all(0 <= i < N for i in ids) and all(map(math.isfinite, weights + shift)), 'MHCLO mapping range')
                require(abs(sum(weights) - 1) <= 1.000001e-5, 'MHCLO barycentric sum')
                refs.append(ids)
                coefficients.append(weights)
                offsets.append(shift)
            else:
                require(mode == 'mask', 'MHCLO unexpected numeric row')
                i = 0
                while i < len(fields):
                    start = int(fields[i]); end = start
                    if i + 1 < len(fields) and fields[i + 1] == '-':
                        require(i + 2 < len(fields), 'MHCLO mask range')
                        end = int(fields[i + 2]); i += 2
                    require(0 <= start <= end < N, 'MHCLO mask identity')
                    mask.update(range(start, end + 1)); i += 1
        else:
            require(key in ('uuid', 'basemesh', 'name', 'obj_file', 'material', 'vertexboneweights_file', 'tag', 'x_scale', 'y_scale', 'z_scale', 'z_depth', 'max_pole'), 'Unsupported MHCLO transform/metadata: ' + key)
            metadata[key] = fields[1:]
    require(metadata.get('basemesh') == ['hm08'] and len(refs) == count, 'MHCLO source topology identity')
    scales = []
    for axis in 'xyz':
        fields = metadata[axis + '_scale']
        require(len(fields) == 3, 'MHCLO axis scale')
        a, b, denominator = int(fields[0]), int(fields[1]), float(fields[2])
        require(0 <= a < N and 0 <= b < N and math.isfinite(denominator) and denominator > 0, 'MHCLO axis scale range')
        scales.append([a, b, denominator])
    return metadata, refs, coefficients, offsets, sorted(mask), scales


def normalize_weights(source, count, bone_order):
    result = [defaultdict(float) for _ in range(count)]
    for name, entries in source['weights'].items():
        if not entries:
            continue  # Source custom files retain empty groups from older rigs.
        require(name in bone_order, 'unknown source bone ' + name)
        for i, weight in entries:
            require(isinstance(i, int) and 0 <= i < count and math.isfinite(weight) and weight >= 0, 'invalid source weight')
            if weight:
                result[i][bone_order[name]] += weight
    for row in result:
        total = sum(row.values())
        require(total > 0, 'unweighted source vertex')
        for bone in row:
            row[bone] /= total
    return result


def compile_assets(cache, rig_path, destination, download=False):
    lock = json.loads(LOCK.read_text())
    cache, destination = Path(cache), Path(destination)
    cache.mkdir(parents=True, exist_ok=True)
    rig_raw = Path(rig_path).read_bytes()
    verify(rig_raw, {**lock['body_rig'], 'path': 'rig.json'})
    rig = json.loads(rig_raw)
    bone_names = [bone['id'] for bone in rig['bones']]
    require(len(bone_names) == 163 and len(set(bone_names)) == 163, 'body bone identity')
    bone_order = {name: i for i, name in enumerate(bone_names)}
    weight_pin = lock['body_weights']; weight_path = cache / 'default_weights.mhw'
    if not weight_path.exists():
        require(download, 'missing helper weights')
        with urllib.request.urlopen(weight_pin['url'], timeout=45) as response:
            raw = response.read(weight_pin['bytes'] + 1)
        verify(raw, weight_pin); weight_path.write_bytes(raw)
    helper_weights = normalize_weights(json.loads(verify(weight_path.read_bytes(), weight_pin)), N, bone_order)
    require(sum(map(len, helper_weights)) == 57107 and max(map(len, helper_weights)) == 12, 'helper influence census')
    for i, expected in enumerate(rig['weights']):
        require(dict(expected) == dict(helper_weights[i]), 'normalized helper/body weight parity')

    requests = [(asset, pin) for asset in lock['assets'] for pin in asset['files']]
    with ThreadPoolExecutor(max_workers=2) as pool:
        sources = dict(zip([pin['name'] for _, pin in requests], pool.map(lambda pair: acquire_member(cache, lock['archives'][pair[0]['archive']], pair[1], download), requests)))
    payload = bytearray()

    def add(values, kind):
        while len(payload) % 4:
            payload.append(0)
        offset = len(payload); typed = array(kind, values)
        if sys.byteorder != 'little':
            typed.byteswap()
        payload.extend(typed.tobytes())
        return {'offset': offset, 'length': len(typed), 'type': {'H': 'uint16', 'f': 'float32'}[kind]}

    assets = []
    for asset in lock['assets']:
        source_files = {Path(pin['name']).name: sources[pin['name']] for pin in asset['files']}
        mhclo = source_files[asset['id'] + '.mhclo']
        marker = b'CC BY 4.0' if asset['license'] == 'CC-BY-4.0' else b'CC0'
        require(marker in mhclo[:900], 'explicit graphical rights notice')
        obj = next(raw for name, raw in source_files.items() if name.endswith('.obj'))
        require(marker in obj[:900], 'explicit mesh rights notice')
        positions, triangles, components = parse_obj(obj)
        count = len(positions)
        metadata, refs, coefficients, offsets, mask, scales = parse_mhclo(mhclo, count)
        if 'vertexboneweights_file' in metadata:
            weights = normalize_weights(json.loads(source_files[metadata['vertexboneweights_file'][0]]), count, bone_order)
            weight_method = 'NORMALIZED_CUSTOM_SOURCE_WEIGHTS_ALL_POSITIVE'
        else:
            mapped = {'weights': defaultdict(list)}
            for i, (indices, values) in enumerate(zip(refs, coefficients)):
                row = defaultdict(float)
                for ref, value in zip(indices, values):
                    for bone, weight in helper_weights[ref].items():
                        if value * weight > 0:
                            row[bone] += value * weight
                for bone, value in row.items():
                    mapped['weights'][bone_names[bone]].append([i, value])
            weights = normalize_weights(mapped, count, bone_order)
            weight_method = 'POSITIVE_BARYCENTRIC_HELPER_WEIGHT_TRANSFER_NO_THRESHOLD_OR_TRUNCATION'
        maximum = max(map(len, weights)); positive = sum(map(len, weights))
        require(maximum <= SLOTS, 'complete garment weights exceed renderer capacity')
        joints, skin_weights = [], []
        for row in weights:
            entries = sorted(row.items(), key=lambda item: (-item[1], item[0]))
            joints.extend([bone for bone, _ in entries] + [0] * (SLOTS - len(entries)))
            skin_weights.extend([weight for _, weight in entries] + [0.] * (SLOTS - len(entries)))
        component_receipts = []
        for component in range(max(components) + 1):
            ids = [i for i, value in enumerate(components) if value == component]
            component_receipts.append({'id': component, 'label': asset['component_labels'].get(str(component), 'component_' + str(component)), 'vertices': len(ids), 'source_bounds_dm': [[min(positions[i][k] for i in ids), max(positions[i][k] for i in ids)] for k in range(3)]})
        descriptors = {
            'references': add([v for row in refs for v in row], 'H'),
            'coefficients': add([v for row in coefficients for v in row], 'f'),
            'offsets': add([v for row in offsets for v in row], 'f'),
            'source_positions': add([v for row in positions for v in row], 'f'),
            'indices': add(triangles, 'H'), 'components': add(components, 'H'),
            'joints': add(joints, 'H'), 'weights': add(skin_weights, 'f'),
            'covered_body_vertices': add([i for i in mask if i < V], 'H')
        }
        assets.append({**{key: asset[key] for key in ('id', 'label', 'category', 'author', 'license', 'license_url', 'source_page', 'files')},
            'source_archive': lock['archives'][asset['archive']],
            'source_uuid': metadata['uuid'][0], 'source_name': ' '.join(metadata['name']),
            'vertex_count': count, 'triangle_count': len(triangles) // 3, 'components': component_receipts,
            'scales': scales, 'positive_influences': positive, 'maximum_influences': maximum,
            'weight_method': weight_method, 'negative_geometry_coefficients': sum(v < 0 for row in coefficients for v in row),
            'mask_source_count': len(mask), 'arrays': descriptors,
            'changes': 'Original vertex order and mapping preserved; quads triangulated as (0,1,2),(0,2,3); display materials replaced; body-relative fit and complete derived/custom skin weights supplied. Source textures are not bundled.'})
    header = {'schema': 'oneirifact.wardrobe-geometry/v1', 'release': lock['release'], 'body_rig': lock['body_rig'],
        'body_weight_source': weight_pin, 'source_coordinates': lock['source_coordinates'], 'bone_names': bone_names,
        'weight_slots': SLOTS, 'assets': assets, 'skin_motion': 'KINEMATIC_LINEAR_BLEND_SKINNING', 'cloth_physics': 'NOT_SIMULATED',
        'child_pattern_fit': 'NO_CHILD_AUTHORED_PATTERNS; SOURCE_GARMENTS_MAPPED_TO_SOURCE_YOUNGER_HELPERS',
        'texture_images': 'NOT_BUNDLED; PLAIN_DISPLAY_MATERIALS', 'payload_bytes': len(payload)}
    encoded = json.dumps(header, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
    header_size = (len(encoded) + 3) & ~3
    binary = b'OWR1' + struct.pack('<I', header_size) + encoded + b' ' * (header_size - len(encoded)) + payload
    identity = {'path': 'wardrobe-r260.bin', 'bytes': len(binary), 'sha256': hashlib.sha256(binary).hexdigest()}
    if lock['output']:
        require(identity == lock['output'], 'compiled wardrobe identity')
    receipt = {**header, 'geometry_schema': header['schema'], 'schema': 'oneirifact.wardrobe-compilation/v1', 'status': 'PASS_PINNED_SOURCE_COMPILATION',
        'asset': identity, 'source_lock_sha256': hashlib.sha256(LOCK.read_bytes()).hexdigest(), 'archives': lock['archives'],
        'helper_weight_census': {'vertices': N, 'positive_influences': 57107, 'maximum_influences': 12, 'normalized_visible_body_parity': 'EXACT_40156_INFLUENCES'}}
    destination.mkdir(parents=True, exist_ok=True)
    (destination / identity['path']).write_bytes(binary)
    (destination / 'wardrobe-r260.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'asset': identity, 'garments': [{k: a[k] for k in ('id', 'vertex_count', 'triangle_count', 'positive_influences', 'maximum_influences')} for a in assets]}))
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_cache'); parser.add_argument('rig_json'); parser.add_argument('output_dir')
    parser.add_argument('--download', action='store_true')
    arguments = parser.parse_args()
    compile_assets(arguments.source_cache, arguments.rig_json, arguments.output_dir, arguments.download)
