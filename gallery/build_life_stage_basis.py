"""Compile exact CC0 younger-age source targets into the R237 coordinate basis.

Only public, pinned graphical data are downloaded. The existing adult release is
not modified. No MakeHuman application code or private reference PDF is bundled.
"""
import argparse
from array import array
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
from pinned_http import open_pinned_url

LOCK = Path(__file__).with_name('life-stage-source-lock.json')
N = 19158
MACROS = ('maxmuscle-minweight', 'maxmuscle-averageweight', 'averagemuscle-minweight')


def require(value, message):
    if not value:
        raise ValueError(message)


def verify(raw, pin):
    require(len(raw) == pin['bytes'], 'source byte count: ' + pin['name'])
    require(hashlib.sha256(raw).hexdigest() == pin['sha256'], 'source SHA-256: ' + pin['name'])
    require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == pin['git_blob_sha1'], 'source Git blob: ' + pin['name'])
    require(b'CC0' in raw[:1200], 'source rights notice: ' + pin['name'])
    return raw


def decode_target(raw):
    import math
    result = [0.] * (N * 3)
    seen = set()
    for line in raw.decode('utf-8').splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        fields = line.split()
        require(len(fields) == 4, 'target row width')
        i = int(fields[0])
        require(0 <= i < N and i not in seen, 'target vertex identity')
        seen.add(i)
        x, y, z = map(float, fields[1:])
        require(all(map(math.isfinite, (x, y, z))), 'finite source displacement')
        result[i * 3:i * 3 + 3] = [x * .1, -z * .1, y * .1]
    require(seen, 'empty target')
    return result


def compile_basis(source_dir, output_dir, download=False):
    lock = json.loads(LOCK.read_text())
    source_dir, output_dir = Path(source_dir), Path(output_dir)
    source_dir.mkdir(parents=True, exist_ok=True)
    root = 'https://raw.githubusercontent.com/' + lock['source_repository'] + '/' + lock['source_revision'] + '/'

    def acquire(pin):
        path = source_dir / (pin['name'] + '.target')
        if not path.exists():
            require(download, 'missing source: ' + pin['name'])
            with open_pinned_url(root + pin['path'], timeout=45) as response:
                raw = response.read(pin['bytes'] + 1)
            verify(raw, pin)
            path.write_bytes(raw)
        return pin['name'], decode_target(verify(path.read_bytes(), pin))

    with ThreadPoolExecutor(max_workers=2) as pool:
        targets = dict(pool.map(acquire, lock['targets']))
    result = array('f')
    for sex in ('female', 'male'):
        for stage in ('baby', 'child'):
            anchors = [targets[name + '-' + sex + '-' + stage] for name in ('african', 'asian', 'caucasian')]
            result.extend((a + b + c) / 3 for a, b, c in zip(*anchors))
            for macro in MACROS:
                result.extend(targets['universal-' + sex + '-' + stage + '-' + macro])
    if sys.byteorder != 'little':
        result.byteswap()
    raw = result.tobytes()
    expected = lock['output']
    require(len(raw) == expected['bytes'], 'compiled byte count')
    require(hashlib.sha256(raw).hexdigest() == expected['sha256'], 'compiled identity')
    receipt = {
        'schema': 'oneirifact.life-stage-basis/v1',
        'status': 'PASS_PINNED_SOURCE_COMPILATION',
        'source_repository': lock['source_repository'],
        'source_revision': lock['source_revision'],
        'license': lock['license'],
        'license_url': lock['license_url'],
        'source_lock_sha256': hashlib.sha256(LOCK.read_bytes()).hexdigest(),
        'source_target_count': len(targets),
        'source_bytes': sum(pin['bytes'] for pin in lock['targets']),
        'target_pins': lock['targets'],
        'asset': expected,
        'base_compatibility': lock['base_compatibility'],
        'age_scope': lock['upstream_age_source'],
        'limits': [
            'Approximate exterior morphology only; no pediatric internal anatomy is generated.',
            'The source has baby and child targets, with young and old targets retained in the original adult release.',
            'Intermediate ages interpolate authored source targets; individual growth, puberty and clinical fit are unqualified.',
            'Regional adult design deltas are attenuated by the young-plus-old source contribution below age 25.',
            'Chronological age and functional capability are independent author inputs.'
        ]
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / expected['path']).write_bytes(raw)
    (output_dir / 'life-stage-basis.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_dir', type=Path)
    parser.add_argument('output_dir', type=Path)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    report = compile_basis(args.source_dir, args.output_dir, args.download)
    print(json.dumps({'status': report['status'], 'asset': report['asset'], 'source_target_count': report['source_target_count']}))
