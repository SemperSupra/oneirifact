"""Build source-conserving canonical system views beside the frozen atlas pack.

Original data/catalog.json and every admitted asset remain byte-identical.
Multiple system memberships reuse the same source record; this does not add
anatomical structures or turn partial surfaces into complete organs.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
from anatomy_classification import records, record_digest, encode

ROOT = Path(__file__).resolve().parents[1]
LABELS = {'skin': 'Exterior / skin', 'skeletal': 'Skeleton', 'muscular': 'Muscles',
          'connective': 'Connective tissue', 'vascular': 'Blood vessels', 'neural': 'Nervous system',
          'lymphatic': 'Lymphatic system', 'reproductive': 'Reproductive anatomy',
          'respiratory': 'Respiratory system', 'digestive': 'Digestive system', 'urinary': 'Urinary system',
          'endocrine': 'Endocrine system', 'sensory': 'Sensory organs', 'cardiac': 'Heart', 'other': 'Other / unclassified'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + '\n')


def refine(data, taxonomy_path=None):
    data = Path(data)
    taxonomy_path = Path(taxonomy_path or ROOT / 'site/human/anatomy-taxonomy.json')
    taxonomy_raw = taxonomy_path.read_bytes()
    taxonomy = json.loads(taxonomy_raw)
    require(taxonomy['schema'] == 'oneirifact.anatomy-taxonomy/v1', 'taxonomy schema')
    raw_catalog = (data / 'catalog.json').read_bytes()
    catalog = json.loads(raw_catalog)
    require(catalog['schema'] == 'oneirifact.reference-viewer/v1', 'reference catalog schema')
    report = {'schema': 'oneirifact.anatomy-canonical-views/v1',
              'taxonomy_sha256': hashlib.sha256(taxonomy_raw).hexdigest(),
              'taxonomy_revision': taxonomy['revision'],
              'source_catalog_sha256': hashlib.sha256(raw_catalog).hexdigest(),
              'original_assets': 'UNCHANGED', 'datasets': {},
              'geometry_status': 'SOURCE_RECORDS_PRESERVED',
              'anatomical_completeness': 'NOT_ESTABLISHED', 'tissue_mechanics': 'NOT_SIMULATED'}
    for dataset in catalog['datasets']:
        sex = dataset['id']
        if sex not in ('male', 'female'):
            continue
        rule = taxonomy['datasets'][sex]
        inventory_path = data / Path(dataset['inventory']).name
        raw_inventory = inventory_path.read_bytes()
        require(hashlib.sha256(raw_inventory).hexdigest() == rule['inventory_sha256'], 'inventory identity changed')
        inventory = json.loads(raw_inventory)
        require(len(inventory) == rule['source_nodes'], 'source census changed')
        rows = {r['id']: r for r in inventory}
        require(len(rows) == len(inventory), 'duplicate source identity')
        excluded = set(rule['excluded_from_adult_motion'])
        source_records, source_asset, original_categories = {}, {}, {}
        source_files = {}
        for layer in dataset['layers']:
            if layer['id'].endswith('-pregnancy-reference'):
                continue
            category = layer['id'].removeprefix(sex + '-')
            raw = (data / Path(layer['file']).name).read_bytes()
            require(hashlib.sha256(raw).hexdigest() == layer['sha256'] and len(raw) == layer['bytes'], 'source GLB identity changed')
            asset, part_records = records(raw)
            source_asset[category] = asset
            source_files[category] = (layer, raw, tuple(part_records))
            for name, part in part_records.items():
                require(name not in source_records and name in rows and name not in excluded, 'source membership changed')
                require(rows[name]['category'] == category, 'source category mismatch')
                source_records[name] = part
                original_categories[name] = category
        require(set(source_records) == set(rows) - excluded, 'incomplete source record intake')
        groups = {system: {} for system in taxonomy['systems']}
        canonical_rows, transfers = [], []
        for row in inventory:
            result = copy.deepcopy(row)
            name = row['id']
            if name in excluded:
                canonical_rows.append(result)
                continue
            correction = rule['corrections'].get(name)
            primary, secondary = row['category'], []
            if correction:
                require(correction['source_category'] == row['category'] and correction['source_names'] == row['names'], 'exact taxonomy source identity mismatch')
                primary = correction['primary_system']
                secondary = correction['secondary_systems']
                transfers.append({'id': name, 'from': row['category'], 'primary': primary, 'secondary': secondary,
                                  'reason': correction['reason']})
                result['representation_note'] = correction.get('representation_note', '')
            memberships = list(dict.fromkeys([primary] + secondary))
            require(all(m in groups for m in memberships), 'unknown canonical system')
            result.update(category=primary, layer=sex + '-' + primary,
                          source_display_category=row['category'], memberships=memberships,
                          classification_revision=taxonomy['revision'])
            canonical_rows.append(result)
            for membership in memberships:
                groups[membership][name] = source_records[name]
        layers, layer_reports = [], []
        for system, group in groups.items():
            if not group:
                continue
            original = source_files.get(system)
            if original and tuple(group) == original[2]:
                layer = copy.deepcopy(original[0])
                raw = original[1]
            else:
                asset = source_asset[original_categories[next(iter(group))]]
                raw = encode(asset, group)
                file = 'canonical-' + sex + '-' + system + '.glb'
                (data / file).write_bytes(raw)
                layer = {'id': sex + '-' + system, 'label': LABELS[system], 'file': 'data/' + file,
                         'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                         'source_triangles': sum(rows[n]['triangles'] for n in group),
                         'display_triangles': sum(p['accessors']['indices']['accessor']['count'] // 3 for r in group.values() for p in r['primitives']),
                         'nodes': len(group), 'fidelity': 'Canonical source-conserving display view'}
            replay = records(raw)[1]
            require(set(replay) == set(group), 'canonical membership loss or duplicate')
            require(all(record_digest(replay[n]) == record_digest(source_records[n]) for n in group), 'canonical view changed geometry/transform/material')
            layer['canonical_system'] = system
            layer['membership_scope'] = 'Primary and explicit secondary memberships; shared structures are counted once in the source inventory.'
            layers.append(layer)
            layer_reports.append({'system': system, 'source_ids': list(group), 'source_records_preserved': True,
                                  'sha256': layer['sha256'], 'nodes': len(group)})
        layers.extend(copy.deepcopy(l) for l in dataset['layers'] if l['id'].endswith('-pregnancy-reference'))
        dataset['layers'] = layers
        inventory_file = 'canonical-' + sex + '-inventory.json'
        write_json(data / inventory_file, canonical_rows)
        dataset['original_inventory'] = dataset['inventory']
        dataset['inventory'] = 'data/' + inventory_file
        dataset['coverage_status'] = rule['coverage_status']
        dataset['coverage_notes'] = rule['coverage_notes']
        report['datasets'][sex] = {'source_nodes': len(rows), 'adult_source_nodes': len(source_records),
                                   'unique_source_ids_preserved': sorted(source_records), 'transfers': transfers,
                                   'system_views': layer_reports, 'excluded_separate_reference': sorted(excluded)}
    catalog['canonical_classification'] = {'revision': taxonomy['revision'],
                                          'rules': '../human/anatomy-taxonomy.json', 'receipt': 'data/canonical-report.json',
                                          'scope': 'Source ID membership correction. Original geometry and raw release assets are preserved.'}
    write_json(data / 'canonical-catalog.json', catalog)
    write_json(data / 'canonical-report.json', report)
    require((data / 'catalog.json').read_bytes() == raw_catalog, 'raw catalog changed')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('--taxonomy', type=Path)
    args = parser.parse_args()
    report = refine(args.data, args.taxonomy)
    print('ANATOMY_CANONICAL_VIEWS_PASS', json.dumps({sex: {'source_nodes': d['source_nodes'], 'systems': len(d['system_views'])} for sex, d in report['datasets'].items()}))
