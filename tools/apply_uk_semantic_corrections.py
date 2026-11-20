#!/usr/bin/env python3
"""Apply and reproduce the adjudicated Ukrainian correction delta."""
import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from build_es419_draft import ROOT, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_native_text_patch import patch_literal_data
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from prepare_zh_tw_review_bundle import authoring_index
from prepare_source_handoff import TOKEN
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target

LOCALE = ROOT / 'localization/locales/uk'
DIST = ROOT / 'dist'


def ref(path, raw=None):
    path = ROOT / path
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes() if raw is None else raw)}


def fingerprint(value):
    return sha(value.encode('utf-16-le', 'surrogatepass'))


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def adjudicated_edits(state, baseline, rows, pin):
    audit = state['adjudication']
    assert state['status'] == audit['status'] == 'complete'
    assert state['nextPacket'] is None and audit['nextReadingReceipt'] is None
    readings = state['receipts']
    findings = {}
    covered = set()
    for pos, receipt in enumerate(readings, 1):
        reading = load(pin(**receipt))
        assert reading['baseline'] == state['baseline'] and reading['model'] == baseline['model']
        for packet in reading['packets']:
            ids = packet['reviewedIds']
            assert len(set(ids)) == len(ids) and not covered.intersection(ids)
            assert packet['targetUtf16Sha256'] == {i: rows[i]['targetUtf16Sha256'] for i in ids}
            covered.update(ids)
            for finding in packet['findings']:
                identity = finding['id']
                assert identity in ids and identity not in findings
                findings[identity] = (pos, finding['proposedTarget'])
    assert covered == rows.keys() and len(findings) == state['findings']
    proposed = set()
    edits = {}
    supplemental = set()
    expected_first = 1
    for receipt in audit['receipts']:
        record = load(pin(**receipt))
        assert record['baseline'] == state['baseline'] and record['model'] == baseline['model']
        first, last = record['readingReceiptRange']
        assert first == expected_first and first <= last <= len(readings)
        assert record['readingReceipts'] == readings[first - 1:last]
        expected_first = last + 1
        for decision in record['decisions']:
            identity, mode = decision['id'], decision['decision']
            row = rows[identity]
            assert identity not in proposed | supplemental
            assert decision['sourceUtf16Sha256'] == row['sourceUtf16Sha256'] == fingerprint(row['source'])
            assert decision['reviewedTargetUtf16Sha256'] == row['targetUtf16Sha256'] == fingerprint(row['target'])
            assert decision['reason'].strip() and decision['dependencies']
            if mode == 'supplemental':
                assert identity not in findings
                supplemental.add(identity)
            else:
                pos, suggestion = findings[identity]
                assert first <= pos <= last
                assert mode in ('accept', 'revise', 'reject')
                proposed.add(identity)
                if mode == 'reject':
                    assert 'target' not in decision
                    continue
                assert (decision['target'] == suggestion) == (mode == 'accept')
            assert decision['target'] != row['target']
            edits[identity] = decision
    assert expected_first == len(readings) + 1 and proposed == findings.keys()
    assert len(proposed) == audit['findingsDecided'] and len(supplemental) == audit['supplementalChanges']
    amendment = load(pin(**audit['buildPreflightAmendment']))
    assert amendment['baseline'] == state['baseline']
    for item in amendment['decisions']:
        identity = item['id']
        old = edits[identity]
        original = load(pin(**item['previousReceipt']))
        assert item['previousReceipt'] in audit['receipts'] and old in original['decisions']
        assert item['previousTargetUtf16Sha256'] == fingerprint(old['target'])
        assert item['reason'].strip()
        edits[identity] = dict(old, target=item['target'])
    for identity, decision in edits.items():
        source = rows[identity]['source']
        digits = lambda value: Counter(re.findall(r'\d+', TOKEN.sub('', value)))
        assert digits(source) == digits(decision['target']), identity
    return edits


