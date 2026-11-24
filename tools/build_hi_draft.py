#!/usr/bin/env python3
"""Build Hindi Frostpunk LANG from the verified special scenes and ordinary batches."""

import argparse
import json
from pathlib import Path

from build_es419_draft import apply_values, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from localization_review_scope import index_review_groups, resolve_review_groups
from validate_source import validate_target
from verify_hi_special_preparation import CHECKPOINT, LOCALE, ROOT, compile_preparation, read_pinned


def compile_draft(candidate=None, *, checkpoint_raw=None):
    if checkpoint_raw is None:
        checkpoint_raw = CHECKPOINT.read_bytes()
    lane = load(checkpoint_raw)['locales']['hi']
    prepared = lane['specialScenePreparation']
    gate_ref = prepared['ordinaryEntry']
    gate = load(read_pinned(gate_ref))
    workflow = load(read_pinned(lane['workflowBinding']))
    if gate['status'] != 'passed' or gate['locale'] != 'hi' or gate['model'] != workflow['model']:
        raise ValueError('Ordinary authoring requires the pinned Hindi entry decision')
    assert gate['sourceBinding'] == lane['sourceBinding']
    assert gate['workflowBinding'] == lane['workflowBinding']
    special, source, target, authored, exact, spans, locks, glossary = compile_preparation(
        checkpoint=checkpoint_raw)
    assert gate['stronglyBoundSpecialLangSha256'] == special['combinedProbeLANGSha256']
    assert set(prepared['casesCompleted']) == gate['specialCases'].keys() == special['caseCoverage'].keys()
    for case_id, case in special['caseCoverage'].items():
        assert case['authored'] == case['registered']
        assert gate['specialCases'][case_id]['targetValuesSha256'] == case['targetValuesSha256']

    scope_index = index_review_groups(source)
    batch_directory = LOCALE / 'batches'
    batch_paths = sorted(batch_directory.glob('*.json'))
    if candidate is not None:
        candidate = candidate.resolve()
        if candidate.parent != batch_directory or candidate in batch_paths:
            raise ValueError('Candidate must be an unpublished file in the Hindi batches directory')
        batch_paths.append(candidate)
    batches = []
    for path in batch_paths:
        raw = path.read_bytes()
        batch = load(raw)
        assert (batch['locale'], batch['sourceLocale']) == ('hi', 'en'), path
        assert batch['model'] == workflow['model'], path
        assert batch['translationEntrySha256'] == gate_ref['sha256'], path
        assert batch['targetGlossaryLayerSha256'] == gate['glossaryLayerSha256'], path
        assert set(batch['glossaryIds']) <= glossary.keys(), path
        groups = batch['ordinaryGroups']
        members = resolve_review_groups(source, groups, index=scope_index)
        expected = {f'english.lang:{row["ordinal"]}' for row in members} - authored
        values = batch['translations']
        if not values or values.keys() != expected:
            raise ValueError(f'Incomplete ordinary scope or duplicate occurrences: {path}')
        unchanged = batch.get('intentionalUnchanged', {})
        apply_values(values, unchanged, source, target, spans, locks)
        authored.update(values)
        exact.update(unchanged)
        batches.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw),
                        'dispositions': len(values), 'changed': len(values) - len(unchanged)})

    validate_target(source, target)
    compiled = build_lang(target)
    decoded = parse_lang(compiled)
    assert build_lang(decoded) == compiled
    delta = {f'english.lang:{row["ordinal"]}' for row, translated in zip(source, decoded)
             if row['value'] != translated['value']}
    assert delta == authored - exact
    assert all(decoded[ordinal(identity)]['value'] == value for identity, value in locks.items())
    return compiled, {
        'locale': 'hi', 'translationEntry': gate_ref, 'specialLANGSha256': special['combinedProbeLANGSha256'],
        'compiledLANGSha256': sha(compiled), 'totalRecords': len(decoded),
        'authoredDispositions': len(authored), 'changedRecords': len(delta),
        'wholeValueLocksExact': len(locks), 'ordinaryBatches': batches,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Optional new output directory under dist/')
    args = parser.parse_args()
    directory = args.output.resolve() if args.output else None
    dist = ROOT / 'dist'
    if directory and (directory == dist or not directory.is_relative_to(dist) or directory.exists()):
        raise ValueError('Use a new output directory under dist/')
    compiled, receipt = compile_draft()
    if directory:
        directory.mkdir(parents=True)
        artifact = directory / f'draft-{receipt["compiledLANGSha256"][:16]}.lang'
        with artifact.open('xb') as output:
            output.write(compiled)
        assert artifact.read_bytes() == compiled
        receipt['artifact'] = str(artifact.relative_to(ROOT))
        with (directory / 'verification.json').open('xb') as output:
            output.write(encode(receipt))
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
