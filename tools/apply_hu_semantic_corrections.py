#!/usr/bin/env python3
"""Preflight the complete Hungarian semantic delta and rebuild its normal draft."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from adjudicate_hu_semantic import build_receipt, proposals
from build_es419_draft import ROOT, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import apply_authored_cues, frame
from prepare_hu_semantic_baseline import CHECKPOINT, HUNGARIAN, fingerprint
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target


def collect_edits(locale, pin):
    audit = locale['semanticAudit']
    adjudication = audit['adjudication']
    ordinary, cues, credits = {}, defaultdict(dict), {}
    counts = Counter()
    covered = set()
    next_reading = 1
    for ref in adjudication['receipts']:
        receipt = load(pin(**ref))
        start, end = receipt['readingReceiptRange']
        assert start == next_reading
        next_reading = end + 1
        overrides = {
            decision['proposal']: {k: decision[k] for k in ('reason', 'wording') if k in decision}
            for decision in receipt['decisions'] if decision['decision'] != 'accept'
        }
        assert build_receipt(locale, start, end, overrides, receipt['observation']) == receipt
        _, pending = proposals(audit, start, end)
        assert covered.isdisjoint(pending)
        covered.update(pending)
        counts.update(receipt['counts'])
        for decision in receipt['decisions']:
            if decision['decision'] == 'reject':
                continue
            finding = pending[decision['proposal']]
            identity = finding['stableId']
            wording = decision.get('wording', finding['proposedWording'])
            if 'label' in finding:
                label = finding['label']
                assert label not in credits
                credits[label] = wording
            elif 'cue' in finding:
                index = str(finding['cue'])
                assert index not in cues[identity]
                cues[identity][index] = wording
            elif 'cues' in finding:
                indices = list(map(str, finding['cues']))
                assert len(indices) == len(wording) and cues[identity].keys().isdisjoint(indices)
                cues[identity].update(zip(indices, wording))
            else:
                assert identity not in ordinary
                ordinary[identity] = wording
    assert next_reading - 1 == len(audit['receipts']) == adjudication['readingReceiptsChecked']
    assert len(covered) == adjudication['decisions'] == audit['readingCoverage']['proposals']
    assert dict(counts) == adjudication['counts']
    return ordinary, cues, credits


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT)

    assert git('branch', '--show-current').strip() == b'main'
    assert not git('status', '--porcelain'), 'Use a clean canonical checkout'
    head = git('rev-parse', 'HEAD').decode().strip()
    frozen = {}
    documents = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def ref(path):
        path = (ROOT / path).resolve()
        return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    def document(path):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(ROOT / HUNGARIAN), path
        if path not in documents:
            documents[path] = load(pin(path))
        return documents[path]

    locale = load(pin(CHECKPOINT))['locales']['hu']
    audit = locale['semanticAudit']
    baseline = load(pin(**audit['baseline']))
    baseline_verification = load(pin(**baseline['verification']))
    assert baseline['target'] == locale['draft']['compiledLang']
    for reference in baseline['frozenInputs']:
        pin(**reference)
    source = parse_lang(pin(**baseline['source']))
    original = pin(**baseline['target'])
    before = parse_lang(original)
    assert build_lang(before) == original
    target = [row.copy() for row in before]
    owners, reasons, _ = authoring_index(baseline_verification, pin)
    ordinary, cue_edits, credit_edits = collect_edits(locale, pin)

    adjudication = audit['adjudication']
    supplement_ref = adjudication['dependentWording']
    supplemental = load(pin(supplement_ref['path'], supplement_ref['sha256']))
    assert supplemental['baseline'] == audit['baseline'] and supplemental['model'] == baseline['model']
    supplement = supplemental['wording']
    assert len(supplement) == supplement_ref['units'] and supplement.keys() <= owners.keys()
    for identity, entry in supplement.items():
        i = ordinal(identity)
        previous = ordinary.get(identity, before[i]['value'])
        assert entry['predecessor'] == ('adjudicated' if identity in ordinary else 'baseline')
        assert entry['predecessorTargetUtf16Sha256'] == fingerprint(previous)
        assert entry['sourceUtf16Sha256'] == fingerprint(source[i]['value'])
        assert entry['reason'].strip() and entry['relatedIds']
        assert identity not in entry['relatedIds'] and set(entry['relatedIds']) <= owners.keys()
        assert entry['wording'] != previous
        ordinary[identity] = entry['wording']

    protection = load(pin(**baseline['protection']))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in protection['spans']}
    assert not ordinary.keys() & (locks.keys() | reasons.keys())
    builder.apply_values(ordinary, {}, source, target, spans, locks)
    for identity, wording in ordinary.items():
        containing = document(owners[identity])['translations']
        assert containing[identity] == before[ordinal(identity)]['value']
        containing[identity] = wording

    for identity, edits in cue_edits.items():
        i = ordinal(identity)
        sheet_path = load(pin(owners[identity]))['subtitleCues']
        sheet = document(sheet_path)['tracks'][identity]['cues']
        src = source[i]['value']
        assert apply_authored_cues(src, sheet) == before[i]['value']
        sheet.update(edits)
        target[i]['value'] = apply_authored_cues(src, sheet)
        assert frame(src) == frame(target[i]['value'])

    contract = load(pin(DEFAULT_CONTRACT))
    credit_id = contract['sourceId']
    if credit_edits:
        index = ordinal(credit_id)
        headings_path = load(pin(owners[credit_id]))['creditsHeadings']
        sheet = document(headings_path)
        headings = sheet['headingsBySource']
        assert not credit_edits.keys() & set(sheet['intentionalUnchanged'])

        def credits_value():
            values = {span['id']: headings[span['source']] for span in contract['editableSpans']}
            return apply_authored_headings(source[index]['value'], values, contract)

        assert credits_value() == before[index]['value']
        headings.update(credit_edits)
        target[index]['value'] = credits_value()
    validate_target(source, target)
    changed = [f'english.lang:{i}' for i, (a, b) in enumerate(zip(before, target)) if a != b]
    assert set(changed) == ordinary.keys() | cue_edits.keys() | ({credit_id} if credit_edits else set())
    expected = build_lang(target)

    config_path = (ROOT / HUNGARIAN / 'translation.json').resolve()
    config = document(config_path)
    case_ref = config['pretranslation']['specialSceneDecisions']
    previous_case_ref = case_ref.copy()
    pin(**previous_case_ref)
    special = document(case_ref['path'])
    touched_cases = {}
    changed_ids = set(changed)
    for case in load(pin(**baseline['specialScenes']))['cases']:
        record = special['cases'][case['id']]
        assert record['targetValuesSha256'] == case_values_sha256(case, before)
        new_hash = case_values_sha256(case, target)
        touched = [identity for identity in case['sourceIds'] if identity in changed_ids]
        assert bool(touched) == (new_hash != record['targetValuesSha256'])
        if touched:
            touched_cases[case['id']] = touched
            record['targetValuesSha256'] = new_hash
        for batch in record['wordingBatches']:
            path = (ROOT / batch['path']).resolve()
            pin(path, batch['sha256'])
            if path in documents:
                batch['sha256'] = sha(encode(documents[path]))
    special['coordinatorSemanticRebinding'] = {
        'previousDecision': previous_case_ref, 'baseline': audit['baseline'],
        'compiledLangSha256': sha(expected), 'changedCases': list(touched_cases),
        'status': 'Corrections verified structurally. Exact dependency reread and independent acceptance pending.',
    }
    case_ref['sha256'] = sha(encode(special))
    writes = {path: encode(doc) for path, doc in documents.items()}
    for path, data in writes.items():
        assert frozen[path] != data and git('show', f'{head}:{path.relative_to(ROOT)}') == frozen[path], path

    read_bytes = Path.read_bytes

    def read_planned(path):
        planned = writes.get(path.resolve())
        return planned if planned is not None else read_bytes(path)

    def compile_to(folder):
        with patch.object(sys, 'argv', [builder.__file__, '--output', str(folder)]):
            builder.main('hu', 'translation.json')
        verification = load((folder / 'verification.json').read_bytes())
        assert (ROOT / verification['artifact']).read_bytes() == expected
        for key in ('totalRecords', 'authoredDispositions', 'changedRecords', 'unchangedDispositions',
                    'wholeValueLocksChecked', 'completeDraftCases', 'targetGlossaryLayerSha256'):
            assert verification[key] == baseline_verification[key], key
        return {key: value for key, value in verification.items() if key != 'artifact'}

    output.mkdir()
    with patch.object(Path, 'read_bytes', read_planned):
        planned = compile_to(output / 'overlay-build')
    assert git('rev-parse', 'HEAD').decode().strip() == head and not git('status', '--porcelain')
    plan = {
        'baseCommit': head, 'baseline': audit['baseline'], 'compiledLangSha256': sha(expected),
        'files': [{'path': str(path.relative_to(ROOT)), 'beforeSha256': sha(frozen[path]),
                   'afterSha256': sha(data)} for path, data in sorted(writes.items())],
    }
    report = {
        'schemaVersion': 1, 'locale': 'hu', 'sourceCommit': head, 'source': baseline['source'],
        'baseline': audit['baseline'], 'beforeLang': baseline['target'], 'native': baseline['native'],
        'changedLang': changed, 'creditLabels': list(credit_edits),
        'subtitleCueChanges': {identity: sorted(map(int, edits)) for identity, edits in cue_edits.items()},
        'specialSceneChanges': touched_cases, 'findingsDecided': adjudication['decisions'],
        'adjudicationReceipts': adjudication['receipts'], 'dependentWording': supplement_ref,
        'overlayVerification': ref(output / 'overlay-build/verification.json'),
        'applied': args.apply, 'completeAdjudication': True,
    }
    if args.apply:
        def temp_path(path):
            return path.with_name('.' + path.name + '.hu-semantic')

        def write_one(path, raw):
            with temp_path(path).open('xb') as stream:
                stream.write(raw)
            assert path.read_bytes() == frozen[path]
            temp_path(path).replace(path)

        assert all(not temp_path(path).exists() for path in writes)
        receipt = output / 'applied.json'
        write_rebind_outputs(writes, frozen, receipt, encode(plan), write_one)
        assert compile_to(output / 'build') == compile_to(output / 'rebuild') == planned
        assert all(path.read_bytes() == data for path, data in writes.items())
        assert all(ref(item['path']) == item for item in baseline['native'].values())
        verification = output / 'build/verification.json'
        report.update({
            'afterLang': ref(load(verification.read_bytes())['artifact']),
            'configuration': ref(config_path), 'specialSceneDecisions': case_ref,
            'buildVerification': ref(verification),
            'rebuildVerification': ref(output / 'rebuild/verification.json'),
            'sourceWriteReceipt': ref(receipt),
        })
    else:
        (output / 'preview-plan.json').write_bytes(encode(plan))
    manifest = output / 'corrections.json'
    manifest.write_bytes(encode(report))
    print(len(changed), 'changed LANG records;', len(writes), 'files;', ref(manifest))


if __name__ == '__main__':
    main()
