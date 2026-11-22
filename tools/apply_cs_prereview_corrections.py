#!/usr/bin/env python3
"""Apply source-bound coordinator follow-ups before the first independent review."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

import build_es419_draft as builder
from apply_cs_semantic_corrections import LOCALE, ROOT, CHECKPOINT, git
from build_es419_draft import case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from prepare_cs_semantic_baseline import fingerprint
from prepare_zh_tw_review_bundle import authoring_index
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target


def apply(output, decisions_path):
    head = git('rev-parse', 'HEAD').decode().strip()
    assert git('branch', '--show-current').strip() == b'main' and not git('status', '--porcelain')
    frozen = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def evidence(path):
        path = (ROOT / path).resolve()
        return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    raw = pin(CHECKPOINT)
    locale = load(raw)['locales']['cs']
    assert locale['independentEditorialReview']['status'] == 'not-run'
    draft = locale['draft']
    original_application_ref = locale['semanticCorrectionApplication']['manifest']
    application = load(pin(**original_application_ref))
    assert application['afterLang'] == draft['compiledLang']
    decisions = load(pin(decisions_path))
    assert decisions['locale'] == 'cs' and decisions['beforeLang'] == application['afterLang']
    assert decisions['previousClosure'] == locale['editorialClosure']['manifest']
    for receipt in decisions['rereadReceipts']:
        assert receipt in locale['correctionReread']['receipts']
        pin(**receipt)

    source = parse_lang(pin(**application['source']))
    previous = parse_lang(pin(**application['afterLang']))
    baseline = load(pin(**application['baseline']))
    initial = parse_lang(pin(**baseline['target']))
    target = [row.copy() for row in previous]
    current_build = load(pin(**application['buildVerification']))
    owners, unchanged, _ = authoring_index(current_build, pin)
    documents = {}

    def document(path):
        path = (ROOT / path).resolve()
        assert path.is_relative_to(LOCALE)
        if path not in documents:
            documents[path] = load(pin(path))
        return documents[path]

    changes = decisions['changes']
    ids = [r['id'] for r in changes]
    assert len(set(ids)) == len(ids) and sorted(ids, key=ordinal) == ids
    for item in changes:
        i = ordinal(item['id'])
        old, new = previous[i]['value'], item['target']
        assert new != old and item['reason'].strip()
        assert item['sourceUtf16Sha256'] == fingerprint(source[i]['value'])
        assert item['beforeUtf16Sha256'] == fingerprint(old)
        assert old[len(old.rstrip()):] == new[len(new.rstrip()):]
        assert old.count('\n') == new.count('\n')
        assert item['id'] not in unchanged and set(item['dependencyIds']) <= owners.keys()
        targets = document(owners[item['id']])['translations']
        assert targets[item['id']] == old
        targets[item['id']] = target[i]['value'] = new
    assert validate_target(source, target)
    expected = build_lang(target)
    assert ids == [f'english.lang:{i}' for i, (a, b) in enumerate(zip(previous, target)) if a != b]
    assert [r['key'] for r in initial] == [r['key'] for r in source]
    total = [f'english.lang:{i}' for i, (a, b) in enumerate(zip(initial, target)) if a['value'] != b['value']]
    restored = [identity for identity in ids if identity not in total]
    assert set(total) == (set(application['changedLang']) | set(ids)) - set(restored)

    config_path = ROOT / draft['config']['path']
    config = document(config_path)
    prior_special = config['pretranslation']['specialSceneDecisions'].copy()
    assert prior_special == application['specialSceneDecisions']
    pin(**prior_special)
    special = document(prior_special['path'])
    cases = application['specialSceneChanges'].copy()
    for scene in load(pin(**baseline['specialScenes']))['cases']:
        record = special['cases'][scene['id']]
        assert record['targetValuesSha256'] == case_values_sha256(scene, previous)
        new_digest = case_values_sha256(scene, target)
        if record['targetValuesSha256'] != new_digest:
            record['targetValuesSha256'] = new_digest
            changed = set(cases.get(scene['id'], [])) | set(ids)
            cases[scene['id']] = [i for i in scene['sourceIds'] if i in changed]
    decision_ref = evidence(decisions_path)
    special['coordinatorPrereviewRebinding'] = {
        'previousDecision': prior_special, 'decisions': decision_ref, 'compiledLangSha256': sha(expected),
    }
    fresh_special = dict(prior_special, sha256=sha(encode(special)))
    config['pretranslation']['specialSceneDecisions'] = fresh_special
    writes = {p: encode(doc) for p, doc in documents.items()}
    for path, content in writes.items():
        assert frozen[path] != content and frozen[path] == git('show', f'{head}:{path.relative_to(ROOT)}')
    default_read = Path.read_bytes

    def read_overlay(path):
        overlay = writes.get(path.resolve())
        return default_read(path) if overlay is None else overlay

    def compile_at(folder):
        argv = [str(builder.__file__), '--output', str(folder)]
        with patch.object(sys, 'argv', argv):
            builder.main('cs', 'translation.json')
        verification = load((folder / 'verification.json').read_bytes())
        assert (ROOT / verification.pop('artifact')).read_bytes() == expected
        for field in ('totalRecords', 'authoredDispositions', 'wholeValueLocksChecked',
                      'completeDraftCases', 'targetGlossaryLayerSha256'):
            assert verification[field] == current_build[field]
        return verification

    output.mkdir()
    with patch.object(Path, 'read_bytes', read_overlay):
        proposed = compile_at(output / 'overlay-build')
    assert git('rev-parse', 'HEAD').decode().strip() == head and not git('status', '--porcelain')
    temporary = {p: p.with_name('.' + p.name + '.cs-prereview') for p in writes}
    assert all(not path.exists() for path in temporary.values())

    def write_one(path, data):
        stage = temporary[path]
        with stage.open('xb') as stream:
            stream.write(data)
        assert path.read_bytes() == frozen[path]
        stage.replace(path)

    receipt = output / 'applied.json'
    plan = {'baseCommit': head, 'decisions': decision_ref, 'compiledLangSha256': sha(expected),
            'files': [{'path': str(p.relative_to(ROOT)), 'beforeSha256': sha(frozen[p]),
                       'afterSha256': sha(data)} for p, data in sorted(writes.items())]}
    write_rebind_outputs(writes, frozen, receipt, encode(plan), write_one)
    assert compile_at(output / 'build') == compile_at(output / 'rebuild') == proposed
    verification = output / 'build/verification.json'
    report = dict(
        application, sourceCommit=head, previousApplication=original_application_ref,
        prereviewDecisions=decision_ref, prereviewChangedLang=ids, restoredBaselineLang=restored, changedLang=total,
        configuration=evidence(config_path), specialSceneDecisions=fresh_special, specialSceneChanges=cases,
        afterLang=evidence(load(verification.read_bytes())['artifact']),
        buildVerification=evidence(verification), rebuildVerification=evidence(output / 'rebuild/verification.json'),
        overlayVerification=evidence(output / 'overlay-build/verification.json'), sourceWriteReceipt=evidence(receipt),
    )
    path = output / 'corrections.json'
    with path.open('xb') as stream:
        stream.write(encode(report))
    print(len(ids), 'prereview corrections;', len(total), 'cumulative corrected LANG records;', path)


def main():
    if not __debug__:
        raise RuntimeError('Corrections require enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decisions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and output.parent.is_dir() and not output.exists()
    apply(output, args.decisions.resolve())


if __name__ == '__main__':
    main()
