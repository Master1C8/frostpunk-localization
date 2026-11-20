#!/usr/bin/env python3
"""Verify the authorized Ukrainian reviewer's closure and delta receipts."""
import argparse
import json
from pathlib import Path
import re

from apply_uk_semantic_corrections import fingerprint
from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from prepare_uk_independent_delta import prepare as derive_delta
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import ids_hash
from verify_vi_independent_review import native_values, reference, scope_output, verify_review_batches

REVIEWER_MODEL = {'provider': 'openai', 'model': 'gpt-6.2-sol',
                  'reasoningEffort': 'medium', 'inheritedHistory': False}
ADDENDUM = re.compile(r'packet-\d{3}-finding-\d+-addendum\.json')
ADDITIONAL_FINDINGS = re.compile(r'packet-(\d{3})-additional-[a-z0-9-]+-findings\.json')
CONTEXT_BINDING = re.compile(r'context-[a-z0-9-]+-binding\.json')


def finding_addenda(index, pin=pinned):
    """Read traceable amendments to findings without rewriting packet receipts."""
    by_path = {r['path']: r for r in index['receipts']}
    results = {}
    for ref in index.get('findingAddenda', []):
        path = Path(ref['path'])
        if not ADDENDUM.fullmatch(path.name):
            raise ValueError('Unexpected Ukrainian review addendum path')
        _, packet_num, _, finding_id, _ = path.stem.split('-')
        original_path = str(path.with_name(f'packet-{packet_num}.json'))
        original_ref = by_path[original_path]
        record = load(pin(ref))
        assert record['supersedesFindingInPacketSha256'] == original_ref['sha256']
        assert record['reason'].strip()
        correction = record['finding']
        identity = f'english.lang:{finding_id}'
        assert correction['id'] == identity and identity not in results
        doc = load(pin(original_ref))
        original, = [r for r in doc['findings'] + doc.get('contextOnlyEditorialObservations', []) if r['id'] == identity]
        assert correction['reviewedTargetUtf16Sha256'] == original['reviewedTargetUtf16Sha256']
        assert correction['reason'].strip()
        results[identity] = (original_ref, correction, ref)
    return results


def supplemental_observations(index, pin=pinned):
    """Bind extra observations to the same reviewer and triggering packet findings."""
    packets = {r['path']: r['sha256'] for r in index['receipts']}
    for binding_ref in index.get('supplementalContextReceipts', []):
        path = Path(binding_ref['path'])
        assert CONTEXT_BINDING.fullmatch(path.name)
        binding = load(pin(binding_ref))
        assert binding['reviewer'] == index['reviewer']
        name = path.name.removesuffix('-binding.json') + '.json'
        context_ref = binding['observations']
        assert Path(context_ref['path']) == path.with_name(name)
        context = load(pin(context_ref))
        assert context['packetManifestSha256'] == index['packetManifest']['sha256']
        assert all(context[k] == value for k, value in index['scope'].items())
        assert context['sourceInventorySha256'] == sha((ROOT / 'localization/source/english-occurrences.jsonl').read_bytes())
        supporting_ids = set()
        for parent in binding['parentReceipts']:
            assert packets[parent['path']] == parent['sha256']
            assert Path(parent['path']).parent == path.parent
            supporting_ids.update(row['id'] for row in load(pin(parent))['findings'])
        for observation in context['contextOnlyEditorialObservations']:
            assert supporting_ids.intersection(observation['dependencyIds'])
            yield observation, binding_ref


