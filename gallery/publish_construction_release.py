"""Publish the already-qualified public pack once; never replace release bytes."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from restore_construction_release import acquire, digest, read_lock, ROOT

def main(archive):
    lock = read_lock(ROOT / 'gallery/construction-release-lock.json')
    if archive.stat().st_size != lock['bytes'] or digest(archive.read_bytes()) != lock['sha256']:
        raise ValueError('Qualified construction pack digest mismatch')
    source = os.environ['GITHUB_SHA']
    if os.environ.get('GITHUB_REPOSITORY') != lock['repository'] or os.environ.get('GITHUB_REF') != 'refs/heads/main':
        raise ValueError('Release publication is restricted to this public main branch')
    current = subprocess.check_output(['gh', 'api', 'repos/' + lock['repository'] + '/git/ref/heads/main', '--jq', '.object.sha'], text=True).strip()
    if current != source:
        raise ValueError('Superseded public source cannot publish a release')
    probe = subprocess.run(['gh', 'api', 'repos/' + lock['repository'] + '/releases/tags/' + lock['tag']], capture_output=True, text=True)
    with tempfile.TemporaryDirectory(prefix='construction-publish-') as temp:
        work = Path(temp)
        if probe.returncode == 0:
            release = json.loads(probe.stdout)
            if release.get('draft') or not any(a['name'] == lock['asset'] for a in release.get('assets', [])):
                raise ValueError('Existing release is incomplete; review required, no overwrite attempted')
        else:
            if '404' not in probe.stderr:
                raise RuntimeError('Could not establish release absence')
            notes = work / 'notes.txt'
            notes.write_text('Immutable browser asset pack for the construction research workbench.\n\nThree original public source-compiled model sets, editable canonical component definitions, pinned scenes and complete public receipts. Physical fit and structural strength are not qualified.\n\nSHA256: ' + lock['sha256'] + '\n')
            subprocess.run(['gh', 'release', 'create', lock['tag'], str(archive), '--repo', lock['repository'], '--target', source, '--title', 'Construction workbench assets v1', '--notes-file', str(notes), '--latest=false'], check=True, timeout=120)
        downloaded = work / lock['asset']
        acquire(downloaded, lock, False)
        if digest(downloaded.read_bytes()) != lock['sha256']:
            raise ValueError('Published asset did not match qualified bytes')
    print('CONSTRUCTION_IMMUTABLE_RELEASE_PASS', lock['tag'], lock['sha256'])

if __name__ == '__main__':
    p = argparse.ArgumentParser();p.add_argument('archive', type=Path);main(p.parse_args().archive)
