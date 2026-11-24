#!/usr/bin/env python3
"""Check Persian independent review receipts against the immutable packet index."""
import argparse
from collections import Counter
import json
from pathlib import Path

from build_fa_cumulative_bridge import CHECKPOINT, ROOT, pin, ref
from ru_editorial_review_sets import ids_hash


def checked_output(root, manifest, filename):
    return pin({'path': root / filename, 'sha256': manifest['outputs'][filename]})


def verify(directory, require_complete, delta_ref=None):
    state = json.loads(CHECKPOINT.read_bytes())['locales']['fa']['editorial']
    approval = state['independentAuthorization']
    reviewer = approval['reviewer']
    assert reviewer['sessionId'] and reviewer == {
        'sessionId': reviewer['sessionId'], 'provider': 'openai',
        'model': 'gpt-6.2-sol', 'reasoningEffort': 'medium',
    }
    delta = json.loads(pin(delta_ref)) if delta_ref is not None else None
    closure_ref = delta['currentClosure'] if delta else approval['closure']
    manifest = json.loads(pin(closure_ref))
    root = (ROOT / closure_ref['path']).parent
    closure_order = checked_output(root, manifest, 'closure-ids.txt').decode().splitlines()
    mandatory = set(json.loads(checked_output(root, manifest, 'mandatory-regressions.json'))['ids'])
    assert len(mandatory) == manifest['mandatoryRegressionUnits']
    assert len(closure_order) == len(set(closure_order)) == manifest['closureUnits']
    assert ids_hash(closure_order) == manifest['closureIdsSha256'] and mandatory <= set(closure_order)
    inherited = set()
    if delta:
        previous = json.loads(pin(delta['previousVerification']))
        old = json.loads(pin(delta['previousClosure']))
        assert previous['reviewer'] == reviewer and previous['complete'] is True
        assert (previous['closure'], previous['target'], previous['native'], previous['reviewedIdsSha256']) == (
            delta['previousClosure'], old['correctedLang'], old['nativeText'], old['closureIdsSha256'])
        assert (delta['target'], delta['native']) == (manifest['correctedLang'], manifest['nativeText'])
        scope_root = (ROOT / delta_ref['path']).parent
        order = checked_output(scope_root, delta, 'review-ids.txt').decode().splitlines()
        decision = delta['decision']
        assert order == decision['reviewIds'] and len(order) == len(set(order))
        assert set(order) <= set(closure_order)
        before_root = (ROOT / delta['previousClosure']['path']).parent
        before_order = checked_output(before_root, old, 'closure-ids.txt').decode().splitlines()
        assert ids_hash(before_order) == old['closureIdsSha256']
        inherited = (set(before_order) & set(closure_order)) - set(order)
        assert inherited | set(order) == set(closure_order)
        assert len(mandatory & inherited) == delta['reviewedMandatoryStillApplicable']
        assert len(mandatory & set(order)) == delta['mandatoryToReview']
        index = json.loads(checked_output(scope_root, delta, 'packet-index.json'))
        packet_binding = delta
    else:
        scope_root, packet_binding = root, manifest
        order = closure_order
        index = json.loads(checked_output(root, manifest, 'packet-index.json'))
    indexed_ids = [identity for entry in index for identity in entry['ids']]
    assert len(indexed_ids) == len(order) and set(indexed_ids) == set(order)
    reviewed, findings, unresolved = set(), [], []
    finding_keys = Counter()
    receipt_refs = {}
    dependency_labels = {}
    by_path = {entry['path']: entry for entry in index}
    packets_seen = set()
    source_inventory = json.loads(pin(manifest['baseline']))
    corpus = pin({
        'path': (ROOT / manifest['baseline']['path']).with_name('paired-corpus.jsonl'),
        'sha256': source_inventory['outputs']['paired-corpus.jsonl'],
    })
    source_rows = [json.loads(line) for line in corpus.splitlines()]
    dependencies = {row['id'] for row in source_rows}
    dependencies.update(manifest['inputs'])
    dependencies.update(json.loads(checked_output(root, manifest, 'glossary-fa.json')))
    registry_path = 'localization/source/special-scenes.json'
    registry = json.loads(pin({'path': registry_path, 'sha256': manifest['inputs'][registry_path]}))
    dependencies.update(case['id'] for case in registry['cases'])
    cinematic_path = 'localization/source/cinematic-structure.json'
    cinematic = json.loads(pin({'path': cinematic_path, 'sha256': manifest['inputs'][cinematic_path]}))
    dependencies.update(entry['name'] for basket in cinematic['baskets'] for entry in basket['entries'])
    credit_rows = checked_output(root, manifest, 'editable-credit-headings.jsonl')
    dependencies.update(json.loads(line)['id'] for line in credit_rows.splitlines())
    for row in source_rows:
        if row['key']:
            parts = row['key'].split('/')
            dependencies.update('/'.join(parts[:n]) for n in range(1, len(parts) + 1))
    for path in sorted(directory.glob('*.json')):
        receipt = json.loads(path.read_bytes())
        if not isinstance(receipt, dict) or 'reviewedIds' not in receipt or 'packet' not in receipt:
            continue
        assert receipt['schemaVersion'] == 1 and receipt['reviewer'] == reviewer, path
        assert receipt['closureManifestSha256'] == closure_ref['sha256'], path
        assert receipt['targetLangSha256'] == manifest['correctedLang']['sha256'], path
        if delta:
            assert receipt['deltaManifestSha256'] == delta_ref['sha256'], path
        packet = receipt['packet']
        filename = Path(packet['path']).name
        assert filename not in packets_seen, path
        entry = by_path[filename]
        assert packet['sha256'] == entry['sha256'] == packet_binding['outputs'][filename], path
        raw = checked_output(scope_root, packet_binding, filename)
        if delta:
            context = entry['completeContext']
            assert context['sha256'] == manifest['outputs'][filename], path
            full_rows = {json.loads(line)['id']: line for line in pin(context).splitlines()}
            assert raw.splitlines() == [full_rows[identity] for identity in entry['ids']], path
        ids = entry['ids']
        members = set(ids)
        assert members.isdisjoint(reviewed) and receipt['reviewedIds'] == ids, path
        rows = [json.loads(line) for line in raw.splitlines()]
        assert [row['id'] for row in rows] == ids, path
        assert receipt['targetUtf16Sha256ById'] == {r['id']: r['targetUtf16Sha256'] for r in rows}, path
        assert receipt['mandatoryIds'] == [identity for identity in ids if identity in mandatory], path
        assert path.name not in receipt_refs
        receipt_refs[path.name] = ref(path)
        for field, collected in (('findings', findings), ('unresolved', unresolved)):
            for item in receipt[field]:
                assert item['id'] in members and item['reason'].strip(), path
                unknown = set(item.get('dependencies', ())) - dependencies
                invalid_ids = {value for value in unknown if value.startswith(('english.lang:', 'native.__ustring:'))}
                assert not invalid_ids, (path, item['id'], sorted(invalid_ids))
                if unknown:
                    dependency_labels.setdefault(item['id'], set()).update(unknown)
                if field == 'findings':
                    key = (path.name, item['id'])
                    finding_keys[key] += 1
                collected.append(item)
        packets_seen.add(filename)
        reviewed.update(members)
    complete = reviewed == set(order) and packets_seen == by_path.keys()
    if require_complete and not complete:
        raise ValueError('Independent review does not cover the full current closure.')
    withdrawals = set()
    withdrawal_refs = []
    for path in sorted(directory.glob('finding-withdrawals-*.json')):
        withdrawal = json.loads(path.read_bytes())
        assert withdrawal['schemaVersion'] == 1 and withdrawal['status'] == 'withdrawn', path
        assert withdrawal['reviewer'] == reviewer and withdrawal['reason'].strip(), path
        assert withdrawal['closureManifestSha256'] == closure_ref['sha256'], path
        assert withdrawal['targetLangSha256'] == manifest['correctedLang']['sha256'], path
        if delta:
            assert withdrawal['deltaManifestSha256'] == delta_ref['sha256'], path
        later = withdrawal['laterPacket']
        assert later in packets_seen and by_path[later]['sha256'] == withdrawal['laterPacketSha256'], path
        for row in withdrawal['withdrawals']:
            key = (row['receipt'], row['id'])
            assert finding_keys[key] == 1 and key not in withdrawals, (path, key)
            assert receipt_refs[row['receipt']]['sha256'] == row['receiptSha256'], (path, key)
            assert row['dependencies'] and set(row['dependencies']) <= dependencies, (path, key)
            withdrawals.add(key)
        withdrawal_refs.append(ref(path))
    active_findings = len(findings) - len(withdrawals)
    covered = reviewed | inherited
    result = {
        'siteLocale': 'fa', 'closure': closure_ref, 'target': manifest['correctedLang'],
        'native': manifest['nativeText'], 'reviewer': reviewer,
        'reviewedUnits': len(covered), 'boundUnits': len(closure_order),
        'reviewedPackets': len(packets_seen), 'boundPackets': len(index),
        'mandatoryReviewed': len(covered & mandatory), 'mandatoryUnits': len(mandatory),
        'reviewedIdsSha256': ids_hash([identity for identity in closure_order if identity in covered]),
        'complete': complete, 'clean': complete and not (active_findings or unresolved),
        'findings': active_findings, 'unresolved': len(unresolved),
        'withdrawnFindings': len(withdrawals), 'withdrawalReceipts': withdrawal_refs,
        'dependencyLabelsRequiringBinding': {k: sorted(v) for k, v in sorted(dependency_labels.items())},
    }
    if delta:
        result.update(delta=delta_ref, deltaReviewedUnits=len(reviewed), deltaBoundUnits=len(order))
    return result


