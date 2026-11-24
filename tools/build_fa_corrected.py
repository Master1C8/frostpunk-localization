#!/usr/bin/env python3
"""Build the Persian LANG from its authored draft and reviewed corrections."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unicodedata

from build_es419_draft import ROOT, case_values_sha256, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from prepare_cs_semantic_baseline import fingerprint
from prepare_source_handoff import TOKEN
from record_fa_semantic_adjudication import validate_decision_target
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target
from verify_fa_special_preparation import load, pin


AUTHORING = ROOT / 'localization/locales/fa/editorial-corrections.json'


def encode(value):
    return (json.dumps(value, ensure_ascii=True, indent=2) + '\n').encode()


def numbers(value):
    return Counter(re.findall(r'\d+', TOKEN.sub('', value)))


def read_corrections(manifest, source, draft):
    adjudicated = {}
    for receipt in manifest['receipts']:
        document = json.loads(pin(receipt))
        assert all(document[key] == value for key, value in manifest['auditBinding'].items())
        for row in document['decisions']:
            identity = row['id']
            assert identity not in adjudicated and row['reason'].strip(), identity
            assert row['decision'] in {'accept', 'revise', 'reject'}, identity
            adjudicated[identity] = row
    assert Counter(r['decision'] for r in adjudicated.values()) == manifest['decisionsByType']

    source_by_id = {f"english.lang:{row['ordinal']}": row for row in source}
    assert adjudicated.keys() <= source_by_id.keys(), 'Native or unknown decisions require a separate adapter'
    followups = {r['id']: r for r in manifest['followups']}
    assert len(followups) == len(manifest['followups']) and followups.keys() <= source_by_id.keys()
    corrections = {}
    for identity, original in source_by_id.items():
        if identity not in adjudicated and identity not in followups:
            continue
        index = original['ordinal']
        previous = draft[index]['value']
        proposed = previous
        if identity in adjudicated:
            decision = adjudicated[identity]
            assert decision['sourceUtf16Sha256'] == fingerprint(original['value']), identity
            assert decision['reviewedTargetUtf16Sha256'] == fingerprint(previous), identity
            proposed = decision['target']
            assert (proposed == previous) == (decision['decision'] == 'reject'), identity
        if identity in followups:
            followup = followups[identity]
            assert followup['previousTargetUtf16Sha256'] == fingerprint(proposed), identity
            assert followup['reason'].strip() and set(followup['relatedIds']) <= source_by_id.keys()
            assert proposed != followup['target'], identity
            proposed = followup['target']
        if proposed != previous:
            corrections[identity] = proposed
    return corrections


def build(output, authoring=AUTHORING):
    authoring_raw = authoring.read_bytes()
    manifest = json.loads(authoring_raw)
    workflow = load(AUTHORING.with_name('workflow-binding.json'))
    assert (manifest['siteLocale'], manifest['sourceLocale']) == ('fa', 'en')
    assert manifest['auditBinding']['model'] == workflow['model']
    source_binding = json.loads(pin(workflow['sourceBinding']))
    refs = {r['path']: r for r in source_binding['inputs']}
    source = parse_lang(pin(refs['localization/assets/localizations/english.lang']))
    protection = json.loads(pin(refs['localization/source/preserve-exactly.json']))
    registry = json.loads(pin(refs['localization/source/special-scenes.json']))

    with tempfile.TemporaryDirectory(dir=ROOT / 'dist', prefix='.fa-draft-') as temporary:
        draft_folder = Path(temporary) / 'draft'
        subprocess.run([sys.executable, '-B', str(ROOT / 'tools/build_fa_draft.py'),
                        '--output', str(draft_folder)], cwd=ROOT, stdout=subprocess.DEVNULL, check=True)
        raw = (draft_folder / 'persian-vn.lang').read_bytes()
        verification = (draft_folder / 'verification.json').read_bytes()
    assert sha(raw) == manifest['draftLangSha256']
    assert sha(verification) == manifest['draftVerificationSha256']
    draft = parse_lang(raw)
    assert len(draft) == len(source) == source_binding['orderedLangCount']

    changes = read_corrections(manifest, source, draft)
    target = [row.copy() for row in draft]
    changed_cues = {}
    for identity, value in changes.items():
        index = int(identity.split(':')[1])
        original, previous = source[index], draft[index]
        row = dict(id=identity, ordinal=index, key=original['key'],
                   source=original['value'], target=previous['value'])
        validate_decision_target(row, value)
        assert numbers(value) == numbers(previous['value']), identity
        assert unicodedata.is_normalized('NFC', value), identity
        assert all(unicodedata.category(c)[0] != 'C' or c == '\u200c'
                   for c in set(value) - set(previous['value'])), identity
        if index in TRACKS:
            before = {str(c['index']): c['text'] for c in cues(previous['value'])}
            after = {str(c['index']): c['text'] for c in cues(value)}
            assert apply_authored_cues(original['value'], after) == value, identity
            changed_cues[identity] = [int(c) for c in after if before[c] != after[c]]
        target[index]['value'] = value

    for lock in protection['wholeValueLocks']:
        assert lock['id'] not in changes, lock['id']
    assert validate_target(source, target)
    compiled = build_lang(target)
    reread = parse_lang(compiled)
    assert build_lang(reread) == compiled
    assert [r['value'] for r in reread] == [r['value'] for r in target]
    assert validate_target(source, reread)
    observed = [f"english.lang:{before['ordinal']}" for before, after in zip(draft, reread)
                if before['value'] != after['value']]
    assert list(changes) == observed
    cases = {}
    for case in registry['cases']:
        affected = [i for i in case['sourceIds'] if i in changes]
        if affected:
            cases[case['id']] = {
                'changedIds': affected, 'beforeValuesSha256': case_values_sha256(case, draft),
                'afterValuesSha256': case_values_sha256(case, reread),
            }
    report = {
        'siteLocale': 'fa', 'model': workflow['model'], 'sourceRecords': len(source),
        'originalDraftSha256': sha(raw), 'compiledLangSha256': sha(compiled),
        'authoredCorrectionsSha256': sha(authoring_raw),
        'changedIds': observed, 'changedIdsSha256': ids_hash(observed),
        'usage': manifest['decisionsByType'], 'wholeValueLocksChecked': len(protection['wholeValueLocks']),
        'creditsProtectedLinesAndSpansVerified': True, 'changedSubtitleCues': changed_cues,
        'affectedSpecialCases': cases,
    }
    output.mkdir()
    (output / 'persian-vn.lang').write_bytes(compiled)
    (output / 'verification.json').write_bytes(encode(report))
    return report


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the Persian corrected build with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--authoring', type=Path, default=AUTHORING)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist.')
    if Path.cwd() != ROOT:
        parser.error('Run from the canonical project root.')
    authoring = args.authoring.resolve()
    if authoring.parent != AUTHORING.parent:
        parser.error('Use a canonical Persian authored correction file.')
    report = build(output, authoring)
    print(json.dumps({k: v for k, v in report.items() if k not in {'changedIds', 'affectedSpecialCases'}}, indent=2))
