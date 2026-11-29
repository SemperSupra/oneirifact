"""Partition an original outfit mask by its source connected components.

The only admitted partial garment is male_casualsuit04 component 0 (T-shirt).
No vertex absent from the original source deletion mask can be added. Nearest
triangle ownership is evaluated on the exact pinned hm08 base/helper geometry,
then kept as source vertex identities across morphology. Ties are not hidden.
This is a bounded display-coverage derivation, not a collision/cloth solver.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import numpy as np

BODY_SHA = 'ac1337a70178720b4aa387c4d33d8239b9a3db7afa45474b6deb575e3a4ebdc4'
WARDROBE_SHA = '71859d2e40a22fa2d5e0692885d638f95a39cb4b7a22197039282c88d9525b9b'


def closest_squared(points, triangles):
    """Exact minimum of projected interior and all three clamped edges."""
    result = []
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    u, v = b - a, c - a
    normal = np.cross(u, v); normal2 = np.sum(normal * normal, axis=1)
    uu, vv, uv = np.sum(u * u, axis=1), np.sum(v * v, axis=1), np.sum(u * v, axis=1)
    determinant = uu * vv - uv * uv
    assert np.all(normal2 > 1e-20) and np.all(determinant > 1e-20)
    for start in range(0, len(points), 32):
        p = points[start:start + 32, None, :]
        q = p - a
        pu, pv = np.sum(q * u, axis=2), np.sum(q * v, axis=2)
        s, t = (pu * vv - pv * uv) / determinant, (pv * uu - pu * uv) / determinant
        plane = np.sum(q * normal, axis=2) ** 2 / normal2
        distance = np.where((s >= 0) & (t >= 0) & (s + t <= 1), plane, np.inf)
        for x, y in ((a, b), (b, c), (c, a)):
            edge = y - x
            factor = np.clip(np.sum((p - x) * edge, axis=2) / np.sum(edge * edge, axis=1), 0, 1)
            delta = p - (x + factor[:, :, None] * edge)
            distance = np.minimum(distance, np.sum(delta * delta, axis=2))
        result.extend(np.min(distance, axis=1).tolist())
    return np.asarray(result)


def derive(basis_path, wardrobe_path, output):
    basis_raw, wardrobe_raw = Path(basis_path).read_bytes(), Path(wardrobe_path).read_bytes()
    assert hashlib.sha256(basis_raw).hexdigest() == BODY_SHA
    assert hashlib.sha256(wardrobe_raw).hexdigest() == WARDROBE_SHA
    length = struct.unpack_from('<I', wardrobe_raw, 4)[0]
    header = json.loads(wardrobe_raw[8:8 + length]); payload = memoryview(wardrobe_raw)[8 + length:]
    asset = next(a for a in header['assets'] if a['id'] == 'male_casualsuit04')
    data = {key: np.frombuffer(payload, dtype='<u2' if desc['type'] == 'uint16' else '<f4', count=desc['length'], offset=desc['offset']) for key, desc in asset['arrays'].items()}
    raw = np.frombuffer(basis_raw, dtype='<f4', count=19158 * 3).astype(np.float64).reshape(-1, 3)
    helpers = raw[:, [0, 2, 1]].copy(); helpers[:, 2] *= -1
    refs = data['references'].reshape(-1, 3); weights = data['coefficients'].reshape(-1, 3)
    scale = np.asarray([abs(helpers[a, axis] - helpers[b, axis]) / (den * .1) for axis, (a, b, den) in enumerate(asset['scales'])])
    fitted = np.sum(helpers[refs] * weights[:, :, None], axis=1) + data['offsets'].reshape(-1, 3) * .1 * scale
    triangles = data['indices'].reshape(-1, 3); labels = data['components'][triangles[:, 0]]
    assert all(np.all(data['components'][triangle] == labels[i]) for i, triangle in enumerate(triangles))
    ids = data['covered_body_vertices']; points = helpers[ids]
    distances = np.stack([closest_squared(points, fitted[triangles[labels == component]]) for component in (0, 1)])
    selected = ids[distances[0] + 1e-10 < distances[1]].astype('<u2')
    assert len(selected) > 0 and len(selected) < len(ids) and set(selected).issubset(ids)
    ranges = []
    for value in selected.tolist():
        if ranges and value == ranges[-1][1] + 1:
            ranges[-1][1] = value
        else:
            ranges.append([value, value])
    record = {
        'schema': 'oneirifact.source-component-coverage/v1', 'source_asset_sha256': WARDROBE_SHA,
        'source_body_basis_sha256': BODY_SHA, 'source_body_basis': 'shared-design-r237-v1 base array; all hm08 helpers',
        'source_id': 'male_casualsuit04', 'source_component': 0, 'source_component_label': 'top',
        'original_source_mask_vertices': len(ids), 'original_source_mask_sha256': hashlib.sha256(ids.tobytes()).hexdigest(),
        'covered_vertices': len(selected), 'covered_vertex_ids_sha256': hashlib.sha256(selected.tobytes()).hexdigest(),
        'ranges': ranges, 'method': 'NEAREST_SOURCE_COMPONENT_TRIANGLE_PARTITION_OF_ORIGINAL_OUTFIT_MASK',
        'tie_squared_distance_tolerance_m2': 1e-10, 'source_mask_expanded': False,
        'baseline_covered_bounds_m': np.stack([helpers[selected].min(axis=0), helpers[selected].max(axis=0)]).tolist(),
        'baseline_garment_component_bounds_m': np.stack([fitted[data['components'] == 0].min(axis=0), fitted[data['components'] == 0].max(axis=0)]).tolist(),
        'face_rule': 'Hide only complete source quads whose four vertices are covered; preserve both triangles otherwise.',
        'qualification': 'REVIEWED_SOURCE_COMPONENT_DISPLAY_COVERAGE; NOT_COLLISION_OR_CLOTH_PHYSICS'
    }
    output = Path(output); output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('/* Generated by gallery/derive_wardrobe_component_coverage.py from pinned graphical data. */\n'
        'const freeze=value=>{if(value&&typeof value===\'object\'){for(const v of Object.values(value))freeze(v);Object.freeze(value);}return value;};\n'
        'export const TSHIRT_SOURCE_COVERAGE=freeze(' + json.dumps(record, sort_keys=True, separators=(',', ':')) + ');\n')
    print(json.dumps({key: value for key, value in record.items() if key != 'ranges'}, indent=2))
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('basis_bin'); parser.add_argument('wardrobe_bin'); parser.add_argument('output_js')
    args = parser.parse_args(); derive(args.basis_bin, args.wardrobe_bin, args.output_js)
