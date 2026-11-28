"""Verify and reconcile sealed Swahili correction deltas."""
import argparse
import json
from pathlib import Path

from correction_scope import CONTINUATION, data, reference, replace_state
from prepare_correction_delta import corpus, prepare
from prepare_corrections import pinned
from verify_text import LOCALE, digest, load, require


def active_delta(root):
    history = root.get('subsequentDeltas', [])
    return history[-1] if history else root['deltaReview']


def verified_reviews(cycle):
    scope_ref = cycle['dependencyScope']
    scope = json.loads(pinned(scope_ref))
    for actual, expected in (('candidateProjection', 'candidate'), ('validation', 'validation'),
                             ('correctionMap', 'correctionMap'), ('deltaMap', 'deltaMap')):
        require(cycle[actual] == scope[expected], f'Delta scope binding differs for {actual}')
    require(cycle['status'] == 'closure-reviewed', 'Delta review is incomplete')
    before, candidate = ({row['id']: row for row in corpus(scope[key])}
                         for key in ('baseline', 'candidate'))
    require(list(before) == list(candidate), 'Delta corpus identities differ')
    refs = cycle['closurePacketReceipts']
    require(len(refs) == len(scope['packets']), 'Delta review packet count differs')
    covered, findings, previous = [], {}, None
    for ref, packet in zip(refs, scope['packets']):
        receipt = json.loads(pinned(ref))
        ids = packet['stableIds']
        require(receipt['dependencyScope'] == scope_ref and receipt['candidate'] == scope['candidate']
                and receipt['locale'] == 'sw' and receipt['previousReceipt'] == previous
                and all(receipt[field] == packet[field] for field in ('keyPrefix', 'stableIds', 'reviewIds'))
                and receipt['pairsSha256'] == digest(data([[before[i], candidate[i]] for i in ids]))
                and receipt['reviewNotes'].strip(), f"Delta receipt differs at {ref['path']}")
        covered.extend(packet['reviewIds'])
        for identity, finding in receipt['findings'].items():
            require(identity in ids and identity not in findings and identity.startswith('english.lang:')
                    and not candidate[identity]['wholeValueLocked']
                    and finding['reason'].strip() and finding['replacement'] != candidate[identity]['target']
                    and finding['currentTargetSha256'] == digest(candidate[identity]['target'].encode()),
                    f'Unbound delta finding at {identity}')
            findings[identity] = {**finding, 'receipt': ref}
        previous = ref
    expected = scope['delta']['reviewIds']
    require(len(covered) == len(set(covered)) == len(expected) == cycle['closureReviewedUnits']
            and set(covered) == set(expected) and len(findings) == cycle['closureFindings'],
            'Sealed delta coverage differs')
    annotated = set()
    for ref in cycle.get('reviewNoteAddenda', []):
        addendum = json.loads(pinned(ref))
        require(addendum['locale'] == 'sw' and addendum['dependencyScope'] == scope_ref
                and addendum['reason'].strip(), 'Review addendum scope differs')
        for entry in addendum['entries']:
            index = entry['packet'] - 1
            require(0 <= index < len(refs) and index not in annotated
                    and entry['originalReceipt'] == refs[index], 'Review addendum receipt differs')
            receipt = json.loads(pinned(refs[index]))
            require(all(entry[key] == receipt[key] for key in ('keyPrefix', 'stableIds', 'pairsSha256'))
                    and entry['reviewNotes'].strip(), 'Review addendum packet evidence differs')
            annotated.add(index)
    return candidate, findings


def write_replay(path, payload):
    raw = data(payload)
    if path.exists():
        require(path.read_bytes() == raw, f'Replay output differs at {path}')
    else:
        with path.open('xb') as stream:
            stream.write(raw)
    return reference(path)


