#!/usr/bin/env python3
"""Preflight adjudicated Czech corrections and apply only the complete set."""
import argparse
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from build_es419_draft import ROOT, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from verify_cs_semantic_adjudication import verify

LOCALE = ROOT / 'localization/locales/cs'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    assert git('branch', '--show-current').strip() == b'main'
    head = git('rev-parse', 'HEAD').decode().strip()
    initial_status = git('status', '--porcelain')
    if args.apply:
        assert not initial_status, 'Application requires a clean canonical checkout'
    frozen = {}
    documents = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def identity_ref(path):
        path = (ROOT / path).resolve()
        return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    def document(path):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(LOCALE), path
        if path not in documents:
            documents[path] = load(pin(path))
        return documents[path]

    locale = load(pin(CHECKPOINT))['locales']['cs']
    audit = locale['semanticAudit']
    counts = verify(locale)
    complete = (counts['nextReadingReceipt'] == len(audit['receipts']) + 1
                and counts['findingsDecided'] == audit['pendingFindings'])
    assert not args.apply or complete, 'Complete every adjudication before applying'
    receipts = audit['adjudication']['receipts']
    baseline_ref = audit['baseline']
    baseline = load(pin(**baseline_ref))
    for ref in baseline['frozenInputs']:
        pin(**ref)
    decisions = {}
    for ref in receipts:
        for decision in load(pin(**ref))['decisions']:
            if decision['decision'] != 'reject':
                decisions[decision['id']] = decision
    assert decisions
    source = parse_lang(pin(**baseline['source']))
    before_raw = pin(**baseline['target'])
    before = parse_lang(before_raw)
    assert build_lang(before) == before_raw
    target = [row.copy() for row in before]
    build = load(pin(**baseline['verification']))
    owners, reasons, _ = authoring_index(build, pin)
    contract = load(pin(DEFAULT_CONTRACT))
    credit_id = contract['sourceId']
    span_sources = {r['id']: r['source'] for r in contract['editableSpans']}
    ordered = sorted(decisions, key=ordinal)
    changed_cues, changed_headings = {}, {}
    for identity in ordered:
        decision = decisions[identity]
        index = ordinal(identity)
        old, src = before[index]['value'], source[index]['value']
        new = decision['target']
        path = owners[identity]
        owner = load(pin(path))
        if index in TRACKS:
            sheet = document(owner['subtitleCues'])['tracks'][identity]['cues']
            assert apply_authored_cues(src, sheet) == old
            sheet.update(decision['cueEdits'])
            assert apply_authored_cues(src, sheet) == new
            changed_cues[identity] = decision['changedCues']
        elif identity == credit_id:
            sheet = document(owner['creditsHeadings'])
            headings = sheet['headingsBySource']
            assert apply_authored_headings(src, {k: headings[v] for k, v in span_sources.items()}, contract) == old
            for span, wording in decision['headingEdits'].items():
                name = span_sources[span]
                assert name not in sheet['intentionalUnchanged'] and headings[name] != wording
                headings[name] = wording
            assert apply_authored_headings(src, {k: headings[v] for k, v in span_sources.items()}, contract) == new
            changed_headings.update(decision['headingEdits'])
        else:
            assert identity not in reasons and owner['translations'][identity] == old
            document(path)['translations'][identity] = new
        target[index]['value'] = new
    assert ordered == [f'english.lang:{i}' for i, (a, b) in enumerate(zip(before, target)) if a != b]
    expected = build_lang(target)
    assert [r['value'] for r in parse_lang(expected)] == [r['value'] for r in target]

    config_path = LOCALE / 'translation.json'
    config = document(config_path)
    case_ref = config['pretranslation']['specialSceneDecisions']
    previous_case_ref = case_ref.copy()
    pin(**previous_case_ref)
    special = document(case_ref['path'])
    touched_cases = {}
    assert baseline['specialScenes']['sha256'] == build['registrySha256']
    for case in load(pin(**baseline['specialScenes']))['cases']:
        record = special['cases'][case['id']]
        old, new = (case_values_sha256(case, rows) for rows in (before, target))
        assert old == record['targetValuesSha256']
        touched = [i for i in case['sourceIds'] if i in decisions]
        assert bool(touched) == (old != new)
        if touched:
            touched_cases[case['id']] = touched
            record['targetValuesSha256'] = new
    special['coordinatorSemanticRebinding'] = {
        'previousDecision': previous_case_ref, 'baseline': baseline_ref, 'adjudicationReceipts': receipts,
        'changedCases': list(touched_cases), 'compiledLangSha256': sha(expected),
        'status': 'Coordinator corrections. Exact dependency reread and independent acceptance pending.',
    }
    case_ref['sha256'] = sha(encode(special))
    writes = {path: encode(doc) for path, doc in documents.items()}
    for path, raw in writes.items():
        assert frozen[path] != raw and git('show', f'{head}:{path.relative_to(ROOT)}') == frozen[path], path

    read_bytes = Path.read_bytes

    def read_planned(path):
        planned = writes.get(path.resolve())
        return planned if planned is not None else read_bytes(path)

    def compile_to(folder):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(folder)]):
            builder.main('cs', 'translation.json')
        result = load((folder / 'verification.json').read_bytes())
        assert (ROOT / result['artifact']).read_bytes() == expected
        for key in ('totalRecords', 'authoredDispositions', 'wholeValueLocksChecked', 'completeDraftCases',
                    'changedRecords', 'unchangedDispositions', 'targetGlossaryLayerSha256'):
            assert result[key] == build[key], key
        return {key: value for key, value in result.items() if key != 'artifact'}

    output.mkdir()
    with patch.object(Path, 'read_bytes', read_planned):
        planned = compile_to(output / 'overlay-build')
    assert git('rev-parse', 'HEAD').decode().strip() == head
    assert git('status', '--porcelain') == initial_status
    assert all(path.read_bytes() == raw for path, raw in frozen.items())
    plan = {
        'baseCommit': head, 'baseline': baseline_ref, 'compiledLangSha256': sha(expected),
        'files': [{'path': str(path.relative_to(ROOT)), 'beforeSha256': sha(frozen[path]),
                   'afterSha256': sha(raw)} for path, raw in sorted(writes.items())],
    }
    report = {
        'schemaVersion': 1, 'locale': 'cs', 'sourceCommit': head, 'source': baseline['source'],
        'baseline': baseline_ref, 'beforeLang': baseline['target'], 'native': baseline['native'],
        'changedLang': ordered, 'creditSpans': list(changed_headings),
        'subtitleCueChanges': changed_cues, 'specialSceneChanges': touched_cases,
        'adjudicationReceipts': receipts, 'findingsDecided': counts['findingsDecided'],
        'overlayVerification': identity_ref(output / 'overlay-build/verification.json'),
        'applied': args.apply, 'completeAdjudication': complete,
    }
    if args.apply:
        def temp_path(path):
            return path.with_name('.' + path.name + '.cs-semantic')

        def write_one(path, raw):
            with temp_path(path).open('xb') as stream:
                stream.write(raw)
            assert path.read_bytes() == frozen[path]
            temp_path(path).replace(path)

        assert all(not temp_path(path).exists() for path in writes)
        receipt = output / 'applied.json'
        write_rebind_outputs(writes, frozen, receipt, encode(plan), write_one)
        assert compile_to(output / 'build') == compile_to(output / 'rebuild') == planned
        assert all(path.read_bytes() == raw for path, raw in writes.items())
        for ref in baseline['native'].values():
            assert identity_ref(ref['path']) == ref
        verification = output / 'build/verification.json'
        report.update({
            'afterLang': identity_ref(load(verification.read_bytes())['artifact']),
            'configuration': identity_ref(config_path), 'specialSceneDecisions': case_ref,
            'buildVerification': identity_ref(verification),
            'rebuildVerification': identity_ref(output / 'rebuild/verification.json'),
            'sourceWriteReceipt': identity_ref(receipt),
        })
    else:
        (output / 'preview-plan.json').write_bytes(encode(plan))
    manifest = output / 'corrections.json'
    manifest.write_bytes(encode(report))
    print(len(ordered), 'changed LANG records;', len(writes), 'files;', identity_ref(manifest))


if __name__ == '__main__':
    main()