def verify_acceptance(bound, closure, target, native):
    acceptance = json.loads(pin(bound))
    if (acceptance['closure'], acceptance['target'], acceptance['native']) != (closure, target, native):
        raise ValueError('Independent acceptance differs from the Persian installer inputs.')
    directory = (ROOT / acceptance['receiptDirectory']).resolve(strict=True)
    assert (ROOT / 'dist') in directory.parents and directory.is_dir()
    observed = verify(directory, require_complete=True, delta_ref=acceptance['delta'])
    if acceptance['verification'] != observed or observed['clean'] is not True:
        raise ValueError('Independent correction-delta verification differs or retains unresolved findings.')
    assert observed['complete'] is True
    assert (observed['closure'], observed['target'], observed['native']) == (closure, target, native)
    return acceptance


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--require-complete', action='store_true')
    parser.add_argument('--delta', type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve(strict=True)
    if ROOT / 'dist' not in directory.parents or not directory.is_dir():
        parser.error('Use the isolated review receipt directory under dist/.')
    delta_ref = None
    if args.delta is not None:
        delta = args.delta.resolve(strict=True)
        if ROOT / 'dist' not in delta.parents:
            parser.error('Use the frozen delta manifest under dist/.')
        delta_ref = ref(delta)
    print(json.dumps(verify(directory, args.require_complete, delta_ref), indent=2))
