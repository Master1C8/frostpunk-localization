#!/usr/bin/env python3
"""Apply the bound Hindi count corrections and rebuild the initial review scope."""

import argparse
from pathlib import Path

from build_es419_draft import apply_values, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from prepare_es419_review_bundle import json_lines
from prepare_hi_editorial_closure import glossary_selectors, subtitle_evidence
from record_hi_semantic_adjudication import reference, review_inputs, utf16_hash
from ru_editorial_review_sets import build_closure, compare_corpora
from validate_source import validate_target
from verify_hi_special_preparation import CHECKPOINT, ROOT, compile_preparation, read_pinned


def prepare(cycle_one, output, canonical):
    correction_ref = cycle_one['authoring']
    authoring = load(read_pinned(correction_ref))
    old_ref = authoring['previousCorrectedLANG']
    evidence = load(read_pinned(authoring['evidence']))
    assert evidence['correctedLANG'] == old_ref and authoring['locale'] == 'hi'
    old_closure_ref = evidence['closure']
    old_closure = load(read_pinned(old_closure_ref))
    assert old_closure['correctedLANG'] == old_ref
    old_build = load(read_pinned(evidence['buildVerification']))
    assert old_build['correctedLangSha256'] == old_ref['sha256']
    before_target = parse_lang(read_pinned(old_ref))
    _, source, _, _, _, spans, locks, _ = compile_preparation()
    assert len(source) == len(before_target) == 23475

    corrections = {}
    for item in authoring['followups']:
        identity = item['id']
        row = ordinal(identity)
        assert identity not in corrections and identity not in locks
        assert item['reason'].strip() and item['target'] != before_target[row]['value']
        assert item['sourceUtf16Sha256'] == utf16_hash(source[row]['value'])
        assert item['previousTargetUtf16Sha256'] == utf16_hash(before_target[row]['value'])
        corrections[identity] = item['target']
    target = [row.copy() for row in before_target]
    apply_values(corrections, {}, source, target, spans, locks)
    validate_target(source, target)
    compiled = build_lang(target)
    readback = parse_lang(compiled)
    assert build_lang(readback) == compiled and validate_target(source, readback)
    old_and_new = zip(before_target, readback, strict=True)
    observed = {f"english.lang:{old['ordinal']}": new['value'] for old, new in old_and_new
                if old['value'] != new['value']}
    assert observed == corrections
    artifact = f'corrected-{sha(compiled)[:16]}.lang'
    target_ref = {'path': str((canonical / artifact).relative_to(ROOT)), 'sha256': sha(compiled)}

    binding, baseline_rows, _ = review_inputs()
    assert binding == old_closure['auditBinding']
    baseline_lang = parse_lang(read_pinned(old_build['baselineLANG']))
    prior_rows, current_rows = {}, {}
    for identity, row in baseline_rows.items():
        index = row['ordinal']
        if index is None:
            prior_rows[identity] = current_rows[identity] = row
            continue
        previous = before_target[index]['value']
        current = readback[index]['value']
        prior_rows[identity] = dict(row, target=previous, targetUtf16Sha256=utf16_hash(previous))
        current_rows[identity] = dict(row, target=current, targetUtf16Sha256=utf16_hash(current))
    before = list(baseline_rows.values())
    after = list(current_rows.values())
    assert compare_corpora(list(prior_rows.values()), after) == list(observed)
    changed = compare_corpora(before, after)

    def previous_output(name):
        return read_pinned({
            'path': Path(old_closure_ref['path']).with_name(name), 'sha256': old_closure['outputs'][name],
        })

    plan = load(previous_output('closure-plan.json'))
    assert changed == old_build['changedIds']
    assert set(observed) <= set(plan['contextIds'])
    previous_plan = {item['id']: item for item in plan['selectors'] if 'sourceForms' in item}
    glossary_raw = previous_output('glossary-hi.json')
    glossary = load(glossary_raw)
    lane = load(CHECKPOINT.read_bytes())['locales']['hi']
    workflow = load(read_pinned(lane['workflowBinding']))
    terms = load(read_pinned(workflow['glossary']['canonicalSource']))
    assert list(glossary) == [entry['id'] for entry in terms]
    selectors = list(glossary_selectors(terms, glossary, baseline_rows, current_rows, set(changed)))
    assert previous_plan == {item['id']: item for item in load(encode(selectors))}
    for item in authoring['followups']:
        assert set(item['relatedIds']) <= set(plan['contextIds'])
    plan['cycle'] = old_closure['cycle'] + 1
    plan['cycleCorrectedIds'] = list(observed)
    plan['coordinatorFollowups'] = correction_ref
    regression_raw = previous_output('mandatory-regressions.json')
    regressions = load(regression_raw)
    closure = build_closure(before, after, plan, regressions['ids'])
    assert closure['changedIds'] == changed
    # The same scopes can be reused only with new review-row fingerprints.
    assert closure['closureIds'] == previous_output('closure-ids.txt').decode().splitlines()
    review = [
        dict(current_rows[identity], baselineTarget=baseline_rows[identity]['target'],
             baselineTargetUtf16Sha256=baseline_rows[identity]['targetUtf16Sha256'])
        for identity in closure['closureIds']
    ]
    tracks = subtitle_evidence(baseline_rows, current_rows)
    assert encode(tracks) == previous_output('timed-subtitle-cues.json')
    assert readback[330]['value'] == before_target[330]['value']
    special = {}
    for case in load(read_pinned(old_build['sharedSpecialScenes']))['cases']:
        old = old_build['affectedSpecialCases'].get(case['id'])
        if old:
            assert old['beforeValuesSha256'] == case_values_sha256(case, baseline_lang)
            special[case['id']] = {**old, 'afterValuesSha256': case_values_sha256(case, readback)}
    verification = {
        **old_build, 'correctedLangSha256': target_ref['sha256'],
        'previousCorrectedLANG': old_ref, 'coordinatorFollowups': correction_ref,
        'cycleChangedIds': list(observed), 'affectedSpecialCases': special,
    }
    payloads = {
        'closure-plan.json': encode(plan), 'closure.json': encode(closure),
        'review-rows.jsonl': json_lines(review), 'glossary-hi.json': glossary_raw,
        'mandatory-regressions.json': regression_raw, 'timed-subtitle-cues.json': encode(tracks),
    }
    for stem in ('changed', 'closure'):
        data = ('\n'.join(closure[stem + 'Ids']) + '\n').encode()
        assert sha(data) == closure[stem + 'IdsSha256']
        payloads[stem + '-ids.txt'] = data
    extra_inputs = [
        old_ref, old_closure_ref, evidence['buildVerification'], authoring['evidence'], correction_ref,
        reference(Path(__file__).resolve()),
    ]
    manifest = {
        **old_closure, 'cycle': plan['cycle'], 'correctedLANG': target_ref,
        'previousClosure': old_closure_ref, 'coordinatorFollowups': correction_ref,
        'inputs': {**old_closure['inputs'], **{ref['path']: ref['sha256'] for ref in extra_inputs}},
        'outputs': {name: sha(raw) for name, raw in payloads.items()},
    }
    output.mkdir()
    for name, raw in {artifact: compiled, 'verification.json': encode(verification),
                      **payloads, 'manifest.json': encode(manifest)}.items():
        with (output / name).open('xb') as file:
            file.write(raw)
    return target_ref


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi follow-up builder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--canonical', required=True, type=Path)
    args = parser.parse_args()
    output, canonical = args.output.resolve(), args.canonical.resolve()
    if any(ROOT / 'dist' not in path.parents for path in (output, canonical)) or output.exists():
        parser.error('Use a fresh output and the canonical cycle directory under dist.')
    state = load(CHECKPOINT.read_bytes())['locales']['hi']['editorial']
    print(prepare(state['coordinatorCountFollowups'], output, canonical))


if __name__ == '__main__':
    main()
