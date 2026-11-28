"""Independent exact-source taxonomy critic, optional derivative geometry replay.

Reads the actual pinned corpus. It does not import a taxonomy migration, browser
binding generator or registration routine. A classification PASS establishes
source identity and display membership only, never anatomy completeness.
"""
from __future__ import annotations
import argparse
import collections
import copy
import hashlib
import json
import struct
from pathlib import Path
from verify_anatomy_classification import decode, encode_doc, snapshot

SYSTEMS = {'skin', 'skeletal', 'muscular', 'connective', 'vascular', 'neural',
           'lymphatic', 'reproductive', 'respiratory', 'digestive', 'urinary',
           'endocrine', 'sensory', 'cardiac', 'other'}
CRITICAL_MALE = {
    'FJ2561': ('other', 'lymphatic', 'spleen'),
    'FJ3150': ('other', 'lymphatic', 'left lobe of thymus'),
    'FJ3151': ('other', 'lymphatic', 'right lobe of thymus'),
    'FJ1305': ('other', 'sensory', 'left lens'),
    'FJ1356': ('other', 'sensory', 'right lens'),
    'FJ1331': ('other', 'sensory', 'left vitreous body'),
    'FJ1382': ('other', 'sensory', 'right vitreous body'),
    'FJ1471': ('sensory', 'connective', 'flexor retinaculum of right wrist'),
    'FJ1471M': ('sensory', 'connective', 'flexor retinaculum of left wrist'),
}
CRITICAL_FEMALE_PREFIXES = {
    'hra_0282_', 'hra_0283_', 'hra_0284_', 'hra_0285_', 'hra_0286_', 'hra_0287_',
    'hra_0288_', 'hra_0289_', 'hra_0396_', 'hra_0397_', 'hra_0413_', 'hra_0414_',
    'hra_0415_', 'hra_0416_', 'hra_0417_', 'hra_0418_', 'hra_0419_', 'hra_0420_',
    'hra_0658_', 'hra_0851_', 'hra_0852_', 'hra_0853_', 'hra_0856_', 'hra_0864_',
    'hra_0900_', 'hra_0901_', 'hra_0902_', 'hra_0903_', 'hra_0931_',
}
PINEAL = ['hra_0182_Allen_pineal_body_L', 'hra_0183_Allen_pineal_body_R']


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source_inventory(data, rules):
    catalog_raw = (data / 'catalog.json').read_bytes()
    require(sha(catalog_raw) == rules['source_catalog_sha256'], 'source catalog identity')
    catalog = json.loads(catalog_raw)
    result = {}
    for sex in ('male', 'female'):
        raw = (data / (sex + '-inventory.json')).read_bytes()
        rule = rules['datasets'][sex]
        require(sha(raw) == rule['inventory_sha256'], 'source inventory identity ' + sex)
        rows = json.loads(raw)
        require(len(rows) == rule['source_nodes'], 'source count ' + sex)
        require(len({r['id'] for r in rows}) == len(rows), 'duplicate source ID ' + sex)
        result[sex] = rows
    return catalog, result


