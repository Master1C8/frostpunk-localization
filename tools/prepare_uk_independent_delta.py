#!/usr/bin/env python3
"""Derive the exact Ukrainian reread after an independent correction cycle."""
import argparse
from pathlib import Path

from apply_uk_semantic_corrections import fingerprint, ref
from build_es419_draft import GLOSSARY, ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from prepare_es419_review_bundle import json_lines
from prepare_uk_editorial_closure import dependencies
from prepare_vi_editorial_closure import closure_context, native_pairs
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, delta_review, ids_hash
from validate_source import validate_target
from verify_vi_independent_review import scope_output

SOURCE = ROOT / 'localization/source'


def source_bound_rows(previous, correction):
    baseline_ref = previous['baseline']
    baseline = load(pinned(baseline_ref))
    path = Path(baseline_ref['path']).with_name('paired-corpus.jsonl')
    paired = [load(line) for line in pinned({'path': str(path),
              'sha256': baseline['outputs'][path.name]['sha256']}).splitlines()]
    english = parse_lang(pinned(baseline['source']))
    old = parse_lang(pinned(previous['target']))
    new = parse_lang(pinned(correction['target']))
    assert len(english) == len(old) == len(new) == 23475
    validate_target(english, old)
    validate_target(english, new)
    rows = ([], [])
    for r, source, earlier, updated in zip(paired, english, old, new):
        assert r['source'] == source['value'] and r['key'] == source['key']
        assert r['id'] == f"english.lang:{source['ordinal']}"
        for result, lang in zip(rows, (earlier, updated)):
            value = lang['value']
            result.append(dict(r, target=value, targetUtf16Sha256=fingerprint(value)))
    previous_native = correction['previousNativeSnapshot']
    assert previous_native['sha256'] == previous['native']['sha256']
    native_order = [r['id'] for r in paired[len(english):]]
    new_native = correction['native']['authored']
    for result, native in zip(rows, (previous_native, new_native)):
        document = load(pinned(native))
        ledger = load(pinned(document['sourceRoleLedger']))
        result.extend(dict(r, ordinal=None) for r in native_pairs(document, ledger, native_order, new_native['path']))
    assert len(rows[0]) == len(rows[1]) == baseline['records'] == 23479
    return rows


