#!/usr/bin/env python3
"""Apply the exact Arabic semantic adjudication and verify the rebuilt LANG."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from build_es419_draft import ROOT, apply_values, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from prepare_ar_semantic_baseline import fingerprint
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target

LOCALE = ROOT / 'localization/locales/ar'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
DIST = ROOT / 'dist'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    assert not output.exists() and DIST in output.parents
    assert git('branch', '--show-current').strip() == b'main'
    head = git('rev-parse', 'HEAD').decode().strip()
    initial_status = git('status', '--porcelain')
    assert initial_status in (b'', b'?? tools/apply_ar_semantic_corrections.py\n')
    frozen = {}

    def pin(path, digest=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert digest is None or sha(raw) == digest, path
        return raw

    def pinned(ref):
        return pin(ref['path'], ref['sha256'])

    def ref(path):
        path = (ROOT / path).resolve()
        return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    full_checkpoint = load(pin(CHECKPOINT))
    locale = full_checkpoint['locales']['ar']
    audit = locale['semanticAudit']
    adjudication = audit['adjudication']
    baseline_ref = audit['deterministicPreflight']['baseline']
    baseline = load(pinned(baseline_ref))
    for item in baseline['frozenInputs']:
        pinned(item)

    readings = audit['receipts']
    assert adjudication['nextReadingReceipt'] == len(readings) + 1
    proposals = {}
    visited = set()
    for item in readings:
        reading = load(pinned(item))
        assert reading['baseline'] == baseline_ref and reading['target'] == baseline['target']
        assert reading['model'] == baseline['model']
        for packet in reading['packets']:
            members = packet['reviewedIds']
            assert not visited.intersection(members)
            visited.update(members)
            for finding in packet['findings']:
                identity = finding['id']
                assert identity in members and identity not in proposals
                proposals[identity] = finding
    assert len(visited) == audit['coverage']['units']
    assert len(proposals) == audit['proposedCorrections'] == adjudication['findingsDecided']
    assert ids_hash(sorted(proposals, key=ordinal)) == audit['fullReadingVerification']['proposedIdsSha256']

    decisions = {}
    next_receipt = 1
    for item in adjudication['receipts']:
        receipt = load(pinned(item))
        assert receipt['baseline'] == baseline_ref and receipt['model'] == baseline['model']
        start, end = receipt['readingReceiptRange']
        assert next_receipt == start <= end <= len(readings)
        assert receipt['readingReceipts'] == readings[start - 1:end]
        next_receipt = end + 1
        for decision in receipt['decisions']:
            identity = decision['id']
            mode = decision['decision']
            assert identity not in decisions and identity in visited
            assert (identity not in proposals) == (mode == 'supplemental')
            assert set(decision['dependencies']['relatedIds']) <= visited and decision['reason'].strip()
            decisions[identity] = decision
    assert next_receipt == len(readings) + 1
    assert set(proposals) <= decisions.keys()
    assert Counter(d['decision'] for d in decisions.values()) == adjudication['decisionsByType']

    before_raw = pinned(baseline['target'])
    source = parse_lang(pinned(baseline['source']))
    before = parse_lang(before_raw)
    assert len(source) == len(before) == audit['coverage']['units'] - audit['coverage']['nativeDisplayUnits']
    assert build_lang(before) == before_raw
    target = [row.copy() for row in before]
    protection = load(pinned(baseline['protection']))
    locks = {r['id']: r['value'] for r in protection['wholeValueLocks']}
    spans = {r['id']: r['spans'] for r in protection['spans']}
    build = load(pinned(baseline['verification']))
    owners, reasons, _ = authoring_index(build, pin)
    documents = {}

    def document(path):
        path = (ROOT / path).resolve()
        assert LOCALE in path.parents, path
        if path not in documents:
            documents[path] = load(pin(path))
        return documents[path]

    contract = load(pin(DEFAULT_CONTRACT))
    credit_id = contract['sourceId']
    span_sources = {r['id']: r['source'] for r in contract['editableSpans']}
    changed = {}
    reclassified = {}
    changed_cues = {}
    changed_headings = {}
    for identity, decision in sorted(decisions.items(), key=lambda item: ordinal(item[0])):
        i = ordinal(identity)
        src, old = source[i]['value'], before[i]['value']
        assert fingerprint(src) == decision['sourceUtf16Sha256']
        assert fingerprint(old) == decision['reviewedTargetUtf16Sha256']
        if decision['decision'] == 'reject':
            continue
        new = decision['target']
        assert old != new != src
        changed[identity] = new
        owner_path = owners[identity]
        if i in TRACKS:
            owner = load(pin(owner_path))
            sheet = document(owner['subtitleCues'])['tracks'][identity]['cues']
            assert apply_authored_cues(src, sheet) == old
            for cue, text in decision['cueEdits'].items():
                assert sheet[cue] != text
                sheet[cue] = text
            assert apply_authored_cues(src, sheet) == new
            changed_cues[identity] = decision['changedCues']
        elif identity == credit_id:
            owner = load(pin(owner_path))
            sheet = document(owner['creditsHeadings'])
            headings = sheet['headingsBySource']
            assert apply_authored_headings(src, {k: headings[v] for k, v in span_sources.items()}, contract) == old
            for span, text in decision['headingEdits'].items():
                name = span_sources[span]
                assert name not in sheet['intentionalUnchanged'] and headings[name] != text
                headings[name] = text
                changed_headings[span] = text
            assert apply_authored_headings(src, {k: headings[v] for k, v in span_sources.items()}, contract) == new
        else:
            owner = document(owner_path)
            assert owner['translations'][identity] == old
            if src == old:
                reclassified[identity] = owner['intentionalUnchanged'].pop(identity)
                assert reclassified[identity] == reasons[identity]
            else:
                assert identity not in reasons
            owner['translations'][identity] = new
    ordinary = {i: value for i, value in changed.items() if i != credit_id and i not in changed_cues}
    apply_values(ordinary, {}, source, target, spans, locks)
    for identity in [credit_id, *changed_cues]:
        if identity in changed:
            target[ordinal(identity)]['value'] = changed[identity]
    assert validate_target(source, target)
    assert list(changed) == [f'english.lang:{i}' for i, (old, new) in enumerate(zip(before, target)) if old != new]
    expected = build_lang(target)
    assert [(r['ordinal'], r['key'], r['value']) for r in parse_lang(expected)] == [
        (r['ordinal'], r['key'], r['value']) for r in target
    ]

    config_path = LOCALE / 'translation.json'
    config = document(config_path)
    decision_ref = config['pretranslation']['specialSceneDecisions']
    previous_decision_ref = decision_ref.copy()
    pinned(decision_ref)
    special = document(decision_ref['path'])
    affected = {}
    assert baseline['specialScenes']['sha256'] == build['registrySha256']
    for case in load(pinned(baseline['specialScenes']))['cases']:
        record = special['cases'][case['id']]
        old, new = (case_values_sha256(case, rows) for rows in (before, target))
        assert old == record['targetValuesSha256']
        touched = [i for i in case['sourceIds'] if i in changed]
        assert bool(touched) == (old != new)
        if touched:
            affected[case['id']] = touched
            record['targetValuesSha256'] = new
    special['coordinatorSemanticRebinding'] = {
        'previousDecision': previous_decision_ref,
        'baseline': baseline_ref,
        'adjudicationReceipts': adjudication['receipts'],
        'changedCases': list(affected), 'compiledLangSha256': sha(expected),
        'status': 'Coordinator changes applied. Independent dependency review pending.',
    }
    decision_ref['sha256'] = sha(encode(special))
    writes = {path: encode(doc) for path, doc in documents.items()}
    for path in writes:
        assert frozen[path] == encode(load(frozen[path])) and frozen[path] != writes[path], path
        assert git('show', f'{head}:{path.relative_to(ROOT)}') == frozen[path]

    read_bytes = Path.read_bytes

    def read_planned(path):
        return writes[path.resolve()] if path.resolve() in writes else read_bytes(path)

    def compile_to(folder):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(folder)]):
            builder.main('ar', 'translation.json')
        result = load((folder / 'verification.json').read_bytes())
        assert (ROOT / result['artifact']).read_bytes() == expected
        for key in ('totalRecords', 'authoredDispositions', 'wholeValueLocksChecked', 'completeDraftCases'):
            assert result[key] == build[key], key
        assert result['changedRecords'] == build['changedRecords'] + len(reclassified)
        assert result['unchangedDispositions'] == [i for i in build['unchangedDispositions'] if i not in reclassified]
        return result

    output.mkdir()
    with patch.object(Path, 'read_bytes', read_planned):
        planned = compile_to(output / 'overlay-build')
    assert git('rev-parse', 'HEAD').decode().strip() == head
    assert git('status', '--porcelain') == initial_status
    plan = {
        'baseCommit': head, 'baseline': baseline_ref, 'compiledLangSha256': sha(expected),
        'files': [{'path': str(path.relative_to(ROOT)), 'beforeSha256': sha(frozen[path]),
                   'afterSha256': sha(raw)} for path, raw in sorted(writes.items())],
    }

    def temp_path(path):
        return path.with_name('.' + path.name + '.ar-semantic')

    def write_one(path, raw):
        temporary = temp_path(path)
        with temporary.open('xb') as stream:
            stream.write(raw)
        assert path.read_bytes() == frozen[path]
        temporary.replace(path)

    assert all(not temp_path(path).exists() for path in writes)
    write_rebind_outputs(writes, frozen, output / 'applied.json', encode(plan), write_one)
    normal, repeated = [compile_to(output / name) for name in ('build', 'rebuild')]
    assert all({k: v for k, v in check.items() if k != 'artifact'} ==
               {k: v for k, v in normal.items() if k != 'artifact'} for check in (planned, repeated))
    assert all(path.read_bytes() == raw for path, raw in writes.items())
    assert all(ref(item['path']) == item for item in baseline['native'].values())
    actual = ref(normal['artifact'])
    report = {
        'schemaVersion': 1, 'locale': 'ar', 'sourceCommit': head, 'source': baseline['source'],
        'baseline': baseline_ref, 'beforeLang': baseline['target'], 'afterLang': actual,
        'native': baseline['native'], 'changedLang': list(changed), 'creditSpans': list(changed_headings),
        'reclassifiedDisplayDispositions': reclassified, 'subtitleCueChanges': changed_cues,
        'specialSceneChanges': affected, 'configuration': ref(config_path),
        'specialSceneDecisions': decision_ref, 'buildVerification': ref(output / 'build/verification.json'),
        'rebuildVerification': ref(output / 'rebuild/verification.json'),
        'sourceWriteReceipt': ref(output / 'applied.json'),
        'unchangedWholeValueLocks': normal['wholeValueLocksChecked'],
        'adjudicationReceipts': adjudication['receipts'],
        'boundary': 'Coordinator corrected corpus rebuilt twice. Independent review and runtime checks pending.',
    }
    manifest = output / 'corrections.json'
    manifest.write_bytes(encode(report))
    print(len(changed), 'corrected LANG records in', len(writes), 'authored files', ref(manifest))


if __name__ == '__main__':
    main()