def verify_rules(rules, inventories):
    require(rules['schema'] == 'oneirifact.anatomy-taxonomy/v1' and rules['version'] == 1,
            'taxonomy schema/version')
    require(set(rules['systems']) == SYSTEMS and len(rules['systems']) == len(SYSTEMS),
            'canonical system inventory')
    require(rules['capabilities']['anatomical_completeness'] == 'NOT_ESTABLISHED' and
            rules['capabilities']['organ_parametric_morphology'] == 'NOT_QUALIFIED' and
            rules['capabilities']['pose_dependent_soft_tissue_mechanics'] == 'NOT_IMPLEMENTED',
            'unsupported anatomical/physiological promotion')
    report = {}
    for sex in ('male', 'female'):
        rows = inventories[sex]
        by_id = {r['id']: r for r in rows}
        rule = rules['datasets'][sex]
        require(set(rule['corrections']) <= set(by_id), 'unknown correction source ID')
        require(rule['coverage_status'] == 'PARTIAL_SOURCE_REFERENCE', 'completeness promoted')
        require(collections.Counter(r['category'] for r in rows) == rule['source_category_counts'],
                'raw category census')
        excluded = [r['id'] for r in rows if r['category'] == 'pregnancy_reference']
        require(rule['excluded_from_adult_motion'] == excluded and
                rule['adult_motion_source_nodes'] == len(rows) - len(excluded),
                'pregnancy/adult source separation')
        primary = collections.Counter()
        memberships = collections.Counter()
        changes = 0
        for row in rows:
            correction = rule['corrections'].get(row['id'])
            if correction is None:
                primary[row['category']] += 1
                memberships[row['category']] += 1
                continue
            require(set(correction) <= {'source_category', 'primary_system', 'secondary_systems',
                                       'identity', 'source_names', 'reason', 'representation_note'},
                    'unknown/non-exact classification mechanism')
            require(correction['source_category'] == row['category'], 'source category changed')
            require(correction['identity'] in row['names'] and
                    correction['source_names'] == row['names'], 'exact source names changed')
            system = correction['primary_system']
            secondary = correction['secondary_systems']
            require(system in SYSTEMS and isinstance(secondary, list) and
                    len(secondary) == len(set(secondary)) and system not in secondary and
                    set(secondary) <= SYSTEMS, 'invalid/doubled display membership')
            require(len(correction['reason']) > 20, 'classification rationale missing')
            primary[system] += 1
            memberships.update([system, *secondary])
            changes += system != row['category']
        require(primary == rule['primary_category_counts'], 'canonical primary census')
        require(sum(primary.values()) == len(rows), 'source identity conservation')
        report[sex] = {'source_nodes': len(rows), 'adult_motion_nodes': len(rows) - len(excluded),
                       'primary_category_counts': dict(primary), 'filter_membership_counts': dict(memberships),
                       'rule_entries': len(rule['corrections']), 'primary_changes': changes,
                       'coverage_status': rule['coverage_status'], 'coverage_notes': rule['coverage_notes']}
    male = rules['datasets']['male']['corrections']
    for identifier, (old, target, identity) in CRITICAL_MALE.items():
        r = male[identifier]
        require(r['source_category'] == old and r['primary_system'] == target and
                identity in r['source_names'], 'critical male semantic regression ' + identifier)
    female = rules['datasets']['female']['corrections']
    for identifier in PINEAL:
        r = female[identifier]
        require(r['source_category'] == 'neural' and r['primary_system'] == 'endocrine' and
                'neural' in r['secondary_systems'], 'pineal endocrine/neural membership')
    found = []
    for row in inventories['female']:
        if row['id'][:9] in CRITICAL_FEMALE_PREFIXES:
            require('spinal_cord' in row['id'], 'source spinal-cord identity')
            r = female[row['id']]
            require(r['source_category'] == 'other' and r['primary_system'] == 'neural',
                    'spinal-cord classification regression')
            found.append(row['id'])
    require(len(found) == 29, 'all 29 independently identified cord segments retained')
    # Earlier exact corrections must remain valid; lexical lookalikes are not glands.
    male_rows = {r['id']: r for r in inventories['male']}
    require(all(male_rows[i]['category'] == 'endocrine' for i in ['FJ3129', 'FJ3130']),
            'earlier adrenal correction regressed')
    female_rows = {r['id']: r for r in inventories['female']}
    require(female_rows['hra_0382_VH_F_diaphragmatic_surface_of_liver']['category'] == 'digestive',
            'earlier liver-surface correction regressed')
    for identifier in ['hra_0918_VH_F_thyroid_cartilage', 'hra_0890_VH_F_suprarenal_impression_of_liver']:
        r = female.get(identifier)
        require(r is None or 'endocrine' not in [r['primary_system'], *r['secondary_systems']],
                'lexical gland false match')
    return report


