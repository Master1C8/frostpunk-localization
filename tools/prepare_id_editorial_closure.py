#!/usr/bin/env python3
"""Generate a reproducible dependency closure for the corrected Indonesian text."""

import argparse
from collections import defaultdict
from pathlib import Path
import re

from build_es419_draft import GLOSSARY, ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from prepare_es419_editorial_closure import has_term, inflected, spellings, words
from prepare_es419_review_bundle import json_lines
from prepare_vi_editorial_closure import closure_context, referenced_units
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash
from validate_source import validate_target


CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
SOURCE = ROOT / 'localization/source'
WORKFLOW = Path.home() / '.codex/instructions/game-localization-audit-workflow.md'


def glossary_dependencies(terms, layer, previous, current, changed):
    corpus = {}
    index = defaultdict(set)
    for before, row in zip(previous, current):
        identity = row['id']
        leaf = row.get('key', '').rsplit('/', 1)[-1]
        fields = (words(row['source']), words(leaf),
                  words(before['target']), words(row['target']))
        corpus[identity] = fields
        for word in set().union(*fields):
            index[word].add(identity)
    for term in terms:
        name = term['id']
        source_forms = set().union(*(inflected(form, False) for form in spellings(term['term'])))
        target_forms = spellings(layer[name]['term'])
        if name == 'frostpunk-technology-tree':
            source_forms.add(words('Tech Tree'))
        if not source_forms or not target_forms:
            continue

        def describes(source, key):
            return (has_term(source, source_forms) or
                    (len(source) <= 5 and (key in source_forms or
                     (key[-1:] in {('label',), ('title',), ('name',)} and key[:-1] in source_forms))))

        triggers = []
        for identity in changed:
            source, key, old, new = corpus[identity]
            if not describes(source, key):
                continue
            if source in source_forms or has_term(old, target_forms) != has_term(new, target_forms):
                triggers.append(identity)
        if not triggers:
            continue
        candidates = set(triggers)
        for form in source_forms | target_forms:
            candidates.update(index[form[0]])
        selected = []
        for identity, (source, key, old, new) in corpus.items():
            if identity not in candidates:
                continue
            if name == 'frostpunk-cold' and 'blooded' in source:
                continue
            if describes(source, key) or old in target_forms or new in target_forms or identity in triggers:
                selected.append(identity)
        assert set(triggers) <= set(selected)
        yield {'id': name, 'reason': 'Edited display label or changed use of the pinned Indonesian concept.',
               'sourceForms': sorted(source_forms), 'targetForms': sorted(target_forms),
               'triggers': triggers, 'sourceIds': selected}


def decision_dependencies(decisions, supplemental, current):
    by_id = {row['id']: row for row in current}
    for edit in decisions:
        if edit['decision'] == 'reject':
            continue
        identity = edit['id']
        selected = set()
        for note in [edit['reason'], *edit['dependencies']]:
            selected.update(referenced_units(note, by_id))
        selected.discard(identity)
        if selected:
            yield {'id': f'editorial-context-{identity}', 'reason': edit['reason'],
                   'sourceIds': [i for i in by_id if i in selected]}
    for edit in supplemental:
        yield {'id': f'bound-dependencies-{edit["id"]}', 'reason': edit['reason'],
               'sourceIds': edit['dependencyIds']}
    yield {
        'id': 'recipe-display-identity-sawdust',
        'reason': 'The amended recipe unlock notice depends on the rendered food name and the related ingredient effect.',
        'sourceIds': ['english.lang:14971', 'english.lang:14973', 'english.lang:18673'],
    }
    yield {
        'id': 'guard-station-or-faith-keepers-prerequisite',
        'reason': 'The same two-way prerequisite has exact, punctuation and legacy marker variants.',
        'sourceRegex': [r'\brequires an active guard station or faith keepers\b'],
    }