def prepare(correction_ref, invalidation_ref):
    correction = load(pinned(correction_ref))
    previous_ref = correction['previousClosure']
    previous = load(pinned(previous_ref))
    cycle = correction['cycle']
    assert previous['locale'] == correction['locale'] == 'uk' and previous['cycle'] + 1 == cycle
    assert correction['beforeLang'] == previous['target']
    adjudication = load(pinned(correction['independentAdjudication']))
    verification = load(pinned(adjudication['verification']))
    assert adjudication['closure'] == verification['closure'] == previous_ref
    assert verification['currentClosureIdsSha256'] == previous['closureIdsSha256']
    assert verification['target'] == previous['target'] and verification['native'] == previous['native']

    before, after = source_bound_rows(previous, correction)
    order = [r['id'] for r in after]
    changed = [a['id'] for a, b in zip(before, after) if a['target'] != b['target']]
    assert len(set(order)) == len(order)
    assert changed == correction['changedLang'] + correction['changedNative'] and changed
    decisions = {r['id']: r for r in adjudication['decisions'] if r['decision'] != 'reject'}
    assert set(changed) == decisions.keys()
    assert all(r['target'] == decisions[r['id']]['value'] for r in after if r['id'] in decisions)
    verification_build = load(pinned(correction['buildVerification']))
    rebuild = load(pinned(correction['rebuildVerification']))
    assert pinned(correction['target']) == pinned({'path': rebuild['artifact'], 'sha256': rebuild['compiledLangSha256']})
    assert all(verification_build[k] == rebuild[k] for k in verification_build if k != 'artifact')

    regressions_raw = scope_output(previous_ref, previous, 'mandatory-regressions.json')
    regressions = load(regressions_raw)['ids']
    assert ids_hash(regressions) == previous['mandatoryIdsSha256']
    glossary_raw = scope_output(previous_ref, previous, 'glossary-uk.json')
    glossary = load(glossary_raw)
    canonical = load(pinned({'path': str(GLOSSARY / 'glossary.json'),
                             'sha256': verification_build['sourceGlossaryRawSha256']}))
    assert len(canonical) == len(glossary) == 328
    assert list(glossary) == [r['id'] for r in canonical]
    assert sha(encode(glossary)) == verification_build['targetGlossaryLayerSha256'] == previous['glossaryLayerSha256']
    selectors = list(dependencies(before, after,
                     {i: dict(r, dependencies=r.get('dependencies', [])) for i, r in decisions.items()},
                     canonical, glossary))
    selectors.extend({'id': f'independent-finding-{i}', 'reason': r['reason'],
                      'sourceIds': [i, *dict.fromkeys(r['dependencyIds'])]}
                     for i, r in decisions.items() if r.get('dependencyIds'))
    prior_closure = load(scope_output(previous_ref, previous, 'closure.json'))
    invalidations = load(pinned(invalidation_ref))
    assert invalidations.keys() <= set(prior_closure['closureIds'])
    for item in invalidations.values():
        assert item['reason'].strip() and pinned(item['evidence'])
    context, standalone, membership = closure_context(after, set(changed))
    cases_ref = ref(SOURCE / 'special-scenes.json')
    assert cases_ref['sha256'] == verification_build['registrySha256']
    cases = load(pinned(cases_ref))['cases']
    runtime = {r['id'] for r in after if r['ordinal'] is None}
    runtime.update(i for case in cases if case['id'] in correction['specialSceneChanges'] for i in case['sourceIds'])
    schema_refs = [correction['specialSceneDecisions'], correction['native']['staticVerification']]
    new_bindings = {r['path']: r['sha256'] for r in schema_refs}
    context_files = [dict(r, sha256=new_bindings.get(r['path'], r['sha256']))
                     for r in prior_closure['nonUnitContext']]
    for evidence in context_files:
        pinned(evidence)
    native_paths = [correction['native']['staticVerification']['path']]
    plan = {'schemaVersion': 1, 'cycle': cycle, 'contextIds': [i for i in order if i in context],
            'contextMembership': membership, 'standaloneReasons': standalone,
            'runtimeIds': [i for i in order if i in runtime], 'cycleCorrectedIds': changed,
            'selectors': selectors, 'contextFiles': context_files, 'invalidatedIds': list(invalidations),
            'nativeContext': {i: {'files': native_paths, 'unitIds': [i]} for i in correction['changedNative']}}
    closure = build_closure(before, after, plan, regressions)
    assert closure['changedIds'] == changed
    retired = set(prior_closure['closureIds']) - set(closure['closureIds'])
    reasons = {i: 'Unchanged and outside the recomputed dependency closure.' for i in order if i in retired}
    delta = delta_review(order, prior_closure, closure, changed, invalidations, reasons)
    delta.update(previousClosure=previous_ref, previousVerification=adjudication['verification'],
                 invalidationsInput=invalidation_ref)
    earlier, updated = ({r['id']: r for r in ds} for ds in (before, after))
    review = [dict(updated[i], baselineTarget=earlier[i]['target'],
                  baselineTargetUtf16Sha256=earlier[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    outputs = {
        'closure-plan.json': encode(plan, errors='backslashreplace'),
        'closure.json': encode(closure, errors='backslashreplace'),
        'delta.json': encode(delta),
        'changed-ids.txt': ('\n'.join(changed) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'review-ids.txt': ('\n'.join(delta['reviewIds']) + '\n').encode(),
        'mandatory-regressions.json': regressions_raw,
        'review-rows.jsonl': json_lines(review), 'glossary-uk.json': glossary_raw,
    }
    assert sha(outputs['review-ids.txt']) == ids_hash(delta['reviewIds'])
    manifest = {'schemaVersion': 1, 'locale': 'uk', 'cycle': cycle, 'baseline': previous['baseline'],
                'previousClosure': previous_ref, 'corrections': correction_ref,
                'target': correction['target'], 'native': correction['native']['authored'],
                'glossaryLayerSha256': previous['glossaryLayerSha256'], 'workflow': previous['workflow'],
                'units': {'semanticCoverage': len(order), 'changed': len(changed), 'closure': len(review),
                          'mandatoryRegressions': len(regressions), 'reviewDelta': len(delta['reviewIds'])},
                'changedIdsSha256': closure['changedIdsSha256'], 'closureIdsSha256': closure['closureIdsSha256'],
                'mandatoryIdsSha256': ids_hash(regressions), 'reviewIdsSha256': ids_hash(delta['reviewIds']),
                'outputs': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in outputs.items()}}
    return manifest, outputs


def main():
    if not __debug__:
        raise RuntimeError('Correction delta preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('corrections', 'invalidations', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and output != ROOT / 'dist' and not output.exists()
    manifest, outputs = prepare(ref(args.corrections.resolve()), ref(args.invalidations.resolve()))
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in outputs.items()},
                         {}, output / 'manifest.json', encode(manifest))
    print(manifest['units'])


if __name__ == '__main__':
    main()