def geometry(data, catalog):
    """Independent ordered accessors/transforms/material census across both bodies."""
    by_sex = {}
    for dataset in catalog['datasets']:
        sex = dataset['id']
        if sex not in ('male', 'female'):
            continue
        all_nodes, membership = {}, {}
        for layer in dataset['layers']:
            path = data / Path(layer['file']).name
            raw = path.read_bytes()
            require(len(raw) == layer['bytes'] and sha(raw) == layer['sha256'], 'catalog GLB digest')
            records, count, asset = snapshot(raw)
            require(len(records) == layer['nodes'] and count == layer['display_triangles'], 'layer counts')
            for identifier, record in records.items():
                require(identifier not in all_nodes, 'source duplicated across layers')
                all_nodes[identifier] = record
                membership[identifier] = layer['id'].removeprefix(sex + '-').replace('-', '_')
        by_sex[sex] = (all_nodes, membership)
    return by_sex


def candidate_path(candidate):
    if candidate.is_file():
        return candidate
    canonical = candidate / 'canonical-catalog.json'
    return canonical if canonical.exists() else candidate / 'catalog.json'


def verify_candidate(source_geometry, source_catalog, inventories, rules, candidate,
                     catalog_override=None, file_overrides=None):
    """Each view occurrence must be exact; unique source IDs and memberships agree.

    The static explorer selects one system at a time. A source record may occur
    in multiple explicit system views, but never twice inside one view or twice
    in its inventory. The motion renderer instead keeps one derived occurrence
    with an OR membership predicate; its separate browser gate checks that rule.
    """
    catalog_file = candidate_path(candidate)
    data = catalog_file.parent
    catalog = catalog_override or json.loads(catalog_file.read_bytes())
    overrides = file_overrides or {}
    def read(name):
        path = Path(name)
        require(len(path.parts) == 2 and path.parts[0] == 'data', 'candidate data path')
        return overrides.get(path.name, None) or (data / path.name).read_bytes()
    require(catalog['schema'] == source_catalog['schema'], 'candidate catalog schema')
    require(len(catalog['datasets']) == len(source_catalog['datasets']) and
            [d['id'] for d in catalog['datasets']] == [d['id'] for d in source_catalog['datasets']],
            'candidate source dataset inventory')
    for old, new in zip(source_catalog['datasets'], catalog['datasets']):
        if old['id'] not in ('male', 'female'):
            require(old == new, 'unaffected reference declaration changed')
        else:
            for field in ('source', 'source_archive_sha256', 'attribution', 'scope'):
                require(old.get(field) == new.get(field), 'source provenance/scope changed')
    stats = {}
    for sex in ('male', 'female'):
        original = source_geometry[sex][0]
        rule = rules['datasets'][sex]
        dataset = next(d for d in catalog['datasets'] if d['id'] == sex)
        require(dataset['coverage_status'] == 'PARTIAL_SOURCE_REFERENCE', 'candidate completeness promoted')
        require(dataset['coverage_notes'] == rule['coverage_notes'], 'candidate source gaps omitted')
        expected, primary = {}, {}
        for row in inventories[sex]:
            correction = rule['corrections'].get(row['id'], {})
            primary[row['id']] = correction.get('primary_system', row['category'])
            expected[row['id']] = {primary[row['id']], *correction.get('secondary_systems', [])}
        actual, occurrences, systems = collections.defaultdict(set), 0, set()
        for layer in dataset['layers']:
            system = layer['id'].removeprefix(sex + '-').replace('-', '_')
            require(system in SYSTEMS | {'pregnancy_reference'} and system not in systems,
                    'invalid/duplicated candidate system view')
            systems.add(system)
            raw = read(layer['file'])
            require(len(raw) == layer['bytes'] and sha(raw) == layer['sha256'], 'candidate GLB digest')
            records, count, _ = snapshot(raw)
            require(len(records) == layer['nodes'] and count == layer['display_triangles'], 'candidate layer counts')
            for identifier, record in records.items():
                require(identifier in original and record == original[identifier],
                        'derived atlas changed source accessors/transforms/materials or identity')
                actual[identifier].add(system)
                occurrences += 1
        require(dict(actual) == expected, 'derived atlas exact primary/secondary membership differs')
        canonical_rows = json.loads(read(dataset['inventory']))
        require(len(canonical_rows) == len(inventories[sex]) and
                [r['id'] for r in canonical_rows] == [r['id'] for r in inventories[sex]],
                'canonical inventory source count/order/identity')
        for before, after in zip(inventories[sex], canonical_rows):
            name = before['id']
            require(after['names'] == before['names'] and after['triangles'] == before['triangles'],
                    'canonical inventory source names/triangles changed')
            require(after['category'] == primary[name] and
                    after['layer'] == sex + '-' + primary[name].replace('_', '-'),
                    'canonical inventory primary membership')
            if name in rule['excluded_from_adult_motion']:
                require(after == before, 'separate pregnancy reference changed')
            else:
                require(len(after['memberships']) == len(set(after['memberships'])) and
                        set(after['memberships']) == expected[name] and
                        after['source_display_category'] == before['category'],
                        'canonical inventory membership or raw source category')
        stats[sex] = {'unique_source_nodes': len(original), 'view_occurrences': occurrences,
                      'shared_view_occurrences': occurrences - len(original), 'system_views': len(systems)}
    return {'status': 'PASS_EXACT_GEOMETRY_AND_MEMBERSHIP_SETS',
            'source_nodes_preserved': sum(len(v[0]) for v in source_geometry.values()),
            'coordinate_accessors_ordered_triangles_transforms_materials': 'EXACT_UNCHANGED',
            'datasets': stats,
            'source_count_rule': 'Unique source IDs; explicit system-view reuse adds no organs or mass.'}


