"""Verify successive Hebrew text packets and save a resumable checkpoint."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

import verify_text as base

ROOT = base.ROOT
LOCALE = base.LOCALE
PROOF = ROOT / 'dist/partial-text-recheck-20261125/he/verification-e0be2660f305c1ec.json'
PROOF_SHA = 'e0be2660f305c1ec0ffc9b93fee2c0d11cc8b556ae7eabe4d4a0e65bee07db04'


def encode_evidence(payload):
    try:
        return base.encode(payload)
    except UnicodeEncodeError:
        # Preserve legacy LANG key bytes represented by surrogateescape.
        return (json.dumps(payload, ensure_ascii=True, indent=2) + '\n').encode('ascii')


def write_receipt(directory, payload):
    data = encode_evidence(payload)
    path = directory / f'verification-{base.digest(data)[:16]}.json'
    if path.exists():
        assert path.read_bytes() == data
    else:
        path.write_bytes(data)
    return base.pin(path)


def update_checkpoint(payload):
    with tempfile.NamedTemporaryFile(dir=LOCALE, mode='wb', delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(encode_evidence(payload))
            out.flush()
            os.fsync(out.fileno())
            temporary.replace(LOCALE / 'continuation.json')
        finally:
            temporary.unlink(missing_ok=True)


def in_group(key, prefix):
    return key == prefix or key.startswith(prefix + '/')


def cinematic_baskets(graph):
    groups = {}
    for basket in graph['baskets']:
        prefix = f"Generated/CinematicsConfig/Baskets/{basket['name']}"
        assert prefix not in groups, prefix
        groups[prefix] = [[line['sourceId'] for line in part['lines']]
                          for entry in basket['entries'] for part in entry['parts']
                          if part['lines']]
    return groups


def index_groups(inventory):
    groups = {}
    for row in inventory:
        prefix = row['key']
        groups.setdefault(prefix, set()).add(row['id'])
        while '/' in prefix:
            prefix, _, _ = prefix.rpartition('/')
            groups.setdefault(prefix, set()).add(row['id'])
    return groups


def group_members(index, prefixes):
    groups = [index.get(prefix, frozenset()) for prefix in prefixes]
    members = set().union(*groups)
    assert groups and all(groups) and sum(map(len, groups)) == len(members), prefixes
    return members


def verify_scoped(source, inventory, manifest, registry, glossary, values, packets, cases, group_index):
    locks = {row['id']: row['value'] for row in manifest['wholeValueLocks']}
    protected = {row['id']: row['spans'] for row in manifest['spans']}
    fingerprints = {
        'sourceInventorySha256': registry['sourceInventorySha256'],
        'sourceGlossaryRawSha256': glossary['sourceRawSha256'],
        'targetGlossaryLayerSha256': glossary['layerSha256'],
    }
    target = [row.copy() for row in source]
    existing = set(values)
    for identity, wording in values.items():
        target[base.ordinal(identity)]['value'] = wording
    cinema_packet, = (packet for packet in packets if packet.get('graph'))
    graph_pin = cinema_packet['graph']
    graph_path = ROOT / graph_pin['path']
    assert base.file_sha(graph_path) == graph_pin['sha256']
    baskets = cinematic_baskets(base.read(graph_path))
    for path in sorted(base.SPECIAL.glob('scoped-*.json')):
        doc = base.read(path)
        assert (doc['locale'], doc['sourceLocale']) == ('he', 'en'), path
        assert all(doc[key] == value for key, value in fingerprints.items()), path
        assert doc['editorial']['status'] == 'translated-and-immediately-edited', path
        case_id = doc['caseId']
        assert case_id in ('FP-DYNAMIC', 'FP-CINEMATIC'), path
        candidates = set(cases[case_id]['sourceIds'])
        structure = {}
        if case_id == 'FP-CINEMATIC':
            assert doc['completeParents'] and doc['prefixes'], path
            ordered_parts = [part for prefix in doc['prefixes'] for part in baskets[prefix]]
            basket_ids = {identity for part in ordered_parts for identity in part}
            assert basket_ids <= candidates, path
            candidates = basket_ids
            structure = {'cinematicGraph': graph_pin, 'serializedParts': ordered_parts}
        elif doc.get('completeParents'):
            assert all(prefix.startswith('Generated/DilemmasConfig/Dilemmas/')
                       for prefix in doc['prefixes']), path
            candidates = {row['id'] for row in inventory
                          if row['family'] == 'Generated/DilemmasConfig'}
        eligible = candidates - locks.keys() - existing
        groups = [eligible.intersection(group_index.get(prefix, ()))
                  for prefix in doc['prefixes']]
        expected = set().union(*groups)
        assert groups and all(groups) and sum(map(len, groups)) == len(expected), path
        wording = doc['translations']
        assert wording.keys() == expected and not expected & values.keys(), (
            path, sorted(expected ^ wording.keys()), sorted(expected & values.keys()))
        base.apply_values(wording, doc['intentionalUnchanged'], source, target, protected, locks)
        assert not any(re.search(r'[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]', text)
                       for text in wording.values()), path
        values.update(wording)
        packets.append({**base.pin(path), **structure, 'ids': sorted(wording, key=base.ordinal),
                        'prefixes': doc['prefixes']})
    special_ids = set().union(*(set(case['sourceIds']) for case in cases.values()))
    for path in sorted((LOCALE / 'ordinary').glob('*.json')):
        doc = base.read(path)
        assert (doc['locale'], doc['sourceLocale'], doc['caseId']) == ('he', 'en', 'ordinary'), path
        assert all(doc[key] == value for key, value in fingerprints.items()), path
        assert doc['completeParents'] and doc['editorial']['status'] == 'translated-and-immediately-edited', path
        assert special_ids <= values.keys() | locks.keys(), path
        expected = group_members(group_index, doc['prefixes']) - values.keys() - locks.keys()
        wording = doc['translations']
        assert expected and wording.keys() == expected, (path, sorted(expected ^ wording.keys()))
        base.apply_values(wording, doc['intentionalUnchanged'], source, target, protected, locks)
        assert not any(re.search(r'[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]', text)
                       for text in wording.values()), path
        values.update(wording)
        packets.append({**base.pin(path), 'ids': sorted(wording, key=base.ordinal),
                        'prefixes': doc['prefixes']})
    assert base.validate_target(source, target)
    encoded = base.build_lang(target)
    decoded = base.parse_lang(encoded)
    assert base.validate_target(source, decoded)
    assert [(row['key'], row['value']) for row in decoded] == [
        (row['key'], row['value']) for row in target]
    changed = [row['id'] for row, old, new in zip(inventory, source, decoded)
               if old['value'] != new['value']]
    return changed, base.digest(encoded), base.preservation_regressions(source, decoded), baskets


def freeze_draft(output, inventory, source, values, locks, common, group_index, lang_sha):
    assert len(inventory) == len(source) == 23475
    assert len(locks) == 804 and len(values.keys() - locks) == 22671
    assert values.keys() - locks == {row['id'] for row in inventory} - locks
    assert all(values[identity] == source[base.ordinal(identity)]['value']
               for identity in values.keys() & locks)
    native = common['native']
    native_source = {row['id']: row['value']
                     for row in base.read(ROOT / native['ledger']['path'])['rows']}
    native_target = base.read(ROOT / native['path'])['translations']
    assert len(native['ids']) == 4 and native_target.keys() == set(native['ids'])
    draft = {'locale': 'he', 'langReadbackSha256': lang_sha,
             'lang': [{'id': row['id'], 'key': old['key'], 'source': old['value'],
                       'target': values.get(row['id'], old['value']), 'locked': row['id'] in locks}
                      for row, old in zip(inventory, source)],
             'native': [{'id': identity, 'source': native_source[identity],
                         'target': native_target[identity]} for identity in native['ids']]}
    draft_pin = write_receipt(output, draft)
    plan = [{'caseId': 'native-text', 'ids': native['ids'], 'packet': native}]
    remaining_locks = locks - values.keys()
    scheduled = set(native['ids'])
    for packet in common['packets']:
        ids = set(packet['ids'])
        context = set().union(*(group_index[prefix] for prefix in packet.get('prefixes', [])))
        context.update(identity for part in packet.get('serializedParts', []) for identity in part)
        ids.update(context & remaining_locks)
        remaining_locks.difference_update(ids)
        assert ids and not ids & scheduled, packet['path']
        scheduled.update(ids)
        plan.append({'caseId': Path(packet['path']).stem, 'packet': packet,
                     'ids': sorted(ids, key=base.ordinal),
                     'contextIds': sorted(context - ids, key=base.ordinal)})
    locked_parents = {}
    for row in inventory:
        if row['id'] in remaining_locks:
            parent = row['key'].rpartition('/')[0] or row['key']
            locked_parents.setdefault(parent, []).append(row['id'])
    for parent, ids in locked_parents.items():
        assert not scheduled.intersection(ids)
        scheduled.update(ids)
        plan.append({'caseId': 'protected-values', 'prefixes': [parent], 'ids': ids,
                     'contextIds': sorted(group_index[parent] - set(ids), key=base.ordinal)})
    assert scheduled == {row['id'] for row in inventory} | set(native['ids'])
    for index, packet in enumerate(plan):
        packet['index'] = index
    plan_pin = write_receipt(output, {'draft': draft_pin, 'packets': plan})
    return draft_pin, plan_pin, plan[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--next-family')
    mode.add_argument('--finish-draft', action='store_true')
    parser.add_argument('--next-case', choices=['FP-DYNAMIC', 'FP-CINEMATIC', 'ordinary'], default='FP-DYNAMIC')
    parser.add_argument('--next-prefix', action='append', default=[])
    parser.add_argument('--next-complete-parents', action='store_true')
    parser.add_argument('--semantic-audit-followups', type=Path)
    args = parser.parse_args()
    assert __debug__
    output = args.output.resolve(strict=True)
    assert ROOT / 'dist' in output.parents
    assert base.file_sha(PROOF) == PROOF_SHA
    accepted = base.read(PROOF)
    checkpoint_path = LOCALE / 'continuation.json'
    previous = base.read(checkpoint_path) if checkpoint_path.exists() else {}
    inputs = accepted['inputs']
    preserved = accepted['packets'] + [accepted['native'], accepted['native']['ledger']]
    glossary = accepted['glossary']
    for item in inputs + preserved + glossary['retainedEvidence'] + [accepted['verificationCode']]:
        assert base.file_sha(ROOT / item['path']) == item['sha256'], item['path']
    if previous:
        for item in [*previous['packets'], previous['coverageReceipt']]:
            assert base.file_sha(ROOT / item['path']) == item['sha256'], item['path']
    followups = previous.get('semanticAuditFollowups', {
        'path': 'dist/cli-continue-20261125/he/attempt-0002/semantic-audit-followups.json',
        'sha256': '910abe08ad7a29b199c45043bcc261b7dd233a46a810eb687e3b042fe70a5cf0',
    })
    assert base.file_sha(ROOT / followups['path']) == followups['sha256']
    if args.semantic_audit_followups:
        path = args.semantic_audit_followups.resolve(strict=True)
        assert path.parent == output
        assert base.read(path)['previousFollowups'] == followups
        followups = base.pin(path)
    assert base.file_sha(ROOT / 'localization/glossary/glossary.json') == glossary['sourceRawSha256']
    layer = base.read(base.SITE / 'glossary-translations.json')['he']
    assert base.digest(base.encode(layer)) == glossary['layerSha256']
    english = ROOT / inputs[0]['path']
    source = base.parse_lang(english.read_bytes())
    inventory = [base.load(line) for line in (ROOT / inputs[1]['path']).read_bytes().splitlines()]
    manifest = base.read(ROOT / inputs[2]['path'])
    registry = base.read(ROOT / inputs[3]['path'])
    cases, values, changed, packets, lang_sha, controls = base.verified_packets(
        source, inventory, manifest, registry, layer, glossary)
    group_index = index_groups(inventory)
    changed, lang_sha, controls, baskets = verify_scoped(
        source, inventory, manifest, registry, glossary, values, packets, cases, group_index)
    prior = set(accepted['authoredDispositionIds'])
    assert prior <= values.keys()
    for identity in values.keys() - prior:
        old = source[base.ordinal(identity)]['value']
        new = values[identity]
        assert old.count('\n') == new.count('\n'), identity
        assert old[len(old.rstrip()):] == new[len(new.rstrip()):], identity
    universe = {row['id'] for row in inventory}
    locks = {row['id'] for row in manifest['wholeValueLocks']}
    covered = values.keys() | locks
    pending = universe - covered
    assert pending <= set(accepted['pendingVisibleLangIds'])
    pending_cases = {key: set(case['sourceIds']) & pending for key, case in cases.items()}
    next_candidates = pending_cases.get(args.next_case, set())
    next_structure = {}
    if args.finish_draft:
        assert not pending and not any(pending_cases.values())
        assert not args.next_prefix and not args.next_complete_parents
    elif args.next_case == 'FP-CINEMATIC':
        assert args.next_complete_parents and args.next_family == 'Generated/CinematicsConfig'
        assert args.next_prefix
        parts = [part for prefix in args.next_prefix for part in baskets[prefix]]
        next_candidates = {key for part in parts for key in part} & pending
        assert next_candidates <= pending_cases['FP-CINEMATIC']
        next_structure = {'serializedParts': parts}
    elif args.next_case == 'ordinary':
        assert not any(pending_cases.values()), 'Special-scene wording is incomplete'
        assert args.next_complete_parents and args.next_prefix
        members = group_members(group_index, args.next_prefix)
        assert all(inventory[base.ordinal(key)]['family'] == args.next_family for key in members)
        next_candidates = members & pending
        next_structure = {'contextIds': sorted(members - pending, key=base.ordinal)}
    elif args.next_complete_parents:
        assert args.next_family == 'Generated/DilemmasConfig' and args.next_prefix
        assert all(any(in_group(inventory[base.ordinal(key)]['key'], prefix)
                       for key in next_candidates) for prefix in args.next_prefix)
        next_candidates = pending
    next_ids = sorted((key for key in next_candidates
                       if inventory[base.ordinal(key)]['family'] == args.next_family
                       and (not args.next_prefix or any(
                           in_group(inventory[base.ordinal(key)]['key'], prefix)
                           for prefix in args.next_prefix))),
                      key=base.ordinal)
    assert args.finish_draft or next_ids, args.next_family
    common = {'inputs': inputs, 'glossary': glossary, 'baselineProof': base.pin(PROOF),
              'semanticAuditFollowups': followups,
              'native': accepted['native'], 'packets': packets}
    if args.finish_draft or args.next_case == 'ordinary':
        common['specialSceneTextGate'] = {
            'status': 'covered-and-statically-verified',
            'registry': inputs[3],
            'cases': {key: sorted(case['sourceIds'], key=base.ordinal) for key, case in cases.items()},
            'implementation': 'not-run', 'runtime': 'not-run', 'visual': 'not-run',
        }
    ordered = lambda ids: sorted(ids, key=base.ordinal)
    receipt = write_receipt(output, {
        **common, 'adapter': base.pin(Path(__file__).resolve()),
        'authoredDispositionIds': ordered(values), 'editableCoveredIds': ordered(values.keys() - locks),
        'changedLangIds': changed, 'pendingVisibleLangIds': ordered(pending),
        'pendingSpecialCases': {key: ordered(ids) for key, ids in pending_cases.items() if ids},
        'langReadbackSha256': lang_sha, 'staticNegativeControls': controls,
    })
    next_packet = {**next_structure, 'caseId': args.next_case, 'family': args.next_family,
                   'prefixes': args.next_prefix, 'completeParents': args.next_complete_parents,
                   'ids': next_ids}
    phase = 'translate-edit/ordinary' if args.next_case == 'ordinary' else 'translate-edit/special-scenes'
    audit = {}
    if args.finish_draft:
        draft, plan, next_packet = freeze_draft(
            output, inventory, source, values, locks, common, group_index, lang_sha)
        phase = 'semantic-audit'
        audit = {'draftArtifact': draft, 'semanticAuditPlan': plan, 'semanticReceipts': [],
                 'semanticUnitsReviewed': 0}
    update_checkpoint({
        **common, 'status': 'continue',
        'phase': phase,
        'locale': 'he', 'model': 'openai/gpt-6.2-sol', 'reasoning': 'medium',
        'sessionId': os.environ['CODEX_THREAD_ID'],
        'coverageReceipt': receipt,
        'editableLangCovered': len(values.keys() - locks),
        'editableLangPending': len(pending), 'wholeValueLocks': len(locks),
        'nativeCovered': len(accepted['native']['ids']),
        'semanticAudit': 'in-progress' if args.finish_draft else 'pending',
        'independentEditorialReview': 'pending',
        'package': 'not-run', 'runtime': 'not-run', 'visual': 'not-run',
        'nextCompletePacket': next_packet, **audit,
    })
    print(json.dumps({'receipt': receipt, 'editableLangCovered': len(values.keys() - locks),
                      'editableLangPending': len(pending), 'nextFamily': args.next_family,
                      'nextCase': next_packet['caseId'], 'nextCount': len(next_packet['ids'])}))


if __name__ == '__main__':
    main()
