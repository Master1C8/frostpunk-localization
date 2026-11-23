#!/usr/bin/env python3
"""Apply adjudicated Ukrainian findings to their canonical authoring files."""
import argparse
from collections import defaultdict
from itertools import chain
from pathlib import Path
import sys
from unittest.mock import patch

import build_es419_draft as builder
from apply_uk_semantic_corrections import DIST, git, ref
from apply_zh_tw_editorial_corrections import check_edit, indexed
from build_es419_draft import ROOT, case_values_sha256, encode, load, ordinal, sha
from build_es419_vn_candidate import adapt_descriptor
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_native_text_patch import patch_literal_data
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target
from verify_uk_independent_review import (
    additional_packet_findings, finding_addenda, supplemental_observations, verify as verify_independent_review,
)
from verify_vi_independent_review import native_values


def verified_decisions(spec, closure_ref, pin):
    verified = load(pin(**spec['verification']))
    assert spec['locale'] == 'uk' and spec['closure'] == verified['closure'] == closure_ref
    index = load(pin(**verified['reviewIndex']))
    authorization = load(pin(**verified['authorization']))
    replay = verify_independent_review(verified['packetManifest'], authorization, index)
    assert all(verified[k] == v for k, v in replay.items()) and replay['findings'] > 0
    amendments = finding_addenda(index)
    groups = defaultdict(list)
    for receipt_ref in index['receipts']:
        receipt = load(pin(**{k: receipt_ref[k] for k in ('path', 'sha256')}))
        for finding in receipt['findings'] + receipt.get('contextOnlyEditorialObservations', []):
            if finding['id'] in amendments:
                amended_receipt, finding, _ = amendments[finding['id']]
                assert amended_receipt == receipt_ref
            groups[finding['id']].append((finding, receipt_ref))
    for finding, receipt_ref in chain(supplemental_observations(index), additional_packet_findings(index)):
        groups[finding['id']].append((finding, receipt_ref))
    decisions = indexed(spec['decisions'])
    assert decisions.keys() == groups.keys()
    for identity, decision in decisions.items():
        assert decision['reason'].strip()
        assert decision['decision'] in ('accept', 'revise', 'reject')
        assert (decision['decision'] == 'reject') == ('value' not in decision)
        for finding, receipt in groups[identity]:
            assert decision['reviewedTargetUtf16Sha256'] == finding['reviewedTargetUtf16Sha256']
            assert any(r['sha256'] == receipt['sha256'] for r in decision['reviewReceipts'])
        if decision['decision'] == 'accept':
            assert any(decision['value'] == finding['suggestedTarget'] for finding, _ in groups[identity])
    assert all(i in decisions for i in spec.get('creditSpanChanges', {}))
    return {i: v for i, v in decisions.items() if v['decision'] != 'reject'}


def update_credits(doc, source, previous, value, changes, contract):
    spans = defaultdict(list)
    for span in contract['editableSpans']:
        spans[span['source']].append(span['id'])
    headings = doc['headingsBySource']

    def assemble():
        return apply_authored_headings(source, {i: headings[text] for text, ids in spans.items() for i in ids}, contract)

    assert assemble() == previous
    assert changes and changes.keys() <= spans.keys()
    for heading, decision in changes.items():
        next_value, reason = check_edit(decision, heading, headings[heading])
        headings[heading] = next_value
        if reason:
            doc['intentionalUnchanged'][heading] = reason
        else:
            doc['intentionalUnchanged'].pop(heading, None)
    assert assemble() == value
    return [i for text in changes for i in spans[text]]


