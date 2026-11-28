"""Review Bulgarian correction proposals against their frozen semantic packets."""

import argparse
from collections import Counter
from difflib import unified_diff
import os
from pathlib import Path
import sys

import semantic_audit as audit
from frostpunk_subtitles import frame

save = audit.save
validate = audit.validate
replay = audit.replay


def load_ref(ref):
    return validate.load(audit.pinned(ref))


def rows_from(ref):
    return [validate.load(line) for line in audit.pinned(ref).splitlines()]


def review_state(checkpoint):
    semantic = checkpoint['semanticAudit']
    baseline = load_ref(semantic['baseline'])
    audit.pinned(baseline['workflow'])
    packet_index = load_ref(baseline['outputs']['packet-index.json'])
    rows = rows_from(baseline['outputs']['paired-corpus.jsonl'])
    corpus = {row['id']: row for row in rows}
    assert len(corpus) == len(rows) == baseline['units'] == semantic['reviewedIds']
    assert audit.ids_hash(list(corpus)) == baseline['canonicalIdsSha256']
    assert len(packet_index) == len(semantic['receipts']) == semantic['completedPackets']
    mandatory = load_ref(baseline['outputs']['mandatory-regressions.json'])
    seen, mandatory_seen, proposals, packets = set(), set(), {}, []
    for entry, ref in zip(packet_index, semantic['receipts']):
        receipt = load_ref(ref)
        assert receipt['packet'] == dict(entry, phase='semantic-audit',
                                         unit='complete semantic review packet')
        assert receipt['baseline'] == semantic['baseline']
        packet_rows = rows_from(entry)
        ids = [row['id'] for row in packet_rows]
        assert ids == entry['stableIds'] and len(ids) == len(set(ids))
        assert seen.isdisjoint(ids) and all(row == corpus[row['id']] for row in packet_rows)
        seen.update(ids)
        assert set(entry['mandatoryIds']) <= set(ids)
        assert mandatory_seen.isdisjoint(entry['mandatoryIds'])
        mandatory_seen.update(entry['mandatoryIds'])
        if receipt['findings']:
            packet = {'readingPacket': entry['number'], 'readingReceipt': ref,
                      'stableIds': [item['id'] for item in receipt['findings']]}
            packets.append(packet)
        for item in receipt['findings']:
            identity = item['id']
            assert identity in ids and identity not in proposals
            assert item['previous'] == corpus[identity]['target'] and item['reason'].strip()
            assert corpus[identity]['role'] != 'preserve-exactly'
            proposals[identity] = item
    assert seen == set(corpus) and mandatory_seen == set(mandatory['ids'])
    return corpus, proposals, packets


def validate_decisions(packet, decisions, corpus, proposals):
    ids = [item['id'] for item in decisions]
    assert len(ids) == len(set(ids)) and set(ids) == set(packet['stableIds'])
    for decision in decisions:
        identity = decision['id']
        row, finding = corpus[identity], proposals[identity]
        assert decision['reason'].strip()
        related = decision.get('relatedIds', [])
        assert identity not in related and len(related) == len(set(related))
        assert set(related) <= corpus.keys()
        mode = decision['decision']
        assert mode in {'accept', 'reject', 'revise'}
        if mode == 'reject':
            assert 'target' not in decision
            continue
        target = decision['target']
        assert target != row['target'] and target.strip()
        assert (target == finding['replacement']) == (mode == 'accept')
        if identity.startswith('english.lang:'):
            index = validate.ordinal(identity)
            source = dict(ordinal=index, key=row['key'], value=row['source'])
            validate.validate_target([source], [dict(source, value=target)])
            assert target.count('\n') == row['target'].count('\n'), identity
            assert target[len(target.rstrip()):] == row['target'][len(row['target'].rstrip()):], identity
            if index in audit.TRACKS:
                assert frame(target) == frame(row['source']), identity


