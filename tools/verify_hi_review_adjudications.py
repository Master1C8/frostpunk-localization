#!/usr/bin/env python3
"""Check coordinator-authored Hindi correction receipts on the frozen review LANG."""

import argparse
from pathlib import Path

from build_es419_draft import apply_values, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, validate_credits
from frostpunk_subtitles import TRACKS, cues, frame
from record_hi_semantic_adjudication import reference, utf16_hash
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target
from verify_hi_special_preparation import CHECKPOINT, ROOT, compile_preparation, read_pinned


def compile_drafts(drafts, checkpoint):
    state = load(checkpoint)['locales']['hi']['editorial']
    target_ref = state['correctionApplication']['correctedLANG']
    baseline = parse_lang(read_pinned(target_ref))
    _, source, _, _, _, spans, locks, _ = compile_preparation(checkpoint=checkpoint)
    assert len(baseline) == len(source) == 23475
    lang_ids = {f'english.lang:{index}' for index in range(len(baseline))}
    closure = load(read_pinned(state['dependencyClosure']['manifest']))
    native = load(read_pinned(closure['nativeVerification']))
    known = lang_ids | native['values'].keys()
    values, decisions, unchanged = {}, {}, {}
    for path in drafts:
        receipt = load(read_pinned(path))
        assert receipt['schemaVersion'] == 1 and receipt['locale'] == 'hi'
        assert receipt['priorCorrectedLANG'] == target_ref
        previous = load(read_pinned(receipt['partialVerification']))
        assert previous['correctedLANG'] == target_ref
        for item in receipt['decisions']:
            identity = item['id']
            assert identity in lang_ids and identity not in decisions
            assert item['reason'].strip() and set(item['dependencyIds']) <= known
            assert len(item['dependencyIds']) == len(set(item['dependencyIds']))
            read_pinned(item['evidence'])
            index = ordinal(identity)
            assert utf16_hash(source[index]['value']) == item['sourceUtf16Sha256']
            assert utf16_hash(baseline[index]['value']) == item['previousTargetUtf16Sha256']
            revised = item['target']
            if item['decision'] == 'reject':
                assert revised == baseline[index]['value']
            else:
                assert item['decision'] == 'revise' and revised != baseline[index]['value']
                values[identity] = revised
                if revised == source[index]['value']:
                    unchanged[identity] = item['reason']
            decisions[identity] = item

    combined = [row.copy() for row in baseline]
    apply_values(values, unchanged, source, combined, spans, locks)
    validate_target(source, combined)
    compiled = build_lang(combined)
    parsed = parse_lang(compiled)
    assert build_lang(parsed) == compiled
    validate_target(source, parsed)
    changed = []
    for old, new in zip(baseline, parsed, strict=True):
        assert (old['ordinal'], old['key']) == (new['ordinal'], new['key'])
        if old['value'] != new['value']:
            identity = f'english.lang:{old["ordinal"]}'
            assert new['value'] == values[identity]
            changed.append(identity)
    assert set(changed) == values.keys()
    validate_credits(source[330]['value'], parsed[330]['value'], load(DEFAULT_CONTRACT.read_bytes()))
    for index, (_, expected) in TRACKS.items():
        assert frame(source[index]['value']) == frame(parsed[index]['value'])
        assert len(cues(parsed[index]['value'])) == expected

    return target_ref, parsed, compiled, decisions, changed


def combine(drafts, checkpoint):
    target_ref, parsed, compiled, decisions, changed = compile_drafts(drafts, checkpoint)
    return {
        'siteLocale': 'hi', 'priorCorrectedLANG': target_ref,
        'draftReceipts': drafts, 'draftDecisions': len(decisions),
        'proposedChangeIds': changed, 'proposedChangeIdsSha256': ids_hash(changed),
        'requiredDependencyIds': sorted({identity for item in decisions.values()
                                         for identity in item['dependencyIds']}),
        'previewLANGSha256': sha(compiled), 'recordsStructurallyChecked': len(parsed),
        'scope': 'Preview compile in memory. No review input or installer was changed.',
        'generator': reference(Path(__file__).resolve()),
    }


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--draft', action='append', type=Path, required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh receipt path under dist.')
    receipts = [reference(path.resolve(strict=True)) for path in args.draft]
    report = combine(receipts, CHECKPOINT.read_bytes())
    with output.open('xb') as stream:
        stream.write(encode(report))
    print(f'{report["draftDecisions"]} proposals checked over {report["recordsStructurallyChecked"]} LANG rows')
