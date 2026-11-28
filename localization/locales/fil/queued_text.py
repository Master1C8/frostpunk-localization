"""Preflight and replay pinned, manually authored Filipino ordinary packets."""

import argparse
import json
import re
from pathlib import Path

import verify_continuation as verifier
from localization_review_scope import index_review_groups, resolve_review_groups


CONTINUATION = verifier.LOCALE / 'continuation.json'
QUEUE_POINTER = verifier.LOCALE / 'queued-draft-inputs.json'
PACKETS = verifier.LOCALE / 'text/packets'


def read_pin(binding):
    return verifier.pinned(verifier.ROOT / binding['path'], binding['sha256'])


def preflight(state, manifest):
    assert state['phase'] == 'ordinary-translation', state['phase']
    pins = state['pinnedInputs']
    assert manifest['pinnedSource'] == pins['sourceInventory']
    glossary_pin = manifest['pinnedGlossary']
    assert glossary_pin == pins['targetGlossary']
    glossary = verifier.read(verifier.ROOT / glossary_pin['path'])[glossary_pin['key']]
    compact = json.dumps(glossary, ensure_ascii=False, separators=(',', ':')).encode()
    assert len(glossary) == 328 and verifier.sha(compact) == glossary_pin['compactJsonSha256']
    rows = [verifier.load(line) for line in read_pin(pins['sourceInventory']).splitlines()]
    index = index_review_groups(rows)
    source = verifier.parse_lang(read_pin(pins['englishLang']))
    target = [row.copy() for row in source]
    contract = verifier.load(read_pin(pins['preservation']))
    locks = {row['id']: row['value'] for row in contract['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in contract['spans']}
    receipt = verifier.load(read_pin(state['coverage']['exactIdsAndReceipt']))
    remaining = dict.fromkeys(receipt['uncoveredEditableIds'])
    assert len(remaining) == len(receipt['uncoveredEditableIds'])
    seen = set()
    plan = []
    for draft in manifest['inputsInOrder']:
        for packet in verifier.load(read_pin(draft)):
            name = packet['name']
            assert re.fullmatch(r'[a-z0-9-]+', name) and name not in seen, name
            seen.add(name)
            if name in state['packets']:
                continue
            first = next(iter(remaining))
            prefix = verifier.ordinary_group(rows[verifier.ordinal(first)]['key'])
            members = [row['id'] for row in resolve_review_groups(rows, [prefix], index=index)]
            ids = [identity for identity in members if identity in remaining]
            wording = packet['wording']
            numbers = packet.get('ordinals', range(packet['first'], packet['first'] + len(wording)))
            assert ids == [f'english.lang:{number}' for number in numbers], (name, prefix, ids)
            assert len(wording) == len(ids) and prefix.rsplit('/', 1)[-1] == packet['parent'], name
            expected = {'case': 'ORDINARY', 'prefix': prefix, 'ids': ids, 'contextIds': members}
            assert plan or expected == state['nextPacket'], (name, expected)
            value = {
                'case': 'ORDINARY',
                'prefix': prefix,
                'review': [packet['review']],
                'values': dict(zip(ids, wording)),
                'intentionalUnchanged': packet.get('intentionalUnchanged', {}),
            }
            verifier.apply_values(value['values'], value['intentionalUnchanged'],
                                  source, target, spans, locks)
            plan.append((name, expected, value))
            for identity in ids:
                del remaining[identity]
    assert next(iter(remaining), None) == manifest['nextUndraftedId']
    verifier.validate_target(source, target)
    return plan


def replay(plan, output, state, queue_binding):
    verifier.OUT = output
    paths = {path.stem for path in PACKETS.glob('*.json')}
    assert set(state['packets']) <= paths
    orphans = paths - state['packets'].keys()
    assert not orphans or (plan and orphans == {plan[0][0]}), orphans
    for name, expected, value in plan:
        assert verifier.read(CONTINUATION) == state, 'Continuation changed during replay'
        assert verifier.read(QUEUE_POINTER)['manifest'] == queue_binding, 'Queue changed during replay'
        assert state['nextPacket'] == expected, name
        assert not (output / f'{name}-verification.json').exists(), name
        path = PACKETS / f'{name}.json'
        if name in orphans:
            assert verifier.read(path) == value, name
        else:
            assert not path.exists(), path
            verifier.atomic_json(path, value)
        verifier.replay(verifier.ROOT / state['checkpoint']['baselineProof']['path'], name)
        state = verifier.read(CONTINUATION)


def main():
    if not __debug__:
        raise RuntimeError('Queued text replay needs validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply-output', type=Path,
                        help='Apply after preflight, using the assigned diagnostics directory')
    args = parser.parse_args()
    state = verifier.read(CONTINUATION)
    queue_binding = verifier.read(QUEUE_POINTER)['manifest']
    manifest = verifier.load(read_pin(queue_binding))
    plan = preflight(state, manifest)
    count = sum(len(expected['ids']) for _, expected, _ in plan)
    print(f'Validated {count} queued editable LANG IDs across {len(plan)} complete packets.')
    if args.apply_output:
        output = args.apply_output.resolve(strict=True)
        assert output.is_dir() and output.is_relative_to(
            verifier.ROOT / 'dist/cli-continue-20261125/fil'), output
        replay(plan, output, state, queue_binding)


if __name__ == '__main__':
    main()
