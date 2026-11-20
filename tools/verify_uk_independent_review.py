#!/usr/bin/env python3
"""Verify the authorized Ukrainian first-cycle assignments and their receipts."""
import argparse
import json
from pathlib import Path

from apply_uk_semantic_corrections import fingerprint
from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import ids_hash
from verify_vi_independent_review import native_values, reference, scope_output, verify_review_batches

REVIEWER_MODEL = {'provider': 'openai', 'model': 'gpt-6.2-sol',
                  'reasoningEffort': 'medium', 'inheritedHistory': False}


def verify_packet_rows(raw, packet, scope, mandatory, rows, parents):
    """Bind the actual reading material, including context rows, to the corpus."""
    expected = set(packet['reviewIds'])
    seen = set()
    seen_groups = set()
    context = set()
    group = None
    group_members = []
    for line in raw.decode('utf-8').split('\n'):
        if not line:
            continue
        if line.startswith('"'):
            if group is not None:
                assert group_members == parents[group], group
            group = json.loads(line)
            assert group in parents and group not in seen_groups, group
            seen_groups.add(group)
            group_members = []
            continue
        tag, identity, label, source, target = line.split('\t', 4)
        owner, field, english, ukrainian = rows[identity]
        assert owner == group and identity not in seen, identity
        escaped_field = field.encode('utf-8', errors='backslashreplace').decode('utf-8')
        assert label == escaped_field and json.loads(source) == english and json.loads(target) == ukrainian, identity
        expected_tag = 'C'
        if identity in scope:
            assert identity in expected, identity
            expected_tag = 'M' if identity in mandatory else 'R'
        assert tag == expected_tag, identity
        if tag == 'C':
            context.add(identity)
        seen.add(identity)
        group_members.append(identity)
    assert group is not None and group_members == parents[group], group
    assert seen - context == expected
    assert set(packet['mandatoryIds']) == expected & mandatory
    assert all(set(parents[group]) & expected for group in seen_groups)
    return context


def packet_corpus(closure):
    baseline = load(pinned(closure['baseline']))
    source = parse_lang(pinned(baseline['source']))
    target = parse_lang(pinned(closure['target']))
    assert len(source) == len(target) == 23475
    rows = {}
    parents = {}
    for english, ukrainian in zip(source, target):
        key, ordinal = english['key'], english['ordinal']
        assert ukrainian['key'] == key and ukrainian['ordinal'] == ordinal
        identity = f'english.lang:{ordinal}'
        group = parent(key, identity)
        field = key.removeprefix(group + '/') if key != group else key.rsplit('/', 1)[-1]
        rows[identity] = (group, field, english['value'], ukrainian['value'])
        parents.setdefault(group, []).append(identity)
    native = native_values(closure)
    assert len(native) == 4
    return rows, parents, native


def preflight(packet_ref):
    packets = load(pinned(packet_ref))
    closure_ref = packets['closure']
    closure = load(pinned(closure_ref))
    assert packets['locale'] == closure['locale'] == 'uk' and closure['cycle'] == 1
    assert closure['target'] == packets['target'] and closure['native'] == packets['native']
    fonts = load(pinned(packets['fontCoverage']))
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
    rows, parents, native = packet_corpus(closure)
    values = {identity: r[3] for identity, r in rows.items()} | native
    assert len(values) == closure['units']['semanticCoverage'] == 23479
    hashes = {identity: fingerprint(value) for identity, value in values.items()}
    scope_rows = [load(line) for line in scope_output(closure_ref, closure, 'review-rows.jsonl').splitlines()]
    assert [r['id'] for r in scope_rows] == order
    ledger_ref = load(pinned(closure['native']))['sourceRoleLedger']
    ledger = load(pinned(ledger_ref))
    native_source = {r['id']: r for r in ledger['rows'] if r['id'] in native}
    assert native_source.keys() == native.keys() and native.keys() <= selected
    for row in scope_rows:
        identity = row['id']
        assert row['target'] == values[identity] and row['targetUtf16Sha256'] == hashes[identity]
        if identity in native:
            entry = native_source[identity]
            assert row['source'] == entry['value'] and row['sourceSpan'] == entry['sourceSpan']
            rows[identity] = (identity, row['consumerContext'], row['source'], native[identity])
            parents[identity] = [identity]
        else:
            assert row['source'] == rows[identity][2]
    contexts = {}
    covered = set()
    packet_ids = []
    for packet in packets['packets']:
        number = packet['id']
        path = Path(packet_ref['path']).with_name(packet['path'])
        raw = pinned({'path': str(path), 'sha256': packet['sha256']})
        contexts[number] = verify_packet_rows(raw, packet, selected, required, rows, parents)
        ids = packet['reviewIds']
        assert len(set(ids)) == len(ids) and not covered.intersection(ids)
        assert packet['reviewedTargetHashes'] == {i: hashes[i] for i in ids}
        covered.update(ids)
        packet_ids.append(number)
    assert covered == selected and packet_ids == list(range(1, len(contexts) + 1))
    assert packet_ids == [i for group in packets['assignments'] for i in group['packets']]
    return packets, closure, selected, required, values, hashes, contexts


def verify(packet_ref, authorization, index):
    packets, closure, selected, required, values, hashes, contexts = preflight(packet_ref)
    closure_ref = packets['closure']
    assert index['locale'] == authorization['locale'] == 'uk' and index['reviewCycle'] == 1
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
        context_ids = contexts[number]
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
            'target': closure['target'], 'native': closure['native'], 'fontCoverage': packets['fontCoverage'],
            'glossaryLayerSha256': closure['glossaryLayerSha256'], 'reviewers': reviewers,
            'reviewedUnits': len(selected), 'currentClosureIdsSha256': closure['closureIdsSha256'],
            'mandatoryRegressionsInCurrentClosure': len(required), 'mandatoryRegressionsReviewedThisCycle': len(required),
            'findings': findings + len(context_findings), 'contextFindings': len(context_findings),
            'clean': findings == 0 and not context_findings}


def main():
    if not __debug__:
        raise RuntimeError('Independent review validation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packets', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--authorization', type=Path)
    parser.add_argument('--index', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and not output.exists()
    packet_ref = reference(args.packets)
    if args.preflight:
        if args.authorization or args.index:
            parser.error('--preflight verifies the packet inputs only')
        packets, closure, selected, required, _, _, context = preflight(packet_ref)
        verified = {'schemaVersion': 1, 'locale': 'uk', 'packetManifest': packet_ref,
                    'closure': packets['closure'], 'target': closure['target'], 'native': closure['native'],
                    'packets': len(context), 'assignedUnits': len(selected), 'mandatoryUnits': len(required),
                    'contextRows': sum(map(len, context.values())), 'semanticCoverageCredited': False}
        print(f"{verified['packets']} verified packet files containing {verified['assignedUnits']} assigned IDs")
    else:
        if not (args.authorization and args.index):
            parser.error('Review verification requires --authorization and --index')
        auth_ref, index_ref = (reference(path) for path in (args.authorization, args.index))
        verified = verify(packet_ref, load(pinned(auth_ref)), load(pinned(index_ref)))
        verified.update(packetManifest=packet_ref, authorization=auth_ref, reviewIndex=index_ref)
        print(f"{verified['reviewedUnits']} verified IDs and {verified['findings']} findings")
    with output.open('xb') as stream:
        stream.write(encode(verified))


if __name__ == '__main__':
    main()
