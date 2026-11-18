#!/usr/bin/env python3
"""Record independent Vietnamese review packets against a pinned closure or delta."""
import argparse
from pathlib import Path
import re

from build_es419_draft import ROOT, encode, load, sha
from build_vi_probe import pinned
from frostpunk_assets import parse_lang
from verify_th_independent_review import verify_receipts
from verify_vi_independent_review import (
    closure_documents, exact_review_scope, native_values, reference, scope_output, verify_review_batches,
)


def prepare_packets(folder, prior, identity, spec, ordered, mandatory, hashes, rows):
    offset = len(prior['reviewedIds'])
    assert prior['reviewedIds'] == ordered[:offset] and spec['reviewedPackets']
    history = prior.get('reviewerContinuations', [])
    refs = list(prior['receipts'])
    pins = prior['scope']
    old_findings = 0
    if refs:
        reviewers = [prior['reviewer'], *history]
        assert identity['sessionId'] not in {reviewer['sessionId'] for reviewer in reviewers}
        old_ids = set(ordered[:offset])
        old_findings = verify_review_batches(prior, reviewers, old_ids, old_ids & mandatory, hashes, pins)
        assert old_findings == prior['findings']
        history = [*history, identity]
    pending = {}
    packets = []
    start = offset
    for packet in spec['reviewedPackets']:
        end = packet['end']
        assert packet['start'] == offset and offset < end <= len(ordered)
        assert re.fullmatch('[a-z0-9-]+', packet['name']) and packet['context'].strip()
        ids = ordered[offset:end]
        assert all(hashes[i] == rows[i]['targetUtf16Sha256'] for i in ids)
        findings = []
        for item in packet['findings']:
            i = item['id']
            value = item['proposedTarget']
            assert i in ids and isinstance(value, str)
            assert sha(value.encode('utf-16le', 'surrogatepass')) != hashes[i]
            findings.append({**item, 'reviewedTargetUtf16Sha256': hashes[i]})
        assert len(findings) == len({item['id'] for item in findings})
        batch = f"{len(refs) + 1:03}-{packet['name']}"
        receipt = {
            'reviewBatch': batch, 'reviewer': identity, **pins,
            'context': packet['context'], 'reviewedIds': ids,
            'mandatoryRegressionIds': [i for i in ids if i in mandatory],
            'reviewedTargetHashes': {i: hashes[i] for i in ids},
            'findings': findings, 'unresolved': [],
        }
        path = folder / (batch + '.json')
        raw = encode(receipt, errors='backslashreplace')
        assert load(raw) == receipt
        pending[path] = raw
        refs.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw), 'bytes': len(raw)})
        packets.append(receipt)
        offset = end
    reviewed = set(ordered[start:offset])
    count = verify_receipts(packets, reviewed, reviewed & mandatory, hashes, pins)
    final = offset == len(ordered)
    next_row = rows[ordered[offset]] if not final else None
    progress = {
        **prior, 'receipts': refs, 'reviewedIds': ordered[:offset],
        'mandatoryRegressionIds': [i for i in ordered[:offset] if i in mandatory],
        'pendingIds': ordered[offset:], 'findings': old_findings + count, 'reviewerContinuations': history,
        'status': 'coverage-complete-pending-verification' if final else 'in-progress',
        'next': 'Full exact coverage pending coordinator verification' if final else
                f"offset {offset}, {next_row['id']} {next_row.get('key') or 'native'}",
    }
    return pending, progress


def main():
    if not __debug__:
        raise RuntimeError('Review packet recording requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--closure', type=Path, required=True)
    parser.add_argument('--closure-sha256', required=True)
    parser.add_argument('--delta-plan', type=Path)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--model-verification', type=Path, required=True)
    parser.add_argument('--decisions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    folder = args.output.resolve()
    assert folder.is_dir() and folder.is_relative_to(ROOT / 'dist') and folder != ROOT / 'dist'
    scope_ref = reference(args.closure)
    assert scope_ref['sha256'] == args.closure_sha256
    scope, closure, mandatory = closure_documents(scope_ref)
    delta_ref = reference(args.delta_plan) if args.delta_plan else None
    ordered, _ = exact_review_scope(scope_ref, scope, closure, delta_ref)
    mandatory_total = len(set(ordered) & mandatory)
    records = [load(line) for line in scope_output(scope_ref, scope, 'review-rows.jsonl').splitlines()]
    rows = {row['id']: row for row in records}
    assert len(rows) == len(records) and list(rows) == closure['closureIds']
    values = {f"english.lang:{row['ordinal']}": row['value'] for row in parse_lang(pinned(scope['target']))}
    values.update(native_values(scope))
    assert len(values) == scope['units']['semanticCoverage'] == 23479
    hashes = {i: sha(value.encode('utf-16le', 'surrogatepass')) for i, value in values.items()}

    identity = load(pinned(reference(args.model_verification)))['reviewer']
    assert identity['sessionId'].strip()
    assert (identity['provider'], identity['model'], identity['reasoningEffort'], identity['inheritedHistory']) == (
        'openai', 'gpt-6.2-sol', 'medium', False)
    spec = load(pinned(reference(args.decisions)))
    pins = {
        'closureManifestSha256': scope_ref['sha256'],
        'candidateLangSha256': scope['target']['sha256'],
        'candidateNativeSha256': scope['native']['sha256'],
    }
    if args.previous:
        prior_ref = reference(args.previous)
        assert spec['previousSha256'] == prior_ref['sha256']
        prior = load(pinned(prior_ref))
        assert prior['locale'] == 'vi' and prior['reviewCycle'] == scope['cycle']
        assert prior['scope'] == pins and prior.get('deltaPlan') == delta_ref
        prefix = len(prior['reviewedIds'])
        assert prior['pendingIds'] == ordered[prefix:] and prior['totalUnits'] == len(ordered)
        assert prior['totalMandatoryRegressions'] == mandatory_total
        fields = ('provider', 'model', 'reasoningEffort', 'inheritedHistory')
        assert all(prior['reviewer'][key] == identity[key] for key in fields)
    else:
        assert spec['previousSha256'] is None and not list(folder.glob('progress-*.json'))
        assert spec['closureManifestSha256'] == scope_ref['sha256']
        assert spec.get('deltaPlan') == delta_ref
        prior = {
            'locale': 'vi', 'reviewCycle': scope['cycle'], 'reviewer': identity, 'scope': pins,
            'deltaPlan': delta_ref, 'receipts': [], 'reviewedIds': [], 'findings': 0,
            'totalUnits': len(ordered), 'totalMandatoryRegressions': mandatory_total,
        }
    pending, progress = prepare_packets(folder, prior, identity, spec, ordered, mandatory, hashes, rows)
    result = folder / f"progress-{len(progress['receipts']):03}.json"
    assert not result.exists() and all(not path.exists() for path in pending)
    for path, raw in pending.items():
        with path.open('xb') as stream:
            stream.write(raw)
    selected = set(progress['reviewedIds'])
    reviewers = [progress['reviewer'], *progress['reviewerContinuations']]
    assert verify_review_batches(progress, reviewers, selected, selected & mandatory, hashes, pins) == progress['findings']
    with result.open('xb') as stream:
        stream.write(encode(progress, errors='backslashreplace'))
    print(result.name, 'offset', len(selected), 'findings', progress['findings'])


if __name__ == '__main__':
    main()
