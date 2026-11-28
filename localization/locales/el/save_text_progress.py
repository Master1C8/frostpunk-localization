#!/usr/bin/env python3
"""Advance the Greek text checkpoint from a verified whole-packet receipt."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


LOCALE = Path(__file__).resolve().parent
ROOT = LOCALE.parents[2]
ATTEMPT = ROOT / 'dist/cli-continue-20261125/el/attempt-0001'


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return {
        'path': str(path.relative_to(ROOT)),
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('packet')
    parser.add_argument('next_scope', help='Cinematic basket name, dynamic:KEY/PREFIX/, or ordinary:JSON_GROUPS')
    parser.add_argument('editorial_note')
    args = parser.parse_args()
    receipt_path = args.receipt.resolve()
    if not receipt_path.is_relative_to(ATTEMPT):
        parser.error('The receipt must be inside the assigned attempt directory')

    checkpoint = LOCALE / 'continuation.json'
    baseline = read(ROOT / 'localization/CHECKPOINT.json')['locales']['el']['parallelTextHandoff']
    previous = read(checkpoint) if checkpoint.exists() else {}
    previous_receipt = previous.get('verification', baseline['textValidation'])
    previous_path = ROOT / previous_receipt['path']
    assert pin(previous_path) == previous_receipt
    assert pin(ROOT / baseline['handoff']['path']) == baseline['handoff']
    receipt = read(receipt_path)
    old_receipt = read(previous_path)
    binding = read(LOCALE / 'source-binding.json')
    assert receipt['status'] == 'passed' and receipt['siteLocale'] == 'el'
    assert receipt['sourceBindingSha256'] == pin(LOCALE / 'source-binding.json')['sha256']
    assert receipt['verifierSha256'] == pin(LOCALE / 'verify_text.py')['sha256']
    assert all(pin(ROOT / 'tools' / name)['sha256'] == digest
               for name, digest in receipt['sharedValidatorSha256'].items())
    authored = receipt['authoredInputs']
    assert all(pin(LOCALE / name)['sha256'] == digest for name, digest in authored.items())
    assert all(authored[name] == digest for name, digest in old_receipt['authoredInputs'].items())
    assert authored.keys() - old_receipt['authoredInputs'].keys() == {args.packet}
    locks = {row['id'] for row in read(ROOT / 'localization/source/preserve-exactly.json')['wholeValueLocks']}
    new_ids = set(receipt['authoredLangIds']) - set(old_receipt['authoredLangIds'])
    assert new_ids and new_ids == set(read(LOCALE / args.packet)['translations'])
    assert set(old_receipt['pendingDisplayLangIds']) - set(receipt['pendingDisplayLangIds']) == new_ids
    assert receipt['orderedLangRecords'] == 23475
    assert len(locks) == receipt['wholeValueLocksExact'] == 804

    source_dir = ROOT / 'localization/source'
    phase = 'special-scenes'
    semantic_start = args.next_scope == 'semantic-start'
    if semantic_start or args.next_scope.startswith('ordinary:'):
        assert not receipt['pendingSpecialLangIds']
        with (source_dir / 'english-occurrences.jsonl').open('rb') as inventory:
            rows = [json.loads(line) for line in inventory]
        sys.path.insert(0, str(ROOT / 'tools'))
        from localization_review_scope import resolve_review_groups
        groups = (['Blueprints', 'Buildings/AdvancedCoalMine', 'Buildings/AdvancedSteelMine',
                   'Buildings/AdvancedWallDrill', 'Buildings/Ambulatorium']
                  if semantic_start else json.loads(args.next_scope.removeprefix('ordinary:')))
        members = resolve_review_groups(rows, groups)
        next_ids = {row['id'] for row in members}
        phase = 'ordinary-contextual-text'
        next_scope = {'ordinaryGroups': groups, 'contextIdCount': len(members)}
        if semantic_start:
            phase = 'coordinator-semantic-audit'
            draft_path = receipt_path.parent / 'semantic-baseline.json'
            draft = read(draft_path)
            assert draft['siteLocale'] == 'el'
            assert len(draft['lang']) == len(rows)
            assert all((target['id'], target['key']) == (source['id'], source['key'])
                       for source, target in zip(rows, draft['lang']))
            assert list(draft['nativeText']) == receipt['nativeDisplayIds']
            assert locks | set(receipt['authoredLangIds']) == {row['id'] for row in rows}
            next_scope = {
                'auditPacket': 1,
                'completeGroups': groups,
                'semanticIds': [row['id'] for row in rows if row['id'] in next_ids],
            }
    elif args.next_scope.startswith('dynamic:'):
        prefix = args.next_scope.removeprefix('dynamic:')
        assert prefix and prefix.endswith('/')
        assert 'FP-CINEMATIC' in receipt['completeSpecialTextCases']
        registry = read(source_dir / 'special-scenes.json')
        dynamic, = (case for case in registry['cases'] if case['id'] == 'FP-DYNAMIC')
        dynamic_ids = set(dynamic['sourceIds'])
        with (source_dir / 'english-occurrences.jsonl').open('rb') as inventory:
            context_ids = [row['id'] for line in inventory
                           if (row := json.loads(line))['key'].startswith(prefix)]
        next_ids = dynamic_ids.intersection(context_ids)
        next_scope = {
            'caseId': 'FP-DYNAMIC',
            'dynamicPrefixes': [prefix],
            'contextIdCount': len(context_ids),
        }
    else:
        graph = read(source_dir / 'cinematic-structure.json')
        basket, = (item for item in graph['baskets'] if item['name'] == args.next_scope)
        next_ids = {line['sourceId'] for entry in basket['entries']
                    for part in entry['parts'] for line in part['lines']}
        next_scope = {'caseId': 'FP-CINEMATIC', 'cinematicBaskets': [args.next_scope]}
    order = lambda identity: int(identity.rsplit(':', 1)[1])
    pending = set(receipt['pendingDisplayLangIds'])
    already_authored = set(receipt['authoredLangIds'])
    assert next_ids <= pending | locks | already_authored
    if semantic_start:
        assert not pending and len(already_authored - locks) == 22671
    else:
        assert next_ids & pending
    packet_history = previous.get('verifiedPackets', [])
    packet_history.append({
        'authoredInput': pin(LOCALE / args.packet),
        'verification': pin(receipt_path),
        'ids': sorted(new_ids, key=order),
        'immediateEditing': args.editorial_note,
    })

    state = {
        'schemaVersion': 1,
        'siteLocale': 'el',
        'status': 'continue',
        'phase': phase,
        'model': {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium'},
        'checkpoint': baseline,
        'sourceBinding': pin(LOCALE / 'source-binding.json'),
        'pinnedSourceInputs': binding['inputs'],
        'glossary': {key: binding['glossary'][key]
                     for key in ('entries', 'sourceRawSha256', 'layerSha256')},
        'authoredInputs': authored,
        'verification': pin(receipt_path),
        'coverage': {
            'receipt': str(receipt_path.relative_to(ROOT)),
            'authoredLangIdsField': 'authoredLangIds',
            'pendingEditableLangIdsField': 'pendingDisplayLangIds',
            'pendingSpecialEditableIds': [
                identity for identity in receipt['pendingSpecialLangIds'] if identity not in locks
            ],
            'nativeIdsField': 'nativeDisplayIds',
            'authoredEditableLangCount': len(set(receipt['authoredLangIds']) - locks),
            'pendingEditableLangCount': len(pending),
            'wholeValueLockCount': len(locks),
            'nativeDisplayCount': len(receipt['nativeDisplayIds']),
        },
        'verifiedPackets': packet_history,
        'nextPacket': {
            **next_scope,
            'editableIds': sorted(next_ids & pending, key=order),
            'wholeValueLockIds': sorted(next_ids & locks, key=order),
            'alreadyAuthoredEditableIds': sorted(next_ids & (already_authored - locks), key=order),
        },
        'fullCoordinatorSemanticAudit': 'pending',
        'independentEditorialAcceptance': 'pending',
        'runtimeRenderingAndPackage': 'not-run',
    }
    if semantic_start:
        state['semanticAudit'] = {
            'baseline': pin(draft_path),
            'packets': [],
            'reviewedCount': 0,
        }
        state['nextPacket'] = next_scope
    write_checkpoint(checkpoint, state)


def write_checkpoint(checkpoint, state):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=LOCALE,
                                     prefix='.continuation-', delete=False) as temp:
        temp_path = Path(temp.name)
        try:
            json.dump(state, temp, ensure_ascii=False, indent=2)
            temp.write('\n')
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(temp_path, checkpoint)
        finally:
            temp_path.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