def update_lang(source, before, decisions, changes, build, document, pin):
    owners, unchanged, _ = authoring_index(build, pin)
    locks = {r['id'] for r in load(pin('localization/source/preserve-exactly.json',
                                       build['protectionSha256']))['wholeValueLocks']}
    updated = [dict(row) for row in before]
    subtitle_changes, credit_changes = {}, []
    for identity, edit in decisions.items():
        if identity not in owners:
            continue
        i = ordinal(identity)
        original, old = source[i]['value'], before[i]['value']
        value, reason = check_edit(edit, original, old)
        assert identity not in locks, identity
        updated[i]['value'] = value
        batch = load(pin(owners[identity]))
        if i in TRACKS:
            assert not reason
            sheet = document(batch['subtitleCues'])['tracks'][identity]
            assert apply_authored_cues(original, sheet['cues']) == old
            new_cues = {str(cue['index']): cue['text'] for cue in cues(value)}
            assert apply_authored_cues(original, new_cues) == value and new_cues.keys() == sheet['cues'].keys()
            subtitle_changes[identity] = [int(k) for k, v in new_cues.items() if v != sheet['cues'][k]]
            sheet['cues'] = new_cues
        elif source[i]['key'] == 'CREDITS':
            assert not reason
            credit_changes = update_credits(document(batch['creditsHeadings']), original, old, value,
                                            changes[identity], load(pin(DEFAULT_CONTRACT)))
        else:
            owner = document(owners[identity])
            assert owner['translations'][identity] == old
            dispositions = owner.get('intentionalUnchanged', {})
            assert dispositions.get(identity) == unchanged.get(identity)
            owner['translations'][identity] = value
            if reason:
                owner.setdefault('intentionalUnchanged', {})[identity] = reason
                unchanged[identity] = reason
            else:
                dispositions.pop(identity, None)
                unchanged.pop(identity, None)
    assert bool(changes) == bool(credit_changes)
    validate_target(source, updated)
    expected = build_lang(updated)
    decoded = parse_lang(expected)
    assert len(decoded) == len(before) and build_lang(decoded) == expected
    changed = [f'english.lang:{i}' for i, (a, b) in enumerate(zip(before, decoded)) if a['value'] != b['value']]
    assert set(changed) == decisions.keys() & owners.keys()
    return updated, expected, changed, subtitle_changes, credit_changes, unchanged


def refresh_native_descriptor(static, authored, original, original_ref, identity, pin):
    descriptor_path = Path(original_ref['path']).with_name('locales.json')
    descriptor = load(pin(descriptor_path, static['baseDescriptorSha256']))
    previous = tuple(descriptor['languages'])
    descriptor_bytes, readback = adapt_descriptor(original, descriptor, authored, identity, previous)
    assert readback['targetSha256'] == static['targetSha256']
    translated = load(descriptor_bytes)['languages']
    assert len(previous) == static['previousDescriptorsExact']
    assert translated['ArabicVN']['nativeRTLProbe'] is True
    assert not translated[identity['name']].get('nativeRTLProbe')
    static['descriptorSha256'] = sha(descriptor_bytes)


def update_native(state, edits, document, pin, identity=None):
    authored = document(**state['authored'])
    static = document(**state['staticVerification'])
    ledger = load(pin(**authored['sourceRoleLedger']))
    previous_values = native_values({'native': state['authored']})
    native_rows = {r['id']: r for r in ledger['rows'] if r['id'] in previous_values}
    assert len(native_rows) == 4 and edits.keys() <= native_rows.keys()
    original_ref = static.get('original')
    if original_ref is None:
        original_ref = {'path': static['originalInput'], 'sha256': static['sourceSha256']}
    original = pin(**original_ref)
    _, proof = patch_literal_data(original, authored)
    assert proof['targetSha256'] == static['targetSha256']
    updates = indexed(authored['edits'])
    exact = authored['intentionalUnchanged']
    for unit_id, edit in edits.items():
        source = native_rows[unit_id]
        a, b = source['sourceSpan']
        assert original[a:b].decode('utf-16le') == source['value']
        prior = updates.get(unit_id)
        previous = prior['target'] if prior else exact[unit_id]['value']
        value, reason = check_edit(edit, source['value'], previous)
        if reason:
            updates.pop(unit_id, None)
            exact[unit_id] = {'value': value, 'reason': reason}
        else:
            updates[unit_id] = {'id': unit_id, 'source': source['value'], 'sourceSpan': source['sourceSpan'],
                                 'target': value, 'context': source['reason']}
            exact.pop(unit_id, None)
    assert updates.keys().isdisjoint(exact) and updates.keys() | exact.keys() == native_rows.keys()
    authored['edits'] = [updates[i] for i in native_rows if i in updates]
    candidate, proof = patch_literal_data(original, authored)
    for unit_id, row in native_rows.items():
        a, b = row['sourceSpan']
        value = updates[unit_id]['target'] if unit_id in updates else exact[unit_id]['value']
        assert candidate[a:b].decode('utf-16le').rstrip('\0') == value
    static.update(proof, authored=ref(state['authored']['path'], encode(authored)), intentionalUnchanged=exact)
    if 'intentionalUnchangedIds' in static:
        static['intentionalUnchangedIds'] = list(exact)
    if static.get('negativeControl', {}).get('sourceId') not in updates:
        static.pop('negativeControl', None)
    if identity is not None:
        refresh_native_descriptor(static, authored, original, original_ref, identity, pin)
    return {**state, 'authored': static['authored'],
            'staticVerification': ref(state['staticVerification']['path'], encode(static))}


