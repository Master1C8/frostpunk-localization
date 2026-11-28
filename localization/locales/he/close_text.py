"""Replay editorial evidence and record scoped Hebrew dependency decisions."""
import argparse
import os
from pathlib import Path
import sys

import adjudicate_text as adjudication
from audit_text import pinned
import continue_text as checkpoint
import verify_text as base


def replay(state, rows, plan):
    audits = [pinned(pin) for pin in state['semanticReceipts']]
    assert len(audits) == len(plan['packets'])
    reviewed = []
    for i, (audit, packet) in enumerate(zip(audits, plan['packets'])):
        assert audit['index'] == packet['index'] == i
        assert audit['caseId'] == packet['caseId'] and audit['ids'] == packet['ids']
        assert audit['draft'] == state['draftArtifact']
        assert audit['plan'] == state['semanticAuditPlan'] and audit['notes'].strip()
        reviewed.extend(audit['ids'])
    assert len(reviewed) == len(rows) == len(set(reviewed)) == 23479
    assert set(reviewed) == rows.keys()
    groups = adjudication.plan_groups(audits)
    assert len(groups) == len(state['correctionReceipts'])
    changes, equal_reasons, decided = {}, {}, set()
    for group, pin in zip(groups, state['correctionReceipts']):
        receipt = pinned(pin)
        decision = pinned(receipt['decision'])
        assert all(group[key] == receipt[key] == decision[key] for key in group)
        assert decision['draft'] == state['draftArtifact']
        assert decision['auditReceipts'] == [state['semanticReceipts'][i]
                                             for i in group['auditPackets']]
        findings = [f for i in group['auditPackets'] for f in audits[i]['findings']]
        ids = [f['id'] for f in findings]
        assert ids == receipt['ids'] == decision['ids']
        assert not decided.intersection(ids) and len(ids) == len(set(ids))
        decided.update(ids)
        amendments = {}
        for finding in findings:
            identity = finding['id']
            assert finding['old'] == rows[identity]['target']
            exception = decision['exceptions'].get(identity, {})
            value = exception.get('value', finding['proposed'])
            if value != finding['old']:
                amendments[identity] = value
                if exception.get('intentionalUnchanged'):
                    equal_reasons[identity] = exception['intentionalUnchanged']
        assert list(amendments) == receipt['amendedIds']
        assert base.digest(checkpoint.encode_evidence(amendments)) == receipt['amendmentsSha256']
        changes.update(amendments)
    assert len(decided) == state['correctionFindingsAdjudicated'] == 1278
    return changes, equal_reasons


def history(state, rows):
    entries = []
    pin = state['semanticAuditFollowups']
    while pin:
        assert pin not in [entry[0] for entry in entries], pin
        document = pinned(pin)
        for row in document.get('corrections', []):
            authored = base.LOCALE / row['packet']
            assert base.file_sha(authored) == row['packetSha256'], authored
            assert rows[row['id']]['source'] == row['source'], row['id']
            assert base.read(authored)['translations'][row['id']] == row['accepted']
        if 'coverageReceipt' in document:
            pinned(document['coverageReceipt'])
        entries.append((pin, document))
        pin = document.get('previousFollowups')
    return entries


def load_state():
    state = base.read(base.LOCALE / 'continuation.json')
    draft = pinned(state['draftArtifact'])
    plan = pinned(state['semanticAuditPlan'])
    assert plan['draft'] == state['draftArtifact']
    rows = {row['id']: row for row in draft['lang'] + draft['native']}
    return state, draft, plan, rows


def apply_dependency(document, state, plan, rows, changes, equal_reasons):
    assert document['draft'] == state['draftArtifact'] and document['notes'].strip()
    ids = document['reviewedIds']
    assert ids and len(set(ids)) == len(ids) and set(ids) <= rows.keys()
    assert document['edits'].keys() <= set(ids)
    owner = {identity: p['index'] for p in plan['packets'] for identity in p['ids']}
    assert document['auditPackets'] == sorted({owner[identity] for identity in ids})
    manifest = pinned(state['inputs'][2])
    for identity, edit in document['edits'].items():
        assert edit['reason'].strip() and edit['before'] == changes.get(
            identity, rows[identity]['target'])
        value = edit['after']
        assert value != edit['before']
        reason = edit.get('intentionalUnchanged')
        adjudication.verify_wording(rows, value, identity, manifest, reason)
        changes[identity] = value
        equal_reasons.pop(identity, None)
        if reason:
            equal_reasons[identity] = reason


def current(state, plan, rows):
    changes, equal_reasons = replay(state, rows, plan)
    for index, pin in enumerate(state.get('dependencyReceipts', [])):
        receipt = pinned(pin)
        document = pinned(receipt['decision'])
        assert document['index'] == index and document['caseId'] == receipt['caseId']
        assert list(document['edits']) == receipt['amendedIds']
        apply_dependency(document, state, plan, rows, changes, equal_reasons)
    return changes, equal_reasons


def record(output, state, plan, rows, decision):
    assert state['status'] == 'continue' and state['phase'] == 'correction-dependency-closure'
    changes, equal_reasons = current(state, plan, rows)
    assert decision['caseId'] == state['nextCompletePacket']['caseId']
    index = len(state.setdefault('dependencyReceipts', []))
    ids = decision['reviewedIds']
    document = {
        'index': index, 'caseId': decision['caseId'], 'draft': state['draftArtifact'],
        'reviewedIds': ids, 'notes': decision['notes'],
        'auditPackets': [p['index'] for p in plan['packets'] if set(ids).intersection(p['ids'])],
        'edits': {identity: {'before': changes.get(identity, rows[identity]['target']), **edit}
                  for identity, edit in decision['edits'].items()},
        'sessionId': os.environ['CODEX_THREAD_ID'],
    }
    apply_dependency(document, state, plan, rows, changes, equal_reasons)
    path = base.LOCALE / 'correction-decisions' / f'dependency-{index:03d}.json'
    data = checkpoint.encode_evidence(document)
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        with path.open('xb') as stream:
            stream.write(data)
    receipt = checkpoint.write_receipt(output, {
        'caseId': document['caseId'], 'decision': base.pin(path),
        'amendedIds': list(document['edits']), 'reviewedIds': ids,
    })
    state['dependencyReceipts'].append(receipt)
    state['nextCompletePacket'] = decision['nextCompletePacket']
    state['sessionId'] = os.environ['CODEX_THREAD_ID']
    checkpoint.update_checkpoint(state)
    print(f"Dependency packet {index}: {len(ids)} reviewed, {len(document['edits'])} amended.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    assert __debug__
    output = args.output.resolve(strict=True)
    assert base.ROOT / 'dist' in output.parents
    state, _, plan, rows = load_state()
    record(output, state, plan, rows, base.load(sys.stdin.buffer.read()))


if __name__ == '__main__':
    main()