def additional_packet_findings(index, pin=pinned):
    """Read later findings for rows whose original receipt already verified reading."""
    by_path = {r['path']: r for r in index['receipts']}
    for supplement_ref in index.get('additionalPacketFindings', []):
        path = Path(supplement_ref['path'])
        match = ADDITIONAL_FINDINGS.fullmatch(path.name)
        assert match
        original_ref = by_path[str(path.with_name(f'packet-{match[1]}.json'))]
        supplement = load(pin(supplement_ref))
        assert supplement['supplementsPacketSha256'] == original_ref['sha256'] and supplement['reason'].strip()
        reviewed = load(pin(original_ref))['reviewedTargetHashes']
        for finding in supplement['findings']:
            assert reviewed[finding['id']] == finding['reviewedTargetUtf16Sha256']
            yield finding, supplement_ref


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
    cycle = closure['cycle']
    assert packets['locale'] == closure['locale'] == 'uk' and packets.get('cycle', 1) == cycle
    assert closure['target'] == packets['target'] and closure['native'] == packets['native']
    fonts = load(pinned(packets['fontCoverage']))
    assert fonts['target'] == closure['target'] and fonts['native'] == closure['native']
    order = scope_output(closure_ref, closure, 'closure-ids.txt').decode().splitlines()
    mandatory = load(scope_output(closure_ref, closure, 'mandatory-regressions.json'))['ids']
    assert ids_hash(order) == closure['closureIdsSha256']
    assert ids_hash(mandatory) == closure['mandatoryIdsSha256']
    assert len(order) == len(set(order)) == closure['units']['closure']
    assert len(mandatory) == len(set(mandatory)) == closure['units']['mandatoryRegressions']
    assert set(mandatory) <= set(order)
    review_ids = order
    if cycle > 1:
        delta = load(scope_output(closure_ref, closure, 'delta.json'))
        replay, outputs = derive_delta(closure['corrections'], delta['invalidationsInput'])
        assert replay == closure
        assert all(scope_output(closure_ref, closure, name) == raw for name, raw in outputs.items())
        review_ids = delta['reviewIds']
        assert len(review_ids) == len(set(review_ids)) == closure['units']['reviewDelta']
        assert ids_hash(review_ids) == closure['reviewIdsSha256']
        assert review_ids == scope_output(closure_ref, closure, 'review-ids.txt').decode().splitlines()
    selected = set(review_ids)
    assert selected <= set(order)
    required = set(mandatory) & selected
    rows, parents, native = packet_corpus(closure)
    values = {identity: r[3] for identity, r in rows.items()} | native
    assert len(values) == closure['units']['semanticCoverage'] == 23479
    hashes = {identity: fingerprint(value) for identity, value in values.items()}
    scope_rows = [load(line) for line in scope_output(closure_ref, closure, 'review-rows.jsonl').splitlines()]
    assert [r['id'] for r in scope_rows] == order
    ledger_ref = load(pinned(closure['native']))['sourceRoleLedger']
    ledger = load(pinned(ledger_ref))
    native_source = {r['id']: r for r in ledger['rows'] if r['id'] in native}
    assert native_source.keys() == native.keys() and native.keys() <= set(order)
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
    cycle = closure['cycle']
    assert index['locale'] == authorization['locale'] == 'uk' and index['reviewCycle'] == cycle
    assert authorization['packetManifest'] == index['packetManifest'] == packet_ref
    assert authorization['closure'] == closure_ref and authorization['authorizationEvidence'].strip()
    packet_order = [number for group in packets['assignments'] for number in group['packets']]
    record, = authorization['assignments']
    reviewer = record['reviewer']
    assert record['packets'] == packet_order
    assert all(reviewer.get(k) == v for k, v in REVIEWER_MODEL.items())
    assert reviewer['sessionId'].strip()
    assert load(pinned(record['modelVerification']))['reviewer'] == reviewer
    assert index['reviewer'] == reviewer and not index.get('reviewerContinuations')
    if cycle > 1:
        initial = load(pinned(authorization['initialAuthorization']))
        first, = initial['assignments']
        assert first['reviewer'] == reviewer and first['modelVerification'] == record['modelVerification']
        delta = load(scope_output(closure_ref, closure, 'delta.json'))
        previous = load(pinned(delta['previousVerification']))
        assert previous['reviewers'] == [reviewer] and previous['cycle'] == cycle - 1

    pins = {'closureManifestSha256': closure_ref['sha256'],
            'candidateLangSha256': closure['target']['sha256'],
            'candidateNativeSha256': closure['native']['sha256']}
    assert index['scope'] == pins
    amendments = finding_addenda(index)

    by_packet = {packet['id']: packet for packet in packets['packets']}
    assert list(by_packet) == packet_order and len(by_packet) == len(packets['packets'])
    assert len(index['receipts']) == len(packet_order)
    context_findings = set()
    findings_seen = set()
    for number, receipt_ref in zip(packet_order, index['receipts']):
        receipt = load(pinned(receipt_ref))
        packet = by_packet[number]
        assert receipt['reviewBatch'] == number and receipt.get('reviewer', reviewer) == reviewer
        assert receipt['reviewedIds'] == packet['reviewIds']
        assert receipt['mandatoryRegressionIds'] == packet['mandatoryIds']
        assert receipt['reviewedTargetHashes'] == packet['reviewedTargetHashes']
        context_ids = contexts[number]
        for item in receipt.get('contextOnlyEditorialObservations', []):
            identity = item['id']
            if identity in amendments:
                amended_receipt, item, _ = amendments[identity]
                assert amended_receipt == receipt_ref
            assert identity in context_ids and identity not in selected
            assert item['reviewedTargetUtf16Sha256'] == hashes[identity] and item['reason'].strip()
            assert item['suggestedTarget'] != values[identity]
            assert set(item.get('dependencyIds', ())) <= hashes.keys()
            context_findings.add(identity)
        for item in receipt['findings']:
            identity = item['id']
            if identity in amendments:
                amended_receipt, item, _ = amendments[identity]
                assert amended_receipt == receipt_ref
            assert identity not in findings_seen
            assert item['suggestedTarget'] != values[identity]
            assert set(item.get('dependencyIds', ())) <= hashes.keys()
            findings_seen.add(identity)
    findings = verify_review_batches(index, [reviewer], selected, required, hashes, pins)
    assert findings == len(findings_seen)
    for item, _ in additional_packet_findings(index):
        identity = item['id']
        assert identity in selected and identity not in findings_seen
        assert item['reviewedTargetUtf16Sha256'] == hashes[identity] and item['reason'].strip()
        assert isinstance(item['suggestedTarget'], str) and item['suggestedTarget'] != values[identity]
        assert set(item['dependencyIds']) <= hashes.keys()
        findings_seen.add(identity)
    assigned_context = set().union(*contexts.values())
    for item, _ in supplemental_observations(index):
        identity = item['id']
        assert identity not in selected and identity not in assigned_context and identity not in context_findings
        assert item['reviewedTargetUtf16Sha256'] == hashes[identity] and item['reason'].strip()
        assert isinstance(item['suggestedTarget'], str) and item['suggestedTarget'] != values[identity]
        assert set(item['dependencyIds']) <= hashes.keys()
        context_findings.add(identity)
    return {'schemaVersion': 1, 'locale': 'uk', 'cycle': cycle, 'closure': closure_ref,
            'target': closure['target'], 'native': closure['native'], 'fontCoverage': packets['fontCoverage'],
            'glossaryLayerSha256': closure['glossaryLayerSha256'], 'reviewers': [reviewer],
            'reviewedUnits': len(selected), 'currentClosureIdsSha256': closure['closureIdsSha256'],
            'mandatoryRegressionsInCurrentClosure': closure['units']['mandatoryRegressions'],
            'mandatoryRegressionsReviewedThisCycle': len(required),
            'findings': len(findings_seen) + len(context_findings), 'contextFindings': len(context_findings),
            'clean': not findings_seen and not context_findings}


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