def native_correction(baseline, rows, edits, document, pin):
    native = baseline['native']
    authored = document(**native['authored'])
    static = document(**native['staticVerification'])
    original = pin(**static['original'])
    original_edits = dict((item['id'], item) for item in authored['edits'])
    assert len(original_edits) == len(authored['edits']) == len(rows)
    assert static['authored'] == native['authored']
    _, original_proof = patch_literal_data(original, authored)
    assert original_proof['targetSha256'] == static['targetSha256']
    unchanged = authored['intentionalUnchanged']
    for identity, decision in edits.items():
        entry = original_edits[identity]
        row = rows[identity]
        assert (entry['sourceSpan'], entry['source'], entry['target']) == (
            row['sourceSpan'], row['source'], row['target'])
        assert decision['target'] == row['source']
        start, end = row['sourceSpan']
        assert original[start:end].decode('utf-16le') == row['source']
        unchanged[identity] = decision['reason']
    authored['edits'] = [r for r in authored['edits'] if r['id'] not in unchanged]
    authored['status'] = 'Coordinator-corrected native display draft'
    candidate, proof = patch_literal_data(original, authored)
    assert set(proof['changedSourceIds']) | unchanged.keys() == rows.keys()
    expected = {i: edits[i]['target'] if i in edits else r['target'] for i, r in rows.items()}
    replacements = {r['id']: r['target'] for r in authored['edits']}
    for identity, row in rows.items():
        start, end = row['sourceSpan']
        assert replacements.get(identity, row['source']) == expected[identity]
        assert candidate[start:end].decode('utf-16le').rstrip('\0') == expected[identity]
    oversized = load(encode(authored))
    control = oversized['edits'][0]
    control['target'] = control['source'] + '!'
    try:
        patch_literal_data(original, oversized)
    except ValueError as error:
        assert str(error) == 'native target exceeds its fixed source slot'
    else:
        raise ValueError('Oversized native target passed')
    previous_authored = static['authored']
    static.update(proof, authored=ref(previous_authored['path'], encode(authored)),
                  intentionalUnchanged=unchanged,
                  negativeControl={'sourceId': control['id'],
                                   'rejection': 'native target exceeds its fixed source slot'})
    return {**native, 'authored': static['authored'],
            'staticVerification': ref(native['staticVerification']['path'], encode(static))}


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output.resolve()
    assert output.is_relative_to(DIST) and output != DIST and not output.exists()
    head = git('rev-parse', 'HEAD').decode().strip()
    status = git('status', '--porcelain').splitlines()
    assert git('branch', '--show-current').strip() == b'main'
    assert all(line == b'?? tools/apply_uk_semantic_corrections.py' for line in status)
    frozen = {}
    documents = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def document(path, sha256=None):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(LOCALE)
        raw = pin(path, sha256)
        if path not in documents:
            documents[path] = load(raw)
        return documents[path]

    draft = load(pin('localization/CHECKPOINT.json'))['locales']['uk']['draft']
    state = draft['semanticAudit']
    baseline = load(pin(**state['baseline']))
    assert draft['artifact'] == baseline['target'] and draft['verification'] == baseline['verification']
    paired_path = Path(state['baseline']['path']).with_name('paired-corpus.jsonl')
    paired = pin(paired_path, baseline['outputs'][paired_path.name]['sha256'])
    rows = {row['id']: row for row in map(load, paired.splitlines())}
    assert len(rows) == baseline['records'] == state['total'] == 23479
    edits = adjudicated_edits(state, baseline, rows, pin)
    source = parse_lang(pin(**baseline['source']))
    before = parse_lang(pin(**baseline['target']))
    after = [dict(row) for row in before]
    build = load(pin(**baseline['verification']))
    owners, _, _ = authoring_index(build, pin)
    native_rows = {i: r for i, r in rows.items() if r['ordinal'] is None}
    native_edits = {i: edits[i] for i in native_rows if i in edits}
    assert len(native_rows) == 4 and baseline['native'] == draft['nativeDisplayDraft']
    native = native_correction(baseline, native_rows, native_edits, document, pin)

    subtitle_delta = {}
    for identity, decision in edits.items():
        if identity in native_rows:
            continue
        i = ordinal(identity)
        row = rows[identity]
        src, old, new = source[i]['value'], before[i]['value'], decision['target']
        assert (src, old, owners[identity]) == (row['source'], row['target'], row['owner'])
        assert not row['wholeValueLock'] and not row['intentionalUnchanged'] and src != new and src != old
        after[i]['value'] = new
        batch = load(pin(owners[identity]))
        if i in TRACKS:
            sheet = document(batch['subtitleCues'])['tracks'][identity]
            assert apply_authored_cues(src, sheet['cues']) == old
            updated = {str(cue['index']): cue['text'] for cue in cues(new)}
            assert apply_authored_cues(src, updated) == new
            delta = [int(k) for k, v in updated.items() if sheet['cues'][k] != v]
            assert delta == decision['changedCues']
            sheet['cues'] = updated
            subtitle_delta[identity] = delta
        else:
            owner = document(owners[identity])
            assert owner['translations'][identity] == old
            owner['translations'][identity] = new
    validate_target(source, after)
    expected = build_lang(after)
    changed = [f'english.lang:{i}' for i, (old, new) in enumerate(zip(before, parse_lang(expected)))
               if old['value'] != new['value']]
    assert set(changed) == edits.keys() - native_rows.keys()

    config = document(**draft['configuration'])
    special_ref = config['pretranslation']['specialSceneDecisions']
    previous_special = special_ref.copy()
    special = document(**special_ref)
    cases = load(pin('localization/source/special-scenes.json', build['registrySha256']))['cases']
    affected = {}
    for case in cases:
        record = special['cases'][case['id']]
        old, new = (case_values_sha256(case, lang) for lang in (before, after))
        assert record['targetValuesSha256'] == old
        touched = [i for i in case['sourceIds'] if i in edits]
        assert bool(touched) == (old != new)
        if touched:
            affected[case['id']] = touched
            record['targetValuesSha256'] = new
    special['coordinatorEditorialRebinding'] = {
        'baseCommit': head, 'previousDecision': previous_special, 'semanticBaseline': state['baseline'],
        'compiledLangSha256': sha(expected), 'changedCases': list(affected),
        'status': 'Coordinator corrections applied. Independent dependency review pending.',
    }
    special_ref['sha256'] = sha(encode(special))
    writes = {path: encode(doc) for path, doc in documents.items()}
    for path, raw in writes.items():
        assert frozen[path] != raw
        assert git('show', f'{head}:{path.relative_to(ROOT)}') == frozen[path]

    read_bytes = Path.read_bytes

    def read_overlay(path):
        return writes[path.resolve()] if path.resolve() in writes else read_bytes(path)

    def compile_to(folder):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(folder)]):
            builder.main('uk', 'translation.json')
        result = load((folder / 'verification.json').read_bytes())
        assert (ROOT / result['artifact']).read_bytes() == expected
        for k in ('totalRecords', 'authoredDispositions', 'changedRecords', 'unchangedDispositions',
                  'wholeValueLocksChecked', 'completeDraftCases'):
            assert result[k] == build[k], k
        return result

    def temporary(path):
        return path.with_name(f'.{path.name}.uk-editorial')

    def write_one(path, raw):
        with temporary(path).open('xb') as stream:
            stream.write(raw)
        assert path.read_bytes() == frozen[path]
        temporary(path).replace(path)

    output.mkdir()
    with patch.object(Path, 'read_bytes', read_overlay):
        planned = compile_to(output / 'overlay-build')
    assert git('rev-parse', 'HEAD').decode().strip() == head
    assert git('status', '--porcelain').splitlines() == status
    assert all(not temporary(path).exists() for path in writes)
    plan = {'baseCommit': head, 'semanticBaseline': state['baseline'], 'compiledLangSha256': sha(expected),
            'files': [{'path': str(path.relative_to(ROOT)), 'beforeSha256': sha(frozen[path]),
                       'afterSha256': sha(raw)} for path, raw in sorted(writes.items())]}
    write_rebind_outputs(writes, frozen, output / 'applied.json', encode(plan), write_one)
    normal, repeated = [compile_to(output / name) for name in ('build', 'rebuild')]
    assert all({k: v for k, v in check.items() if k != 'artifact'} ==
               {k: v for k, v in normal.items() if k != 'artifact'} for check in (planned, repeated))
    assert all(path.read_bytes() == raw for path, raw in writes.items())
    report = {'schemaVersion': 1, 'locale': 'uk', 'sourceCommit': head, 'source': baseline['source'],
              'semanticBaseline': state['baseline'], 'beforeLang': baseline['target'],
              'afterLang': ref(normal['artifact']), 'adjudicationReceipts': state['adjudication']['receipts'],
              'adjudicationAmendment': state['adjudication']['buildPreflightAmendment'],
              'changedLang': changed, 'changedNative': list(native_edits),
              'subtitleCueChanges': subtitle_delta, 'specialSceneChanges': affected,
              'configuration': ref(draft['configuration']['path']), 'specialSceneDecisions': special_ref,
              'buildVerification': ref(output / 'build/verification.json'),
              'rebuildVerification': ref(output / 'rebuild/verification.json'),
              'writeReceipt': ref(output / 'applied.json'), 'native': native,
              'unchangedWholeValueLocks': normal['wholeValueLocksChecked'],
              'boundary': 'Coordinator verification complete. Independent and runtime checks pending.'}
    file = output / 'corrections.json'
    with file.open('xb') as stream:
        stream.write(encode(report))
    print(f'{len(changed)} LANG and {len(native_edits)} native corrections verified in {len(writes)} files', ref(file))


if __name__ == '__main__':
    main()
