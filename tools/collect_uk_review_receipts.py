#!/usr/bin/env python3
"""Collect the single Ukrainian reviewer's completed packet receipts."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from verify_uk_independent_review import additional_packet_findings, supplemental_observations, verify
from verify_vi_independent_review import reference


def collect(packet_ref, auth_ref, receipt_dir):
    packet_manifest = load(pinned(packet_ref))
    authorization = load(pinned(auth_ref))
    assignment, = authorization['assignments']
    reviewer = assignment['reviewer']
    assert authorization['packetManifest'] == packet_ref
    assert authorization['closure'] == packet_manifest['closure']
    assert assignment['packets'] == [item['id'] for item in packet_manifest['packets']]
    pins = {'closureManifestSha256': packet_manifest['closure']['sha256'],
            'candidateLangSha256': packet_manifest['target']['sha256'],
            'candidateNativeSha256': packet_manifest['native']['sha256']}
    found = []
    pending = []
    counts = {'units': 0, 'mandatory': 0, 'findings': 0, 'contextObservations': 0}
    expected = set()
    for packet in packet_manifest['packets']:
        number = packet['id']
        path = receipt_dir / f'packet-{number:03d}.json'
        expected.add(path)
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            pending.append(number)
            continue
        try:
            receipt = load(raw)
        except ValueError as error:
            raise ValueError(f'Packet receipt is unreadable: {path}') from error
        assert receipt['reviewBatch'] == number, path
        assert receipt.get('reviewer', reviewer) == reviewer, path
        assert all(receipt[key] == digest for key, digest in pins.items()), path
        assert receipt['reviewedIds'] == packet['reviewIds'] and receipt['mandatoryRegressionIds'] == packet['mandatoryIds'], path
        assert receipt['reviewedTargetHashes'] == packet['reviewedTargetHashes'] and not receipt['unresolved'], path
        found.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw), 'bytes': len(raw)})
        counts['units'] += len(receipt['reviewedIds'])
        counts['mandatory'] += len(receipt['mandatoryRegressionIds'])
        counts['findings'] += len(receipt['findings'])
        counts['contextObservations'] += len(receipt.get('contextOnlyEditorialObservations', []))
    if set(receipt_dir.glob('packet-[0-9][0-9][0-9].json')) - expected:
        raise ValueError('Unrecognized reviewer packet receipt')
    addenda = sorted(receipt_dir.glob('packet-*-finding-*-addendum.json'))
    index = {'schemaVersion': 1, 'locale': 'uk', 'reviewCycle': packet_manifest.get('cycle', 1), 'packetManifest': packet_ref,
             'scope': pins, 'reviewer': reviewer, 'receipts': found,
             'findingAddenda': [reference(path) for path in addenda]}
    supplemental = sorted(receipt_dir.glob('context-*-binding.json'))
    if supplemental:
        index['supplementalContextReceipts'] = [reference(path) for path in supplemental]
        counts['supplementalContextObservations'] = sum(1 for _ in supplemental_observations(index))
    additional = sorted(receipt_dir.glob('packet-*-additional-*-findings.json'))
    if additional:
        index['additionalPacketFindings'] = [reference(path) for path in additional]
        counts['additionalFindings'] = sum(1 for _ in additional_packet_findings(index))
    return index, pending, counts


def main():
    if not __debug__:
        raise RuntimeError('Review receipt collection requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('packets', 'authorization', 'receipts'):
        parser.add_argument(f'--{name}', required=True, type=Path)
    parser.add_argument('--output', type=Path, help='Verify and write the index after every packet receipt is present')
    args = parser.parse_args()
    dist = ROOT / 'dist'
    receipts = (ROOT / args.receipts).resolve()
    assert receipts.is_relative_to(dist) and receipts != dist
    packet_ref, auth_ref = map(reference, (args.packets, args.authorization))
    index, pending, counts = collect(packet_ref, auth_ref, receipts)
    print(f"{len(index['receipts'])} packet receipts, {len(pending)} pending, {counts}",
          f'missing begins at {pending[0]}' if pending else '')
    if args.output is not None:
        out = (ROOT / args.output).resolve()
        assert out.is_relative_to(dist) and not out.exists()
        if pending:
            raise ValueError('Complete packet receipts are required to write a review index')
        verify(packet_ref, load(pinned(auth_ref)), index)
        with out.open('xb') as stream:
            stream.write(encode(index))


if __name__ == '__main__':
    main()
