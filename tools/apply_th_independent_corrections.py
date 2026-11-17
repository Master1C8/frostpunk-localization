#!/usr/bin/env python3
"""Verify and apply source-bound Thai corrections after independent review."""
import argparse
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from apply_th_semantic_corrections import git, identity_ref
from apply_zh_tw_editorial_corrections import check_edit, indexed
from build_es419_draft import ROOT, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_native_text_patch import patch_literal_data
from frostpunk_locale_formats import format_adaptation_applied, load_format_adaptations
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target

LOCALE = ROOT / 'localization/locales/th'
DIST = ROOT / 'dist'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decisions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args()
    spec_path, out = (path.resolve() for path in (args.decisions, args.output))
    if out.exists() or any(path == DIST or not path.is_relative_to(DIST) for path in (spec_path, out)):
        raise ValueError('Use pinned decisions and a fresh project dist directory')
    head = git('rev-parse', 'HEAD').decode().strip()
    assert git('branch', '--show-current').strip() == b'main'
    status = git('status', '--porcelain')
    if not args.preflight_only:
        assert not status, 'Reconcile existing working changes before application'

    frozen = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def ref(path):
        path = (ROOT / path).resolve()
        return identity_ref(path, path.read_bytes())

    th = load(pin(CHECKPOINT))['locales']['th']
    editorial = th['editorial']
    spec = load(pin(spec_path))
    edits = indexed(spec['edits'])
    credit_edits = indexed(spec.get('creditSpans', []))
    assert edits or credit_edits
    review_ref = editorial['independentClosure']['manifest']
    review = load(pin(**review_ref))
    intent = editorial.get('independentReviewInput')
    if intent is not None:
        review_ref = intent['manifest']
        review = load(pin(**review_ref))
    corpus_ref = review['corrected'] if review['cycle'] == 1 else review['currentCorpus']
    corpus = load(pin(**corpus_ref))
    assert corpus['locale'] == 'th' and corpus['target'] == review['target']
    assert spec['candidateLangSha256'] == corpus['target']['sha256']
    if args.preflight_only:
        finding_receipt = load(pin(**spec['receipt']))
        assert finding_receipt['closureManifestSha256'] == review_ref['sha256']
        assert finding_receipt['candidateLangSha256'] == spec['candidateLangSha256']
    else:
        assert spec['reviewManifest'] == review_ref
        verified_ref = spec['reviewIndex']
        pin(**verified_ref)
        authorized = editorial['independentClosure']['reviewerLaunch']['sessionId']
        if review['cycle'] == 1:
            subprocess.run([sys.executable, '-B', str(ROOT / 'tools/verify_th_independent_review.py'),
                            str(ROOT / verified_ref['path']), '--verified-session', authorized], cwd=ROOT, check=True)
        else:
            # The exact delta intake separately verifies its reviewed set and writes this receipt.
            verified = load(pin(**verified_ref))
            assert verified['scope'] == review_ref and verified['reviewerSessionId'] == authorized
            assert verified['target'] == review['target'] and verified['reviewIdsSha256'] == review['reviewIdsSha256']

    plan_ref = ref(spec_path)
    build = load(pin(**corpus['targetManifest']))
    source = parse_lang(pin(**corpus['source']))
    prior = parse_lang(pin(**corpus['target']))
    assert len(source) == len(prior) == 23475
    target = [dict(row) for row in prior]
    owners, _, _ = authoring_index(build, pin)
    protected = load(pin('localization/source/preserve-exactly.json', build['protectionSha256']))
    locks = {row['id'] for row in protected['wholeValueLocks']}
    format_configuration = load(pin(LOCALE / 'translation.json'))
    if format_configuration.get('protectedFormatAdaptation'):
        pin(**format_configuration['protectedFormatAdaptation'])
    format_adaptations = load_format_adaptations(format_configuration)
    docs = {}

    def document(path):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(LOCALE), path
        if path not in docs:
            docs[path] = load(pin(path))
        return docs[path]

    contract = load(pin(DEFAULT_CONTRACT))
    credit_id = contract['sourceId']
    substantive = set()
    cue_changes = {}
    for identity, edit in edits.items():
        if identity.startswith('native.'):
            continue
        assert identity in owners and identity != credit_id, identity
        i = ordinal(identity)
        original, previous = source[i]['value'], prior[i]['value']
        value, unchanged = check_edit(edit, original, previous)
        assert identity not in locks or format_adaptation_applied(source[i], value, format_adaptations), identity
        assert value.count('\n') == original.count('\n'), identity
        assert value[len(value.rstrip()):] == original[len(original.rstrip()):], identity
        target[i]['value'] = value
        owner = load(pin(owners[identity]))
        if i in TRACKS:
            assert not unchanged
            track = document(owner['subtitleCues'])['tracks'][identity]
            assert apply_authored_cues(original, track['cues']) == previous
            next_cues = {str(cue['index']): cue['text'] for cue in cues(value)}
            assert apply_authored_cues(original, next_cues) == value and next_cues.keys() == track['cues'].keys()
            cue_changes[identity] = [key for key in next_cues if next_cues[key] != track['cues'][key]]
            track['cues'] = next_cues
        else:
            batch = document(owners[identity])
            assert batch['translations'][identity] == previous
            batch['translations'][identity] = value
            disposition = batch.setdefault('intentionalUnchanged', {})
            if unchanged:
                disposition[identity] = unchanged
            else:
                disposition.pop(identity, None)
        substantive.add(identity)

    if credit_edits:
        sheet_ref = load(pin(owners[credit_id]))['creditsHeadings']
        sheet = document(sheet_ref)
        headings = sheet['headingsBySource']
        span_sources = {item['id']: item['source'] for item in contract['editableSpans']}
        original = source[ordinal(credit_id)]['value']
        assert apply_authored_headings(original, {i:headings[v] for i,v in span_sources.items()}, contract) == prior[ordinal(credit_id)]['value']
        for identity, edit in credit_edits.items():
            text = span_sources[identity]
            keys = [i for i, value in span_sources.items() if value == text]
            assert all(i in credit_edits and credit_edits[i]['value'] == edit['value'] for i in keys)
            before_headings = load(pin(sheet_ref))['headingsBySource']
            value, unchanged = check_edit(edit, text, before_headings[text])
            headings[text] = value
            if unchanged:
                sheet['intentionalUnchanged'][text] = unchanged
            else:
                sheet['intentionalUnchanged'].pop(text, None)
        target[ordinal(credit_id)]['value'] = apply_authored_headings(
            original, {i: headings[v] for i,v in span_sources.items()}, contract)
        substantive.add(credit_id)

    assert validate_target(source, target, format_adaptations)
    assert {f'english.lang:{i}' for i, (old,new) in enumerate(zip(prior,target)) if old['value'] != new['value']} == substantive
    expected = build_lang(target)
    decoded = parse_lang(expected)
    assert len(decoded) == len(target) and build_lang(decoded) == expected
    assert [(r['ordinal'],r['key'],r['value']) for r in decoded] == [
        (r['ordinal'],r['key'],r['value']) for r in target]
    translation = LOCALE / 'translation.json'
    config = load(pin(translation))
    cases_ref = config['pretranslation']['specialSceneDecisions']
    old_cases = cases_ref.copy()
    decisions = load(pin(**cases_ref))
    cases = load(pin('localization/source/special-scenes.json', build['registrySha256']))['cases']
    affected = {}
    for case in cases:
        item = decisions['cases'][case['id']]
        before, after = (case_values_sha256(case, rows) for rows in (prior,target))
        assert item['targetValuesSha256'] == before
        if before != after:
            item['targetValuesSha256'] = after
            affected[case['id']] = [i for i in case['sourceIds'] if i in substantive]
            assert affected[case['id']]
    if affected:
        decisions['independentEditorialRebinding'] = {'previousDecision':old_cases,'review':review_ref,
                                                     'decision':plan_ref,'caseIds':list(affected),
                                                     'compiledLangSha256':sha(expected)}
        docs[ROOT/cases_ref['path']] = decisions
        cases_ref['sha256'] = sha(encode(decisions))
        docs[translation] = config

    native = corpus['native'].copy()
    native_changes = {i:edit for i,edit in edits.items() if i.startswith('native.')}
    known_native = native['changedNativeIds'] + native['intentionalUnchanged']
    known_units = set(owners) | set(known_native)
    dependencies = {i for edit in list(edits.values())+list(credit_edits.values()) for i in edit.get('dependencyIds', [])}
    invalidated = spec.get('invalidatedIds', [])
    closure_ref, = [item for item in review['outputs'] if Path(item['path']).name == 'closure.json']
    closure = load(pin(closure_ref['path'], closure_ref['sha256']))
    assert dependencies <= known_units and len(invalidated) == len(set(invalidated))
    assert set(invalidated) <= set(closure['closureIds'])
    next_native_receipt = None
    if native_changes:
        authored_ref = native['authored']
        draft = document(authored_ref['path'])
        assert sha(pin(authored_ref['path'])) == authored_ref['sha256']
        native_edits = indexed(draft['edits'])
        exact = draft['intentionalUnchanged']
        ledger = load(pin(**draft['sourceRoleLedger']))
        roles = {row['id']:row for row in ledger['rows']
                 if row['category'] == 'confirmed-display-with-authored-adaptation'}
        assert len(roles) == 4 and roles.keys() == native_edits.keys() | exact.keys()
        for i,edit in native_changes.items():
            row = roles[i]
            previous = native_edits[i]['target'] if i in native_edits else exact[i]['value']
            value, disposition = check_edit(edit, row['value'], previous)
            if disposition:
                exact[i] = {'value':value,'reason':disposition}
                native_edits.pop(i, None)
            else:
                exact.pop(i, None)
                native_edits[i] = {'id':i,'source':row['value'],'sourceSpan':row['sourceSpan'],
                                   'target':value,'context':edit['reason']}
        draft['edits'] = [native_edits[i] for i in roles if i in native_edits]
        app = load(pin(LOCALE/'config.json'))['probe']['baseApp']
        original = pin(f'{app}/Contents/Resources/VNLocalizations/Frostpunk.original', native['sourceSha256'])
        old_native_receipt = load(pin(**native['readbackReceipt']))
        _, checked = patch_literal_data(original, draft)
        native['authored'] = {'path':authored_ref['path'],'sha256':sha(encode(draft))}
        next_native_receipt = dict(old_native_receipt, **checked)
        next_native_receipt.update(authored=authored_ref['path'],authoredSha256=native['authored']['sha256'],
                                   intentionalUnchanged=list(exact),nativeDispositions=len(roles),
                                   targetUtf16Units={i:len(row['target'].encode('utf-16-le'))//2
                                                     for i,row in native_edits.items()})
        native.update(unsignedReadbackSha256=checked['targetSha256'],changedNativeIds=checked['changedSourceIds'],
                      intentionalUnchanged=list(exact))

    raw_reader = Path.read_bytes
    writes = {path:encode(document) for path,document in docs.items()}
    for path, raw in writes.items():
        assert raw != frozen[path] and git('show', f'{head}:{path.relative_to(ROOT)}') == frozen[path]

    def overlay(path):
        resolved = path.resolve()
        return writes[resolved] if resolved in writes else raw_reader(path)

    def compile_to(folder):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(folder)]):
            builder.main('th', 'translation.json')
        result = load((folder/'verification.json').read_bytes())
        assert (ROOT/result['artifact']).read_bytes() == expected
        for key in ('totalRecords','authoredDispositions','wholeValueLocksChecked','completeDraftCases'):
            assert result[key] == build[key]
        return result

    out.mkdir()
    with patch.object(Path, 'read_bytes', overlay):
        preflight = compile_to(out/'preflight')
    if next_native_receipt is not None:
        native_file = out/'native-readback.json'
        native_file.write_bytes(encode(next_native_receipt))
        native['readbackReceipt'] = ref(native_file)
    if not args.preflight_only:
        assert not git('status', '--porcelain') and git('rev-parse','HEAD').decode().strip() == head
        plan = {'sourceCommit':head,'review':review_ref,'coordinatorDecisions':plan_ref,
                'files':[{'path':str(p.relative_to(ROOT)),'beforeSha256':sha(frozen[p]),'afterSha256':sha(data)}
                         for p,data in sorted(writes.items())]}
        def stage_path(path):
            return path.with_name('.' + path.name + '.th-independent-stage')

        def write_atomic(path, data):
            temporary = stage_path(path)
            with temporary.open('xb') as stream:
                stream.write(data)
            assert path.read_bytes() == frozen[path]
            temporary.replace(path)

        assert all(not stage_path(path).exists() for path in writes)
        write_rebind_outputs(writes, frozen, out/'applied.json', encode(plan), write_atomic)
        normal, rebuild = (compile_to(out/folder) for folder in ('build','rebuild'))
        assert all({k:v for k,v in row.items() if k!='artifact'} == {k:v for k,v in preflight.items() if k!='artifact'}
                   for row in (normal,rebuild))
        assert all(path.read_bytes() == data for path,data in writes.items())
    else:
        normal = preflight

    native_order = [i for i in native['changedNativeIds'] + native['intentionalUnchanged'] if i in native_changes]
    ids = sorted(substantive, key=ordinal) + native_order
    report = {'schemaVersion':1,'locale':'th','sourceCommit':head,'source':corpus['source'],
              'previousReviewManifest':review_ref,'beforeLang':corpus['target'],'afterLang':ref(normal['artifact']),
              'beforeNative':corpus['native']['authored'],'afterNative':native['authored'],'native':native,
              'changedIds':ids,'creditSpans':list(credit_edits),'subtitleCues':cue_changes,'specialSceneChanges':affected,
              'dependencyIds':sorted(dependencies),'invalidatedIds':invalidated,
              'coordinatorDecisions':plan_ref,'preflightOnly':args.preflight_only,'reviewedCreditsParent':credit_id}
    if not args.preflight_only:
        report.update(buildVerification=ref(out/'build/verification.json'),rebuildVerification=ref(out/'rebuild/verification.json'),
                      sourceWriteReceipt=ref(out/'applied.json'),reviewReceipt=spec['reviewIndex'])
    (out/'corrections.json').write_bytes(encode(report))
    print(f'{len(ids)} corrected display units, {len(writes)} source writes planned, {len(native_changes)} native edits')


if __name__ == '__main__':
    main()