def candidate_controls(source_geometry, source_catalog, inventories, rules, candidate):
    catalog_file = candidate_path(candidate)
    original_catalog = json.loads(catalog_file.read_bytes())
    outcomes = []
    def reject(name, change):
        catalog, files = copy.deepcopy(original_catalog), {}
        change(catalog, files)
        try:
            verify_candidate(source_geometry, source_catalog, inventories, rules, candidate, catalog, files)
        except (ValueError, KeyError, TypeError) as exc:
            outcomes.append({'name': name, 'status': 'PASS_REJECTED', 'reason': str(exc)})
        else:
            raise AssertionError('Candidate corruption accepted: ' + name)
    def female(catalog):
        return next(d for d in catalog['datasets'] if d['id'] == 'female')
    def corrupt_geometry(catalog, files, triangles=False, transform=False):
        layer = next(l for l in female(catalog)['layers'] if l['id'] == 'female-endocrine')
        filename = Path(layer['file']).name
        doc, raw = decode((catalog_file.parent / filename).read_bytes())
        if transform:
            doc['nodes'][1]['translation'] = [0.001, 0, 0]
        else:
            blob = bytearray(raw)
            node = next(n for n in doc['nodes'] if n.get('name') == PINEAL[0])
            primitive = doc['meshes'][node['mesh']]['primitives'][0]
            accessor = doc['accessors'][primitive['indices'] if triangles else primitive['attributes']['POSITION']]
            view = doc['bufferViews'][accessor['bufferView']]
            offset = view.get('byteOffset', 0) + accessor.get('byteOffset', 0)
            if triangles:
                blob[offset:offset+4], blob[offset+4:offset+8] = blob[offset+4:offset+8], blob[offset:offset+4]
            else:
                struct.pack_into('<f', blob, offset, struct.unpack_from('<f', blob, offset)[0] + .001)
            raw = bytes(blob)
        files[filename] = encode_doc(doc, raw)
        # Refresh transport pins: the independent semantic/geometry comparison,
        # rather than a deliberately stale checksum, must reject this alteration.
        layer.update(bytes=len(files[filename]), sha256=sha(files[filename]))
    reject('actual_candidate_vertex_displaced', lambda c, f: corrupt_geometry(c, f))
    reject('actual_candidate_triangle_order_changed', lambda c, f: corrupt_geometry(c, f, triangles=True))
    reject('actual_candidate_node_transform_changed', lambda c, f: corrupt_geometry(c, f, transform=True))
    reject('canonical_endocrine_view_omitted', lambda c, f: female(c).update(layers=[l for l in female(c)['layers'] if l['id'] != 'female-endocrine']))
    def doubled_inventory(catalog, files):
        name = Path(female(catalog)['inventory']).name
        rows = json.loads((catalog_file.parent / name).read_bytes())
        rows.append(copy.deepcopy(rows[0]))
        files[name] = json.dumps(rows).encode()
    reject('shared_view_inflates_source_inventory', doubled_inventory)
    reject('candidate_source_completeness_promoted', lambda c, f: female(c).update(coverage_status='COMPLETE'))
    return outcomes


