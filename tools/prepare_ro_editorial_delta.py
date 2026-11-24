#!/usr/bin/env python3
"""Freeze the Romanian correction delta against the first independently reviewed corpus."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import unicodedata

from build_es419_draft import ROOT, encode, load, sha
from build_ro_draft import LOCALE, SOURCE
from frostpunk_assets import build_lang, parse_lang
from prepare_cs_editorial_closure import affected_terms
from prepare_cs_semantic_baseline import fingerprint, pack
from prepare_es419_review_bundle import json_lines
from prepare_ro_editorial_closure import matching_dependencies, structured_context
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, compare_corpora, delta_review, ids_hash
from validate_source import validate_target
from verify_id_corpus_fonts import PICKER_PREFIX, alphabet, measure


def prepare(previous_path, verification_path, rebuild_path, output):
    frozen = {}

    def read(path, sha256=None):
        path = (ROOT / path).resolve(strict=True)
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def ref(path):
        path = (ROOT / path).resolve(strict=True)
        return {'path': str(path.relative_to(ROOT)), 'sha256': sha(read(path))}

    def file_from_manifest(ref, manifest, name):
        record = manifest['outputs'][name]
        raw = read((ROOT / ref['path']).parent / name, record['sha256'])
        assert len(raw) == record['bytes']
        return raw

    previous_ref, verification_ref, rebuild_ref = map(ref, (previous_path, verification_path, rebuild_path))
    assert verification_ref['path'] != rebuild_ref['path']
    previous, verified, rebuilt = (load(read(**x)) for x in (previous_ref, verification_ref, rebuild_ref))
    assert previous['locale'] == 'ro' and previous['cycle'] >= 1
    cycle = previous['cycle'] + 1
    assert {k: v for k, v in verified.items() if k != 'compiledLang'} == {
        k: v for k, v in rebuilt.items() if k != 'compiledLang'}
    target_ref = verified['compiledLang']
    assert target_ref['path'] != rebuilt['compiledLang']['path']
    target = read(**target_ref)
    assert target == read(**rebuilt['compiledLang'])
    assert verified['totalRecords'] == verified['authoredDispositions'] == 23475
    configuration = load(read(**verified['translationConfig']))
    previous_configuration = load(read(**previous['configuration']))
    assert {k: v for k, v in configuration.items() if k != 'independentCorrections'} == {
        k: v for k, v in previous_configuration.items() if k != 'independentCorrections'}
    assert configuration['independentCorrections'] == verified['independentCorrections']
    earlier_corrections, correction_ref = verified['independentCorrections'][:-1], verified['independentCorrections'][-1]
    assert earlier_corrections == previous_configuration.get('independentCorrections', [])
    correction = load(read(**correction_ref))
    assert correction['reviewClosure'] == previous_ref and correction['baseLangSha256'] == previous['target']['sha256']
    assert correction['model'] == previous['model'] and correction['siteLocale'] == 'ro'
    for receipt in correction['packetReceipts'] + correction.get('findingRevisions', []):
        read(**receipt)

    baseline_ref = previous['baseline']
    baseline = load(read(**baseline_ref))
    assert previous['source'] == baseline['source'] and previous['inventory'] == baseline['inventory']
    for manifest in (baseline, previous):
        assert manifest['locale'] == 'ro' and manifest['model'] == correction['model']
    original = list(map(load, file_from_manifest(baseline_ref, baseline, 'paired-corpus.jsonl').splitlines()))
    prior = list(map(load, file_from_manifest(previous_ref, previous, 'corrected-corpus.jsonl').splitlines()))
    source = parse_lang(read(**previous['source']))
    records = parse_lang(target)
    assert build_lang(records) == target and len(source) == len(records) == 23475
    validation = validate_target(source, records)
    assert len(original) == len(prior) == 23479
    order = [row['id'] for row in original]
    assert ids_hash(order) == baseline['canonicalIdsSha256']
    current = {}
    for row in prior:
        i = row['ordinal']
        if i is None:
            current[row['id']] = row.copy()
            continue
        assert (source[i]['key'], source[i]['value']) == (row['key'], row['source'])
        assert (records[i]['ordinal'], records[i]['key']) == (i, row['key'])
        value = records[i]['value']
        current[row['id']] = dict(row, target=value, targetUtf16Sha256=fingerprint(value))
    corrected = compare_corpora(prior, list(current.values()))
    assert corrected == list(correction['edits']) and corrected
    assert all(unicodedata.is_normalized('NFC', current[i]['target']) for i in corrected)
    assert not any(set('ŞşŢţ') & set(row['target']) for row in current.values())

    previous_closure = load(file_from_manifest(previous_ref, previous, 'closure.json'))
    assert previous_closure['closureIdsSha256'] == previous['closureIdsSha256']
    old_ids = set(previous_closure['closureIds'])
    plan = load(file_from_manifest(previous_ref, previous, 'scope.json'))
    for binding in plan['contextFiles']:
        read(binding['path'], binding['sha256'])
    context_paths = {binding['path'] for binding in plan['contextFiles']}
    runtime_ids = set(plan['runtimeIds'])
    for decision in correction['adjudication']:
        for binding in decision.get('runtimeEvidence', []):
            read(**binding)
            runtime_ids.add(decision['id'])
            if binding['path'] not in context_paths:
                plan['contextFiles'].append({**binding, 'reason': 'Casing evidence from the corresponding exact-package control.'})
                context_paths.add(binding['path'])
    plan['runtimeIds'] = [i for i in order if i in runtime_ids]
    assert runtime_ids == set(plan['runtimeIds'])
    prior_by_id = {row['id']: row for row in prior}
    related = {i for item in correction['adjudication'] if 'wording' in item for i in item['dependencies']}
    related.update(corrected)
    direct = related.copy()
    glossary_raw = file_from_manifest(baseline_ref, baseline, 'glossary-ro.json')
    glossary = load(glossary_raw)
    terms = load(read(**configuration['glossary']['canonicalSource']))
    assert [term['id'] for term in terms] == list(glossary) and len(glossary) == 328
    glossary_projection = {}
    for selector in affected_terms(terms, glossary, prior_by_id, current, set(corrected)):
        term = selector['id']
        candidates = selector['sourceIds']
        reason = 'The correction changes a local use. Review the exact edited and directly dependent uses of the glossary term.'
        included = set(candidates) & direct
        if term in {'frostpunk-hephaestus', 'frostpunk-prometheus'}:
            included.update(candidates)
            reason = 'The corrected vessel identity is shared by its other named occurrences.'
        if term in {'frostpunk-efficiency', 'frostpunk-convicts'}:
            risk = r'\brandament\w*' if term == 'frostpunk-efficiency' else r'\bdeținu\w*'
            included.update(i for i in candidates if re.search(risk, prior_by_id[i]['target'], re.IGNORECASE))
            reason = 'Include uses vulnerable to the same unapproved alternative and the explicitly related uses.'
        projected = [i for i in candidates if i in included]
        assert projected and set(selector['triggerIds']) <= included
        glossary_projection[term] = {'candidateCount': len(candidates), 'candidateIdsSha256': ids_hash(candidates),
                                     'triggerIds': selector['triggerIds'], 'retainedContextIds': projected,
                                     'reason': reason}
        plan['selectors'].append({'id': f'independent-cycle{cycle}-{term}',
                                  'sourceIds': projected, 'reason': reason})
        related.update(projected)
    plan.setdefault('glossaryProjectionByCycle', {})[str(cycle)] = glossary_projection
    cinematic_ref = ref(SOURCE / 'cinematic-structure.json')
    scenes = load(read(**baseline['specialScenes']))['cases']
    scopes = matching_dependencies(ROOT / cinematic_ref['path'], scenes, set(corrected))
    assert sha((ROOT / cinematic_ref['path']).read_bytes()) == cinematic_ref['sha256']
    related.update(i for scope in scopes for i in scope['ids'])
    assert related <= current.keys()
    groups = defaultdict(list)
    parents = {}
    for identity, row in current.items():
        group = parent(row.get('key'), identity)
        parents[identity] = group
        groups[group].append(identity)
    context_groups = {parents[i] for i in related}
    context = {i for group in context_groups for i in groups[group]}
    for group, ids in groups.items():
        if group in context_groups:
            plan['selectedParents'][group] = ids
    plan['sceneScope'].extend(scope for scope in scopes if scope not in plan['sceneScope'])
    for identity in corrected:
        if '/Entries/' not in current[identity]['key']:
            plan['standaloneReasons'][identity] = 'The complete declared parent is enumerated in the delta context.'

    # Include direct repetitions relative to the first reviewed target, even when
    # the original-cycle target and source had a different set of matches.
    source_values = {current[i]['source'] for i in corrected}
    target_values = {value for i in corrected for value in (prior_by_id[i]['target'], current[i]['target'])}
    repeats = {i for i in order if current[i]['source'] in source_values or
               prior_by_id[i]['target'] in target_values or current[i]['target'] in target_values}
    invalidated = (related | context | repeats) & old_ids
    context.update(plan['contextIds'])
    plan['contextIds'] = [i for i in order if i in context]
    plan['selectors'].append({'id': f'independent-cycle{cycle}-repetitions-and-direct-dependencies',
                              'sourceIds': [i for i in order if i in related or i in repeats],
                              'reason': 'Exact review dependencies and prior and current repetitions of corrected wording.'})
    plan.update(cycle=cycle, target=target_ref, cycleCorrectedIds=corrected,
                invalidatedIds=[i for i in order if i in invalidated])
    regression = load(file_from_manifest(baseline_ref, baseline, 'mandatory-regressions.json'))
    mandatory = regression['ids']
    assert ids_hash(mandatory) == regression['idsSha256'] and len(mandatory) == 4386
    closure = build_closure(original, list(current.values()), plan, mandatory)
    removed = old_ids - set(closure['closureIds'])
    retired = {i: 'The current closure no longer selects this repetition of the previous target.'
               for i in order if i in removed}
    delta = delta_review(order, previous_closure, closure, corrected, invalidated, retired)
    review = [dict(current[i], baselineTarget=prior_by_id[i]['target'],
                   baselineTargetUtf16Sha256=prior_by_id[i]['targetUtf16Sha256']) for i in delta['reviewIds']]
    review_groups = defaultdict(list)
    for row in review:
        review_groups[parents[row['id']]].append(row)

    credit_sheet = load(read(**baseline['credits']))
    contract = load(read(**credit_sheet['creditsContract']))
    credit_id = contract['sourceId']
    new_credit_edits = {}
    for binding in [configuration['editorialCorrections'], *verified['independentCorrections']]:
        edits = load(read(**binding))['edits']
        new_credit_edits.update(edits.get(credit_id, {}).get('wording', {}))
    structured = structured_context({r['id']: r for r in original}, current, credit_sheet, contract,
                                    {'edits': {credit_id: {'wording': new_credit_edits}}})
    prior_structure = load(file_from_manifest(previous_ref, previous, 'structured-text.json'))
    assert len(structured['credits']) == len(prior_structure['credits']) == 201
    for a, b in zip(structured['credits'], prior_structure['credits']):
        assert a['id'] == b['id']
        a['baselineTarget'] = b['target']
    assert len(structured['tracks']) == len(prior_structure['tracks']) == 4
    for a, b in zip(structured['tracks'], prior_structure['tracks']):
        assert a['id'] == b['id']
        assert len(a['cues']) == len(b['cues'])
        for new, old in zip(a['cues'], b['cues']):
            assert (new['index'], new['timing']) == (old['index'], old['timing'])
            new['baselineTarget'] = old['target']
            bounds = []
            for stamp in new['timing'].split(' --> '):
                hours, minutes, seconds, milliseconds = map(int, re.split(r'[:,]', stamp))
                bounds.append(((hours * 60 + minutes) * 60 + seconds) * 1000 + milliseconds)
            start, end = bounds
            new['durationMilliseconds'] = end - start
            assert end > start
            for field in ('source', 'target'):
                new[f'{field}CodepointsPerSecond'] = round(len(new[field]) * 1000 / (end - start), 2)
    dedicated = {parents[i] for i in [credit_id, *(track['id'] for track in structured['tracks'])]}

    fonts = load(file_from_manifest(baseline_ref, baseline, 'font-preflight.json'))
    characters = {
        'body': alphabet(row['target'] for row in current.values()
                         if row['ordinal'] is not None and not row['key'].startswith((PICKER_PREFIX, 'CREDITS'))),
        'credits': alphabet([current[credit_id]['target']]),
        'native': alphabet(current[i]['target'] for i in order[-4:]),
        'romanian': set('ĂăÂâÎîȘșȚț'), 'autonym': set('Română (VN)'),
    }
    metrics = {}
    for name in fonts['faces']:
        data = file_from_manifest(baseline_ref, baseline, name)
        assert sha(data) == fonts['faces'][name]['sha256']
        metrics[name] = measure(data, characters)
        assert all(not entry['missing'] for entry in metrics[name]['coverage'].values())
    assert not fonts['picker']['coverage']['autonym']['missing']

    pending = {
        'scope.json': encode(plan, errors='backslashreplace'), 'closure.json': encode(closure),
        'delta.json': encode(delta), 'review-rows.jsonl': json_lines(review),
        'corrected-corpus.jsonl': json_lines(current.values()), 'glossary-ro.json': glossary_raw,
        'structured-text.json': encode(structured),
        'review-ids.txt': ('\n'.join(delta['reviewIds']) + '\n').encode(),
        'font-coverage.json': encode({'target': target_ref, 'faces': metrics,
                                      'native': baseline['native'], 'picker': fonts['picker']}),
    }
    assert sha(pending['review-ids.txt']) == delta['reviewIdsSha256']
    packets = []
    for number, rows in enumerate(pack(review_groups, dedicated), 1):
        name = f'packet-{number:03}.jsonl'
        pending[name] = data = json_lines(rows)
        packets.append({'packet': number, 'path': name, 'sha256': sha(data), 'ids': [r['id'] for r in rows]})
    packet_ids = [i for packet in packets for i in packet['ids']]
    assert len(packet_ids) == len(set(packet_ids)) and set(packet_ids) == set(delta['reviewIds'])
    pending['packet-index.json'] = encode(packets)
    receipt = {
        'schemaVersion': 1, 'locale': 'ro', 'cycle': cycle, 'model': previous['model'], 'baseline': baseline_ref,
        'previousClosure': previous_ref, 'previousTarget': previous['target'], 'target': target_ref,
        'source': previous['source'], 'inventory': previous['inventory'], 'native': previous['native'],
        'verification': verification_ref, 'cleanRebuild': rebuild_ref, 'corrections': correction_ref,
        'configuration': verified['translationConfig'], 'sourceUnits': len(order), 'correctedUnits': len(corrected),
        'closureUnits': len(closure['closureIds']), 'closureIdsSha256': closure['closureIdsSha256'],
        'reviewUnits': len(review), 'reviewIdsSha256': delta['reviewIdsSha256'], 'reviewPackets': len(packets),
        'mandatoryRegressions': len(mandatory), 'mandatoryInDelta': len(set(mandatory) & set(delta['reviewIds'])),
        'retiredUnits': len(retired), 'validation': validation,
        'outputs': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in pending.items()},
    }
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in pending.items()}, frozen,
                         output / 'manifest.json', encode(receipt))
    print(f'{len(review)} exact delta units, {len(corrected)} corrected, {len(packets)} review packets.')


def main():
    if not __debug__:
        raise RuntimeError('Delta preparation requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--verification', type=Path, required=True)
    parser.add_argument('--rebuild', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        raise ValueError('Use a new project dist directory')
    prepare(args.previous, args.verification, args.rebuild, output)


if __name__ == '__main__':
    main()
