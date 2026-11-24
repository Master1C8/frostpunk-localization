#!/usr/bin/env python3
"""Read and record explicit Persian correction decisions against frozen evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from frostpunk_subtitles import TRACKS, frame
from prepare_cs_semantic_baseline import fingerprint
from record_fa_semantic_packets import AUDIT, CHECKPOINT, digest, pinned
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target


def reference(path):
    return {'path': str(path), 'sha256': digest(path.read_bytes())}


def read_ref(ref):
    return pinned(Path(ref['path']), ref['sha256'])


def validate_decision_target(row, target):
    previous = row['target']
    assert target.strip() and target.count('\n') == previous.count('\n'), row['id']
    assert target[len(target.rstrip()):] == previous[len(previous.rstrip()):], row['id']
    if row['ordinal'] is not None:
        original = {'ordinal': row['ordinal'], 'key': row['key'], 'value': row['source']}
        validate_target([original], [dict(original, value=target)])
    if row['ordinal'] in TRACKS:
        assert frame(target) == frame(row['source']), row['id']


def review_state():
    fa = json.loads(CHECKPOINT.read_bytes())['locales']['fa']
    coverage_ref = fa['editorial']['semantic']['coverageVerification']
    coverage = json.loads(read_ref(coverage_ref))
    baseline_ref = coverage['baseline']
    assert baseline_ref == fa['editorial']['preflight']
    baseline = json.loads(read_ref(baseline_ref))
    corpus_path = Path(baseline_ref['path']).parent / 'paired-corpus.jsonl'
    corpus = [json.loads(line) for line in pinned(
        corpus_path, baseline['outputs'][corpus_path.name]).splitlines()]
    by_id = {row['id']: row for row in corpus}
    assert len(by_id) == len(corpus) == baseline['sourceUnits']
    assert ids_hash(list(by_id)) == coverage['orderedReviewedIdsSha256']
    proposals = {}
    for ref in coverage['receipts']:
        for proposal in json.loads(read_ref(ref))['findings']:
            identity = proposal['id']
            assert identity in by_id and identity not in proposals
            proposals[identity] = (proposal, ref)
    assert len(proposals) == coverage['proposedCorrections']
    assert ids_hash([i for i in by_id if i in proposals]) == coverage['orderedProposedIdsSha256']

    binding = {'schemaVersion': 1, 'baseline': baseline_ref, 'coverage': coverage_ref,
               'model': coverage['model']}
    decided = {}
    paths = sorted(AUDIT.glob('adjudication-context-*.json'))
    assert paths == [AUDIT / f'adjudication-context-{i:03}.json' for i in range(1, len(paths) + 1)]
    for path in paths:
        doc = json.loads(path.read_bytes())
        assert {k: doc[k] for k in binding} == binding
        for decision in doc['decisions']:
            identity = decision['id']
            assert identity not in decided and identity in proposals
            row = by_id[identity]
            proposal, ref = proposals[identity]
            mode = decision['decision']
            assert mode in {'accept', 'revise', 'reject'}
            expected = row['target'] if mode == 'reject' else proposal['correction']
            assert (decision['target'] == expected) == (mode != 'revise')
            assert (decision['target'] == row['target']) == (mode == 'reject')
            assert decision['sourceUtf16Sha256'] == row['sourceUtf16Sha256']
            assert decision['reviewedTargetUtf16Sha256'] == row['targetUtf16Sha256']
            assert decision['proposalUtf16Sha256'] == fingerprint(proposal['correction'])
            assert decision['proposalReceipt'] == ref
            assert decision['reason'].strip() and set(decision['relatedIds']) <= by_id.keys()
            validate_decision_target(row, decision['target'])
            decided[identity] = decision
    return binding, by_id, proposals, decided, paths


def record(binding, by_id, proposals, decided, paths, selections):
    decisions = {}
    for item in selections:
        identity = item['id']
        assert identity not in decided and identity not in decisions
        row = by_id[identity]
        proposal, ref = proposals[identity]
        mode = item['decision']
        assert mode in {'accept', 'revise', 'reject'} and item['reason'].strip()
        if mode == 'accept':
            target = proposal['correction']
        elif mode == 'reject':
            target = row['target']
        else:
            target = item['target']
            assert target not in (row['target'], proposal['correction'])
        related = item['relatedIds']
        assert identity not in related and len(related) == len(set(related))
        assert set(related) <= by_id.keys()
        validate_decision_target(row, target)
        decisions[identity] = {
            'id': identity, 'decision': mode, 'sourceUtf16Sha256': row['sourceUtf16Sha256'],
            'reviewedTargetUtf16Sha256': row['targetUtf16Sha256'],
            'proposalUtf16Sha256': fingerprint(proposal['correction']), 'proposalReceipt': ref,
            'target': target, 'reason': item['reason'], 'relatedIds': related,
        }
    assert decisions
    path = AUDIT / f'adjudication-context-{len(paths) + 1:03}.json'
    output = dict(binding, decisions=[decisions[i] for i in by_id if i in decisions])
    with path.open('x', encoding='utf-8') as file:
        file.write(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    decided.update(decisions)
    print(json.dumps({'proposals': len(proposals), 'decided': len(decided),
                      'decisionsByType': Counter(r['decision'] for r in decided.values()),
                      'latestReceipt': reference(path)}, indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the adjudication recorder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', action='store_true', help='Read explicit decisions from stdin.')
    parser.add_argument('--limit', type=int, default=25, help='Count of undecided rows to show.')
    args = parser.parse_args()
    binding, by_id, proposals, decided, paths = review_state()
    if args.record:
        record(binding, by_id, proposals, decided, paths, json.load(sys.stdin))
    else:
        pending = [i for i in by_id if i in proposals and i not in decided]
        for identity in pending[:args.limit]:
            row = by_id[identity]
            proposal, _ = proposals[identity]
            if identity == 'english.lang:330':
                from difflib import unified_diff
                old = row['target'].splitlines()
                new = proposal['correction'].splitlines()
                print(identity, row['key'], '\n'.join(unified_diff(old, new, n=1)))
            else:
                fields = (identity, row['key'], row['source'], row['target'], proposal['correction'])
                print(json.dumps(fields, ensure_ascii=True))
            print(proposal['objectiveReason'])
