#!/usr/bin/env python3
"""Apply the source-bound Indonesian author corrections and verify exact LANG readback."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from build_es419_draft import ROOT, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import apply_authored_cues, frame
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target


CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
LOCALE = ROOT / 'localization/locales/id'
DIST = ROOT / 'dist'


def utf16_hash(value):
    return sha(value.encode('utf-16le', 'surrogatepass'))


def adjudicated_edits(editorial, pin):
    proposal_refs = editorial['readingReceipts']
    index = 0
    covered = set()
    decisions = []
    for ref in editorial['adjudicationReceipts']:
        receipt = load(pin(ref['path'], ref['sha256']))
        assert receipt['locale'] == 'id' and receipt['manifest'] == editorial['input']
        bound_refs = receipt['readingReceipts']
        assert bound_refs and bound_refs == proposal_refs[index:index + len(bound_refs)]
        index += len(bound_refs)
        proposals = {}
        for proposal_ref in bound_refs:
            source = load(pin(proposal_ref['path'], proposal_ref['sha256']))
            assert source['manifest'] == editorial['input']
            for packet in source['packets']:
                for proposal in packet['findings']:
                    identity = proposal['id']
                    assert identity not in covered, identity
                    covered.add(identity)
                    proposals[identity] = proposal
        assert receipt['decisions'] and list(proposals) == [edit['id'] for edit in receipt['decisions']]
        for edit in receipt['decisions']:
            original = proposals[edit['id']]
            assert edit.get('subunit') == original.get('subunit') and edit['reason'].strip()
            assert edit['dependencies'] == original['dependencies']
            action = edit['decision']
            fields = {field for field in edit if field.startswith('proposed')}
            assert action in {'accept', 'revise', 'reject'}
            if action == 'reject':
                assert not fields
            else:
                field, = fields
                assert field in original
                assert (edit[field] == original[field]) == (action == 'accept')
                decisions.append(edit)
    assert len(covered) == editorial['findingsAdjudicated']
    return index, decisions, covered


def independently_adjudicated_edits(state, decision_path, pin):
    def read(ref):
        return load(pin(ref['path'], ref['sha256']))

    editorial = state['editorial']
    decisions = load(pin(decision_path))
    closure_ref = editorial['dependencyClosure']['manifest']
    closure = read(closure_ref)
    verification = read(decisions['verification'])
    assert decisions['locale'] == verification['locale'] == closure['locale'] == 'id'
    assert verification['closure'] == decisions['previousClosure'] == closure_ref
    assert verification['cycle'] == closure['cycle']
    assert verification['target'] == closure['target'] and verification['native'] == closure['native']
    index = read(verification['index'])
    findings = {}
    for packet in [*index['receipts'], *index.get('contextFindings', [])]:
        receipt = read(packet)
        for i, finding in enumerate(receipt['findings']):
            findings[(receipt['reviewBatch'], i)] = finding
    assert len(findings) == verification['findings']
    recorded = {}
    edits = {}
    for decision in decisions['decisions']:
        key = (decision['reviewBatch'], decision['findingIndex'])
        finding = findings[key]
        assert key not in recorded and finding['id'] == decision['id'] and decision['reason'].strip()
        recorded[key] = decision['decision']
        assert decision['decision'] in {'accept', 'revise', 'reject'}
        if decision['decision'] == 'reject':
            assert 'edit' not in decision
            continue
        identity = finding['id']
        source = {
            'id': identity, 'reason': decision['reason'],
            'sourceUtf16Sha256': utf16_hash(finding['source']),
            'reviewedTargetUtf16Sha256': finding['reviewedTargetUtf16Sha256'],
        }
        edit = decision['edit']
        assert set(edit) in ({'proposedTarget'}, {'proposedHeadings'}, {'proposedCue', 'subunit'}, {'proposedCues'})
        if identity in edits:
            current = edits[identity]
            assert 'proposedHeadings' in edit and 'proposedHeadings' in current
            assert not edit['proposedHeadings'].keys() & current['proposedHeadings'].keys()
            current['proposedHeadings'].update(edit['proposedHeadings'])
        else:
            edits[identity] = {**source, **edit}
    assert set(recorded) == findings.keys(), 'Each independent finding needs an explicit decision'
    current = read(closure['corrections'])
    prior = read(editorial['input'])
    manifest = {**prior, 'target': closure['target'], 'native': current['native'],
                'targetManifest': current['buildVerification']}
    ref = {'path': str(decision_path.relative_to(ROOT)), 'sha256': sha(pin(decision_path))}
    return manifest, list(edits.values()), ref, closure_ref, closure['cycle'] + 1


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--preflight-only', action='store_true')
    parser.add_argument('--independent-decisions', type=Path,
                        help='Apply the completely adjudicated findings of an exact independent review')
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    assert output.is_relative_to(DIST) and output != DIST and not output.exists()
    frozen = {}

    def pin(path, digest=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert digest is None or digest == sha(raw), path
        return raw

    def by_ref(ref):
        return pin(ref['path'], ref['sha256'])

    def git(*command):
        return subprocess.check_output(['git', *command], cwd=ROOT)

    head = git('rev-parse', 'HEAD').decode().strip()
    if not args.preflight_only:
        assert not git('status', '--porcelain'), 'Reconcile canonical work before the correction application'
    assert git('branch', '--show-current').decode().strip() == 'main'
    state = load(pin(CHECKPOINT))['locales']['id']
    editorial = state['editorial']
    manifest_ref = editorial['input']
    independent_ref = previous_closure = None
    cycle_number = 1
    if args.independent_decisions:
        manifest, edits, independent_ref, previous_closure, cycle_number = independently_adjudicated_edits(
            state, (ROOT / args.independent_decisions).resolve(), pin)
        extra_ref = None
        adjudication_refs = []
    else:
        manifest = load(by_ref(manifest_ref))
        complete, edits, covered = adjudicated_edits(editorial, pin)
        if not args.preflight_only:
            assert complete == len(editorial['readingReceipts'])
            assert len(covered) == editorial['findingsProposed']
        extra_ref = editorial.get('supplementalAdjudication')
        adjudication_refs = editorial['adjudicationReceipts']
    assert manifest['locale'] == 'id'
    assert editorial['semanticUnitsAudited'] == manifest['records'] == 23479
    assert editorial['mandatoryRegressionsAudited'] == manifest['regressionUnits'] == 4461
    if extra_ref:
        extra = load(by_ref(extra_ref))
        assert extra['locale'] == 'id' and extra['manifest'] == manifest_ref
        for ref in extra['sourceEvidence']:
            by_ref(ref)
        for edit in extra['decisions']:
            assert edit['id'] not in covered and edit['decision'] == 'accept'
            assert edit['reason'].strip() and edit['dependencyIds']
            edits.append(edit)
    source = parse_lang(by_ref(manifest['source']))
    previous = parse_lang(by_ref(manifest['target']))
    target = [row.copy() for row in previous]
    assert len(source) == len(previous) == 23475
    validate_target(source, previous)
    if extra_ref:
        all_ids = {f"english.lang:{row['ordinal']}" for row in source}
        for edit in extra['decisions']:
            assert set(edit['dependencyIds']) <= all_ids and edit['id'] in edit['dependencyIds']
    build = load(by_ref(manifest['targetManifest']))
    assert build['preservationAndReadback'] == 'passed'
    owners, _, _ = authoring_index(build, pin)
    assert len(owners) == 23475

    documents = {}

    def document(path):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(LOCALE), path
        if path not in documents:
            documents[path] = load(pin(path))
        return documents[path]

    replacements = {}
    changed_cues = {}
    changed_spans = []
    dispositions = {}
    seen = set()
    for edit in edits:
        identity = edit['id']
        assert identity not in seen
        seen.add(identity)
        i = ordinal(identity)
        original, old = source[i]['value'], previous[i]['value']
        assert edit['sourceUtf16Sha256'] == utf16_hash(original)
        assert edit['reviewedTargetUtf16Sha256'] == utf16_hash(old)
        batch = load(pin(owners[identity]))
        if 'proposedCue' in edit or 'proposedCues' in edit:
            sheet = document(batch['subtitleCues'])['tracks'][identity]['cues']
            updates = edit['proposedCues'] if 'proposedCues' in edit else {
                edit['subunit'].removeprefix('cue:'): edit['proposedCue']}
            assert updates and updates.keys() <= sheet.keys() and apply_authored_cues(original, sheet) == old
            assert all(sheet[index] != wording for index, wording in updates.items())
            sheet.update(updates)
            value = apply_authored_cues(original, sheet)
            assert frame(value) == frame(old)
            changed_cues[identity] = sorted(updates, key=int)
        elif 'proposedHeadings' in edit:
            contract = load(pin(DEFAULT_CONTRACT))
            assert contract['sourceId'] == identity
            sheet = document(batch['creditsHeadings'])
            headings = sheet['headingsBySource']
            spans = contract['editableSpans']

            def render():
                return apply_authored_headings(
                    original, {s['id']: headings[s['source']] for s in spans}, contract)

            assert render() == old
            for heading, new in edit['proposedHeadings'].items():
                span, = [s for s in spans if s['source'] == heading]
                assert new != headings[heading]
                headings[heading] = new
                sheet['intentionalUnchanged'].pop(heading, None)
                changed_spans.append(span['id'])
            value = render()
        else:
            authored = document(owners[identity])
            assert authored['translations'][identity] == old
            value = edit['proposedTarget']
            authored['translations'][identity] = value
            if value == original:
                reason = edit['reason']
                authored.setdefault('intentionalUnchanged', {})[identity] = reason
                dispositions[identity] = reason
            else:
                authored.get('intentionalUnchanged', {}).pop(identity, None)
        assert value != old
        replacements[identity] = value

    protection = load(pin('localization/source/preserve-exactly.json', build['protectionSha256']))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in protection['spans']}
    assert len(locks) == 804 and not locks.keys() & replacements.keys()
    builder.apply_values(replacements, dispositions, source, target, spans, locks)
    validate_target(source, target)
    changed = [
        f"english.lang:{row['ordinal']}" for old, row in zip(previous, target)
        if row['value'] != old['value']
    ]
    assert set(changed) == replacements.keys() and changed
    expected = build_lang(target)
    assert build_lang(parse_lang(expected)) == expected

    config_path = LOCALE / 'translation.json'
    configuration = document(config_path)
    assert sha(pin(config_path)) == state['translation']['configurationSha256']
    case_ref = configuration['pretranslation']['specialSceneDecisions']
    old_case_ref = case_ref.copy()
    by_ref(case_ref)
    case_file = document(case_ref['path'])
    cases = load(pin('localization/source/special-scenes.json', build['registrySha256']))['cases']
    affected = {}
    for case in cases:
        info = case_file['cases'][case['id']]
        before, after = (builder.case_values_sha256(case, rows) for rows in (previous, target))
        assert info['targetValuesSha256'] == before
        touched = [i for i in case['sourceIds'] if i in replacements]
        assert bool(touched) == (before != after)
        if touched:
            affected[case['id']] = touched
            info['targetValuesSha256'] = after
    if independent_ref:
        if affected:
            case_file['independentEditorialRebinding'] = {
                'previousDecision': old_case_ref, 'adjudication': independent_ref,
                'caseIds': list(affected), 'compiledLangSha256': sha(expected),
            }
            case_ref['sha256'] = sha(encode(case_file))
        else:
            del documents[(ROOT / case_ref['path']).resolve()]
            del documents[config_path]
    else:
        assert affected
        case_file['authorEditorialRebinding'] = {
            'baseline': manifest_ref, 'previousDecision': old_case_ref,
            'adjudicationReceipts': adjudication_refs,
            'caseIds': list(affected), 'compiledLangSha256': sha(expected),
        }
        case_ref['sha256'] = sha(encode(case_file))
    writes = {path: encode(doc) for path, doc in documents.items()}
    for path in writes:
        assert git('show', head + ':' + str(path.relative_to(ROOT))) == frozen[path], path

    read_bytes = Path.read_bytes

    def planned_read(path):
        resolved = path.resolve()
        return writes[resolved] if resolved in writes else read_bytes(path)

    def compile_to(path):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(path)]):
            builder.main('id', 'translation.json')
        ref = path / 'verification.json'
        receipt = load(ref.read_bytes())
        assert (ROOT / receipt['artifact']).read_bytes() == expected
        assert receipt['wholeValueLocksChecked'] == 804
        assert receipt['completeDraftCases'] == build['completeDraftCases']
        assert receipt['authoredDispositions'] == 23475
        return receipt, {'path': str(ref.relative_to(ROOT)), 'sha256': sha(ref.read_bytes())}

    output.mkdir()
    with patch.object(Path, 'read_bytes', planned_read):
        planned, planned_ref = compile_to(output / 'preflight')
    plan = {
        'schemaVersion': 1, 'locale': 'id', 'sourceCommit': head, 'baseline': manifest_ref,
        'adjudicationReceipts': adjudication_refs, 'changedIds': changed,
        'supplementalAdjudication': extra_ref,
        'preflightBuild': planned_ref, 'afterLangSha256': sha(expected),
        'files': [
            {'path': str(path.relative_to(ROOT)), 'beforeSha256': sha(frozen[path]),
             'afterSha256': sha(data)} for path, data in sorted(writes.items())
        ],
    }
    if independent_ref:
        plan.update(independentAdjudication=independent_ref, previousClosure=previous_closure)
    if args.preflight_only:
        (output / 'preflight.json').write_bytes(encode(plan))
        print(f'Preflight verified {len(changed)} corrections in {len(writes)} authored files.')
        return

    assert not git('status', '--porcelain') and git('rev-parse', 'HEAD').decode().strip() == head
    suffix = '.id-editorial-pending'

    def write_atomic(path, data):
        tmp = path.with_name(path.name + suffix)
        with tmp.open('xb') as stream:
            stream.write(data)
        assert path.read_bytes() == frozen[path]
        tmp.replace(path)

    assert all(not path.with_name(path.name + suffix).exists() for path in writes)
    applied = output / 'applied.json'
    write_rebind_outputs(writes, frozen, applied, encode(plan), write_atomic)
    primary, primary_ref = compile_to(output / 'build')
    replay, replay_ref = compile_to(output / 'rebuild')
    assert all({k: v for k, v in receipt.items() if k != 'artifact'} ==
               {k: v for k, v in primary.items() if k != 'artifact'} for receipt in (planned, replay))
    final = {
        **plan, 'cycle': cycle_number, 'beforeLang': manifest['target'],
        'target': {'path': primary['artifact'], 'sha256': sha(expected)},
        'native': manifest['native'], 'changedNativeIds': [],
        'buildVerification': primary_ref, 'rebuildVerification': replay_ref,
        'sourceWriteReceipt': {'path': str(applied.relative_to(ROOT)), 'sha256': sha(applied.read_bytes())},
        'configuration': {'path': str(config_path.relative_to(ROOT)), 'sha256': sha(writes.get(config_path, pin(config_path)))},
        'specialSceneChanges': affected, 'specialSceneDecisions': case_ref,
        'subtitleCueEdits': changed_cues, 'creditSpanEdits': changed_spans,
        'adjudicationTally': dict(Counter(
            edit['decision'] for ref in ([independent_ref] if independent_ref else adjudication_refs)
            for edit in load(by_ref(ref))['decisions'])),
    }
    (output / 'corrections.json').write_bytes(encode(final))
    print(f'Applied and rebuilt {len(changed)} corrections in {len(writes)} authored files.')


if __name__ == '__main__':
    main()
