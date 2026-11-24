#!/usr/bin/env python3
"""Verify exact coverage and attribution of independent Romanian review receipts."""
import argparse
from collections import defaultdict
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from ru_editorial_review_sets import compare_corpora, delta_review, ids_hash


def utf16_sha(value):
    return sha(value.encode('utf-16le', errors='surrogatepass'))


def verify(closure_ref, directory, allow_partial):
    manifest = load(pinned(closure_ref))
    cycle = manifest['cycle']
    assert manifest['locale'] == 'ro' and cycle >= 1
    assert manifest['model'] == {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium'}
    folder = (ROOT / closure_ref['path']).parent
    assert directory.is_relative_to(ROOT / 'dist') and directory != folder

    def output(name):
        expected = manifest['outputs'][name]
        path = folder / name
        raw = path.read_bytes()
        assert len(raw) == expected['bytes'] and sha(raw) == expected['sha256'], path
        return raw

    for key in ('inventory', 'configuration'):
        pinned(manifest[key])
    original = parse_lang(pinned(manifest['source']))
    translated = parse_lang(pinned(manifest['target']))
    assert len(original) == len(translated) == 23475
    closure = load(output('closure.json'))
    closure_order = closure['closureIds']
    closure_set = set(closure_order)
    mandatory = closure['components']['mandatory-regressions']['ids']
    changed = closure['changedIds']
    assert len(closure_order) == len(closure_set) == manifest['closureUnits']
    assert len(mandatory) == len(set(mandatory)) == manifest['mandatoryRegressions']
    assert set(mandatory) <= closure_set and set(changed) <= closure_set
    assert ids_hash(changed) == closure['changedIdsSha256']
    assert ids_hash(closure_order) == closure['closureIdsSha256'] == manifest['closureIdsSha256']
    for component in closure['components'].values():
        assert len(component['ids']) == len(set(component['ids'])) == component['count']
        assert ids_hash(component['ids']) == component['idsSha256']
    assert closure_set == set().union(*(set(item['ids']) for item in closure['components'].values()))
    if cycle == 1:
        assert ids_hash(changed) == manifest['changedIdsSha256']
        assert output('changed-ids.txt').decode().splitlines() == changed
        assert output('closure-ids.txt').decode().splitlines() == closure_order
        order = closure_order
    else:
        delta = load(output('delta.json'))
        order = delta['reviewIds']
        assert len(order) == len(set(order)) == manifest['reviewUnits']
        assert ids_hash(order) == delta['reviewIdsSha256'] == manifest['reviewIdsSha256']
        assert output('review-ids.txt').decode().splitlines() == order
        assert set(order) == set(delta['correctedIds'] + delta['newClosureIds'] + delta['explicitlyInvalidatedIds'])
        assert len(delta['correctedIds']) == manifest['correctedUnits']
        assert delta['correctedIds'] == closure['components']['current-cycle-corrections']['ids']
        assert len(delta['removedDependencyIds']) == manifest['retiredUnits']
        assert set(delta['removedDependencyIds']) == set(delta['retirementReasons'])
        assert all(reason.strip() for reason in delta['retirementReasons'].values())
    review_set = set(order)
    assert review_set <= closure_set
    structured = load(output('structured-text.json'))
    assert sum(len(track['cues']) for track in structured['tracks']) == 59
    assert len(structured['credits']) == 201
    structured_ids = review_set & {'english.lang:330', *(track['id'] for track in structured['tracks'])}
    mandatory_set = set(mandatory) & review_set
    assert len(mandatory_set) == manifest.get('mandatoryInDelta', manifest['mandatoryRegressions'])
    corpus = [load(line) for line in output('corrected-corpus.jsonl').splitlines()]
    declared = {row['id']: row for row in corpus}
    assert len(declared) == len(corpus) == manifest['sourceUnits']
    for row, source, target in zip(corpus, original, translated):
        assert (row['ordinal'], row['key'], row['source'], row['target']) == (
            source['ordinal'], source['key'], source['value'], target['value'])
        assert (source['ordinal'], source['key']) == (target['ordinal'], target['key'])
    assert [row['id'] for row in corpus if row['id'] in closure_set] == closure_order
    assert [row['id'] for row in corpus if row['id'] in review_set] == order
    reviewed_rows = {row['id']: row for row in map(load, output('review-rows.jsonl').splitlines())}
    assert list(reviewed_rows) == order
    if cycle > 1:
        previous_reference = manifest['previousClosure']
        previous = load(pinned(previous_reference))
        previous_folder = Path(previous_reference['path']).parent
        assert previous['cycle'] == cycle - 1 and previous['target'] == manifest['previousTarget']
        assert previous['source'] == manifest['source'] and previous['inventory'] == manifest['inventory']
        def read_previous(name):
            data = pinned({'path': str(previous_folder / name), 'sha256': previous['outputs'][name]['sha256']})
            assert len(data) == previous['outputs'][name]['bytes']
            return data
        previous_closure = load(read_previous('closure.json'))
        previous_rows = [load(line) for line in read_previous('corrected-corpus.jsonl').splitlines()]
        assert compare_corpora(previous_rows, corpus) == delta['correctedIds']
        assert delta_review(list(declared), previous_closure, closure, delta['correctedIds'],
                            delta['explicitlyInvalidatedIds'], delta['retirementReasons']) == delta
        for previous_row in previous_rows:
            reviewed_row = reviewed_rows.get(previous_row['id'])
            if reviewed_row is not None:
                assert reviewed_row['baselineTarget'] == previous_row['target']
    packets = load(output('packet-index.json'))
    assert len(packets) == manifest['reviewPackets']
    packet_ids = [identity for packet in packets for identity in packet['ids']]
    assert len(packet_ids) == len(set(packet_ids)) and set(packet_ids) == review_set
    receipts = sorted(directory.glob('packet-*.json'))
    assert len(receipts) <= len(packets)
    assert [path.name for path in receipts] == [f'packet-{i:03d}.json' for i in range(1, len(receipts)+1)]
    revisions = defaultdict(list)
    for path in sorted(directory.glob('revision-*.json')):
        raw = path.read_bytes()
        revision = load(raw)
        packet = revision['packet']
        assert 1 <= packet <= len(receipts)
        group = revisions[packet]
        assert path.name == f'revision-{packet:03d}-{len(group)+1:02d}.json'
        group.append((revision, {'path': str(path.relative_to(ROOT)), 'sha256': sha(raw)}))
    reviewed = set()
    regressions = set()
    structured_reviewed = set()
    findings = []
    references = []
    finding_revisions = []
    for position, packet in enumerate(packets, 1):
        assert packet['packet'] == position
        assert packet['path'] == f'packet-{position:03d}.jsonl'
        raw = output(packet['path'])
        assert packet['sha256'] == sha(raw)
        rows = [load(line) for line in raw.splitlines()]
        assert [row['id'] for row in rows] == packet['ids']
        for row in rows:
            assert row == reviewed_rows[row['id']]
            for field in ('source', 'target', 'baselineTarget'):
                assert utf16_sha(row[field]) == row[field+'Utf16Sha256'], row['id']
            for key, value in declared[row['id']].items():
                assert row[key] == value, row['id']
        if position > len(receipts):
            continue
        path = receipts[position - 1]
        raw_receipt = path.read_bytes()
        receipt = load(raw_receipt)
        assert receipt['packet'] == position and receipt['packetSha256'] == packet['sha256']
        assert receipt['closureManifestSha256'] == closure_ref['sha256']
        assert receipt['targetSha256'] == manifest['target']['sha256']
        assert receipt['reviewedIds'] == packet['ids']
        assert receipt['observation'].strip()
        assert receipt['mandatoryIds'] == [identity for identity in packet['ids'] if identity in mandatory_set]
        assert receipt['reviewedStructured'] == [identity for identity in packet['ids'] if identity in structured_ids]
        effective = {item['id']: item for item in receipt['findings']}
        assert len(effective) == len(receipt['findings'])
        for revision, reference in revisions.get(position, []):
            assert revision['receiptSha256'] == sha(raw_receipt), path
            if 'observationCorrection' in revision:
                assert revision['observationCorrection'].strip()
            corrections = revision.get('findingsCorrections', [])
            if corrections:
                assert len(corrections) == len({item['id'] for item in corrections})
                for item in corrections:
                    assert set(item) == {'id', 'suggestedTarget'} and item['id'] in effective
                    previous = effective[item['id']]
                    assert item['suggestedTarget'] != previous['suggestedTarget']
                    effective[item['id']] = {**previous, 'suggestedTarget': item['suggestedTarget']}
                finding_revisions.append(reference)
            else:
                assert 'observationCorrection' in revision
        for finding in effective.values():
            identity = finding['id']
            assert identity in packet['ids'] and finding['objectiveReason'].strip()
            assert isinstance(finding['dependencyIds'], list) and set(finding['dependencyIds']) <= declared.keys()
            suggestion = finding['suggestedTarget']
            assert suggestion and suggestion != declared[identity]['target'], f'{identity} repeats the current target'
        reviewed.update(receipt['reviewedIds'])
        regressions.update(receipt['mandatoryIds'])
        structured_reviewed.update(receipt['reviewedStructured'])
        findings.extend(effective.values())
        references.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw_receipt)})
    completed = len(receipts) == len(packets)
    if completed:
        assert reviewed == review_set and regressions == mandatory_set and structured_reviewed == structured_ids
    if not allow_partial and not completed:
        raise ValueError(f'Independent review is incomplete: {len(receipts)} of {len(packets)} packet receipts.')
    report = {
        'closureManifest': closure_ref, 'target': manifest['target'],
        'status': ('complete with findings' if findings else 'clean') if completed else 'in progress',
        'packetReceipts': references, 'packetsReviewed': len(receipts), 'packetsTotal': len(packets),
        'unitsReviewed': len(reviewed), 'mandatoryRegressionsReviewed': len(regressions),
        'structuredOwnersReviewed': [identity for identity in order if identity in structured_reviewed],
        'findings': findings,
    }
    if finding_revisions:
        report['findingRevisions'] = finding_revisions
    return report


def main():
    if not __debug__:
        raise RuntimeError('Independent review verification requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, help='A pinned Romanian delta manifest under project dist/')
    parser.add_argument('--allow-partial', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    checkpoint = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())
    state = checkpoint['locales']['ro']
    reference = state['independentReviewScope']['manifest']
    if args.manifest is not None:
        reference = state['independentDeltaScope']['manifest']
        assert args.manifest.resolve() == ROOT / reference['path']
    result = verify(reference, args.directory.resolve(), args.allow_partial)
    if args.output is not None:
        assert args.output.resolve().is_relative_to(ROOT / 'dist')
        with args.output.open('xb') as stream:
            stream.write(encode(result))
    print(f"{result['status']}: {result['packetsReviewed']}/{result['packetsTotal']} packets, "
          f"{result['unitsReviewed']} units, {result['mandatoryRegressionsReviewed']} regressions, "
          f"{len(result['findings'])} findings")


if __name__ == '__main__':
    main()
