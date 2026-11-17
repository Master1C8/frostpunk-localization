#!/usr/bin/env python3
"""Bind the corrected Thai corpus to its first independent review scope."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import subprocess

from build_es419_draft import ROOT, encode, load, sha
from prepare_es419_editorial_closure import has_term, inflected, source_parent, spellings, words
from prepare_es419_review_bundle import json_lines
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, compare_corpora, ids_hash

DIST = ROOT / 'dist'
MODEL = {'provider': 'openai', 'name': 'gpt-6.1-sol', 'reasoning': 'high'}


def english_variants(term):
    variants = {v for form in spellings(term['term']) for v in inflected(form, False)}
    if term['id'] == 'frostpunk-technology-tree':
        variants.add(words('Tech Tree'))
    return variants


def receipt_members(prefix, prefix_ids, current):
    """Reproduce the three audited UI and configuration groupings."""
    path = prefix.removesuffix('/')
    parts = path.split('/')
    if re.fullmatch(r'UI/Menu/Patch_\d_\d(?:_\d+)?', path):
        return path, [i for i, r in current.items() if r.get('key', '').startswith(path + '_')]
    members = prefix_ids[path]
    mode_header = len(parts) == 4 and parts[:3] == ['Generated', 'EndlessModeConfig', 'Endless modes']
    if mode_header or path == 'UI/OtherPanels/Economy':
        return path, [i for i in members if current[i]['key'].rpartition('/')[0] == path]
    if prefix.endswith('/'):
        members = [i for i in members if current[i]['key'] != path]
    return path, members


def glossary_dependencies(terms, layer, baseline, current, changed):
    fields = {
        row['id']: (words(row['source']), words(row.get('key', '')),
                    baseline[row['id']]['target'], row['target'])
        for row in current
    }
    for term in terms:
        identity = term['id']
        forms = english_variants(term)
        thai = [v.strip() for v in layer[identity]['term'].split(' / ') if v.strip()]
        if not forms or not thai:
            continue

        def mentions(tokens, key):
            return has_term(tokens, forms) or (len(tokens) <= 5 and has_term(key, forms))

        def approved_in(value):
            return any(v in value for v in thai)

        triggers = {i for i in changed if fields[i][0] in forms or (
            approved_in(fields[i][2]) != approved_in(fields[i][3])
            and mentions(*fields[i][:2])
        )}
        if not triggers:
            continue
        relevant = [
            i for i, (src, key, old, new) in fields.items()
            if i in triggers or mentions(src, key) or approved_in(old) or approved_in(new)
        ]
        yield {
            'id': identity, 'reason': 'The named display or use of the approved Thai term changed.',
            'triggers': [i for i in fields if i in triggers],
            'sourceForms': sorted(forms), 'targetForms': thai, 'sourceIds': relevant,
        }


def main():
    if not __debug__:
        raise RuntimeError('Closure preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--application', required=True, type=Path)
    parser.add_argument('--corrected', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    application, corrected, output = (path.resolve() for path in (
        args.application, args.corrected, args.output))
    if output.exists() or any(not p.is_relative_to(DIST) or p == DIST
                              for p in (application, corrected, output)):
        raise ValueError('Use existing review inputs and a new output directory under dist/')

    frozen = {}

    def pin(path, digest=None):
        path = ROOT / path
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert digest is None or sha(raw) == digest, path
        return raw

    def pinned(ref):
        return pin(ref['path'], ref['sha256'])

    def reference(path):
        path = ROOT / path
        label = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(label), 'sha256': sha(pin(path))}

    def output_bytes(ref, manifest, name):
        raw = pin(Path(ref['path']).with_name(name), manifest['outputs'][name]['sha256'])
        assert len(raw) == manifest['outputs'][name]['bytes']
        return raw

    checkpoint_path = 'localization/CHECKPOINT.json'
    checkpoint_raw = pin(checkpoint_path)
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    assert checkpoint_raw == subprocess.check_output(['git', 'show', f'{head}:{checkpoint_path}'], cwd=ROOT)
    state = load(checkpoint_raw)['locales']['th']
    editorial = state['editorial']
    first_ref = editorial['preflight']['manifest']
    corrected_ref, application_ref = reference(corrected), reference(application)
    first, second = [load(pinned(ref)) for ref in (first_ref, corrected_ref)]
    applied = load(pinned(application_ref))
    assert first_ref == applied['baseline']
    assert first['source'] == second['source'] == applied['source']
    assert first['inventory'] == second['inventory']
    assert first['native'] == second['native'] == applied['native']
    assert first['authoringModel'] == second['authoringModel'] == MODEL
    assert first['imageTextScope'] == second['imageTextScope']
    assert first['target'] == applied['beforeLang'] and second['target'] == applied['afterLang']
    assert second['targetManifest'] == applied['buildVerification']
    assert second['equivalentRebuildManifest'] == applied['rebuildVerification']
    for ref in (first['source'], first['inventory'], first['target'], second['target'],
                applied['native']['authored'], applied['native']['readbackReceipt'],
                applied['buildVerification'], applied['rebuildVerification'],
                applied['proposalPreflight'], applied['sourceWriteReceipt'],
                applied['configuration'], applied['specialSceneDecisions']):
        pinned(ref)

    before, after = [[load(line) for line in output_bytes(ref, manifest, 'paired-corpus.jsonl').splitlines()]
                     for ref, manifest in ((first_ref, first), (corrected_ref, second))]
    changed = compare_corpora(before, after)
    assert changed == applied['changedLang'] and len(before) == len(after) == editorial['semanticCoverageCredited']
    changed_set = set(changed)
    old = {r['id']: r for r in before}
    current = {r['id']: r for r in after}
    for b, a in zip(before, after):
        i = a['id']
        assert b['owner'] == a['owner'] and b.get('wholeValueLock') == a.get('wholeValueLock')
        if i in applied['reclassifiedDisplayDispositions']:
            assert b['intentionalUnchanged'] == applied['reclassifiedDisplayDispositions'][i]
            assert a['intentionalUnchanged'] is None and i in changed_set
        else:
            assert b['intentionalUnchanged'] == a['intentionalUnchanged']

    regression_before, regression_after = [load(output_bytes(ref, m, 'mandatory-regressions.json'))
                                           for ref, m in ((first_ref, first), (corrected_ref, second))]
    mandatory = regression_before['ids']
    assert len(mandatory) == len(set(mandatory)) == editorial['mandatoryRegressionsReviewed']
    assert set(mandatory) == set().union(*map(set, regression_before['components'].values()))
    assert set(mandatory) - set(regression_after['ids']) == set(applied['reclassifiedDisplayDispositions'])
    assert set(regression_after['ids']) <= set(mandatory)

    prefix_ids = defaultdict(list)
    for row in after:
        parts = row.get('key', '').split('/')
        if parts[0]:
            for end in range(1, len(parts) + 1):
                prefix_ids['/'.join(parts[:end])].append(row['id'])
    owner_group = {}
    virtual_groups = {}
    receipt_selectors = []
    for ref in editorial['reviewReceipts']:
        receipt = load(pinned(ref))
        assert receipt['manifest'] == first_ref
        for item in receipt.get('completeGroups', []):
            prefix, members = receipt_members(item['prefix'], prefix_ids, current)
            assert len(members) == item['records'] and ids_hash(members) == item['orderedIdsSha256'], prefix
            if members != prefix_ids[prefix]:
                assert prefix not in virtual_groups or virtual_groups[prefix] == members
                virtual_groups[prefix] = members
            for i in changed_set.intersection(members):
                if len(prefix) > len(owner_group.get(i, '')):
                    owner_group[i] = prefix
        for position, candidate in enumerate(receipt.get('dependencyCandidates', []), 1):
            members = set(candidate['sourceIds'])
            assert members <= current.keys()
            if members & changed_set:
                receipt_selectors.append({
                    'id': f'{Path(ref["path"]).stem[:3]}-dependency-{position}',
                    'reason': candidate['reason'],
                    'sourceIds': [i for i in current if i in members],
                })
    selected = {i: owner_group.get(i, source_parent(current[i]['key'])) for i in changed}
    groups = set(selected.values()) - virtual_groups.keys()
    assert all(groups)
    entry_parents = set()
    for i in changed:
        key = current[i]['key']
        if '/Entries/' in key:
            base, rest = key.split('/Entries/', 1)
            entry_parents.add(base + '/Entries/' + rest.split('/')[0])
    # The shared closure adds each changed Entries parent automatically. A broader
    # audited group still contributes all its members through explicit context IDs.
    split_groups = {g: prefix_ids[g] for g in groups
                    if any(parent.startswith(g + '/') for parent in entry_parents)}
    groups -= split_groups.keys()
    groups = {g for g in groups if not any(g.startswith(other + '/') for other in groups | entry_parents)}
    selected_groups = set(selected.values())
    explicit_members = {g: members for g, members in sorted((virtual_groups | split_groups).items())
                        if g in selected_groups}
    explicit_context = {i for members in explicit_members.values() for i in members}
    standalone = {i: f'Exact audited group {g}, with membership bound in contextIds.'
                  for i, g in selected.items() if g in explicit_members}

    layer_path = 'glossary-th.json'
    glossary_raw = output_bytes(first_ref, first, layer_path)
    assert glossary_raw == output_bytes(corrected_ref, second, layer_path)
    glossary_ref, = [r for r in first['frozenInputs'] if r['path'].endswith('/frostpunk/glossary.json')]
    terms, thai = load(pinned(glossary_ref)), load(glossary_raw)
    assert [r['id'] for r in terms] == list(thai) and len(thai) == 328
    term_selectors = list(glossary_dependencies(terms, thai, old, after, changed))

    registry_path = 'localization/source/special-scenes.json'
    registry = load(pin(registry_path))['cases']
    runtime = {i for case in registry if case['id'] in applied['specialSceneChanges'] for i in case['sourceIds']}
    runtime.update(regression_before['components']['confirmed-native-display'])
    context_paths = {
        registry_path: 'Special scene contracts and exact membership.',
        'localization/source/cinematic-structure.json': 'Serialized sequence, line and conditional topology.',
        'localization/source/cinematic-structure-validation.json': 'Cinematic structure validation and unresolved source questions.',
        'localization/source/credits-contract.json': 'Exact credit framing and editable spans.',
        'localization/source/consumer-coverage.json': 'Known runtime consumers and unresolved coverage.',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json': 'Native text roles and real display bindings.',
        'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json': 'Voice and role source evidence.',
        'localization/glossary/readiness/2026-10-29/source-roster-selection-20261031.json': 'Exact source voice group selection.',
        state['probe']['receipt']['path']: 'Static Thai probe and font mapping boundary.',
    }
    plan = {
        'schemaVersion': 1, 'cycle': 1, 'completeGroups': sorted(groups),
        'contextIds': [i for i in current if i in explicit_context],
        'explicitGroupMembership': explicit_members,
        'standaloneReasons': standalone,
        'runtimeIds': [i for i in current if i in runtime], 'cycleCorrectedIds': changed,
        'selectors': receipt_selectors + term_selectors,
        'contextFiles': [dict(reference(p), reason=reason) for p, reason in context_paths.items()],
        'reclassifiedButRetainedInMandatoryCatalog': list(applied['reclassifiedDisplayDispositions']),
    }
    closure = build_closure(before, after, plan, mandatory)
    assert closure['changedIds'] == changed and set(mandatory) <= set(closure['closureIds'])
    assert changed_set <= set(closure['components']['context']['ids'])
    review = [dict(current[i], baselineTarget=old[i]['target'],
                   baselineTargetUtf16Sha256=old[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    pending = {
        output / 'closure-plan.json': encode(plan),
        output / 'closure.json': encode(closure),
        output / 'review-rows.jsonl': json_lines(review),
        output / 'changed-ids.txt': ('\n'.join(changed) + '\n').encode(),
        output / 'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
    }
    assert sha(pending[output / 'changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(pending[output / 'closure-ids.txt']) == closure['closureIdsSha256']
    for path in (Path(__file__), 'tools/prepare_es419_editorial_closure.py',
                 'tools/ru_editorial_review_sets.py',
                 '/Users/antonkrutov/.codex/instructions/game-localization-audit-workflow.md'):
        pin(path)
    manifest = {
        'schemaVersion': 1, 'locale': 'th', 'cycle': 1,
        'baseline': first_ref, 'corrected': corrected_ref, 'application': application_ref,
        'reviewerModel': MODEL, 'target': second['target'],
        'headAtPreparation': head,
        'checkpointAtPreparation': {'commit': head, 'path': checkpoint_path, 'sha256': sha(checkpoint_raw)},
        'coordinatorCoverageUnits': len(after), 'changedUnits': len(changed), 'closureUnits': len(review),
        'mandatoryRegressionUnits': len(mandatory), 'closureIdsSha256': closure['closureIdsSha256'],
        'affectedGlossaryConcepts': len(term_selectors),
        'inputs': [dict(reference(p), bytes=len(raw)) for p, raw in sorted(frozen.items())
                   if p != ROOT / checkpoint_path],
        'outputs': [dict(path=str(p.relative_to(ROOT)), sha256=sha(raw), bytes=len(raw))
                    for p, raw in pending.items()],
        'status': 'Independent dependency review pending owner authorization.',
    }
    output.mkdir()
    write_rebind_outputs(pending, frozen, output / 'manifest.json', encode(manifest))
    print(len(review), 'closure units;', len(mandatory), 'mandatory regressions;', len(changed), 'changed')


if __name__ == '__main__':
    main()