def reconcile(state, cycle, adjudications_path, output_dir):
    candidate, findings = verified_reviews(cycle)
    adjudications = load(adjudications_path)
    require(adjudications.keys() <= findings.keys(), 'Adjudication without a recorded finding')
    for identity, decision in adjudications.items():
        require(decision['receipt'] == findings[identity]['receipt'] and decision['reason'].strip()
                and set(decision) <= {'receipt', 'reason', 'replacement', 'intentionalUnchanged'},
                f'Unbound adjudication at {identity}')
        findings[identity].update(decision)

    baseline = {row['id']: row for row in corpus(state['semanticAudit']['baselineProjection'])}
    require(list(candidate) == list(baseline), 'Delta and accepted draft identities differ')
    cumulative = json.loads(pinned(cycle['correctionMap']))
    delta = {}
    for identity, current in candidate.items():
        base_target = baseline[identity]['target']
        existing = cumulative.get(identity)
        require(current['target'] == (existing['replacement'] if existing else base_target)
                and (existing is None or existing['baselineTargetSha256'] == digest(base_target.encode())),
                f'Existing corrections do not reproduce the candidate at {identity}')
        if identity not in findings:
            continue
        finding = findings[identity]
        replacement = finding['replacement']
        if replacement == current['target']:
            require(identity in adjudications, f'Ineffective edit at {identity}')
            continue
        require(bool(finding.get('intentionalUnchanged')) == (replacement == current['source']),
                f'Source-equal disposition differs at {identity}')
        change = {key: value for key, value in finding.items() if key != 'currentTargetSha256'}
        delta[identity] = {**change, 'baselineTargetSha256': finding['currentTargetSha256']}
        if replacement == base_target:
            cumulative.pop(identity, None)
        else:
            cumulative[identity] = {**change, 'baselineTargetSha256': digest(base_target.encode())}
    require(cumulative.keys() <= candidate.keys(), 'Unknown IDs in cumulative correction map')

    cycle['reconciliation'] = {
        'deltaMap': write_replay(output_dir / 'review-delta-map.json', delta),
        'correctionMap': write_replay(output_dir / 'review-cumulative-map.json',
                                      {i: cumulative[i] for i in candidate if i in cumulative}),
        'findings': write_replay(output_dir / 'review-reconciled-findings.json', findings),
        'recipe': reference(Path(__file__)),
        'adjudications': reference(adjudications_path),
        'findingsCount': len(findings), 'deltaCount': len(delta), 'cumulativeCount': len(cumulative),
    }
    state['nextPacket'] = {'kind': 'verify-reconciled-candidate'}
    replace_state(state)
    print(f'{len(findings)} findings, {len(delta)} new edits, {len(cumulative)} cumulative edits.')


def advance(state, root, cycle, output_dir):
    projection = reference(output_dir / 'text.jsonl')
    validation = reference(output_dir / 'proof.json')
    scope = prepare({**state, 'correctionClosure': cycle}, projection, validation)
    scope_ref = write_replay(output_dir / 'delta-scope.json', scope)
    packets = scope['packets']
    history = root.setdefault('subsequentDeltas', [])
    sequence = len(history) + 2
    stage = {
        'dependencyScope': scope_ref, 'candidateProjection': projection,
        'validation': validation, 'correctionMap': scope['correctionMap'],
        'deltaMap': scope['deltaMap'], 'closurePacketReceipts': [],
        'closureReviewedUnits': 0, 'closureFindings': 0,
        'receiptDirectory': f'semantic-review/correction-delta-{sequence:02}',
        'status': 'closure-review-in-progress' if packets else 'closure-reviewed',
    }
    history.append(stage)
    state['nextPacket'] = (dict(packets[0], kind='correction-delta-review') if packets
                           else {'kind': 'rebuild-and-verify-final-logical-text'})
    replace_state(state)
    print(f"{len(scope['delta']['reviewIds'])} review IDs in {len(packets)} complete packets, "
          f"{len(scope['closureIds'])} total dependency IDs.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('reconcile')
    command.add_argument('output_dir', type=Path)
    command.add_argument('adjudications', type=Path)
    command = commands.add_parser('advance')
    command.add_argument('output_dir', type=Path)
    args = parser.parse_args()
    state = load(CONTINUATION)
    require(state['locale'] == 'sw' and state['phase'] == 'semantic-correction-closure',
            'Swahili semantic correction phase is inactive')
    root = state['correctionClosure']
    cycle = active_delta(root)
    if args.command == 'reconcile':
        require(state['nextPacket'] == {'kind': 'reconcile-correction-closure-findings'},
                'Delta reconciliation is inactive')
        reconcile(state, cycle, args.adjudications, args.output_dir)
    else:
        require(state['nextPacket'] == {'kind': 'verify-reconciled-candidate'},
                'Delta candidate verification is inactive')
        advance(state, root, cycle, args.output_dir)


if __name__ == '__main__':
    main()
