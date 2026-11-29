"""Independent numerical witness using the pinned upstream mapping methods.

The application source is fetched to a test cache only, verified, and parsed by
AST. Only TMatrix.getMatrix and Proxy.getCoords execute, against the same source
data and complete helper coordinates as the browser. No upstream application
code is copied into the production bundle or this repository.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import types
import urllib.request
import numpy as np

REVISION = 'a8bc2d54ff0ac92e78ff71431b1023eda42bf482'
PIN = 'a83091c0677eb714b04f32e0be5e870241f135ecaf27ab935629319a6204a5ff'


def qualify(cache, helpers_path, descriptor_path, destination):
    cache, destination = Path(cache), Path(destination)
    path = cache / 'proxy.py'
    if not path.exists():
        url = f'https://raw.githubusercontent.com/makehumancommunity/makehuman/{REVISION}/makehuman/shared/proxy.py'
        with urllib.request.urlopen(url, timeout=45) as response:
            raw = response.read(39831)
        assert len(raw) == 39830 and hashlib.sha256(raw).hexdigest() == PIN, 'upstream mapping source identity'
        path.write_bytes(raw)
    raw = path.read_bytes()
    assert len(raw) == 39830 and hashlib.sha256(raw).hexdigest() == PIN, 'upstream mapping source identity'
    syntax = ast.parse(raw)
    functions = []
    for name, method in [('TMatrix', 'getMatrix'), ('Proxy', 'getCoords')]:
        cls = next(node for node in syntax.body if isinstance(node, ast.ClassDef) and node.name == name)
        functions.append(next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method))
    namespace = {'np': np, 'Unit3': np.identity(3, float)}
    exec(compile(ast.fix_missing_locations(ast.Module(body=functions, type_ignores=[])), str(path), 'exec'), namespace)
    descriptors = json.loads(Path(descriptor_path).read_text())
    helpers = np.fromfile(helpers_path, dtype='<f8').reshape((-1, 19158, 3))
    assert len(helpers) == len(descriptors['cases'])
    lock = json.loads((Path(__file__).parents[1] / 'gallery/wardrobe-source-lock.json').read_text())
    output, records = [], []
    for case, helper in zip(descriptors['cases'], helpers):
        for asset in lock['assets']:
            mhclo = cache / 'clothes' / asset['id'] / (asset['id'] + '.mhclo')
            pin = next(p for p in asset['files'] if p['name'].endswith('.mhclo'))
            text = mhclo.read_bytes()
            assert hashlib.sha256(text).hexdigest() == pin['sha256'], 'original MHCLO identity'
            refs, weights, offsets, scales = [], [], [], [None] * 3
            mapping = False
            for line in text.decode().splitlines():
                fields = line.split()
                if not fields or fields[0].startswith('#'):
                    continue
                if fields[0] in ('x_scale', 'y_scale', 'z_scale'):
                    scales['xyz'.index(fields[0][0])] = (int(fields[1]), int(fields[2]), float(fields[3]))
                elif fields[0] == 'verts':
                    mapping = True
                elif fields[0] == 'delete_verts':
                    mapping = False
                elif mapping and fields[0][0].isdigit():
                    if len(fields) == 1:
                        refs.append([int(fields[0]), 0, 0]); weights.append([1., 0., 0.]); offsets.append([0., 0., 0.])
                    else:
                        refs.append(list(map(int, fields[:3]))); weights.append(list(map(float, fields[3:6]))); offsets.append(list(map(float, fields[6:9])))
            # Original source uses MakeHuman decimetres; runtime helpers use m.
            human = types.SimpleNamespace(getRestposeCoordinates=lambda: helper * 10.)
            matrix = types.SimpleNamespace(scaleData=scales, shearData=None, lShearData=None, rShearData=None)
            matrix.getMatrix = types.MethodType(namespace['getMatrix'], matrix)
            proxy = types.SimpleNamespace(human=human, tmatrix=matrix, ref_vIdxs=np.asarray(refs, dtype=np.uint32), weights=np.asarray(weights, dtype=np.float32), offsets=np.asarray(offsets, dtype=np.float32))
            fitted = namespace['getCoords'](proxy) * .1
            assert np.isfinite(fitted).all()
            output.append(fitted.astype('<f8').ravel())
            records.append({'case': case, 'asset': asset['id'], 'vertices': len(fitted), 'start': sum(len(x) for x in output[:-1])})
    destination.parent.mkdir(parents=True, exist_ok=True)
    binary = np.concatenate(output).tobytes()
    destination.write_bytes(binary)
    result = {'schema': 'oneirifact.upstream-wardrobe-fit-witness/v1', 'source_revision': REVISION, 'mapping_source_sha256': PIN,
        'methods': ['TMatrix.getMatrix', 'Proxy.getCoords'], 'source_precision': 'MHCLO indices uint32; coefficients and offsets float32 as original; helper inputs float64',
        'records': records, 'output_sha256': hashlib.sha256(binary).hexdigest(), 'output_bytes': len(binary)}
    destination.with_suffix('.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'status': 'PASS_UPSTREAM_METHOD_EXECUTION', 'records': len(records), 'vertices': sum(r['vertices'] for r in records), 'sha256': result['output_sha256']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_cache'); parser.add_argument('helpers_bin'); parser.add_argument('cases_json'); parser.add_argument('output_bin')
    args = parser.parse_args()
    qualify(args.source_cache, args.helpers_bin, args.cases_json, args.output_bin)
