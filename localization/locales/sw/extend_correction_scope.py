"""Reopen documented complete packets before the next correction review begins."""
import argparse
import json
from pathlib import Path

from continue_correction_delta import active_delta, write_replay
from correction_scope import CONTINUATION, complete_groups, reference, replace_state
from prepare_correction_delta import corpus, ordered_union
from prepare_corrections import pinned
from ru_editorial_review_sets import delta_review, ids_hash
from verify_text import load, require


def extend(scope, followups):
    order = [row['id'] for row in corpus(scope['candidate'])]
    available = set(order)
    wanted = set()
    for followup in followups.values():
        ids = set(followup['stableIds'])
        require(ids and ids <= available and not ids & wanted and followup['reviewNote'].strip(),
                'Unknown or duplicated follow-up selection')
        require(followup['evidence'], 'Follow-up must have pinned evidence')
        for evidence in followup['evidence']:
            pinned(evidence)
        wanted.update(ids)
    groups = complete_groups(corpus(scope['candidate']))
    complete = {r['id'] for _, group in groups
                if any(r['id'] in wanted for r in group) for r in group}
    old = json.loads(pinned(scope['previousScope']))
    full = ordered_union(order, scope['closureIds'], complete)
    current = {'closureIds': full, 'closureIdsSha256': ids_hash(full)}
    reasons = {i: reason for i, reason in scope['delta']['retirementReasons'].items()
               if i not in complete}
    delta = delta_review(order, old, current, set(scope['delta']['correctedIds']),
                         set(scope['delta']['explicitlyInvalidatedIds']) | (complete & set(old['closureIds'])),
                         reasons)
    selected = set(delta['reviewIds'])
    packets = [{'keyPrefix': name, 'stableIds': [r['id'] for r in group],
                'reviewIds': [r['id'] for r in group if r['id'] in selected]}
               for name, group in groups if any(r['id'] in selected for r in group)]
    require(wanted <= selected, 'A documented follow-up was excluded from review')
    return {
        **scope, **current, 'delta': delta, 'packets': packets,
        'invalidationReasons': {**scope['invalidationReasons'],
                                'documentedEditorialFollowUps': ordered_union(order, complete)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    state = load(CONTINUATION)
    cycle = active_delta(state['correctionClosure'])
    require(not cycle['closurePacketReceipts'] and 'scopeExtension' not in cycle,
            'Only an unopened scope can be extended')
    original_ref = cycle['dependencyScope']
    original = json.loads(pinned(original_ref))
    refs = {'originalScope': original_ref, 'input': reference(args.input),
            'recipe': reference(Path(__file__))}
    scope = extend(original, json.loads(pinned(refs['input'])))
    scope['scopeExtension'] = refs
    cycle['dependencyScope'] = write_replay(args.output, scope)
    cycle['scopeExtension'] = refs
    state['nextPacket'] = dict(scope['packets'][0], kind='correction-delta-review')
    replace_state(state)
    print(f"{len(scope['delta']['reviewIds'])} IDs in {len(scope['packets'])} complete packets.")


if __name__ == '__main__':
    main()
