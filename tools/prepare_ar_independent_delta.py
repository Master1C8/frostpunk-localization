#!/usr/bin/env python3
"""Bind Arabic independent corrections to their exact required reread."""
import argparse
from collections import defaultdict
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from prepare_ar_editorial_closure import SUBTITLE_IDS, glossary_dependencies, structured_text_evidence
from prepare_ar_semantic_baseline import fingerprint, pack
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, delta_review, ids_hash
from validate_source import validate_target


def review_packets(review, changed, mandatory, credit_id):
    """Prepare bounded packets while keeping structured/native units separate."""
    groups = defaultdict(list)
    dedicated = SUBTITLE_IDS | {credit_id}
    for row in review:
        identity = row['id']
        if row['ordinal'] is None:
            dedicated.add(identity)
        group = identity if identity in dedicated else parent(row['key'], identity)
        groups[group].append(row)
    output, index = {}, []
    changed, mandatory = set(changed), set(mandatory)
    for number, page in enumerate(pack(groups, dedicated), 1):
        filename = f'packet-{number:03}.jsonl'
        data = json_lines([row if row['id'] in changed else
                           {k: v for k, v in row.items() if not k.startswith('baselineTarget')} for row in page])
        ids = [row['id'] for row in page]
        output[filename] = data
        index.append({'id': number, 'path': filename, 'sha256': sha(data),
                      'ids': ids, 'mandatoryIds': [i for i in ids if i in mandatory]})
    seen = [i for packet in index for i in packet['ids']]
    assert len(seen) == len(set(seen)) == len(review) and set(seen) == {row['id'] for row in review}
    assert dedicated.intersection(seen) <= {p['ids'][0] for p in index if len(p['ids']) == 1}
    output['packet-index.json'] = encode(index)
    return output, index


def native_rows(doc, source_rows):
    edited = {row['id']: row for row in doc['edits']}
    unchanged = doc['intentionalUnchanged']
    assert edited.keys().isdisjoint(unchanged) and edited.keys() | unchanged.keys() == source_rows.keys()
    for identity, source in source_rows.items():
        if identity in edited:
            row = edited[identity]
            assert row['source'] == source['source'] and row['sourceSpan'] == source['sourceSpan']
            value = row['target']
        else:
            assert unchanged[identity]['value'] == source['source']
            value = source['source']
        yield dict(source, target=value, targetUtf16Sha256=fingerprint(value))


