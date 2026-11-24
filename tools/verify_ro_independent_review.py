#!/usr/bin/env python3
"""Verify exact coverage and attribution of independent Romanian review receipts."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from ru_editorial_review_sets import ids_hash


def utf16_sha(value):
    return sha(value.encode('utf-16le', errors='surrogatepass'))


def verify(closure_ref, directory, allow_partial):
    manifest = load(pinned(closure_ref))
    assert manifest['locale'] == 'ro' and manifest['cycle'] == 1
    assert manifest['model'] == {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium'}
    folder = (ROOT / closure_ref['path']).parent
    assert directory.is_relative_to(ROOT / 'dist') and directory != folder

    def output(name):
        expected = manifest['outputs'][name]
        path = folder / name
        raw = path.read_bytes()
        assert len(raw) == expected['bytes'] and sha(raw) == expected['sha256'], path
        return raw

    for key in ('source', 'target', 'inventory', 'configuration'):
        pinned(manifest[key])
    closure = load(output('closure.json'))
    order = closure['closureIds']
    closure_set = set(order)
    mandatory = closure['components']['mandatory-regressions']['ids']
    changed = closure['changedIds']
    assert len(order) == len(closure_set) == manifest['closureUnits']
    assert len(mandatory) == len(set(mandatory)) == manifest['mandatoryRegressions']
    assert set(mandatory) <= closure_set and set(changed) <= closure_set
    for key, ids in (('changed', changed), ('closure', order)):
        assert ids_hash(ids) == closure[f'{key}IdsSha256'] == manifest[f'{key}IdsSha256']
        assert output(key + '-ids.txt').decode().splitlines() == ids
    for component in closure['components'].values():
        assert len(component['ids']) == len(set(component['ids'])) == component['count']
        assert ids_hash(component['ids']) == component['idsSha256']
    assert closure_set == set().union(*(set(item['ids']) for item in closure['components'].values()))
    structured = load(output('structured-text.json'))
    assert sum(len(track['cues']) for track in structured['tracks']) == 59
    assert len(structured['credits']) == 201
    structured_ids = {'english.lang:330', *(track['id'] for track in structured['tracks'])}
    mandatory_set = set(mandatory)
    corpus = [load(line) for line in output('corrected-corpus.jsonl').splitlines()]
    declared = {row['id']: row for row in corpus}
    assert len(declared) == len(corpus) == manifest['sourceUnits']
    assert [row['id'] for row in corpus if row['id'] in closure_set] == order
    reviewed_rows = {row['id']: row for row in map(load, output('review-rows.jsonl').splitlines())}
    assert list(reviewed_rows) == order
    packets = load(output('packet-index.json'))
    assert len(packets) == manifest['reviewPackets']
    packet_ids = [identity for packet in packets for identity in packet['ids']]
    assert len(packet_ids) == len(set(packet_ids)) and set(packet_ids) == closure_set
    receipts = sorted(directory.glob('packet-*.json'))
    assert len(receipts) <= len(packets)
    assert [path.name for path in receipts] == [f'packet-{i:03d}.json' for i in range(1, len(receipts)+1)]
    reviewed = set()
    regressions = set()
    structured_reviewed = set()
    findings = []
    references = []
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
        for finding in receipt['findings']:
            identity = finding['id']
            assert identity in packet['ids'] and finding['objectiveReason'].strip()
            assert isinstance(finding['dependencyIds'], list) and set(finding['dependencyIds']) <= declared.keys()
            suggestion = finding['suggestedTarget']
            assert suggestion and suggestion != declared[identity]['target']
        reviewed.update(receipt['reviewedIds'])
        regressions.update(receipt['mandatoryIds'])
        structured_reviewed.update(receipt['reviewedStructured'])
        findings.extend(receipt['findings'])
        references.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw_receipt)})
    completed = len(receipts) == len(packets)
    if completed:
        assert reviewed == closure_set and regressions == mandatory_set and structured_reviewed == structured_ids
    if not allow_partial and not completed:
        raise ValueError(f'Independent review is incomplete: {len(receipts)} of {len(packets)} packet receipts.')
    return {
        'closureManifest': closure_ref, 'target': manifest['target'],
        'status': ('complete with findings' if findings else 'clean') if completed else 'in progress',
        'packetReceipts': references, 'packetsReviewed': len(receipts), 'packetsTotal': len(packets),
        'unitsReviewed': len(reviewed), 'mandatoryRegressionsReviewed': len(regressions),
        'structuredOwnersReviewed': [identity for identity in order if identity in structured_reviewed],
        'findings': findings,
    }


def main():
    if not __debug__:
        raise RuntimeError('Independent review verification requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--allow-partial', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    checkpoint = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())
    reference = checkpoint['locales']['ro']['independentReviewScope']['manifest']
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
