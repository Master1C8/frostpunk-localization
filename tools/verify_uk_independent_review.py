#!/usr/bin/env python3
"""Verify the authorized Ukrainian first-cycle assignments and their receipts."""
import argparse
from pathlib import Path

from apply_uk_semantic_corrections import fingerprint
from build_es419_draft import ROOT, encode, load
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from ru_editorial_review_sets import ids_hash
from verify_vi_independent_review import native_values, reference, scope_output, verify_review_batches

REVIEWER_MODEL = {'provider': 'openai', 'model': 'gpt-6.2-sol',
                  'reasoningEffort': 'medium', 'inheritedHistory': False}


def verify(packet_ref, authorization, index):
    packets = load(pinned(packet_ref))
    closure_ref = packets['closure']
    closure = load(pinned(closure_ref))
    assert packets['locale'] == closure['locale'] == index['locale'] == authorization['locale'] == 'uk'
    assert closure['cycle'] == index['reviewCycle'] == 1
    assert authorization['packetManifest'] == index['packetManifest'] == packet_ref
    assert authorization['closure'] == closure_ref and authorization['authorizationEvidence'].strip()
    assignments = packets['assignments']
    authorized = authorization['assignments']
    assert len(assignments) == len(authorized) == 3
    reviewers = []
    expected_packets = {}
    for assigned, record in zip(assignments, authorized):
        reviewer = record['reviewer']
        assert record['packets'] == assigned['packets']
        assert all(reviewer.get(k) == v for k, v in REVIEWER_MODEL.items())
        assert reviewer['sessionId'].strip()
        assert load(pinned(record['modelVerification']))['reviewer'] == reviewer
        reviewers.append(reviewer)
        for number in record['packets']:
            assert number not in expected_packets
            expected_packets[number] = reviewer
    assert index['reviewer'] == reviewers[0]
    assert len({r['sessionId'] for r in reviewers}) == len(reviewers)

    assert closure['target'] == packets['target'] and closure['native'] == packets['native']
    font_ref = packets['fontCoverage']
    fonts = load(pinned(font_ref))
    assert fonts['target'] == closure['target'] and fonts['native'] == closure['native']
    order = scope_output(closure_ref, closure, 'closure-ids.txt').decode().splitlines()
    mandatory = load(scope_output(closure_ref, closure, 'mandatory-regressions.json'))['ids']
    assert ids_hash(order) == closure['closureIdsSha256']
    assert ids_hash(mandatory) == closure['mandatoryIdsSha256']
    assert len(order) == len(set(order)) == closure['units']['closure']
    assert len(mandatory) == len(set(mandatory)) == closure['units']['mandatoryRegressions']
    selected = set(order)
    required = set(mandatory)
    assert required <= selected
    values = {f"english.lang:{r['ordinal']}": r['value'] for r in parse_lang(pinned(closure['target']))}
    values.update(native_values(closure))
    assert len(values) == closure['units']['semanticCoverage'] == 23479
    hashes = {identity: fingerprint(value) for identity, value in values.items()}
    pins = {'closureManifestSha256': closure_ref['sha256'],
            'candidateLangSha256': closure['target']['sha256'],
            'candidateNativeSha256': closure['native']['sha256']}
    assert index['scope'] == pins

    by_packet = {packet['id']: packet for packet in packets['packets']}
    assert len(by_packet) == len(packets['packets']) and by_packet.keys() == expected_packets.keys()
    packet_order = [number for group in assignments for number in group['packets']]
    assert len(index['receipts']) == len(packet_order)
    context_findings = set()
    findings_seen = set()
    for number, receipt_ref in zip(packet_order, index['receipts']):
        receipt = load(pinned(receipt_ref))
        packet = by_packet[number]
        assert receipt['reviewBatch'] == number and receipt['reviewer'] == expected_packets[number]
        assert receipt['reviewedIds'] == packet['reviewIds']
        assert receipt['mandatoryRegressionIds'] == packet['mandatoryIds']
        assert receipt['reviewedTargetHashes'] == packet['reviewedTargetHashes']
        path = Path(packet_ref['path']).with_name(packet['path'])
        raw = pinned({'path': str(path), 'sha256': packet['sha256']})
        context_ids = {line.split(b'\t', 2)[1].decode() for line in raw.splitlines()
                       if line.startswith(b'C\t')}
        for item in receipt.get('contextOnlyEditorialObservations', []):
            identity = item['id']
            assert identity in context_ids and identity not in selected
            assert item['reviewedTargetUtf16Sha256'] == hashes[identity] and item['reason'].strip()
            assert set(item.get('dependencyIds', ())) <= hashes.keys()
            context_findings.add(identity)
        for item in receipt['findings']:
            identity = item['id']
            assert identity not in findings_seen
            assert item['suggestedTarget'] != values[identity]
            findings_seen.add(identity)
    findings = verify_review_batches(index, reviewers, selected, required, hashes, pins)
    assert findings == len(findings_seen)
    return {'schemaVersion': 1, 'locale': 'uk', 'cycle': 1, 'closure': closure_ref,
            'target': closure['target'], 'native': closure['native'], 'fontCoverage': font_ref,
            'glossaryLayerSha256': closure['glossaryLayerSha256'], 'reviewers': reviewers,
            'reviewedUnits': len(selected), 'currentClosureIdsSha256': closure['closureIdsSha256'],
            'mandatoryRegressionsInCurrentClosure': len(required), 'mandatoryRegressionsReviewedThisCycle': len(required),
            'findings': findings + len(context_findings), 'contextFindings': len(context_findings),
            'clean': findings == 0 and not context_findings}


def main():
    if not __debug__:
        raise RuntimeError('Independent review validation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('packets', 'authorization', 'index', 'output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and not output.exists()
    packet_ref, auth_ref, index_ref = (reference(path) for path in (args.packets, args.authorization, args.index))
    verified = verify(packet_ref, load(pinned(auth_ref)), load(pinned(index_ref)))
    verified.update(packetManifest=packet_ref, authorization=auth_ref, reviewIndex=index_ref)
    with output.open('xb') as stream:
        stream.write(encode(verified))
    print(f"{verified['reviewedUnits']} verified IDs and {verified['findings']} findings")


if __name__ == '__main__':
    main()
