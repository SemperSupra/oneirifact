"""Restore the hash-pinned construction pack, with a bounded first-run bootstrap.

The bootstrap reads only the three already-qualified public Actions artifacts.
It is unnecessary after the immutable release exists. It never publishes.
"""
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from build_construction_pack import build

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 20000000
PRODUCERS = {'brick_bridge': 15268789775, 'log_cabin': 15268984030, 'rod_hub_frame': 15269163601}
NAME = re.compile(r'[-a-z0-9_]+\.(?:json|glb|png)\Z')

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def read_lock(path):
    lock = json.loads(path.read_bytes())
    require(lock['schema'] == 'oneirifact.construction-browser-release/v1' and lock['repository'] == 'SemperSupra/oneirifact', 'Release scope')
    require(lock['tag'] == 'construction-workbench-assets-v1' and lock['asset'] == lock['tag'] + '.zip', 'Release identity')
    require(re.fullmatch('[a-f0-9]{64}', lock['sha256']) and 0 < lock['bytes'] <= MAX_BYTES and 0 < lock['unpacked_bytes'] <= MAX_BYTES, 'Release budgets')
    return lock

def restore(archive, lock, destination):
    require(not destination.exists(), 'Construction destination already exists')
    require(archive.stat().st_size == lock['bytes'] and digest(archive.read_bytes()) == lock['sha256'], 'Construction archive digest mismatch')
    files = {}
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries) == lock['files'] and len({i.filename for i in entries}) == len(entries), 'Archive inventory or duplicate entry')
        require(sum(i.file_size for i in entries) == lock['unpacked_bytes'], 'Archive expansion budget')
        for item in entries:
            require(NAME.fullmatch(item.filename) and not item.is_dir() and item.file_size <= MAX_BYTES and (item.external_attr >> 16) & 0o170000 in (0, 0o100000), 'Unsafe archive member')
            files[item.filename] = z.read(item)
    require('catalog.json' in files and digest(files['catalog.json']) == lock['catalog_sha256'], 'Catalog digest mismatch')
    catalog = json.loads(files['catalog.json'])
    require(catalog['schema'] == 'oneirifact.construction-browser-catalog/v1' and {r['id'] for r in catalog['recipes']} == set(PRODUCERS) and len(catalog['recipes']) == 3, 'Catalog identity')
    require(set(catalog['files']) == set(files) - {'catalog.json'}, 'Catalog inventory mismatch')
    for name, entry in catalog['files'].items():
        require(len(files[name]) == entry['bytes'] and digest(files[name]) == entry['sha256'], 'Member digest mismatch')
    destination.mkdir(parents=True)
    for name, raw in files.items():
        (destination / name).write_bytes(raw)
    print('CONSTRUCTION_DURABLE_RESTORE_PASS', len(files), lock['sha256'])

def acquire(archive, lock, bootstrap):
    url = 'https://github.com/' + lock['repository'] + '/releases/download/' + lock['tag'] + '/' + lock['asset']
    downloaded = subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location', '--proto', '=https', '--proto-redir', '=https', '--tlsv1.2', '--connect-timeout', '12', '--max-time', '120', '--max-filesize', str(MAX_BYTES), '--write-out', '%{http_code}', '--output', str(archive), url], capture_output=True, text=True, timeout=130)
    if downloaded.returncode == 0:
        return
    if downloaded.stdout.strip() != '404' or not bootstrap:
        raise RuntimeError('Pinned construction release unavailable; no permitted fallback for this response')
    print('CONSTRUCTION_BOOTSTRAP', 'Exact public producer run 46159963454; immutable release not yet present')
    with tempfile.TemporaryDirectory(prefix='construction-bootstrap-') as temp:
        work = Path(temp)
        for case, identity in PRODUCERS.items():
            with (work / (case + '.zip')).open('wb') as stream:
                subprocess.run(['gh', 'api', 'repos/SemperSupra/oneirifact/actions/artifacts/' + str(identity) + '/zip'], stdout=stream, check=True, timeout=120)
        generated_lock = work / 'lock.json'
        build(work, ROOT / 'gallery/construction-sources/fixtures', work / 'pack', archive, generated_lock)
        require(json.loads(generated_lock.read_bytes()) == lock, 'Rebuilt pack differs from the committed release lock')

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--lock', type=Path, default=ROOT / 'gallery/construction-release-lock.json')
    p.add_argument('--source', type=Path)
    p.add_argument('--archive', type=Path)
    p.add_argument('--dest', type=Path, default=ROOT / 'site/construction/data')
    p.add_argument('--bootstrap', action='store_true')
    a = p.parse_args()
    pinned = read_lock(a.lock)
    with tempfile.TemporaryDirectory(prefix='construction-release-') as temp:
        archive = a.source or a.archive or Path(temp) / pinned['asset']
        if a.source is None:
            archive.parent.mkdir(parents=True, exist_ok=True)
            acquire(archive, pinned, a.bootstrap)
        restore(archive, pinned, a.dest)
