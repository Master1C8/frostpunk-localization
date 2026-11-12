#!/usr/bin/env python3
"""Freeze the exact review set after an independently reviewed zh-TW correction cycle."""
import argparse
from pathlib import Path
import subprocess

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from prepare_es419_editorial_closure import source_parent
from prepare_es419_review_bundle import json_lines
from prepare_zh_tw_editorial_closure import glossary_selectors
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, compare_corpora, delta_review, ids_hash

DIST = ROOT / 'dist'
REVIEWER = {'provider': 'openai', 'name': 'gpt-6.1-sol', 'reasoning': 'high'}


def main():
    if not __debug__:
        raise RuntimeError('Delta preparation requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', required=True, type=Path, help='Previous closure or delta manifest')
    parser.add_argument('--current-corpus', required=True, type=Path)
    parser.add_argument('--corrections', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(DIST) or output == DIST:
        raise ValueError('Use a new project dist directory')
    frozen = {}

    def pin(path, digest=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        data = frozen[path]
        if digest is not None and sha(data) != digest:
            raise ValueError(f'Delta input fingerprint differs: {path}')
        return data

    def reference(path):
        path = (ROOT / path).resolve()
        return {'path': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                'sha256': sha(pin(path))}

    def pinned(ref):
        return pin(ref['path'], ref['sha256'])

    def load_corpus(ref):
        manifest = load(pinned(ref))
        assert (manifest['locale'], manifest['sourceLocale'], manifest['model']) == ('zh-TW', 'en', REVIEWER)
        parent = (ROOT / ref['path']).parent
        rows = [load(line) for line in pin(parent / 'paired-corpus.jsonl',
                                           manifest['outputs']['paired-corpus.jsonl']['sha256']).splitlines()]
        english, target = (parse_lang(pinned(manifest[key])) for key in ('source', 'target'))
        assert len(rows) == manifest['records'] == 23479
        assert len(english) == len(target) == 23475
        assert len(rows) - len(target) == manifest['native']['units'] == 4
        for row, source, translated in zip(rows, english, target):
            assert (row['ordinal'], row['key'], row['source'], row['target']) == (
                source['ordinal'], source['key'], source['value'], translated['value'])
            assert source['key'] == translated['key']
        native = manifest['native']
        native_ref = native['authored']
        receipt = load(pinned(native['staticReceipt']))
        assert receipt['authoredSha256'] == native_ref['sha256']
        native_raw = (ROOT / native_ref['path']).read_bytes()
        if sha(native_raw) != native_ref['sha256']:
            native_raw = subprocess.check_output(
                ['git', 'show', manifest['createdFromHead'] + ':' + native_ref['path']], cwd=ROOT)
        else:
            pin(native_ref['path'], native_ref['sha256'])
        assert sha(native_raw) == native_ref['sha256']
        native_draft = load(native_raw)
        values = {row['id']: row['target'] for row in native_draft['edits']}
        values.update({i: row['value'] for i, row in native_draft['intentionalUnchanged'].items()})
        assert {row['id']: row['target'] for row in rows[len(english):]} == values
        assert set(values) == set(receipt['confirmedNativeIds']) and len(values) == 4
        return manifest, rows

    previous_ref, current_ref, correction_ref = map(reference, (args.previous, args.current_corpus, args.corrections))
    previous = load(pinned(previous_ref))
    assert (previous['locale'], previous['reviewerModel']) == ('zh-TW', REVIEWER)
    prior_files = {Path(item['path']).name: item for item in previous['outputs']}
    old_set = load(pinned(prior_files['closure.json']))
    plan = load(pinned(prior_files['closure-plan.json']))
    prior_ref = previous['corrected'] if previous['cycle'] == 1 else previous['currentCorpus']
    original_ref = previous['baseline']
    original, base_rows = load_corpus(original_ref)
    prior, prior_rows = load_corpus(prior_ref)
    current, current_rows = load_corpus(current_ref)
    correction = load(pinned(correction_ref))
    assert original['source'] == prior['source'] == current['source'] == correction['source']
    assert original['inventory'] == prior['inventory'] == current['inventory']
    assert original['imageTextScope'] == prior['imageTextScope'] == current['imageTextScope']
    assert correction['previousReviewManifest'] == previous_ref
    assert correction['beforeLang'] == prior['target'] and correction['afterLang'] == current['target']
    assert correction['beforeNative'] == prior['native']['authored']
    assert correction['afterNative'] == current['native']['authored']

    order = [row['id'] for row in current_rows]
    current_by = {row['id']: row for row in current_rows}
    prior_by = {row['id']: row for row in prior_rows}
    corrected = compare_corpora(prior_rows, current_rows)
    assert corrected == correction['changedIds'] and corrected
    context_ids = set(correction['dependencyIds'])
    invalidated = correction['invalidatedIds']
    assert context_ids <= current_by.keys() and set(invalidated) <= set(old_set['closureIds'])
    assert len(invalidated) == len(set(invalidated))
    groups = set(plan['completeGroups'])
    groups.update(source_parent(current_by[identity]['key']) for identity in corrected
                  if current_by[identity].get('key'))
    plan['completeGroups'] = sorted(group for group in groups
                                    if not any(group.startswith(other + '/') for other in groups))
    cycle = previous['cycle'] + 1
    plan.update(cycle=cycle, cycleCorrectedIds=corrected, invalidatedIds=invalidated)
    if context_ids:
        plan['selectors'].append({'id': f'independent-cycle-{cycle}-dependencies',
                                  'reason': 'Exact dependency IDs bound by adjudicated findings.',
                                  'sourceIds': [i for i in order if i in context_ids]})
    for identity, details in correction.get('nativeContext', {}).items():
        assert identity in corrected and current_by[identity]['ordinal'] is None
        plan.setdefault('nativeContext', {})[identity] = details
    for item in plan['contextFiles']:
        pinned(item)
    glossary_ref, = [r for r in original['frozenInputs'] if r['path'].endswith('/frostpunk/glossary.json')]
    glossary = load(pinned(glossary_ref))
    current_dir = (ROOT / current_ref['path']).parent
    layer = load(pin(current_dir / 'glossary-zh-TW.json', current['outputs']['glossary-zh-TW.json']['sha256']))
    assert [entry['id'] for entry in glossary] == list(layer) and len(layer) == 328
    assert current['outputs']['glossary-zh-TW.json'] == prior['outputs']['glossary-zh-TW.json']
    for selector in glossary_selectors(glossary, layer, prior_by, current_by, corrected):
        plan['selectors'].append(dict(selector, id=f"independent-cycle-{cycle}-{selector['id']}"))
    mandatory = load(pin(current_dir / 'mandatory-regressions.json',
                         current['outputs']['mandatory-regressions.json']['sha256']))['ids']
    assert len(mandatory) == len(set(mandatory)) == current['mandatoryRegressionUnits']

    new_set = build_closure(base_rows, current_rows, plan, mandatory)
    removed = set(old_set['closureIds']) - set(new_set['closureIds'])
    retired = {}
    for name, component in old_set['components'].items():
        for identity in removed.intersection(component['ids']):
            retired.setdefault(identity, []).append(name)
    reasons = {identity: f"Current closure selectors no longer include this ID. Previous components: {', '.join(names)}."
               for identity, names in retired.items()}
    delta = delta_review(order, old_set, new_set, corrected, invalidated, reasons)
    review_rows = [dict(current_by[i], baselineTarget=prior_by[i]['target'],
                        baselineTargetUtf16Sha256=prior_by[i]['targetUtf16Sha256']) for i in delta['reviewIds']]
    review_ids = ('\n'.join(delta['reviewIds']) + '\n').encode()
    assert sha(review_ids) == delta['reviewIdsSha256'] == ids_hash(delta['reviewIds'])
    pending = {
        output / 'closure-plan.json': encode(plan),
        output / 'closure.json': encode(new_set),
        output / 'delta.json': encode(delta),
        output / 'review-rows.jsonl': json_lines(review_rows),
        output / 'review-ids.txt': review_ids,
    }
    for tool in (__file__, 'tools/ru_editorial_review_sets.py', 'tools/prepare_zh_tw_editorial_closure.py'):
        pin(tool)
    manifest = {
        'schemaVersion': 1, 'locale': 'zh-TW', 'cycle': cycle, 'reviewerModel': REVIEWER,
        'sourceCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'baseline': original_ref, 'previousClosure': previous_ref, 'previousTarget': prior['target'],
        'currentCorpus': current_ref, 'target': current['target'], 'corrections': correction_ref,
        'reviewUnits': len(review_rows), 'reviewIdsSha256': delta['reviewIdsSha256'],
        'correctedUnits': len(corrected), 'newClosureUnits': len(new_set['closureIds']),
        'newClosureIdsSha256': new_set['closureIdsSha256'], 'retiredUnits': len(removed),
        'mandatoryRegressionUnits': len(mandatory), 'mandatoryInDelta': len(set(mandatory) & set(delta['reviewIds'])),
        'inputs': [reference(path) for path in sorted(frozen)],
        'outputs': [{'path': str(path.relative_to(ROOT)), 'sha256': sha(data), 'bytes': len(data)}
                    for path, data in pending.items()],
    }
    output.mkdir()
    write_rebind_outputs(pending, frozen, output / 'manifest.json', encode(manifest))
    print(f"{manifest['reviewUnits']} exact delta units, {manifest['correctedUnits']} corrected, {len(removed)} retired.")


if __name__ == '__main__':
    main()
