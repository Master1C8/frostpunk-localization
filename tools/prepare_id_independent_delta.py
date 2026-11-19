#!/usr/bin/env python3
"""Freeze the Indonesian correction closure and exact independent reread set."""
import argparse
from pathlib import Path

from build_es419_draft import GLOSSARY, ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from prepare_es419_review_bundle import json_lines
from prepare_id_editorial_closure import glossary_dependencies
from prepare_vi_editorial_closure import closure_context
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, delta_review, ids_hash
from validate_source import validate_target
from verify_vi_independent_review import reference, scope_output


def prepare(corrections_ref, fonts_ref, invalidations_ref):
    corrections, fonts, invalidated = map(lambda ref: load(pinned(ref)), (corrections_ref, fonts_ref, invalidations_ref))
    prior_ref = corrections['previousClosure']
    prior = load(pinned(prior_ref))
    assert corrections['locale'] == prior['locale'] == fonts['locale'] == 'id'
    cycle = corrections['cycle']
    assert cycle == prior['cycle'] + 1 and corrections['beforeLang'] == prior['target']
    assert corrections['target'] == fonts['target'] and fonts['native'] == prior['native']
    assert not corrections['changedNativeIds']
    adjudication_ref = corrections['independentAdjudication']
    adjudication = load(pinned(adjudication_ref))
    prior_verification = load(pinned(adjudication['verification']))
    assert prior_verification['closure'] == adjudication['previousClosure'] == prior_ref
    assert prior_verification['currentClosureIdsSha256'] == prior['closureIdsSha256']
    assert prior_verification['target'] == prior['target'] and prior_verification['native'] == prior['native']
    first = load(pinned(prior['baseline']))
    canonical = parse_lang(pinned(first['source']))
    old, new = (parse_lang(pinned(ref)) for ref in (prior['target'], corrections['target']))
    assert len(canonical) == len(old) == len(new) == 23475
    validate_target(canonical, old)
    validate_target(canonical, new)
    rows_before = Path(prior['baseline']['path']).with_name('paired-corpus.jsonl')
    paired = [load(line) for line in pinned({'path': str(rows_before),
              'sha256': first['outputs'][rows_before.name]['sha256']}).splitlines()]
    build, rebuild = (load(pinned(corrections[key])) for key in ('buildVerification', 'rebuildVerification'))
    assert pinned(corrections['target']) == pinned({'path': rebuild['artifact'], 'sha256': rebuild['compiledLangSha256']})
    assert {k: v for k, v in build.items() if k != 'artifact'} == {k: v for k, v in rebuild.items() if k != 'artifact'}
    assert build['compiledLangSha256'] == corrections['target']['sha256'] and build['wholeValueLocksChecked'] == 804
    unchanged = set(build['unchangedDispositions'])
    previous, current = [], []
    for original, a, b, row in zip(canonical, old, new, paired):
        assert row['id'] == f"english.lang:{original['ordinal']}" and row['source'] == original['value']
        assert row['key'] == a['key'] == b['key']
        for destination, lang in ((previous, a), (current, b)):
            value = lang['value']
            record = dict(row, target=value, targetUtf16Sha256=sha(value.encode('utf-16le', 'surrogatepass')))
            if destination is current:
                assert (value == row['source']) == (row['id'] in unchanged)
            destination.append(record)
    native = paired[len(canonical):]
    assert len(native) == 4 and all(row['ordinal'] is None for row in native)
    previous.extend(native)
    current.extend(native)
    order = [r['id'] for r in current]
    assert len(order) == len(set(order)) == first['records'] == 23479
    changed = [a['id'] for a, b in zip(previous, current) if a['target'] != b['target']]
    assert changed == corrections['changedIds'] and changed

    regressions_raw = scope_output(prior_ref, prior, 'mandatory-regressions.json')
    regressions = load(regressions_raw)
    assert ids_hash(regressions['ids']) == prior['mandatoryIdsSha256']
    assert len(regressions['ids']) == prior['units']['mandatoryRegressions'] == 4461
    glossary_raw = scope_output(prior_ref, prior, 'glossary-id.json')
    layer = load(glossary_raw)
    canonical_glossary = load(pinned({'path': str(GLOSSARY / 'glossary.json'),
                                      'sha256': build['sourceGlossaryRawSha256']}))
    assert sha(glossary_raw) == build['targetGlossaryLayerSha256'] == prior['glossaryLayerSha256']
    assert len(canonical_glossary) == 328 and [item['id'] for item in canonical_glossary] == list(layer)
    prior_closure = load(scope_output(prior_ref, prior, 'closure.json'))
    required = set(regressions['ids'])
    context, standalone, membership = closure_context(current, set(changed))
    runtime = {r['id'] for r in native}
    cases_ref = reference(ROOT / 'localization/source/special-scenes.json')
    cases = load(pinned(cases_ref))['cases']
    runtime.update(i for case in cases if case['id'] in corrections['specialSceneChanges'] for i in case['sourceIds'])
    selectors = list(glossary_dependencies(canonical_glossary, layer, previous, current, changed))
    for decision in adjudication['decisions']:
        if decision['decision'] != 'reject' and decision.get('dependencyIds'):
            selectors.append({'id': f"review-context-{decision['reviewBatch']}-{decision['findingIndex']}",
                              'reason': decision['reason'], 'sourceIds': decision['dependencyIds']})
    for identity, evidence in invalidated.items():
        assert identity in prior_closure['closureIds'] and evidence['reason'].strip() and pinned(evidence['evidence'])
    context.update(invalidated)
    replacements = {ref['path']: ref for ref in (fonts_ref, corrections['configuration'], corrections['specialSceneDecisions'])}
    context_files = [{**replacements.get(entry['path'], {'path': entry['path'], 'sha256': entry['sha256']}),
                      'reason': entry['reason']}
                     for entry in prior_closure['nonUnitContext']
                     if entry['path'] != prior['fonts']['path']]
    context_files.append({**fonts_ref, 'reason': 'Full corrected Indonesian text and bitmap coverage.'})
    for ref in context_files:
        pinned(ref)
    plan = {
        'schemaVersion': 1, 'cycle': cycle, 'contextIds': [i for i in order if i in context],
        'contextMembership': membership, 'standaloneReasons': standalone,
        'runtimeIds': [i for i in order if i in runtime], 'cycleCorrectedIds': changed,
        'selectors': selectors, 'contextFiles': context_files,
    }
    closure = build_closure(previous, current, plan, regressions['ids'])
    assert closure['changedIds'] == changed and set(changed) | required <= set(closure['closureIds'])
    retired = set(prior_closure['closureIds']) - set(closure['closureIds'])
    reasons = {i: 'Unchanged value outside the recomputed dependency closure.' for i in order if i in retired}
    delta = delta_review(order, prior_closure, closure, changed, invalidated, reasons)
    delta.update(previousClosure=prior_ref, previousVerification=adjudication['verification'],
                 invalidationsInput=invalidations_ref)
    old_by_id = {row['id']: row for row in previous}
    by_id = {row['id']: row for row in current}
    review = [dict(by_id[i], baselineTarget=old_by_id[i]['target'],
                   baselineTargetUtf16Sha256=old_by_id[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    outputs = {
        'closure-plan.json': encode(plan, errors='backslashreplace'),
        'closure.json': encode(closure, errors='backslashreplace'),
        'changed-ids.txt': ('\n'.join(changed) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'mandatory-regressions.json': regressions_raw, 'review-rows.jsonl': json_lines(review),
        'glossary-id.json': glossary_raw, 'delta.json': encode(delta),
    }
    manifest = {
        'schemaVersion': 1, 'locale': 'id', 'cycle': cycle, 'recipe': reference(Path(__file__)),
        'baseline': prior['baseline'], 'corrections': corrections_ref, 'fonts': fonts_ref,
        'target': corrections['target'], 'native': fonts['native'], 'workflow': prior['workflow'],
        'glossaryLayerSha256': prior['glossaryLayerSha256'], 'imageTextPlans': prior['imageTextPlans'],
        'units': {'semanticCoverage': len(current), 'changed': len(changed), 'closure': len(review),
                  'mandatoryRegressions': len(regressions['ids'])},
        'changedIdsSha256': closure['changedIdsSha256'], 'closureIdsSha256': closure['closureIdsSha256'],
        'mandatoryIdsSha256': ids_hash(regressions['ids']), 'previousClosure': prior_ref,
        'adjudication': adjudication_ref,
        'outputs': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in outputs.items()},
        'editorialAcceptance': 'Pending clean review of the exact correction delta.',
    }
    return manifest, outputs


def main():
    if not __debug__:
        raise RuntimeError('Correction-delta preparation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('corrections', 'fonts', 'invalidations', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    out = (ROOT / args.output).resolve()
    if out.exists() or out == ROOT / 'dist' or not out.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a new correction-delta directory below dist/')
    manifest, outputs = prepare(*map(reference, (args.corrections, args.fonts, args.invalidations)))
    out.mkdir()
    write_rebind_outputs({out / name: raw for name, raw in outputs.items()},
                         {}, out / 'manifest.json', encode(manifest))
    print(manifest['units'])


if __name__ == '__main__':
    main()