def controls(rules, inventories):
    rows = []
    def reject(name, change):
        bad = copy.deepcopy(rules)
        change(bad)
        try:
            verify_rules(bad, inventories)
        except (ValueError, KeyError, TypeError) as exc:
            rows.append({'name': name, 'status': 'PASS_REJECTED', 'reason': str(exc)})
        else:
            raise AssertionError('Corruption accepted: ' + name)
    reject('invented_source_identity', lambda d: d['datasets']['male']['corrections'].update(FAKE=copy.deepcopy(d['datasets']['male']['corrections']['FJ2561'])))
    reject('source_category_drift', lambda d: d['datasets']['male']['corrections']['FJ2561'].update(source_category='vascular'))
    reject('wrong_source_anatomical_name', lambda d: d['datasets']['male']['corrections']['FJ2561'].update(identity='spleen of another source'))
    reject('altered_source_aliases', lambda d: d['datasets']['male']['corrections']['FJ2561']['source_names'].append('invented alias'))
    reject('noncanonical_primary', lambda d: d['datasets']['male']['corrections']['FJ2561'].update(primary_system='complete_anatomy'))
    reject('noncanonical_secondary', lambda d: d['datasets']['male']['corrections']['FJ2561'].update(secondary_systems=['complete_anatomy']))
    reject('double_counted_primary_secondary', lambda d: d['datasets']['male']['corrections']['FJ2561'].update(secondary_systems=['lymphatic']))
    reject('generalized_substring_rule', lambda d: d['datasets']['male']['corrections']['FJ1471'].update(pattern='retin.*'))
    reject('retinaculum_promoted_to_retina', lambda d: d['datasets']['male']['corrections']['FJ1471'].update(primary_system='sensory'))
    reject('pineal_removed_from_neural_membership', lambda d: d['datasets']['female']['corrections'][PINEAL[0]].update(secondary_systems=[]))
    reject('pregnancy_mixed_into_adult', lambda d: d['datasets']['female'].update(excluded_from_adult_motion=[], adult_motion_source_nodes=956))
    reject('source_completeness_promoted', lambda d: d['datasets']['female'].update(coverage_status='COMPLETE'))
    reject('organ_morphology_promoted', lambda d: d['capabilities'].update(organ_parametric_morphology='PASS'))
    reject('tissue_physics_promoted', lambda d: d['capabilities'].update(pose_dependent_soft_tissue_mechanics='PASS'))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source_data', type=Path)
    p.add_argument('--rules', type=Path, default=Path('site/human/anatomy-taxonomy.json'))
    p.add_argument('--candidate', type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    rules = json.loads(a.rules.read_text())
    catalog, inventories = source_inventory(a.source_data, rules)
    report = {'schema': 'oneirifact.anatomy-taxonomy-qualification/v1',
              'status': 'PASS_EXACT_SOURCE_TAXONOMY', 'rules_sha256': sha(a.rules.read_bytes()),
              'source_catalog_sha256': rules['source_catalog_sha256'],
              'datasets': verify_rules(rules, inventories), 'negative_controls': controls(rules, inventories)}
    actual = geometry(a.source_data, catalog)
    require(all(set(actual[s][0]) == {r['id'] for r in inventories[s]} for s in actual), 'mesh/inventory exact ID correspondence')
    report['source_geometry_nodes_checked'] = sum(len(x[0]) for x in actual.values())
    report['candidate_geometry'] = verify_candidate(actual, catalog, inventories, rules, a.candidate) if a.candidate else {'status': 'NOT_RUN_NO_DERIVATIVE_SUPPLIED'}
    if a.candidate:
        report['candidate_negative_controls'] = candidate_controls(actual, catalog, inventories, rules, a.candidate)
    report['limits'] = ['Taxonomy correction is not anatomical completeness.',
                        'Secondary memberships do not duplicate organs or mass.',
                        'No organ morphology, physiological, mass, inertia or tissue-motion acceptance.']
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'datasets'}, indent=2))


if __name__ == '__main__':
    main()
