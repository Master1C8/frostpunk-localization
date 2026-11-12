#!/usr/bin/env python3
"""Apply coordinator-authored, source-bound corrections after independent review."""
import argparse
from collections import defaultdict
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from build_es419_draft import ROOT, TOKEN, encode, load, ordinal, sha
from build_zh_tw_probe import font_coverage
from frostpunk_assets import archive_records, build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_native_text_patch import patch_literal_data
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues, frame
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target

LOCALE = ROOT / 'localization/locales/zh-TW'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
DIST = ROOT / 'dist'


def utf16(text):
    return sha(text.encode('utf-16le', 'surrogatepass'))


def check_edit(edit, original, previous):
    value = edit['value']
    assert isinstance(value, str) and value != previous and edit['reason'].strip(), edit['id']
    assert edit['sourceUtf16Sha256'] == utf16(original), edit['id']
    assert edit['reviewedTargetUtf16Sha256'] == utf16(previous), edit['id']
    reason = edit.get('intentionalUnchanged')
    assert (isinstance(reason, str) and bool(reason.strip())) == (value == original), edit['id']
    return value, reason


def indexed(items):
    result = {item['id']: item for item in items}
    assert len(result) == len(items)
    return result


def verify_fonts(config, checkpoint, source, target, native, changed, locks):
    probe = checkpoint['probe']
    probe_raw = (ROOT / probe['receipt']['path']).read_bytes()
    assert sha(probe_raw) == probe['receipt']['sha256']
    mappings = load(probe_raw)['fontMappings']
    inventory_ref = config['probe']['fontInventory']
    inventory = (ROOT / inventory_ref['path']).read_bytes()
    assert sha(inventory) == inventory_ref['sha256']
    known = {row['font']: row for row in load(inventory)['fonts']}
    groups = {'newChangedRows': {}, 'completeAuthoredChangedLang': {},
              'nativeDisplay': native, 'explicitUnchangedDisplayCandidates': {}}
    for original, row in zip(source, target):
        identity = f"english.lang:{row['ordinal']}"
        if identity in changed:
            groups['newChangedRows'][identity] = row['value']
        if original['value'] != row['value']:
            groups['completeAuthoredChangedLang'][identity] = row['value']
        elif identity not in locks:
            groups['explicitUnchangedDisplayCandidates'][identity] = row['value']
    glyph_ids = {}
    for group, values in groups.items():
        ids = defaultdict(list)
        for identity, value in values.items():
            for char in set(TOKEN.sub('', value)):
                if not char.isspace():
                    ids[char].append(identity)
        glyph_ids[group] = ids
    resources = ROOT / probe['app'] / 'Contents/Resources'
    result = font_coverage(resources, archive_records(resources, 'common'), known,
                           {'syntheticText': [], **{group: sorted(ids) for group, ids in glyph_ids.items()}},
                           {rule['resource'] for rule in mappings})
    rules = []
    for rule in mappings:
        face = result[rule['resource']]
        coverage = {name: face['groups'][name] for name in groups}
        for name, entry in coverage.items():
            if entry['missing']:
                affected = {f'U+{ord(c):04X}': glyph_ids[name][c] for c in entry['missing']}
                raise ValueError(f"Missing glyphs in {rule['role']}/{name}: {affected}")
        rules.append(dict(rule, fontSha256=face['sha256'], groups=coverage))
    assert len(rules) == 4
    return {'rowsByGroup': {name: len(values) for name, values in groups.items()}, 'candidateRules': rules}


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corrections', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--preflight-only', action='store_true', help='Build the proposed bytes without editing source')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or output == DIST or not output.is_relative_to(DIST):
        raise ValueError('Use a new project dist directory')
    frozen = {}

    def pin(path, digest=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        if digest is not None and sha(raw) != digest:
            raise ValueError(f'Correction input differs: {path}')
        return raw

    def pinned(ref):
        return pin(ref['path'], ref['sha256'])

    def reference(path):
        return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    def git(*command):
        return subprocess.check_output(['git', *command], cwd=ROOT)

    head = git('rev-parse', 'HEAD').decode().strip()
    if not args.preflight_only:
        assert not git('status', '--porcelain'), 'Reconcile working changes before applying corrections'
    checkpoint = load(pin(CHECKPOINT))['locales']['zh-TW']
    spec = load(pin(args.corrections))
    assert spec['locale'] == 'zh-TW'
    if not args.preflight_only:
        assert spec['partialPreflightOnly'] is False
    pinned(spec['reviewReceipt'])
    manifest = load(pinned(spec['previousReviewManifest']))
    if not args.preflight_only:
        assert spec['reviewedUnitsAtFreeze'] == manifest.get('reviewUnits', manifest.get('closureUnits'))
    corpus = load(pinned(manifest['corrected'] if manifest['cycle'] == 1 else manifest['currentCorpus']))
    assert (spec['beforeLang'], spec['beforeNative']) == (corpus['target'], corpus['native']['authored'])
    assert spec['beforeLang'] == checkpoint['draft']['compiledLang']
    assert corpus['targetManifest'] == checkpoint['draft']['verification']
    assert spec['beforeNative']['sha256'] == checkpoint['nativeDisplayDraft']['sha256']
    source = parse_lang(pinned(corpus['source']))
    before = parse_lang(pinned(corpus['target']))
    assert len(source) == len(before) == 23475
    build = load(pinned(corpus['targetManifest']))
    assert build['preservationAndReadback'] == 'passed'
    owners, _, _ = authoring_index(build, pin)
    batches = {item['path']: item for item in build['batches']}
    docs = {}
    replacements, unchanged, changed_credits, changed_cues = {}, {}, [], {}
    track_ids = {f'english.lang:{i}' for i in TRACKS}

    def edit_doc(path):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(LOCALE)
        if path not in docs:
            docs[path] = load(pin(path))
        return docs[path]

    for identity, edit in indexed(spec['lang']).items():
        i = ordinal(identity)
        original, previous = source[i]['value'], before[i]['value']
        assert source[i]['key'] != 'CREDITS'
        value, reason = check_edit(edit, original, previous)
        batch = load(pin(owners[identity], batches[owners[identity]]['sha256']))
        if identity in track_ids:
            sheet = edit_doc(batch['subtitleCues'])['tracks'][identity]
            assert frame(original) == frame(value)
            assert apply_authored_cues(original, sheet['cues']) == previous
            cue_values = {str(item['index']): item['text'] for item in cues(value)}
            assert apply_authored_cues(original, cue_values) == value
            changed_cues[identity] = [cue for cue in cue_values if cue_values[cue] != sheet['cues'][cue]]
            sheet['cues'] = cue_values
        else:
            batch = edit_doc(owners[identity])
            assert batch['translations'][identity] == previous
            batch['translations'][identity] = value
            dispositions = batch.get('intentionalUnchanged', {})
            if reason:
                batch.setdefault('intentionalUnchanged', {})[identity] = reason
            else:
                dispositions.pop(identity, None)
        replacements[identity] = value
        if reason:
            unchanged[identity] = reason

    if spec.get('creditSpans'):
        contract = load(pin(DEFAULT_CONTRACT))
        identity = contract['sourceId']
        batch = load(pin(owners[identity], batches[owners[identity]]['sha256']))
        sheet = edit_doc(batch['creditsHeadings'])
        headings = sheet['headingsBySource']
        spans = indexed(contract['editableSpans'])
        original, previous = source[ordinal(identity)]['value'], before[ordinal(identity)]['value']

        def render_credits():
            return apply_authored_headings(original, {i: headings[span['source']] for i, span in spans.items()}, contract)

        assert render_credits() == previous
        for span_id, edit in indexed(spec['creditSpans']).items():
            heading = spans[span_id]['source']
            assert sum(item['source'] == heading for item in spans.values()) == 1
            value, reason = check_edit(edit, heading, headings[heading])
            headings[heading] = value
            if reason:
                sheet['intentionalUnchanged'][heading] = reason
            else:
                sheet['intentionalUnchanged'].pop(heading, None)
            changed_credits.append(span_id)
        replacements[identity] = render_credits()

    target = [row.copy() for row in before]
    protection = load(pin('localization/source/preserve-exactly.json', build['protectionSha256']))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    assert not set(replacements) & locks.keys() and len(locks) == 804
    builder.apply_values(replacements, unchanged, source, target,
                         {row['id']: row['spans'] for row in protection['spans']}, locks)
    validate_target(source, target)
    expected = build_lang(target)
    decoded = parse_lang(expected)
    assert build_lang(decoded) == expected
    assert [(r['ordinal'], r['key'], r['value']) for r in decoded] == [
        (r['ordinal'], r['key'], r['value']) for r in target]

    config_path = ROOT / checkpoint['configuration']['path']
    config = load(pinned(checkpoint['configuration']))
    case_ref = config['pretranslation']['specialSceneDecisions']
    assert case_ref == checkpoint['draft']['specialSceneGate']['decisions']
    case_path = ROOT / case_ref['path']
    cases = load(pin('localization/source/special-scenes.json', build['registrySha256']))['cases']
    decisions = load(pinned(case_ref))
    affected = {}
    for case in cases:
        record = decisions['cases'][case['id']]
        old, new = (builder.case_values_sha256(case, rows) for rows in (before, target))
        assert old == record['targetValuesSha256']
        ids = [i for i in case['sourceIds'] if i in replacements]
        assert bool(ids) == (old != new)
        if ids:
            affected[case['id']] = ids
            record['targetValuesSha256'] = new
    case_notes = spec.get('specialSceneNotes', {})
    assert set(case_notes) <= affected.keys() and all(note.strip() for note in case_notes.values())
    if affected:
        decisions['independentEditorialRebinding'] = {'previousDecision': case_ref.copy(),
                                                      'review': spec['previousReviewManifest'],
                                                      'caseIds': list(affected), 'caseNotes': case_notes,
                                                      'compiledLangSha256': sha(expected)}
        docs[case_path] = decisions
        case_ref['sha256'] = sha(encode(decisions))
        docs[config_path] = config

    native_ref = corpus['native']['authored']
    native_receipt_ref = corpus['native']['staticReceipt']
    native_draft = load(pinned(native_ref))
    native_receipt = load(pinned(native_receipt_ref))
    assert native_receipt['authoredSha256'] == native_ref['sha256']
    native_edits = indexed(native_draft['edits'])
    native_exact = native_draft['intentionalUnchanged']
    native_changes = indexed(spec.get('native', []))
    if native_changes:
        ledger = load(pinned(native_draft['sourceRoleLedger']))
        roles = {row['id']: row for row in ledger['rows']
                 if row['category'] == 'confirmed-display-with-authored-adaptation'}
        assert set(native_changes) <= roles.keys() == native_edits.keys() | native_exact.keys()
        for identity, edit in native_changes.items():
            row = roles[identity]
            old = native_edits[identity]['target'] if identity in native_edits else native_exact[identity]['value']
            value, reason = check_edit(edit, row['value'], old)
            if reason:
                native_exact[identity] = {'value': value, 'reason': reason}
                native_edits.pop(identity, None)
            else:
                native_edits[identity] = {'id': identity, 'source': row['value'], 'sourceSpan': row['sourceSpan'],
                                          'target': value, 'context': edit['reason']}
                native_exact.pop(identity, None)
        native_draft['edits'] = [native_edits[i] for i in native_receipt['confirmedNativeIds'] if i in native_edits]
        original = pin(native_receipt['originalExecutable'], native_draft['sourceSha256'])
        _, result = patch_literal_data(original, native_draft)
        docs[ROOT / native_ref['path']] = native_draft
        native_ref = dict(native_ref, sha256=sha(encode(native_draft)))
        native_receipt.update(result, authoredSha256=native_ref['sha256'])

    native = {i: row['target'] for i, row in native_edits.items()}
    native.update({i: row['value'] for i, row in native_exact.items()})
    assert len(native) == 4
    prefix = native['native.__ustring:20364802']
    assert prefix.endswith(': ') and prefix.removesuffix(': ') + '：' == target[607]['value']
    changed = [f"english.lang:{row['ordinal']}" for old, row in zip(before, target)
               if old['value'] != row['value']]
    assert set(changed) == replacements.keys() and (changed or native_changes)
    changed += [i for i in native_receipt['confirmedNativeIds'] if i in native_changes]
    fonts = verify_fonts(config, checkpoint, source, target, native, set(replacements), locks)
    writes = {path: encode(doc) for path, doc in docs.items()}
    for path in writes:
        assert git('show', head + ':' + str(path.relative_to(ROOT))) == frozen[path]

    read_bytes = Path.read_bytes

    def planned_read(path):
        resolved = path.resolve()
        return writes[resolved] if resolved in writes else read_bytes(path)

    def compile_to(path):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(path)]):
            builder.main('zh-TW')
        result = load((path / 'verification.json').read_bytes())
        assert (ROOT / result['artifact']).read_bytes() == expected
        assert result['completeDraftCases'] == build['completeDraftCases'] and result['wholeValueLocksChecked'] == 804
        return result

    output.mkdir()
    with patch.object(Path, 'read_bytes', planned_read):
        planned = compile_to(output / 'preflight')
    if args.preflight_only:
        print(f'Preflight verified {len(changed)} corrections across {len(writes)} authored files.')
        return
    assert not git('status', '--porcelain') and head == git('rev-parse', 'HEAD').decode().strip()
    plan = {'sourceCommit': head, 'previousReviewManifest': spec['previousReviewManifest'],
            'compiledLangSha256': sha(expected), 'changedIds': changed,
            'files': [{'path': str(path.relative_to(ROOT)), 'beforeSha256': sha(frozen[path]),
                       'afterSha256': sha(data)} for path, data in sorted(writes.items())]}

    def write_atomic(path, data):
        temporary = path.with_name('.' + path.name + '.zh-tw-review')
        with temporary.open('xb') as stream:
            stream.write(data)
        assert path.read_bytes() == frozen[path]
        temporary.replace(path)

    assert all(not path.with_name('.' + path.name + '.zh-tw-review').exists() for path in writes)
    write_rebind_outputs(writes, frozen, output / 'applied.json', encode(plan), write_atomic)
    normal = compile_to(output / 'build')
    repeated = compile_to(output / 'rebuild')
    assert all({k: v for k, v in candidate.items() if k != 'artifact'} ==
               {k: v for k, v in normal.items() if k != 'artifact'} for candidate in (planned, repeated))
    if native_changes:
        path = output / 'native-static-checks.json'
        path.write_bytes(encode(native_receipt))
        native_receipt_ref = reference(path)
    fonts.update(compiledLangSha256=sha(expected), previousLangSha256=spec['beforeLang']['sha256'],
                 nativeAuthoredSha256=native_ref['sha256'], nativeReceiptSha256=native_receipt_ref['sha256'],
                 boundary='Static candidate font coverage. Actual renderer and layout were not exercised.')
    fonts_path = output / 'authored-font-coverage.json'
    fonts_path.write_bytes(encode(fonts))
    report = {
        'schemaVersion': 1, 'locale': 'zh-TW', 'source': corpus['source'], 'sourceCommit': head,
        'previousReviewManifest': spec['previousReviewManifest'], 'reviewReceipt': spec['reviewReceipt'],
        'coordinatorDecisions': reference(args.corrections.resolve()), 'changedIds': changed,
        'dependencyIds': spec['dependencyIds'], 'invalidatedIds': spec['invalidatedIds'],
        'nativeContext': spec.get('nativeContext', {}), 'beforeLang': spec['beforeLang'],
        'afterLang': reference(ROOT / normal['artifact']), 'beforeNative': spec['beforeNative'],
        'afterNative': native_ref, 'nativeStaticReceipt': native_receipt_ref, 'nativeChanges': list(native_changes),
        'subtitleCueEdits': changed_cues, 'creditSpanEdits': changed_credits,
        'specialSceneChanges': affected, 'specialSceneDecisions': case_ref, 'configuration': reference(config_path),
        'buildVerification': reference(output / 'build/verification.json'),
        'rebuildVerification': reference(output / 'rebuild/verification.json'),
        'fontCoverage': reference(fonts_path), 'sourceWriteReceipt': reference(output / 'applied.json'),
        'verifiedRoundTrip': True, 'unchangedWholeValueLocks': len(locks), 'runtime': 'not-run',
    }
    (output / 'corrections.json').write_bytes(encode(report))
    print(f'Applied {len(changed)} corrections in {len(writes)} authored files.')


if __name__ == '__main__':
    main()