def main():
    if not __debug__:
        raise RuntimeError('Closure generation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if output.exists() or output == ROOT / 'dist' or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a fresh output directory below dist/')

    inputs = {}

    def pin(path, expected=None):
        path = (ROOT / path).resolve()
        if path not in inputs:
            inputs[path] = path.read_bytes()
        raw = inputs[path]
        assert expected is None or sha(raw) == expected, path
        return raw

    def read(ref):
        return load(pin(ref['path'], ref['sha256']))

    def reference(path):
        path = (ROOT / path).resolve()
        display = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(display), 'sha256': sha(pin(path))}

    editorial = load(CHECKPOINT.read_bytes())['locales']['id']['editorial']
    baseline_ref = editorial['input']
    cycle_ref = editorial['correctionCycle']
    fonts_ref = editorial['corpusFonts']
    baseline, cycle, fonts = map(read, (baseline_ref, cycle_ref, fonts_ref))
    assert cycle['baseline'] == baseline_ref and cycle['cycle'] == 1
    assert (baseline['locale'], cycle['locale'], fonts['locale']) == ('id', 'id', 'id')
    assert cycle['beforeLang'] == baseline['target'] and fonts['target'] == cycle['target']
    assert editorial['findingsAdjudicated'] == editorial['findingsProposed'] == 1063
    assert cycle['adjudicationReceipts'] == editorial['adjudicationReceipts']
    build = read(cycle['buildVerification'])
    rebuild = read(cycle['rebuildVerification'])
    assert build['artifact'] == cycle['target']['path']
    assert build['compiledLangSha256'] == cycle['target']['sha256'] == rebuild['compiledLangSha256']
    assert pin(build['artifact'], build['compiledLangSha256']) == pin(rebuild['artifact'], rebuild['compiledLangSha256'])
    assert all(build[k] == rebuild[k] for k in build if k != 'artifact')

    bundle = Path(baseline_ref['path']).parent
    previous = [load(line) for line in pin(bundle / 'paired-corpus.jsonl',
                                           baseline['outputs']['paired-corpus.jsonl']['sha256']).splitlines()]
    original = parse_lang(pin(baseline['source']['path'], baseline['source']['sha256']))
    old = parse_lang(pin(baseline['target']['path'], baseline['target']['sha256']))
    translated = parse_lang(pin(build['artifact'], build['compiledLangSha256']))
    assert len(original) == len(old) == len(translated) == 23475
    validate_target(original, old)
    validate_target(original, translated)
    unchanged = set(build['unchangedDispositions'])
    current = []
    for baseline_row, english, before, after in zip(previous, original, old, translated):
        identity = f"english.lang:{english['ordinal']}"
        assert (baseline_row['id'], baseline_row['key']) == (identity, english['key'])
        assert (baseline_row['source'], baseline_row['target']) == (english['value'], before['value'])
        current.append(dict(baseline_row, target=after['value'],
                            targetUtf16Sha256=sha(after['value'].encode('utf-16-le', 'surrogatepass'))))
        assert (after['value'] == english['value']) == (identity in unchanged)
    native = previous[len(current):]
    assert len(native) == 4 and all(row['ordinal'] is None for row in native)
    assert not cycle['changedNativeIds'] and cycle['native'] == baseline['native']
    assert fonts['native'] == {'path': cycle['native']['authored'], 'sha256': cycle['native']['authoredSha256']}
    pin(cycle['native']['receipt'], cycle['native']['receiptSha256'])
    native_source = read(fonts['native'])['sourceRoleLedger']
    read(native_source)
    current.extend(native)
    order = [row['id'] for row in current]
    assert len(order) == len(set(order)) == editorial['semanticUnitsAudited'] == 23479

    decisions = [edit for ref in cycle['adjudicationReceipts'] for edit in read(ref)['decisions']]
    extra = read(cycle['supplementalAdjudication'])
    assert extra['manifest'] == baseline_ref
    assert len(decisions) == len({edit['id'] for edit in decisions}) == 1063
    for ref in extra['sourceEvidence']:
        read(ref)
    changed = cycle['changedIds']
    assert len(changed) == len(set(changed)) == 1060
    assert set(changed) == {e['id'] for e in [*decisions, *extra['decisions']] if e['decision'] != 'reject'}

    regressions_relative = bundle / 'mandatory-regressions.json'
    regressions_raw = pin(regressions_relative, baseline['outputs']['mandatory-regressions.json']['sha256'])
    regressions = load(regressions_raw)
    assert len(regressions['ids']) == editorial['mandatoryRegressionsAudited'] == 4461
    read(regressions['sourceCatalog'])
    assert set(regressions['ids']) == set().union(*map(set, regressions['components'].values()))
    assert set(regressions['ids']) <= set(order)
    case_path = SOURCE / 'special-scenes.json'
    cases = load(pin(case_path, build['registrySha256']))['cases']
    runtime = {row['id'] for row in native}
    runtime.update(identity for case in cases if case['id'] in cycle['specialSceneChanges']
                   for identity in case['sourceIds'])
    assert all(case in {c['id'] for c in cases} for case in cycle['specialSceneChanges'])

    canonical = load(pin(GLOSSARY / 'glossary.json', build['sourceGlossaryRawSha256']))
    glossary_raw = pin(bundle / 'glossary-id.json', baseline['outputs']['glossary-id.json']['sha256'])
    layer = load(glossary_raw)
    assert len(canonical) == 328 and [item['id'] for item in canonical] == list(layer)
    assert sha(encode(layer)) == build['targetGlossaryLayerSha256']
    context, standalone, membership = closure_context(current, set(changed))
    context_refs = {
        case_path: 'Shared case membership, original timing and exact source dependencies.',
        SOURCE / 'consumer-coverage.json': 'Established and unresolved game text consumers.',
        SOURCE / 'cinematic-structure.json': 'Serialized cinematic assembly and alternative captions.',
        SOURCE / 'credits-contract.json': 'Original credits structure and editable display spans.',
        Path(native_source['path']): 'Native controllers, literal slots and generated data boundary.',
        Path(fonts_ref['path']): 'Full corrected-corpus bitmap coverage and layout boundary.',
        Path(extra['sourceEvidence'][0]['path']): 'Temple modifier identity, level values and template references.',
        Path(cycle['specialSceneDecisions']['path']): 'Indonesian wording routes and corrected case bindings.',
        Path(cycle['configuration']['path']): 'Approved runtime identity, terminology binding and source inputs.',
    }
    read(cycle['specialSceneDecisions'])
    read(cycle['configuration'])
    plan = {
        'schemaVersion': 1, 'cycle': 1, 'contextIds': [i for i in order if i in context],
        'contextMembership': membership, 'standaloneReasons': standalone,
        'runtimeIds': [i for i in order if i in runtime], 'cycleCorrectedIds': changed,
        'selectors': [*glossary_dependencies(canonical, layer, previous, current, changed),
                      *decision_dependencies(decisions, extra['decisions'], current)],
        'contextFiles': [dict(reference(path), reason=reason) for path, reason in context_refs.items()],
    }
    closure = build_closure(previous, current, plan, regressions['ids'])
    assert closure['changedIds'] == changed and set(changed) <= set(closure['closureIds'])
    assert set(regressions['ids']) <= set(closure['closureIds'])
    old_by_id = {row['id']: row for row in previous}
    by_id = {row['id']: row for row in current}
    review = [dict(by_id[i], baselineTarget=old_by_id[i]['target'],
                   baselineTargetUtf16Sha256=old_by_id[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    outputs = {
        'closure-plan.json': encode(plan, errors='backslashreplace'),
        'closure.json': encode(closure, errors='backslashreplace'),
        'changed-ids.txt': ('\n'.join(changed) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'mandatory-regressions.json': regressions_raw,
        'review-rows.jsonl': json_lines(review),
        'glossary-id.json': glossary_raw,
    }
    assert sha(outputs['changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(outputs['closure-ids.txt']) == closure['closureIdsSha256']
    recipe = reference(Path(__file__))
    workflow = reference(WORKFLOW)
    for name in ('ru_editorial_review_sets.py', 'prepare_es419_editorial_closure.py',
                 'prepare_vi_editorial_closure.py', 'prepare_es419_review_bundle.py'):
        pin(ROOT / 'tools' / name)
    manifest = {
        'schemaVersion': 1, 'locale': 'id', 'cycle': 1, 'recipe': recipe,
        'baseline': baseline_ref, 'corrections': cycle_ref, 'fonts': fonts_ref,
        'target': cycle['target'], 'native': fonts['native'], 'workflow': workflow,
        'glossaryLayerSha256': build['targetGlossaryLayerSha256'],
        'imageTextPlans': baseline['imageTextScope'],
        'units': {'semanticCoverage': len(current), 'changed': len(changed),
                  'closure': len(review), 'mandatoryRegressions': len(regressions['ids'])},
        'components': {name: {k: v for k, v in item.items() if k != 'ids'}
                       for name, item in closure['components'].items()},
        'changedIdsSha256': closure['changedIdsSha256'], 'closureIdsSha256': closure['closureIdsSha256'],
        'mandatoryIdsSha256': ids_hash(regressions['ids']),
        'inputs': [dict(reference(path), bytes=len(raw)) for path, raw in sorted(inputs.items())],
        'outputs': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in outputs.items()},
        'newSourceDependencyBoundary': 'The verified Temple modifier and template references supplement the shared case. Renderer dispatch and threshold choice are still unrun.',
        'editorialAcceptance': 'Independent review remains pending separate owner authorization.',
    }
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in outputs.items()},
                         inputs, output / 'manifest.json', encode(manifest))
    print(manifest['units'])


if __name__ == '__main__':
    main()
