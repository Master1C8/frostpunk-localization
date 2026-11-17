#!/usr/bin/env python3
"""Rebuild the reconciled Thai semantic corrections from the authored inputs."""
import argparse
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import build_es419_draft as builder
from build_es419_draft import ROOT, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target

LOCALE = ROOT / 'localization/locales/th'
DIST = ROOT / 'dist'


def identity_ref(path, raw):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(raw)}


def row_fingerprint(value):
    return sha(value.encode('utf-16-le', 'surrogatepass'))


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adjudicated', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or output == DIST or not output.is_relative_to(DIST):
        raise ValueError('Use a new directory under project dist/')

    head = git('rev-parse', 'HEAD').decode().strip()
    assert git('branch', '--show-current').strip() == b'main'
    changes = git('status', '--porcelain').splitlines()
    assert all(line == b'?? tools/apply_th_semantic_corrections.py' for line in changes)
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

    checkpoint = load(pin('localization/CHECKPOINT.json'))['locales']['th']
    editorial = checkpoint['editorial']
    original_proposal_ref = editorial['adjudicationPreflight']['manifest']
    original_proposal = load(pinned(original_proposal_ref))
    adjudicated_path = args.adjudicated.resolve()
    assert adjudicated_path.is_relative_to(DIST)
    spec_raw = pin(adjudicated_path)
    proposal_ref = identity_ref(adjudicated_path, spec_raw)
    spec = load(spec_raw)
    assert spec['previousProposalPreflight'] == original_proposal_ref
    before_edits = {edit['id']: edit for edit in original_proposal['lang']}
    after_edits = {edit['id']: edit for edit in spec['lang']}
    assert all(after_edits[k] == edit for k, edit in before_edits.items())
    assert set(after_edits) - set(before_edits) == set(spec['adjudicationAdditions'])
    baseline_ref = editorial['preflight']['manifest']
    baseline = load(pinned(baseline_ref))
    assert spec['locale'] == baseline['locale'] == 'th'
    assert spec['pairedCorpus'] == baseline_ref
    assert spec['reviewReceipts'] == editorial['reviewReceipts'] and len(spec['reviewReceipts']) == 64
    for ref in spec['reviewReceipts']:
        pinned(ref)
    assert spec['beforeLang'] == baseline['target'] and spec['nativeAuthored'] == baseline['native']['authored']
    pinned(spec['nativeAuthored'])
    source = parse_lang(pinned(baseline['source']))
    before = parse_lang(pinned(spec['beforeLang']))
    expected = pinned(spec['proposedLang'])
    proposed = parse_lang(expected)
    assert len(source) == len(before) == len(proposed) == 23475
    assert validate_target(source, proposed)
    changed = [f'english.lang:{i}' for i, (old, new) in enumerate(zip(before, proposed))
               if old['value'] != new['value']]
    assert changed == spec['changedLang']

    build = load(pinned(baseline['targetManifest']))
    owners, _, _ = authoring_index(build, pin)
    documents = {}

    def document(path):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(LOCALE), path
        if path not in documents:
            documents[path] = load(pin(path))
        return documents[path]

    changed_lang = set()
    reclassified = spec['reclassifiedDisplayDispositions']
    reclassified_seen = set()
    for edit in spec['lang']:
        identity = edit['id']
        i = ordinal(identity)
        src, old, new = (rows[i]['value'] for rows in (source, before, proposed))
        assert identity not in changed_lang and edit['owner'] == owners[identity]
        assert edit['reason'].strip() and edit['value'] == edit['proposal'] == new and old != new != src
        assert edit['sourceUtf16Sha256'] == row_fingerprint(src)
        assert edit['reviewedTargetUtf16Sha256'] == row_fingerprint(old)
        changed_lang.add(identity)
        if i in TRACKS:
            owner = load(pin(owners[identity]))
            sheet = document(owner['subtitleCues'])['tracks'][identity]
            assert apply_authored_cues(src, sheet['cues']) == old
            edited = {str(cue['index']): cue['text'] for cue in cues(new)}
            assert apply_authored_cues(src, edited) == new
            assert [int(k) for k, v in edited.items() if sheet['cues'][k] != v] == spec['subtitleCueChanges'][identity]
            sheet['cues'] = edited
        else:
            owner = document(owners[identity])
            assert owner['translations'][identity] == old
            unchanged = owner.get('intentionalUnchanged', {})
            if identity in reclassified:
                assert old == src and unchanged.pop(identity) == reclassified[identity]
                reclassified_seen.add(identity)
            else:
                assert identity not in unchanged and old != src
            owner['translations'][identity] = new
    assert reclassified_seen == set(reclassified)

    contract = load(pin(DEFAULT_CONTRACT))
    credit_id = contract['sourceId']
    credit_owner = load(pin(owners[credit_id]))
    credit_sheet = document(credit_owner['creditsHeadings'])
    headings = credit_sheet['headingsBySource']
    span_sources = {r['id']: r['source'] for r in contract['editableSpans']}
    for edit in spec['creditSpans']:
        name = span_sources[edit['id']]
        assert name == edit['source'] and edit['parentId'] == credit_id
        assert list(span_sources.values()).count(name) == 1
        assert headings[name] == edit['reviewedTarget'] and edit['proposal'] != name
        assert name not in credit_sheet['intentionalUnchanged']
        headings[name] = edit['proposal']
    assert changed_lang | {credit_id} == set(changed) and credit_id not in changed_lang
    assert apply_authored_headings(source[ordinal(credit_id)]['value'],
                                   {i: headings[s] for i, s in span_sources.items()},
                                   contract) == proposed[ordinal(credit_id)]['value']

    translation_path = str((LOCALE / 'translation.json').relative_to(ROOT))
    translation_ref, = [ref for ref in baseline['frozenInputs'] if ref['path'] == translation_path]
    assert checkpoint['translateEdit']['configuration']['path'] == translation_ref['path']
    pinned(translation_ref)
    config = document(translation_ref['path'])
    decision_ref = config['pretranslation']['specialSceneDecisions']
    previous_decision = decision_ref.copy()
    pinned(decision_ref)
    decisions = document(decision_ref['path'])
    cases = load(pin('localization/source/special-scenes.json', build['registrySha256']))['cases']
    affected = {}
    for case in cases:
        record = decisions['cases'][case['id']]
        old, new = (case_values_sha256(case, rows) for rows in (before, proposed))
        assert old == record['targetValuesSha256']
        touched = [i for i in case['sourceIds'] if i in changed_lang or i == credit_id]
        assert bool(touched) == (old != new)
        if touched:
            affected[case['id']] = touched
            record['targetValuesSha256'] = new
    decisions['coordinatorEditorialRebinding'] = {
        'previousDecision': previous_decision, 'proposalPreflight': proposal_ref,
        'changedCases': list(affected), 'compiledLangSha256': sha(expected),
        'status': 'Coordinator changes applied. Independent dependency review pending.',
    }
    decision_ref['sha256'] = sha(encode(decisions))
    writes = {path: encode(doc) for path, doc in documents.items()}
    for path in writes:
        assert frozen[path] == encode(load(frozen[path])) and frozen[path] != writes[path]
        assert git('show', f'{head}:{path.relative_to(ROOT)}') == frozen[path]

    read_bytes = Path.read_bytes

    def read_planned(path):
        resolved = path.resolve()
        return writes[resolved] if resolved in writes else read_bytes(path)

    def compile_to(folder):
        with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(folder)]):
            builder.main('th', 'translation.json')
        result = load((folder / 'verification.json').read_bytes())
        assert (ROOT / result['artifact']).read_bytes() == expected
        for k in ('totalRecords', 'authoredDispositions', 'wholeValueLocksChecked', 'completeDraftCases'):
            assert result[k] == build[k], k
        assert result['changedRecords'] == build['changedRecords'] + len(reclassified)
        assert result['unchangedDispositions'] == [i for i in build['unchangedDispositions'] if i not in reclassified]
        return result

    output.mkdir()
    with patch.object(Path, 'read_bytes', read_planned):
        planned = compile_to(output / 'overlay-build')
    assert git('rev-parse', 'HEAD').decode().strip() == head
    assert git('status', '--porcelain').splitlines() == changes
    plan = {
        'baseCommit': head, 'proposalPreflight': proposal_ref, 'compiledLangSha256': sha(expected),
        'files': [{'path': str(path.relative_to(ROOT)), 'beforeSha256': sha(frozen[path]),
                   'afterSha256': sha(raw)} for path, raw in sorted(writes.items())],
    }

    def temp_path(path):
        return path.with_name('.' + path.name + '.th-editorial')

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

    def current_ref(path):
        path = ROOT / path
        return identity_ref(path, path.read_bytes())

    report = {
        'schemaVersion': 1, 'locale': 'th', 'sourceCommit': head, 'source': baseline['source'],
        'proposalPreflight': proposal_ref, 'baseline': baseline_ref, 'beforeLang': spec['beforeLang'],
        'afterLang': current_ref(normal['artifact']), 'native': baseline['native'],
        'changedLang': changed, 'creditSpans': [r['id'] for r in spec['creditSpans']],
        'reclassifiedDisplayDispositions': reclassified,
        'adjudicationAdditions': spec['adjudicationAdditions'],
        'subtitleCueChanges': spec['subtitleCueChanges'], 'specialSceneChanges': affected,
        'configuration': current_ref(translation_ref['path']), 'specialSceneDecisions': decision_ref,
        'buildVerification': current_ref(output / 'build/verification.json'),
        'rebuildVerification': current_ref(output / 'rebuild/verification.json'),
        'sourceWriteReceipt': current_ref(output / 'applied.json'),
        'unchangedWholeValueLocks': normal['wholeValueLocksChecked'],
        'boundary': 'Coordinator corrected corpus rebuilt twice. Independent review and runtime checks pending.',
    }
    file = output / 'corrections.json'
    file.write_bytes(encode(report))
    print(len(changed), 'corrected LANG records in', len(writes), 'authored files', current_ref(file))


if __name__ == '__main__':
    main()
