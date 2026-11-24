#!/usr/bin/env python3
"""Record explicit Hindi correction decisions against verified semantic receipts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from build_es419_draft import sha
from frostpunk_credits import DEFAULT_CONTRACT, validate_credits
from frostpunk_subtitles import TRACKS, frame
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target
from verify_hi_semantic_coverage import AUDIT, CHECKPOINT, ROOT, read_pinned


def reference(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def utf16_hash(value):
    return sha(value.encode('utf-16-le', 'surrogatepass'))


def review_inputs():
    editorial = json.loads(CHECKPOINT.read_bytes())['locales']['hi']['editorial']
    coverage_ref = editorial['semantic']['coverageVerification']
    coverage = json.loads(read_pinned(coverage_ref))
    baseline = editorial['preflight']
    assert baseline == coverage['baseline']
    manifest = json.loads(read_pinned(baseline))
    assert manifest['model'] == coverage['model']
    path = Path(baseline['path']).parent / 'paired-corpus.jsonl'
    corpus = [json.loads(line) for line in read_pinned({
        'path': path, 'sha256': manifest['outputs'][path.name],
    }).splitlines()]
    rows = {row['id']: row for row in corpus}
    assert len(rows) == len(corpus) == manifest['sourceUnits']
    assert ids_hash(rows) == coverage['orderedReviewedIdsSha256']
    proposals = {}
    for ref in coverage['receipts']:
        for finding in json.loads(read_pinned(ref))['findings']:
            identity = finding['id']
            assert identity in rows and identity not in proposals
            proposals[identity] = (finding, ref)
    assert len(proposals) == coverage['proposedCorrections']
    assert ids_hash([identity for identity in rows if identity in proposals]) == coverage['orderedProposedIdsSha256']
    return {'baseline': baseline, 'coverage': coverage_ref, 'model': coverage['model']}, rows, proposals


def build_decision(selection, rows, proposals):
    identity = selection['id']
    row = rows[identity]
    proposal, ref = proposals[identity]
    mode = selection['decision']
    original, suggested = row['target'], proposal['correction']
    assert mode in ('accept', 'reject', 'revise')
    if mode == 'revise':
        target = selection['target']
        assert target not in (original, suggested)
    else:
        target = suggested if mode == 'accept' else original
    reason = selection['reason']
    related = selection['relatedIds']
    assert reason.strip() and identity not in related and len(related) == len(set(related))
    assert set(related) <= rows.keys()
    assert target.strip() and target.count('\n') == original.count('\n')
    assert target[len(target.rstrip()):] == original[len(original.rstrip()):]
    if row['ordinal'] is not None:
        source = {'ordinal': row['ordinal'], 'key': row['key'], 'value': row['source']}
        validate_target([source], [dict(source, value=target)])
    if row['ordinal'] in TRACKS:
        assert frame(target) == frame(row['source'])
    if identity == 'english.lang:330':
        validate_credits(row['source'], target, json.loads(DEFAULT_CONTRACT.read_bytes()))
    return {
        'id': identity, 'decision': mode, 'reason': reason, 'relatedIds': related,
        'sourceUtf16Sha256': row['sourceUtf16Sha256'],
        'reviewedTargetUtf16Sha256': row['targetUtf16Sha256'],
        'proposalUtf16Sha256': utf16_hash(suggested), 'proposalReceipt': ref, 'target': target,
    }


def read_decisions(binding, rows, proposals):
    paths = sorted(AUDIT.glob('adjudication-context-*.json'))
    assert paths == [AUDIT / f'adjudication-context-{i:03}.json' for i in range(1, len(paths) + 1)]
    decisions = {}
    for path in paths:
        receipt = json.loads(path.read_bytes())
        assert {key: receipt[key] for key in binding} == binding
        for decision in receipt['decisions']:
            identity = decision['id']
            assert identity not in decisions
            assert decision == build_decision(decision, rows, proposals)
            decisions[identity] = decision
    return decisions, paths


def record(selections):
    binding, rows, proposals = review_inputs()
    decided, paths = read_decisions(binding, rows, proposals)
    decisions = {}
    for selection in selections:
        identity = selection['id']
        assert identity not in decided and identity not in decisions
        decisions[identity] = build_decision(selection, rows, proposals)
    assert decisions
    path = AUDIT / f'adjudication-context-{len(paths) + 1:03}.json'
    receipt = dict(binding, decisions=[decisions[identity] for identity in rows if identity in decisions])
    with path.open('x', encoding='utf-8') as file:
        file.write(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    decided.update(decisions)
    return {'proposals': len(proposals), 'decided': len(decided),
            'decisionCounts': dict(Counter(row['decision'] for row in decided.values())),
            'latestReceipt': reference(path)}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the Hindi adjudication recorder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', action='store_true', help='Read explicit decisions from stdin.')
    parser.add_argument('--limit', type=int, default=25, help='Maximum pending proposals to list.')
    args = parser.parse_args()
    if args.record:
        print(json.dumps(record(json.load(sys.stdin)), indent=2))
    else:
        binding, rows, proposals = review_inputs()
        decisions, _ = read_decisions(binding, rows, proposals)
        pending = [identity for identity in rows if identity in proposals and identity not in decisions]
        for identity in pending[:args.limit]:
            row = rows[identity]
            print(json.dumps({**row, 'proposal': proposals[identity][0]}, ensure_ascii=True))
