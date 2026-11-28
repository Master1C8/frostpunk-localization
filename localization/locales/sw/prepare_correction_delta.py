"""Pin a verified correction candidate and derive its exact review delta."""
import argparse
import json
from pathlib import Path

from correction_scope import CONTINUATION, complete_groups, data, derive, reference, replace_state
from prepare_corrections import pinned
from ru_editorial_review_sets import delta_review, ids_hash
from verify_text import LOCALE, digest, load, require


def corpus(ref):
    return list(map(json.loads, pinned(ref).splitlines()))


def ordered_union(order, *groups):
    members = set().union(*groups)
    return [i for i in order if i in members]


def prepare(state, projection, validation):
    previous = state['correctionClosure']
    previous_ref = previous['dependencyScope']
    previous_scope = json.loads(pinned(previous_ref))
    reconciled = previous['reconciliation']
    current = {'candidateProjection': projection, 'validation': validation,
               'correctionMap': reconciled['correctionMap']}
    latest = derive({**state, 'correctionClosure': current})
    transition = derive({
        **state,
        'semanticAudit': {**state['semanticAudit'], 'baselineProjection': previous['candidateProjection']},
        'correctionClosure': {**current, 'correctionMap': reconciled['deltaMap']},
    })
    rows = corpus(projection)
    order = [row['id'] for row in rows]
    groups = complete_groups(rows)
    corrected = set(transition['changedIds'])
    components = transition['components']
    # A change can invalidate meaning in its own scene, replications, terminology
    # and split surfaces. Unchanged regressions are reusable unless affected.
    reasons = {
        'completeChangedPackets': [row['id'] for _, packet in groups
                                   if any(row['id'] in corrected for row in packet) for row in packet],
        'exactRepetitions': components['repetitions']['ids'],
        'triggeredConceptsAndReferents': components['concepts-referents-risk']['ids'],
        'splitSourceSurfaces': components['runtime-bindings']['ids'],
    }
    selected_invalid = set().union(*reasons.values()) - corrected
    old = set(previous_scope['closureIds'])
    invalidated = selected_invalid & old
    # Preserve the cumulative dependency set and add dependencies of this
    # transition, including reverts or terminology found only in prior wording.
    full_ids = ordered_union(order, latest['closureIds'], transition['closureIds'])
    current_scope = {'closureIds': full_ids, 'closureIdsSha256': ids_hash(full_ids)}
    retired = {i: 'Selected by the preceding cycle only; neither cumulative nor transition dependencies select this ID.'
               for i in previous_scope['closureIds'] if i not in set(full_ids)}
    delta = delta_review(order, previous_scope, current_scope, corrected, invalidated, retired)
    review = set(delta['reviewIds'])
    packets = [{'keyPrefix': key, 'stableIds': [row['id'] for row in members],
                'reviewIds': [row['id'] for row in members if row['id'] in review]}
               for key, members in groups if any(row['id'] in review for row in members)]
    require(set().union(*(set(p['reviewIds']) for p in packets)) == review, 'Incomplete delta packet partition')
    return {
        'locale': 'sw', **current_scope, 'previousScope': previous_ref,
        'baseline': previous['candidateProjection'], 'candidate': projection,
        'validation': validation, 'correctionMap': reconciled['correctionMap'],
        'deltaMap': reconciled['deltaMap'], 'sourceBindings': state['sourceBindings'],
        'cumulativeScope': latest, 'transitionScope': transition,
        'invalidationReasons': reasons, 'delta': delta, 'packets': packets,
        'recipe': reference(Path(__file__)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('projection', type=Path)
    parser.add_argument('validation', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--advance', action='store_true')
    args = parser.parse_args()
    state = load(CONTINUATION)
    require(state['nextPacket'] == {'kind': 'verify-reconciled-candidate'}, 'Candidate verification is inactive')
    scope = prepare(state, reference(args.projection), reference(args.validation))
    raw = data(scope)
    if args.output.exists():
        require(args.output.read_bytes() == raw, 'Delta scope does not reproduce')
    else:
        with args.output.open('xb') as stream:
            stream.write(raw)
    print(f"{len(scope['closureIds'])} closure IDs, {len(scope['delta']['reviewIds'])} delta IDs "
          f"in {len(scope['packets'])} complete packets. "
          f"{len(scope['delta']['newClosureIds'])} entrants and {len(scope['delta']['removedDependencyIds'])} removals.")
    if args.advance:
        closure = state['correctionClosure']
        closure['deltaReview'] = {
            'dependencyScope': reference(args.output), 'candidateProjection': scope['candidate'],
            'validation': scope['validation'], 'correctionMap': scope['correctionMap'],
            'deltaMap': scope['deltaMap'], 'closurePacketReceipts': [],
            'closureReviewedUnits': 0, 'closureFindings': 0,
            'status': 'closure-review-in-progress',
        }
        state['nextPacket'] = dict(scope['packets'][0], kind='correction-delta-review')
        replace_state(state)


if __name__ == '__main__':
    main()
