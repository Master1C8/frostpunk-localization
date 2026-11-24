#!/usr/bin/env python3
"""Rebuild the Hindi LANG from the authored draft and semantic decisions."""

import argparse
from collections import Counter
from pathlib import Path

from build_es419_draft import apply_values, case_values_sha256, encode, load, ordinal, sha
from build_hi_draft import compile_draft
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, validate_credits
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from record_hi_semantic_adjudication import read_decisions, reference, review_inputs
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target
from verify_hi_special_preparation import CHECKPOINT, ROOT, compile_preparation, read_pinned


def compile_corrected():
    checkpoint = CHECKPOINT.read_bytes()
    binding, rows, proposals = review_inputs()
    decisions, receipts = read_decisions(binding, rows, proposals)
    if decisions.keys() != proposals.keys():
        raise ValueError('Complete Hindi semantic adjudication before building corrections')
    lane = load(checkpoint)['locales']['hi']
    assert lane['editorial']['preflight'] == binding['baseline']
    baseline = load(read_pinned(binding['baseline']))
    draft, _ = compile_draft(checkpoint_raw=checkpoint)
    assert draft == read_pinned(baseline['compiledLANG'])
    before = parse_lang(draft)
    _, source, _, _, _, spans, locks, _ = compile_preparation(checkpoint=checkpoint)
    assert len(source) == len(before) == baseline['LANGUnits']
    native = load(read_pinned(baseline['nativeVerification']))['values']
    language_ids = [f"english.lang:{row['ordinal']}" for row in source]
    assert list(rows) == language_ids + [key for key in rows if key in native]
    assert len(native) == 4 and decisions.keys().isdisjoint(native)
    for identity, original, previous in zip(language_ids, source, before, strict=True):
        review = rows[identity]
        assert review['ordinal'] == original['ordinal']
        assert review['key'] == original['key'] == previous['key']
        assert review['source'] == original['value'] and review['target'] == previous['value']
    for identity, row in native.items():
        assert rows[identity]['ordinal'] is None and rows[identity]['target'] == row['value']

    corrected = {
        identity: decisions[identity]['target'] for identity in language_ids
        if identity in decisions and decisions[identity]['decision'] != 'reject'
    }
    assert corrected.keys().isdisjoint(locks)
    unchanged = {
        identity: decisions[identity]['reason'] for identity, target in corrected.items()
        if target == source[ordinal(identity)]['value']
    }
    target = [row.copy() for row in before]
    apply_values(corrected, unchanged, source, target, spans, locks)
    validate_target(source, target)
    compiled = build_lang(target)
    readback = parse_lang(compiled)
    assert build_lang(readback) == compiled
    # Parsed offsets and UTF-16 lengths are derived again from the revised values.
    for expected, observed in zip(target, readback, strict=True):
        assert all(observed[key] == expected[key] for key in ('ordinal', 'key', 'value'))
    validate_target(source, readback)
    assert all(readback[ordinal(identity)]['value'] == value for identity, value in locks.items())
    changes = {
        identity: after['value'] for identity, old, after in zip(language_ids, before, readback, strict=True)
        if old['value'] != after['value']
    }
    assert changes == corrected

    subtitle_changes = {}
    for number in TRACKS:
        original = source[number]['value']
        previous = before[number]['value']
        current = readback[number]['value']
        cue_values = {str(cue['index']): cue['text'] for cue in cues(current)}
        assert apply_authored_cues(original, cue_values) == current
        changed = [
            cue['index'] for cue in cues(previous)
            if cue['text'] != cue_values[str(cue['index'])]
        ]
        if changed:
            subtitle_changes[language_ids[number]] = changed
    validate_credits(source[330]['value'], readback[330]['value'], load(DEFAULT_CONTRACT.read_bytes()))

    source_binding = load(read_pinned(lane['sourceBinding']))
    registry_ref = next(
        ref for ref in source_binding['inputs'] if ref['path'] == 'localization/source/special-scenes.json'
    )
    cases = {}
    for case in load(read_pinned(registry_ref))['cases']:
        affected = [identity for identity in case['sourceIds'] if identity in changes]
        if affected:
            cases[case['id']] = {
                'changedIds': affected,
                'beforeValuesSha256': case_values_sha256(case, before),
                'afterValuesSha256': case_values_sha256(case, readback),
            }

    report = {
        'schemaVersion': 1,
        'siteLocale': 'hi',
        'auditBinding': binding,
        'authoringReceipts': [reference(path) for path in receipts],
        'decisionsByType': dict(Counter(row['decision'] for row in decisions.values())),
        'baselineLANG': baseline['compiledLANG'],
        'nativeVerification': baseline['nativeVerification'],
        'sharedSpecialScenes': registry_ref,
        'correctedLangSha256': sha(compiled),
        'langRecords': len(readback),
        'nativeUnitsUnchanged': list(native),
        'changedIds': list(changes),
        'orderedChangedIdsSha256': ids_hash(changes),
        'wholeValueLocksVerified': len(locks),
        'subtitleCueChanges': subtitle_changes,
        'creditProtectedSpansVerified': True,
        'affectedSpecialCases': cases,
    }
    return compiled, report


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi corrected builder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist.')
    compiled, report = compile_corrected()
    artifact_name = f'corrected-{report["correctedLangSha256"][:16]}.lang'
    output.mkdir()
    with (output / artifact_name).open('xb') as file:
        file.write(compiled)
    assert (output / artifact_name).read_bytes() == compiled
    with (output / 'verification.json').open('xb') as file:
        file.write(encode(report))
    print(f'{len(report["changedIds"])} corrections verified in {output / artifact_name}')


if __name__ == '__main__':
    main()
