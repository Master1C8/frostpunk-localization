"""Read and record bilingual audit packets against the frozen Hebrew draft."""
import argparse
import os
from pathlib import Path
import sys

import continue_text as checkpoint
import verify_text as base


def pinned(pin):
    path = base.ROOT / pin['path']
    assert base.file_sha(path) == pin['sha256'], path
    return base.read(path)


def record(directory, state, plan, packet, rows, decision):
    assert decision.keys() == {'ids', 'notes', 'findings'}
    assert decision['ids'] == packet['ids']
    assert isinstance(decision['notes'], str) and decision['notes'].strip()
    finding_ids = set()
    for finding in decision['findings']:
        assert finding.keys() == {'id', 'old', 'proposed', 'reason'}
        identity = finding['id']
        assert identity in packet['ids'] and identity not in finding_ids
        finding_ids.add(identity)
        row = rows[identity]
        assert not row.get('locked') and row['target'] == finding['old']
        assert isinstance(finding['proposed'], str) and finding['proposed'] != finding['old']
        assert isinstance(finding['reason'], str) and finding['reason'].strip()
    receipt = checkpoint.write_receipt(directory, {
        **decision, 'phase': 'semantic-audit', 'index': packet['index'], 'caseId': packet['caseId'],
        'draft': state['draftArtifact'], 'plan': state['semanticAuditPlan'],
        'model': state['model'], 'reasoning': state['reasoning'],
        'sessionId': os.environ['CODEX_THREAD_ID'],
    })
    state['semanticReceipts'].append(receipt)
    state['semanticUnitsReviewed'] += len(packet['ids'])
    state['sessionId'] = os.environ['CODEX_THREAD_ID']
    index = packet['index'] + 1
    if index < len(plan['packets']):
        state['nextCompletePacket'] = plan['packets'][index]
    else:
        assert state['semanticUnitsReviewed'] == len(rows) == 23479
        state['phase'] = 'correction-adjudication'
        state['semanticAudit'] = 'source-to-target-pass-complete'
        state['nextCompletePacket'] = {'caseId': 'review-all-proposed-corrections',
                                       'firstPassReceipts': len(state['semanticReceipts'])}
    checkpoint.update_checkpoint(state)
    print(f"{state['semanticUnitsReviewed']} / {len(rows)} reviewed. "
          f"Next packet: {state['nextCompletePacket']['caseId']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--record', action='store_true', help='Read a manual decision from stdin')
    parser.add_argument('--context', action='store_true', help='Print the packet context after its IDs')
    args = parser.parse_args()
    directory = args.output.resolve(strict=True)
    assert base.ROOT / 'dist' in directory.parents
    state = base.read(base.LOCALE / 'continuation.json')
    assert state['status'] == 'continue' and state['phase'] == 'semantic-audit'
    plan = pinned(state['semanticAuditPlan'])
    assert plan['draft'] == state['draftArtifact']
    index = len(state['semanticReceipts'])
    packet = plan['packets'][index]
    assert packet == state['nextCompletePacket'] and packet['index'] == index
    draft = pinned(state['draftArtifact'])
    units = draft['lang'] + draft['native']
    rows = {row['id']: row for row in units}
    assert len(rows) == len(units) == 23479
    if args.record:
        record(directory, state, plan, packet, rows, base.load(sys.stdin.buffer.read()))
        return
    print(checkpoint.encode_evidence(packet).decode(), end='')
    ids = packet['ids'] + (packet.get('contextIds', []) if args.context else [])
    for identity in ids:
        row = rows[identity]
        print(identity, repr(row.get('key', '')), 'LOCKED' if row.get('locked') else '')
        print(' EN', repr(row['source']))
        print(' HE', repr(row['target']))


if __name__ == '__main__':
    main()
