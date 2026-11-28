"""Seal reviewed whole packets of the pinned Swahili correction closure."""
import argparse
import json
from pathlib import Path

from continue_correction_delta import active_delta
from correction_scope import data, reference, replace_state
from prepare_corrections import pinned
from review_semantics import CONTINUATION
from verify_text import LOCALE, digest, load, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('observations', type=Path)
    parser.add_argument('--delta', action='store_true')
    args = parser.parse_args()
    state = load(CONTINUATION)
    closure = state['correctionClosure']
    kind = 'correction-closure-review'
    receipt_dir = LOCALE / 'semantic-review/correction-closure'
    if args.delta:
        closure = active_delta(closure)
        kind = 'correction-delta-review'
        receipt_dir = LOCALE / closure.get('receiptDirectory', 'semantic-review/correction-delta-01')
    require(closure['status'] == 'closure-review-in-progress', 'Correction closure review is inactive')
    scope_ref = closure['dependencyScope']
    scope = json.loads(pinned(scope_ref))
    require(scope['candidate'] == closure['candidateProjection'] and
            scope['validation'] == closure['validation'] and
            scope['correctionMap'] == closure['correctionMap'],
            'Reviewed scope does not bind the active candidate')
    candidate = {row['id']: row for row in map(
        json.loads, pinned(scope['candidate']).splitlines())}
    before = {row['id']: row for row in map(
        json.loads, pinned(scope['baseline']).splitlines())}
    observations = load(args.observations)
    require(isinstance(observations, list) and observations, 'No human-reviewed packets supplied')
    receipt_dir.mkdir(exist_ok=True)
    for observation in observations:
        chain = closure['closurePacketReceipts']
        index = len(chain)
        packet = scope['packets'][index]
        key = packet['keyPrefix']
        ids = packet['stableIds']
        selected = packet.get('reviewIds', ids)
        require(dict(packet, kind=kind) == state['nextPacket']
                and observation['keyPrefix'] == key and observation['stableIds'] == ids,
                f'Expected complete closure packet {key}')
        require(observation['reviewNotes'].strip(), f'Missing review observations for {key}')
        findings = observation.get('findings', {})
        require(findings.keys() <= set(ids), f'Findings outside closure packet {key}')
        for identity, finding in findings.items():
            require(not candidate[identity].get('wholeValueLocked')
                    and finding['reason'].strip() and finding['replacement'] != candidate[identity]['target']
                    and finding['currentTargetSha256'] == digest(candidate[identity]['target'].encode()),
                    f'Finding is unbound or unchanged at {identity}')
        receipt = {
            'locale': 'sw', **packet, 'dependencyScope': scope_ref, 'candidate': scope['candidate'],
            'previousReceipt': chain[-1] if chain else None,
            'pairsSha256': digest(data([[before[i], candidate[i]] for i in ids])),
            'reviewNotes': observation['reviewNotes'], 'findings': findings,
        }
        path = receipt_dir / f'{index + 1:04}.json'
        raw = data(receipt)
        if path.exists():
            require(path.read_bytes() == raw, f'Interrupted receipt differs at {path}')
        else:
            with path.open('xb') as stream:
                stream.write(raw)
        chain.append(reference(path))
        closure['closureReviewedUnits'] += len(selected)
        closure['closureFindings'] = closure.get('closureFindings', 0) + len(findings)
        if len(chain) == len(scope['packets']):
            expected = scope['delta']['reviewIds'] if args.delta else scope['closureIds']
            require(closure['closureReviewedUnits'] == len(expected), 'Closure coverage differs')
            closure['status'] = 'closure-reviewed'
            state['nextPacket'] = {'kind': 'reconcile-correction-closure-findings'
                                   if closure['closureFindings'] else 'rebuild-and-verify-final-logical-text'}
        else:
            state['nextPacket'] = dict(scope['packets'][index + 1], kind=kind)
        replace_state(state)
    print(f"{len(closure['closurePacketReceipts'])} packets, {closure['closureReviewedUnits']} units, "
          f"{closure.get('closureFindings', 0)} findings")


if __name__ == '__main__':
    main()
