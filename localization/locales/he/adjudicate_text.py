"""Record manual Hebrew correction decisions against pinned audit packets."""
import argparse
import os
from pathlib import Path
import re
import sys

from audit_text import pinned
import continue_text as checkpoint
import verify_text as base


def plan_groups(receipts):
    groups, members, count = [], [], 0
    for index, receipt in enumerate(receipts):
        findings = receipt['findings']
        if not findings:
            continue
        if members and count + len(findings) > 24:
            groups.append(members)
            members, count = [], 0
        members.append(index)
        count += len(findings)
    if members:
        groups.append(members)
    return [{'caseId': 'semantic-correction-adjudication', 'index': index,
             'auditPackets': members} for index, members in enumerate(groups)]


def verify_wording(rows, value, identity, manifest, equal_reason=None):
    row = rows[identity]
    assert not row.get('locked') and isinstance(value, str) and value
    assert not re.search(r'[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]', value)
    if not identity.startswith('english.lang:'):
        # Native units need a separate ledger-bound validation if amended.
        raise ValueError(f'Native amendment requires a separate verified decision: {identity}')
    index = base.ordinal(identity)
    original = {'ordinal': index, 'key': row['key'], 'value': row['source']}
    target = original.copy()
    assert (value == row['source']) == bool(equal_reason), identity
    if row['key'] == 'CREDITS':
        target['value'] = value
    else:
        protected = {item['id']: item['spans'] for item in manifest['spans']
                     if item['id'] == identity}
        unchanged = {identity: equal_reason} if equal_reason else {}
        base.apply_values({identity: value}, unchanged, {index: original},
                          {index: target}, protected, {})
    assert base.validate_target([original], [target])


def record(output, state, group, groups, receipts, rows, manifest, decision):
    findings = {item['id']: item for index in group['auditPackets']
                for item in receipts[index]['findings']}
    assert decision.keys() == {'ids', 'notes', 'exceptions'}
    assert decision['ids'] == list(findings), 'Explicit reviewed IDs differ from current group'
    assert isinstance(decision['notes'], str) and decision['notes'].strip()
    assert decision['exceptions'].keys() <= findings.keys()
    amendments = {}
    for identity, finding in findings.items():
        assert rows[identity]['target'] == finding['old']
        exception = decision['exceptions'].get(identity)
        if exception is not None:
            assert exception.keys() <= {'value', 'reason', 'intentionalUnchanged'}
            assert exception['reason'].strip()
            value = exception['value']
        else:
            value = finding['proposed']
        if value == finding['old']:
            continue
        verify_wording(rows, value, identity, manifest,
                       (exception or {}).get('intentionalUnchanged'))
        amendments[identity] = value
    path = base.LOCALE / 'correction-decisions' / f"{group['index']:03d}.json"
    data = checkpoint.encode_evidence({
        **decision, **group, 'draft': state['draftArtifact'],
        'auditReceipts': [state['semanticReceipts'][index] for index in group['auditPackets']],
        'model': state['model'], 'reasoning': state['reasoning'],
        'sessionId': os.environ['CODEX_THREAD_ID'],
    })
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        with path.open('xb') as stream:
            stream.write(data)
    receipt = checkpoint.write_receipt(output, {
        **group, 'decision': base.pin(path), 'ids': list(findings),
        'amendedIds': list(amendments), 'amendmentsSha256': base.digest(
            checkpoint.encode_evidence(amendments)), 'validation': 'shared-static-text-guards',
    })
    state.setdefault('correctionReceipts', []).append(receipt)
    state['correctionFindingsAdjudicated'] = state.get('correctionFindingsAdjudicated', 0) + len(findings)
    state['sessionId'] = os.environ['CODEX_THREAD_ID']
    next_index = group['index'] + 1
    if next_index < len(groups):
        state['nextCompletePacket'] = groups[next_index]
    else:
        state['phase'] = 'correction-dependency-closure'
        state['nextCompletePacket'] = {'caseId': 'resolve-linked-audit-followups'}
    checkpoint.update_checkpoint(state)
    print(f"{state['correctionFindingsAdjudicated']} proposals adjudicated. "
          f"Next packet: {state['nextCompletePacket']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--record', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve(strict=True)
    assert base.ROOT / 'dist' in output.parents
    state = base.read(base.LOCALE / 'continuation.json')
    assert state['status'] == 'continue' and state['phase'] == 'correction-adjudication'
    receipts = [pinned(pin) for pin in state['semanticReceipts']]
    groups = plan_groups(receipts)
    group = groups[len(state.get('correctionReceipts', []))]
    if group['index']:
        assert state['nextCompletePacket'] == group
    draft = pinned(state['draftArtifact'])
    rows = {row['id']: row for row in draft['lang'] + draft['native']}
    if args.record:
        manifest = base.read(base.SOURCE / 'preserve-exactly.json')
        record(output, state, group, groups, receipts, rows, manifest, base.load(sys.stdin.buffer.read()))
        return
    print(group)
    for index in group['auditPackets']:
        receipt = receipts[index]
        print(index, receipt['caseId'], receipt['notes'])
        for item in receipt['findings']:
            identity = item['id']
            print(identity, repr(rows[identity]['key']))
            print(' EN', repr(rows[identity]['source']))
            print(' HE', repr(item['proposed']))
            print(' Finding', item['reason'])


if __name__ == '__main__':
    main()
