"""Bounded, hash-pinned review of every animation in restored motion catalogs.

Surface findings are observations, not contact acceptance. Original assets and
catalogs are read only. Every completed package retains full witnesses and an
independent complete-weight replay comparison. Failed executions remain failures.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
FRACTIONS = [0, .125, .25, .375, .5, .625, .75, .875, 1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args):
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    version = subprocess.check_output([args.blender, '--version'], text=True).splitlines()[0]
    records = []
    for catalog in sorted(args.site.glob('motion/data/*/catalog.json')):
        document = json.loads(catalog.read_text())
        for package in document['packages']:
            asset = package['assets']['model']
            model = catalog.parent / asset['path']
            assert model.stat().st_size == asset['bytes'] and digest(model) == asset['sha256']
            records.append((catalog, package, model))
    assert records and len({p['id'] for _, p, _ in records}) == len(records)
    report = {'schema': 'oneirifact.motion-catalog-surface-review/v1', 'status': 'RUNNING',
              'runtime': version, 'fractions': FRACTIONS, 'packages_expected': len(records),
              'clips_expected': sum(len(p['clips']) for _, p, _ in records),
              'audit_source_sha256': digest(ROOT / 'experiments/r260/contact_audit.py'),
              'scope': 'Original exterior surfaces and supplied rigid props; complete source weights. Separate from revised morphology, garments and organs.',
              'limits': ['Nine sampled instants per clip do not establish continuous-time separation.',
                         'Transverse crossing counts are triangle-pair observations, not depth, force or number of physical contact events.',
                         'Coplanar overlap, containment, neighboring-edge foldover, grip and contact dynamics remain unqualified.'],
              'packages': [], 'failures': []}

    def one(record):
        catalog, package, model = record
        folder = out / package['id']
        folder.mkdir(exist_ok=True)
        command = [args.blender, '-b', '--factory-startup', '-t', '1', '--python-exit-code', '1',
                   '-P', str(ROOT / 'experiments/r260/contact_audit.py'), '--', '--model', str(model),
                   '--output', str(folder / 'surface-crossing.json'), '--include-rigid-props',
                   '--witness-limit', '3', '--dump-replay', str(folder / 'replay'), '--fractions', *map(str, FRACTIONS)]
        with (folder / 'audit.log').open('w') as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=1200)
        with (folder / 'independent.log').open('w') as log:
            subprocess.run(['node', str(ROOT / 'tests/r260_contact_replay_independent.mjs'), str(model),
                            str(folder / 'replay'), str(folder / 'independent-replay.json')],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
        data = json.loads((folder / 'surface-crossing.json').read_text())
        names = {c['animation_name'] for c in package['clips']}
        assert {s['clip'] for s in data['samples']} == names
        assert len(data['samples']) == len(names) * len(FRACTIONS)
        clips = []
        for clip in package['clips']:
            samples = [s for s in data['samples'] if s['clip'] == clip['animation_name']]
            rows = []
            for s in samples:
                counts = {kind: sum(p['counts'].get('TRANSVERSE_INTERIOR_CROSSING', 0) for p in s['pairs'] if p['kind'] == kind)
                          for kind in ['SELF', 'INTER_PARTICIPANT', 'BODY_OBJECT']}
                counts['SELF_NEW_SINCE_REST'] = sum(p.get('source_rest_comparison', {}).get('absent_from_source_rest_crossing_pairs', 0) for p in s['pairs'] if p['kind'] == 'SELF')
                rows.append({'time_s': s['time_s'], **counts})
            clips.append({'id': clip['id'], 'animation': clip['animation_name'], 'samples': rows,
                          'status': 'CROSSINGS_OBSERVED' if any(sum(r[k] for k in ['SELF','INTER_PARTICIPANT','BODY_OBJECT']) for r in rows) else 'NO_TRANSVERSE_CROSSINGS_AT_SAMPLES; CONTACT_HELD'})
        return {'id': package['id'], 'model_sha256': data['model_sha256'], 'catalog_sha256': digest(catalog),
                'audit_sha256': digest(folder / 'surface-crossing.json'),
                'independent_replay_sha256': digest(folder / 'independent-replay.json'),
                'source_rest_self': [{'actor': b['actors'][0], 'pairs': b['counts'].get('TRANSVERSE_INTERIOR_CROSSING', 0)} for b in data['source_rest_self_baselines']],
                'summary': data['summary'], 'clips': clips}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(one, r): r[1]['id'] for r in records}
        for future in as_completed(futures):
            name = futures[future]
            try:
                row = future.result()
                report['packages'].append(row)
                print(json.dumps({'package': name, 'status': 'REVIEWED', 'summary': row['summary']}), flush=True)
            except Exception as error:
                report['failures'].append({'id': name, 'error': str(error)})
                print(json.dumps({'package': name, 'status': 'EXECUTION_FAILED', 'error': str(error)}), flush=True)
            report['packages'].sort(key=lambda r: r['id'])
            (out / 'catalog-surface-review.json').write_text(json.dumps(report, indent=2) + '\n')
    report['status'] = 'COMPLETE_SAMPLED_REVIEW; CONTACT_HELD' if not report['failures'] else 'INCOMPLETE_EXECUTION_FAILURES'
    (out / 'catalog-surface-review.json').write_text(json.dumps(report, indent=2) + '\n')
    if report['failures']:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--blender', default='blender')
    parser.add_argument('--workers', type=int, choices=[1, 2, 3], default=3)
    run(parser.parse_args())