def next_packet(packets, completed):
    if completed == len(packets):
        return {'phase': 'semantic-correction-application', 'unit':
                'apply the adjudicated set and rebuild the logical corpus before dependency closure'}
    return dict(packets[completed], phase='semantic-correction-adjudication',
                unit='all proposals in one complete frozen reading packet')


def prior_decisions(checkpoint, corpus, proposals, packets):
    state = checkpoint['semanticAudit'].get('adjudication', {})
    refs = state.get('receipts', [])
    assert len(refs) <= len(packets)
    counts = Counter()
    for packet, ref in zip(packets[:len(refs)], refs):
        receipt = load_ref(ref)
        assert receipt['baseline'] == checkpoint['semanticAudit']['baseline']
        assert receipt['model'] == checkpoint['model'] and receipt['packet'] == packet
        validate_decisions(packet, receipt['decisions'], corpus, proposals)
        counts.update(item['decision'] for item in receipt['decisions'])
    if state:
        assert state['proposalCount'] == len(proposals)
        assert state['proposalsDecided'] == sum(counts.values())
        assert state['decisionsByType'] == counts
        assert checkpoint['nextPacket'] == next_packet(packets, len(refs))
    return list(refs), counts


def show(packet, corpus, proposals):
    receipt = load_ref(packet['readingReceipt'])
    packet_ids = set(packet['stableIds'])
    print(f"Reading packet {packet['readingPacket']} | {len(packet_ids)} proposals")
    for identity in receipt['packet']['stableIds']:
        row = corpus[identity]
        finding = proposals.get(identity)
        print(identity, str(row['key']).encode('utf-8', 'backslashreplace').decode())
        if identity == 'english.lang:330':
            assert finding
            print('\n'.join(unified_diff(row['target'].splitlines(),
                                         finding['replacement'].splitlines(), n=1, lineterm='')))
        else:
            print('EN', repr(row['source']))
            print('BG', repr(row['target']))
            if finding:
                print('PROPOSED', repr(finding['replacement']))
        if finding:
            print('REASON', finding['reason'])


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument('--read', action='store_true')
    options.add_argument('--initialize', action='store_true')
    options.add_argument('--record', action='store_true', help='Read explicit decisions from JSON stdin.')
    args = parser.parse_args()
    checkpoint = save.read(audit.CHECKPOINT)
    assert checkpoint['phase'] == 'semantic-correction-adjudication'
    semantic = checkpoint['semanticAudit']
    corpus, proposals, packets = review_state(checkpoint)
    refs, counts = prior_decisions(checkpoint, corpus, proposals, packets)
    if args.read:
        show(packets[len(refs)], corpus, proposals)
        return
    if args.initialize:
        assert not semantic.get('adjudication')
    else:
        items = validate.load(sys.stdin.buffer.read())
        packet = packets[len(refs)]
        for item in items:
            if item['decision'] == 'accept':
                assert 'target' not in item
                item['target'] = proposals[item['id']]['replacement']
        validate_decisions(packet, items, corpus, proposals)
        receipt = {'baseline': semantic['baseline'], 'packet': packet, 'model': checkpoint['model'],
                   'session': os.environ['CODEX_SESSION_ID'], 'decisions': items}
        evidence = validate.encode(receipt)
        path = audit.LOCALE / 'semantic-receipts' / (
            f"adjudication-{packet['readingPacket']:03d}-{validate.sha(evidence)}.json")
        replay.retain_bytes(path, evidence)
        refs.append(audit.reference(path))
        counts.update(item['decision'] for item in items)
    semantic['adjudication'] = {'proposalCount': len(proposals), 'proposalsDecided': sum(counts.values()),
                                'decisionsByType': dict(counts), 'receipts': refs}
    checkpoint['nextPacket'] = next_packet(packets, len(refs))
    checkpoint['phase'] = checkpoint['nextPacket']['phase']
    save.write_checkpoint(checkpoint, audit.CHECKPOINT)
    print(f"Adjudicated {sum(counts.values())} of {len(proposals)} proposals. "
          f"Next reading packet: {checkpoint['nextPacket'].get('readingPacket', 'application')}.")


if __name__ == '__main__':
    main()