def apply(spec, spec_ref, draft, closure_ref, edits, output, head, initial_status, *, preview, locale='uk'):
    frozen, documents = {}, {}
    locale_root = ROOT / 'localization/locales' / locale

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def document(path, sha256=None):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(locale_root), path
        raw = pin(path, sha256)
        if path not in documents:
            documents[path] = load(raw)
        return documents[path]

    closure = load(pin(**closure_ref))
    assert draft['artifact'] == closure['target']
    baseline = load(pin(**closure['baseline']))
    source = parse_lang(pin(**baseline['source']))
    before = parse_lang(pin(**draft['artifact']))
    build = load(pin(**draft['verification']))
    assert len(source) == len(before) == build['totalRecords'] == 23475
    after, expected, changed, sub, credit, unchanged = update_lang(
        source, before, edits, spec.get('creditSpanChanges', {}), build, document, pin)
    native_edits = {i: edits[i] for i in sorted(edits) if i.startswith('native.__ustring:')}
    assert set(edits) == set(changed) | native_edits.keys()
    native = draft['nativeDisplayDraft']
    if 'native' not in closure:
        expected_native = load(pin(**closure['application']))['native']['authored']
    else:
        expected_native = closure['native']
    assert native['authored'] == expected_native
    previous_native_raw = pin(**native['authored'])
    config = load(pin(**draft['configuration']))
    if native_edits:
        identity = config['runtimeIdentity'] if locale == 'hu' else None
        native = update_native(native, native_edits, document, pin, identity)

    special_ref = config['pretranslation']['specialSceneDecisions']
    previous_special = special_ref.copy()
    special = load(pin(**special_ref))
    cases = load(pin('localization/source/special-scenes.json', build['registrySha256']))['cases']
    affected = {}
    rebound_wording = False
    for case in cases:
        row = special['cases'][case['id']]
        old, new = (case_values_sha256(case, lang) for lang in (before, after))
        assert row['targetValuesSha256'] == old
        touched = [i for i in case['sourceIds'] if i in edits]
        assert bool(touched) == (old != new)
        if touched:
            affected[case['id']] = touched
            row['targetValuesSha256'] = new
        for batch in row.get('wordingBatches', []):
            path = (ROOT / batch['path']).resolve()
            if path in documents:
                pin(**batch)
                batch['sha256'] = sha(encode(documents[path]))
                rebound_wording = True
    if affected or rebound_wording:
        special['independentEditorialRebinding'] = {
            'previousDecision': previous_special, 'review': closure_ref, 'adjudication': spec_ref,
            'compiledLangSha256': sha(expected), 'changedCases': list(affected)}
        special_ref['sha256'] = sha(encode(special))
        documents[(ROOT / previous_special['path']).resolve()] = special
        documents[(ROOT / draft['configuration']['path']).resolve()] = config
    writes = {path: encode(doc) for path, doc in documents.items()}
    for path, raw in writes.items():
        assert frozen[path] != raw and git('show', f'{head}:{path.relative_to(ROOT)}') == frozen[path]
    read_bytes = Path.read_bytes

    def read_overlay(path):
        return writes[path.resolve()] if path.resolve() in writes else read_bytes(path)

    def compile_to(folder):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(folder)]):
            builder.main(locale, 'translation.json')
        result = load((folder / 'verification.json').read_bytes())
        assert (ROOT / result['artifact']).read_bytes() == expected
        for k in ('totalRecords', 'authoredDispositions', 'wholeValueLocksChecked', 'completeDraftCases'):
            assert result[k] == build[k], k
        assert set(result['unchangedDispositions']) == unchanged.keys()
        return result

    def temporary(path):
        return path.with_name(f'.{path.name}.{locale}-independent')

    def write_one(path, raw):
        with temporary(path).open('xb') as stream:
            stream.write(raw)
        assert path.read_bytes() == frozen[path]
        temporary(path).replace(path)

    output.mkdir()
    with patch.object(Path, 'read_bytes', read_overlay):
        planned = compile_to(output / 'overlay-build')
    assert git('rev-parse', 'HEAD').decode().strip() == head and git('status', '--porcelain') == initial_status
    if preview:
        return {'previewOnly': True, 'changedLang': changed, 'changedNative': list(native_edits), 'affected': affected}
    historical_native = output / 'previous-native-authored.json'
    with historical_native.open('xb') as stream:
        stream.write(previous_native_raw)
    assert all(not temporary(path).exists() for path in writes)
    plan = {'baseCommit': head, 'beforeLang': draft['artifact'], 'compiledLangSha256': sha(expected),
            'files': [{'path': str(p.relative_to(ROOT)), 'beforeSha256': sha(frozen[p]),
                       'afterSha256': sha(raw)} for p, raw in sorted(writes.items())]}
    write_rebind_outputs(writes, frozen, output / 'applied.json', encode(plan), write_one)
    normal, repeated = [compile_to(output / name) for name in ('build', 'rebuild')]
    assert {k: v for k, v in normal.items() if k != 'artifact'} == {k: v for k, v in repeated.items() if k != 'artifact'}
    assert all(planned[k] == normal[k] for k in planned if k != 'artifact')
    return {'schemaVersion': 1, 'locale': locale, 'cycle': closure['cycle'] + 1, 'sourceCommit': head,
            'previousClosure': closure_ref, 'independentAdjudication': spec_ref, 'beforeLang': draft['artifact'],
            'target': ref(normal['artifact']), 'changedLang': changed, 'changedNative': list(native_edits),
            'previousNativeSnapshot': ref(historical_native),
            'native': native, 'subtitleCueChanges': sub, 'creditSpans': credit, 'specialSceneChanges': affected,
            'configuration': ref(draft['configuration']['path']), 'specialSceneDecisions': special_ref,
            'buildVerification': ref(output / 'build/verification.json'),
            'rebuildVerification': ref(output / 'rebuild/verification.json'),
            'writeReceipt': ref(output / 'applied.json')}


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decisions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(DIST) and output != DIST and not output.exists()
    head = git('rev-parse', 'HEAD').decode().strip()
    status = git('status', '--porcelain')
    assert git('branch', '--show-current').strip() == b'main' and not status
    draft = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']['uk']['draft']
    closure_ref = draft['semanticAudit']['dependencyClosure']['manifest']
    spec_ref = ref(args.decisions.resolve())
    spec = load((ROOT / spec_ref['path']).read_bytes())

    def pin(path, sha256):
        raw = (ROOT / path).read_bytes()
        assert sha(raw) == sha256, path
        return raw

    edits = verified_decisions(spec, closure_ref, pin)
    assert edits, 'No adjudicated wording changes to apply'
    receipt = apply(spec, spec_ref, draft, closure_ref, edits, output, head, status, preview=False)
    with (output / 'corrections.json').open('xb') as stream:
        stream.write(encode(receipt))
    print(ref(output / 'corrections.json'))


if __name__ == '__main__':
    main()
