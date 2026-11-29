"""Recover pinned original garment layers and complete helper deletion masks.

The geometry binary stays byte-identical. All admitted source garments consist
of quads, whose original pairing is checked against the binary. A selected
T-shirt component uses the same bounded nearest-source-component partition as
the visible body mask, extended to the original helper vertex identities.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import numpy as np
from build_wardrobe_assets import LOCK, parse_mhclo, parse_obj, verify, require
from derive_wardrobe_component_coverage import BODY_SHA, WARDROBE_SHA, closest_squared

REVISION = 'a8bc2d54ff0ac92e78ff71431b1023eda42bf482'
METHODS = [
    {'path': 'makehuman/shared/proxy.py', 'bytes': 39830, 'sha256': 'a83091c0677eb714b04f32e0be5e870241f135ecaf27ab935629319a6204a5ff', 'method': 'transferVertexMaskToProxy'},
    {'path': 'makehuman/plugins/3_libraries_clothes_chooser.py', 'bytes': 8220, 'sha256': '9abb82b06b47a2acdf4aa71c38b8fe887eb792b9666bde35e3a3195049b6d2d8', 'method': 'getClothesByRenderOrder; updateFaceMasks'},
    {'path': 'makehuman/core/guicommon.py', 'bytes': 25723, 'sha256': '49fe8207c3b360e54826e2ca8106cec663e525aa6b73308fe0a77af45e9b036e', 'method': 'changeVertexMask'},
    {'path': 'makehuman/core/module3d.py', 'bytes': 46446, 'sha256': '37ec490fa8380d60b3f4997451d9c90f0405e52582b665143417309088d89a60', 'method': 'getFaceMaskForVertices'}
]


def ranges(ids):
    result = []
    for value in ids:
        value = int(value)
        if result and result[-1][1] + 1 == value:
            result[-1][1] = value
        else:
            result.append([value, value])
    return result


def mask_record(ids):
    return {'delete_vertex_ranges': ranges(ids), 'delete_vertex_count': len(ids),
            'delete_vertex_ids_sha256': hashlib.sha256(np.asarray(ids, dtype='<u2').tobytes()).hexdigest()}


def compile_metadata(cache, wardrobe_bin, basis_bin, output, check=False):
    cache = Path(cache)
    binary = Path(wardrobe_bin).read_bytes()
    require(hashlib.sha256(binary).hexdigest() == WARDROBE_SHA, 'pinned wardrobe geometry')
    header_length = struct.unpack_from('<I', binary, 4)[0]
    header = json.loads(binary[8:8 + header_length]); payload = 8 + header_length
    basis = Path(basis_bin).read_bytes()
    require(hashlib.sha256(basis).hexdigest() == BODY_SHA, 'pinned source body basis')
    raw = np.frombuffer(basis, dtype='<f4', count=19158 * 3).astype(np.float64).reshape(-1, 3)
    helpers = raw[:, [0, 2, 1]].copy(); helpers[:, 2] *= -1
    lock = json.loads(LOCK.read_text()); assets = {}
    for pin in lock['assets']:
        source = next(a for a in header['assets'] if a['id'] == pin['id'])
        files = {Path(p['name']).suffix: (verify((cache / p['name']).read_bytes(), p), p) for p in pin['files']}
        obj, obj_pin = files['.obj']; mhclo, mhclo_pin = files['.mhclo']
        positions, triangles, components = parse_obj(obj)
        metadata, refs, weights, offsets, full_mask, scales = parse_mhclo(mhclo, len(positions))
        faces = [[int(v.split('/')[0]) - 1 for v in line.split()[1:]] for line in obj.decode().splitlines() if line.startswith('f ')]
        require(all(len(face) == 4 for face in faces), 'exact source quad topology')
        require(np.array_equal(np.asarray(triangles).reshape(-1, 6)[:, [0, 1, 2, 5]], faces), 'source triangulation identity')
        arrays = {key: np.frombuffer(binary, dtype='<u2' if d['type'] == 'uint16' else '<f4', count=d['length'], offset=payload + d['offset']) for key, d in source['arrays'].items()}
        require(np.array_equal(arrays['indices'], triangles), 'binary/source triangle identity')
        require(np.array_equal(arrays['components'], components), 'binary/source component identity')
        require(np.array_equal(arrays['covered_body_vertices'], [v for v in full_mask if v < 13380]), 'binary/source visible coverage identity')
        record = {'source_uuid': metadata['uuid'][0], 'z_depth': int(metadata['z_depth'][0]),
                  'mhclo_sha256': mhclo_pin['sha256'], 'obj_sha256': obj_pin['sha256'],
                  'source_quad_count': len(faces), 'source_vertex_count': len(positions),
                  'face_rule': 'ALL_FOUR_SOURCE_QUAD_VERTICES', **mask_record(full_mask)}
        if pin['id'] == 'male_casualsuit04':
            refs = arrays['references'].reshape(-1, 3); coefficients = arrays['coefficients'].reshape(-1, 3)
            scale = np.asarray([abs(helpers[a, axis] - helpers[b, axis]) / (den * .1) for axis, (a, b, den) in enumerate(scales)])
            fitted = np.sum(helpers[refs] * coefficients[:, :, None], axis=1) + arrays['offsets'].reshape(-1, 3) * .1 * scale
            triangles = arrays['indices'].reshape(-1, 3); labels = arrays['components'][triangles[:, 0]]
            ids = np.asarray(full_mask, dtype='<u2')
            distances = np.stack([closest_squared(helpers[ids], fitted[triangles[labels == component]]) for component in (0, 1)])
            selected = ids[distances[0] + 1e-10 < distances[1]]
            visible = selected[selected < 13380]
            require(len(visible) == 1354 and hashlib.sha256(visible.tobytes()).hexdigest() == '79249f93a121723ca4a39e5c14e3101aaec9fd83701af28e8ab5978996f90a5a', 'unchanged reviewed T-shirt body coverage')
            record['component_masks'] = {'0': {**mask_record(selected), 'source_component_label': 'top',
                'method': 'NEAREST_SOURCE_COMPONENT_TRIANGLE_PARTITION_OF_ORIGINAL_OUTFIT_MASK',
                'body_basis_sha256': BODY_SHA, 'tie_squared_distance_tolerance_m2': 1e-10,
                'source_mask_expanded': False, 'visible_body_vertex_count': len(visible)}}
        assets[pin['id']] = record
    result = {'schema': 'oneirifact.source-garment-surface-metadata/v1', 'asset_sha256': WARDROBE_SHA,
              'source_revision': REVISION, 'source_methods': METHODS,
              'layer_order': 'DESCENDING_SOURCE_Z_DEPTH_THEN_SOURCE_UUID',
              'vertex_rule': 'EXACT_SINGLE_REFERENCE_OR_AT_LEAST_TWO_OF_THREE_COVERED_REFERENCES',
              'face_rule': 'HIDE_BOTH_TRIANGLES_ONLY_WHEN_ALL_FOUR_ORIGINAL_QUAD_VERTICES_ARE_COVERED',
              'assets': assets}
    encoded = ('/* Generated by gallery/build_wardrobe_surface_metadata.py from pinned graphical data. */\n'
               'const freeze=value=>{if(value&&typeof value===\'object\'){for(const v of Object.values(value))freeze(v);Object.freeze(value);}return value;};\n'
               'export const WARDROBE_SURFACE_SOURCES=freeze(' + json.dumps(result, sort_keys=True, separators=(',', ':')) + ');\n')
    output = Path(output)
    if check:
        require(output.read_text() == encoded, 'source surface metadata reproduction')
    else:
        output.parent.mkdir(parents=True, exist_ok=True); output.write_text(encoded)
    print(json.dumps({'status': 'PASS_PINNED_SURFACE_METADATA', 'module_bytes': len(encoded.encode()),
                      'module_sha256': hashlib.sha256(encoded.encode()).hexdigest(),
                      'assets': {key: {k: value[k] for k in ('z_depth', 'source_quad_count', 'delete_vertex_count')} for key, value in assets.items()},
                      'component_mask': {k: v for k, v in assets['male_casualsuit04']['component_masks']['0'].items() if k != 'delete_vertex_ranges'}}, indent=2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_cache'); parser.add_argument('wardrobe_bin'); parser.add_argument('basis_bin'); parser.add_argument('output_js')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(); compile_metadata(args.source_cache, args.wardrobe_bin, args.basis_bin, args.output_js, args.check)