def prepare(correction_ref, invalidations_ref):
    frozen = {}

    def pin(ref):
        path = (ROOT / ref['path']).resolve()
        if path not in frozen:
            frozen[path] = pinned(ref)
        assert sha(frozen[path]) == ref['sha256']
        return frozen[path]

    def output(ref, manifest, name):
        path = Path(ref['path']).with_name(name)
        record = manifest['outputs'][name]
        raw = pin({'path': str(path), 'sha256': record['sha256']})
        assert len(raw) == record['bytes']
        return raw

    correction = load(pin(correction_ref))
    previous_ref = correction['previousClosure']
    previous = load(pin(previous_ref))
    adjudication = load(pin(correction['independentAdjudication']))
    verification_ref = adjudication['verification']
    verified = load(pin(verification_ref))
    cycle = correction['cycle']
    assert previous['locale'] == correction['locale'] == verified['locale'] == 'ar'
    assert cycle == previous['cycle'] + 1 and correction['beforeLang'] == previous['target'] == verified['target']
    assert previous_ref == adjudication['closureManifest'] == verified['closureManifest']
    assert previous['closureIdsSha256'] == verified['closureIdsSha256'] and not verified['clean']
    baseline_ref = previous['baseline']
    baseline = load(pin(baseline_ref))
    source = parse_lang(pin(baseline['source']))
    old, new = [parse_lang(pin(r)) for r in (correction['beforeLang'], correction['target'])]
    assert len(source) == len(old) == len(new) == 23475
    assert all(validate_target(source, rows) for rows in (old, new))
    build, repeat = [load(pin(correction[k])) for k in ('buildVerification', 'rebuildVerification')]
    assert pin(correction['target']) == pin({'path': repeat['artifact'], 'sha256': repeat['compiledLangSha256']})
    assert {k: v for k, v in build.items() if k != 'artifact'} == {k: v for k, v in repeat.items() if k != 'artifact'}
    paired = [load(line) for line in output(baseline_ref, baseline, 'paired-corpus.jsonl').splitlines()]
    native_sources = {row['id']: row for row in paired[len(source):]}
    assert len(native_sources) == 4
    before_native = load(pin(correction['previousNativeSnapshot']))
    native_ref = correction['native']['authored']
    native_raw = pin(native_ref)
    expected_native = previous.get('native')
    if expected_native is None:
        expected_native = load(pin(previous['application']))['native']['authored']
    assert correction['previousNativeSnapshot']['sha256'] == expected_native['sha256']
    ordered = [row['id'] for row in paired]
    assert ids_hash(ordered) == baseline['canonicalIdsSha256']
    before, after = [], []
    for row, src, a, b in zip(paired, source, old, new):
        assert row['id'] == f"english.lang:{src['ordinal']}" and row['source'] == src['value']
        assert row['key'] == src['key'] == a['key'] == b['key']
        for out, lang in ((before, a), (after, b)):
            out.append(dict(row, target=lang['value'], targetUtf16Sha256=fingerprint(lang['value'])))
    before.extend(native_rows(before_native, native_sources))
    after.extend(native_rows(load(native_raw), native_sources))
    past, current = ({row['id']: row for row in corpus} for corpus in (before, after))
    changed = correction['changedLang'] + correction['changedNative']
    assert changed == [i for i in ordered if past[i]['target'] != current[i]['target']]
    decisions = {r['id']: r for r in adjudication['decisions'] if r['decision'] != 'reject'}
    assert set(changed) == decisions.keys()
    for identity, decision in decisions.items():
        assert decision['value'] == current[identity]['target']
    previous_closure = load(output(previous_ref, previous, 'closure.json'))
    assert previous_closure['closureIdsSha256'] == previous['closureIdsSha256']
    regressions_raw = output(previous_ref, previous, 'mandatory-regressions.json')
    mandatory = load(regressions_raw)['ids']
    assert len(mandatory) == previous['mandatoryRegressionUnits']
    glossary_raw = output(previous_ref, previous, 'glossary-ar.json')
    glossary = load(glossary_raw)
    canonical_ref, = [r for r in baseline['frozenInputs'] if r['path'].endswith('/frostpunk/glossary.json')]
    terms = load(pin(canonical_ref))
    assert len(glossary) == 328 and list(glossary) == [r['id'] for r in terms]

    invalidated = load(pin(invalidations_ref))
    assert invalidated.keys() <= set(previous_closure['closureIds'])
    for row in invalidated.values():
        assert row['reason'].strip()
        pin(row['evidence'])
    parents = defaultdict(list)
    for row in after:
        parents[parent(row.get('key'), row['id'])].append(row['id'])
    selected_parents = {parent(current[i].get('key'), i) for i in changed}
    context = {i for group in selected_parents for i in parents[group]}
    structural = load(pin(baseline['specialScenes']))['cases']
    runtime = set(native_sources)
    for case in structural:
        if case['id'] in correction['specialSceneChanges']:
            runtime.update(case['sourceIds'])
    replacements = {r['path']: r['sha256'] for r in (
        correction['specialSceneDecisions'], correction['native']['staticVerification'],
    )}
    context_files = [dict(r, sha256=replacements.get(r['path'], r['sha256']))
                     for r in previous_closure['nonUnitContext']]
    native_proof = correction['native']['staticVerification']
    if not any(r['path'] == native_proof['path'] for r in context_files):
        context_files.append(dict(native_proof, reason='Source-pinned native declaration and read-back.'))
    for row in context_files:
        pin(row)
    selectors = [
        {'id': i, 'sourceIds': [i, *r['dependencyIds']], 'reason': r['reason']}
        for i, r in decisions.items() if r['dependencyIds']
    ]
    plan = {
        'schemaVersion': 1, 'cycle': cycle, 'contextIds': [i for i in ordered if i in context],
        'standaloneReasons': {i: 'Full source-parent fields are in contextIds.' for i in correction['changedLang']},
        'runtimeIds': [i for i in ordered if i in runtime], 'cycleCorrectedIds': changed,
        'selectors': selectors + list(glossary_dependencies(terms, glossary, before, after, set(changed))),
        'contextFiles': context_files, 'invalidatedIds': list(invalidated),
        'nativeContext': {i: {'files': [native_proof['path']], 'unitIds': [i]} for i in correction['changedNative']},
    }
    closure = build_closure(before, after, plan, mandatory)
    assert closure['changedIds'] == changed
    removed = set(previous_closure['closureIds']) - set(closure['closureIds'])
    retired = {i: 'Unchanged and outside all dependencies of the current correction cycle.' for i in ordered if i in removed}
    delta = delta_review(ordered, previous_closure, closure, changed, invalidated, retired)
    delta.update(previousClosure=previous_ref, previousVerification=verification_ref, invalidationsInput=invalidations_ref)

    review = [dict(current[i], baselineTarget=past[i]['target'],
                   baselineTargetUtf16Sha256=past[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    by_id = {r['id']: r for r in review}
    derived, = [r['derived'] for r in build['batches'] if 'headingsPath' in r['derived']]
    contract = load(pin({'path': str(DEFAULT_CONTRACT), 'sha256': derived['contractSha256']}))
    headings = pin({'path': derived['headingsPath'], 'sha256': derived['headingsSha256']})
    credit_rows, tracks = structured_text_evidence(current, past, contract, load(headings))
    packets, index = review_packets([by_id[i] for i in delta['reviewIds']], changed, mandatory, contract['sourceId'])
    outputs = {
        'closure-plan.json': encode(plan, errors='backslashreplace'),
        'closure.json': encode(closure, errors='backslashreplace'), 'delta.json': encode(delta),
        'changed-ids.txt': ('\n'.join(changed) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'review-ids.txt': ('\n'.join(delta['reviewIds']) + '\n').encode(),
        'mandatory-regressions.json': regressions_raw, 'glossary-ar.json': glossary_raw,
        'review-rows.jsonl': json_lines(review), 'native-authored.json': native_raw,
        'credits-authored.json': headings, 'editable-credit-headings.jsonl': json_lines(credit_rows),
        'timed-subtitle-cues.json': encode(tracks), **packets,
    }
    assert sha(outputs['review-ids.txt']) == ids_hash(delta['reviewIds'])
    manifest = {
        'schemaVersion': 1, 'locale': 'ar', 'cycle': cycle, 'baseline': baseline_ref,
        'previousClosure': previous_ref, 'previousVerification': verification_ref, 'correction': correction_ref,
        'target': correction['target'], 'native': native_ref,
        'currentGlossaryFingerprint': previous['currentGlossaryFingerprint'],
        'imageTextScope': previous['imageTextScope'], 'closureUnits': len(review), 'changedUnits': len(changed),
        'mandatoryRegressionUnits': len(mandatory), 'closureIdsSha256': closure['closureIdsSha256'],
        'reviewUnits': len(delta['reviewIds']), 'reviewIdsSha256': delta['reviewIdsSha256'], 'packets': len(index),
        'structuredText': {'creditHeadingSpans': len(credit_rows),
                           'timedSubtitleCues': sum(len(t['cues']) for t in tracks)},
        'outputs': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in outputs.items()},
    }
    return manifest, outputs, frozen


def main():
    if not __debug__:
        raise RuntimeError('Delta preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('correction', 'invalidations', 'output'):
        parser.add_argument('--' + option, required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    assert ROOT / 'dist' in output.parents and not output.exists()

    def reference(path):
        return {'path': str(path.resolve().relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    manifest, files, frozen = prepare(reference(args.correction), reference(args.invalidations))
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in files.items()}, frozen,
                         output / 'manifest.json', encode(manifest))
    print(f"{manifest['reviewUnits']} independent delta rows in {manifest['packets']} packets")


if __name__ == '__main__':
    main()
