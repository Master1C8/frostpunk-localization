#!/usr/bin/env python3
"""Reproduce and validate a Hindi independent correction-delta review."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from build_es419_draft import encode, load
from frostpunk_credits import DEFAULT_CONTRACT
from prepare_hi_independent_delta import prepare
from record_hi_semantic_adjudication import reference, utf16_hash
from ru_editorial_review_sets import ids_hash
from verify_hi_independent_review import CREDITS, MODEL, SUBTITLES, read_output
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


def preflight(manifest_ref):
    manifest = load(read_pinned(manifest_ref))
    assert manifest['locale'] == 'hi'
    inputs = [manifest[key] for key in (
        'previousPackets', 'currentPackets', 'previousVerification', 'invalidationEvidence',
    )]
    with TemporaryDirectory(prefix='hi-delta-replay-', dir=ROOT / 'dist') as temporary:
        replay = Path(temporary) / 'replay'
        assert prepare(*inputs, replay) == manifest
        for name in manifest['outputs']:
            assert read_output(manifest_ref, manifest, name) == (replay / name).read_bytes()
    previous = load(read_pinned(manifest['previousVerification']))
    packets_ref = manifest['currentPackets']
    packet_manifest = load(read_pinned(packets_ref))
    assert packet_manifest['correctedLANG'] == manifest['correctedLANG']
    closure = load(read_pinned(packet_manifest['closureManifest']))
    assert closure['nativeVerification'] == manifest['nativeVerification']
    baseline_ref = closure['auditBinding']['baseline']
    baseline = load(read_pinned(baseline_ref))
    corpus = read_output(baseline_ref, baseline, 'paired-corpus.jsonl')
    known = {load(line)['id'] for line in corpus.splitlines()}
    assert len(known) == baseline['sourceUnits']
    contract = load(read_pinned({
        'path': DEFAULT_CONTRACT,
        'sha256': closure['inputs'][str(DEFAULT_CONTRACT.relative_to(ROOT))],
    }))
    return manifest, previous, known, len(contract['editableSpans'])


def verify(manifest_ref, directory, authorization_ref):
    auth = load(read_pinned(authorization_ref))
    assert auth['locale'] == 'hi' and auth['deltaManifest'] == manifest_ref
    assert auth['ownerAuthorizationEvidence'].strip()
    reviewer = auth['reviewer']
    assert reviewer['model'] == MODEL and reviewer['agentId'].strip() and reviewer['sessionId'].strip()
    observed = load(read_pinned(auth['observedModel']))
    assert observed['reviewer'] == reviewer and observed['forkTurns'] == 'none'
    manifest, previous, known, credit_spans = preflight(manifest_ref)
    assert previous['reviewer']['model'] == reviewer['model']
    current_packets = load(read_pinned(manifest['currentPackets']))
    index = load(read_output(manifest_ref, manifest, 'packet-index.json'))
    expected = {f'receipt-{packet["number"]:03}.json' for packet in index}
    assert {path.name for path in directory.glob('receipt-*.json')} == expected
    findings, unresolved, verified_receipts = [], [], []
    reviewed, mandatory = set(), set()
    structured = {CREDITS: credit_spans, **SUBTITLES}
    for packet in index:
        receipt_ref = reference(directory / f'receipt-{packet["number"]:03}.json')
        receipt = load(read_pinned(receipt_ref))
        assert receipt['schemaVersion'] == 1
        assert receipt['reviewer'] == reviewer and receipt['deltaManifest'] == manifest_ref
        assert receipt['correctedLANG'] == manifest['correctedLANG']
        assert (receipt['packet'], receipt['packetSha256']) == (packet['number'], packet['sha256'])
        rows = [load(line) for line in read_output(manifest_ref, manifest, packet['path']).splitlines()]
        ids = packet['ids']
        assert ids == [row['id'] for row in rows] == receipt['reviewedIds']
        assert len(ids) == len(set(ids)) and reviewed.isdisjoint(ids)
        assert receipt['mandatoryIds'] == packet['mandatoryIds']
        for field in ('source', 'predecessorTarget', 'target'):
            hashes = {row['id']: row[field + 'Utf16Sha256'] for row in rows}
            assert hashes == {row['id']: utf16_hash(row[field]) for row in rows}
            assert receipt[field + 'Utf16Sha256ById'] == hashes
        assert receipt['structuredUnitsReviewed'] == {i: structured[i] for i in ids if i in structured}
        values = {row['id']: row['target'] for row in rows}
        for key, collection in (('findings', findings), ('unresolved', unresolved)):
            seen = set()
            for item in receipt[key]:
                identity = item['id']
                assert identity in values and identity not in seen and item['reason'].strip()
                dependencies = item['dependencyIds']
                assert len(dependencies) == len(set(dependencies)) and set(dependencies) <= known
                if key == 'findings':
                    assert item['suggestedTarget'].strip() and item['suggestedTarget'] != values[identity]
                seen.add(identity)
                collection.append({**item, 'receipt': receipt_ref})
        reviewed.update(ids)
        mandatory.update(packet['mandatoryIds'])
        verified_receipts.append(receipt_ref)

    ordered = manifest['decision']['reviewIds']
    assert len(reviewed) == len(ordered) and reviewed == set(ordered)
    assert len(mandatory) == manifest['mandatoryToReview']
    assert ids_hash(ordered) == manifest['decision']['reviewIdsSha256']
    return {
        'schemaVersion': 1, 'locale': 'hi', 'deltaManifest': manifest_ref,
        'authorization': authorization_ref, 'reviewer': reviewer,
        'previousVerification': manifest['previousVerification'],
        'correctedLANG': manifest['correctedLANG'], 'nativeVerification': manifest['nativeVerification'],
        'reviewedUnits': len(reviewed), 'mandatoryReviewed': len(mandatory),
        'reviewedIdsSha256': ids_hash(ordered), 'reviewedPackets': len(verified_receipts),
        'coverage': {
            'closureIdsSha256': current_packets['closureIdsSha256'],
            'units': current_packets['units'],
            'mandatoryRegressionUnits': current_packets['mandatoryRegressionUnits'],
        },
        'findings': findings, 'unresolved': unresolved, 'receipts': verified_receipts,
        'complete': True, 'clean': not findings and not unresolved,
    }


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi delta verifier with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    manifest_ref = reference(args.manifest.resolve(strict=True))
    if args.receipts is None and args.output is None:
        manifest, _, _, _ = preflight(manifest_ref)
        print(f'{len(manifest["decision"]["reviewIds"])} Hindi delta units reproduced.')
        return
    if args.receipts is None or args.output is None:
        parser.error('Supply both --receipts and a fresh --output under dist.')
    directory, output = args.receipts.resolve(strict=True), args.output.resolve()
    if ROOT / 'dist' not in directory.parents or not directory.is_dir() or ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Use paths under dist and a fresh verification output.')
    state = load(CHECKPOINT.read_bytes())['locales']['hi']['editorial']['independent']
    authorization = state.get('deltaAuthorization')
    if authorization is None:
        raise SystemExit('The checkpoint needs owner authorization for this independent Hindi delta.')
    verified = verify(manifest_ref, directory, authorization)
    with output.open('xb') as stream:
        stream.write(encode(verified))


if __name__ == '__main__':
    main()
