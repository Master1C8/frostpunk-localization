#!/usr/bin/env python3
"""Check first-cycle Thai review receipts against the pinned closure and corpus."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, load
from build_th_probe import pinned
from ru_editorial_review_sets import ids_hash


def checked_ids(values, expected, label):
    if len(values) != len(set(values)) or set(values) != expected:
        raise ValueError(f'{label}: missing, extra, or duplicate IDs')


def verify_receipts(receipts, closure, mandatory, target_hashes, expected_pins):
    seen, mandatory_seen, batches = set(), set(), set()
    findings = 0
    for receipt in receipts:
        if any(receipt.get(key) != value for key, value in expected_pins.items()):
            raise ValueError('Independent receipt is bound to a different closure or target')
        batch = receipt['reviewBatch']
        if batch in batches:
            raise ValueError(f'Duplicate independent batch: {batch}')
        batches.add(batch)
        ids = receipt['reviewedIds']
        selected = set(ids)
        if len(ids) != len(selected) or selected & seen or selected - closure:
            raise ValueError(f'{batch}: duplicated, overlapping, or out-of-scope IDs')
        checked_ids(receipt['mandatoryRegressionIds'], selected & mandatory, f'{batch} regressions')
        for finding in receipt['findings']:
            identity = finding['id']
            if identity not in closure or finding['reviewedTargetUtf16Sha256'] != target_hashes[identity]:
                raise ValueError(f'{batch}: finding does not match the reviewed target for {identity}')
            if not finding['reason'].strip() or set(finding.get('dependencyIds', ())) - target_hashes.keys():
                raise ValueError(f'{batch}: missing rationale or unknown dependency for {identity}')
        findings += len(receipt['findings'])
        seen.update(selected)
        mandatory_seen.update(receipt['mandatoryRegressionIds'])
    checked_ids(list(seen), closure, 'Complete independent closure')
    checked_ids(list(mandatory_seen), mandatory, 'Complete mandatory regressions')
    return findings


def read_receipts(index):
    for ref in index['receipts']:
        path = (ROOT / ref['path']).resolve()
        if not path.is_relative_to(ROOT / 'dist'):
            raise ValueError(f'Expected local review evidence under dist/: {path}')
        raw = pinned(ref)
        if len(raw) != ref['bytes']:
            raise ValueError(f'Review receipt size differs: {path}')
        yield load(raw)


def main():
    if not __debug__:
        raise RuntimeError('Receipt verification requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review_index', type=Path)
    parser.add_argument('--verified-session', required=True,
                        help='Reviewer session ID established separately from actual launch and model evidence')
    args = parser.parse_args()
    review = load((ROOT / args.review_index).read_bytes())
    checkpoint = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']['th']['editorial']
    scope_ref = checkpoint['independentClosure']['manifest']
    scope = load(pinned(scope_ref))
    assert review['locale'] == scope['locale'] == 'th' and review['reviewCycle'] == scope['cycle'] == 1
    reviewer = review['reviewer']
    expected = scope['reviewerModel']
    assert reviewer['sessionId'] == args.verified_session
    assert (reviewer['provider'], reviewer['model'], reviewer['reasoningEffort'], reviewer['inheritedHistory']) == (
        expected['provider'], expected['name'], expected['reasoning'], False)
    expected_pins = {'closureManifestSha256': scope_ref['sha256'], 'candidateLangSha256': scope['target']['sha256']}
    assert all(review['scope'].get(key) == value for key, value in expected_pins.items())
    pinned(scope['target'])
    outputs = {Path(ref['path']).name: ref for ref in scope['outputs']}
    closure = pinned(outputs['closure-ids.txt']).decode().splitlines()
    plan = load(pinned(outputs['closure.json']))
    assert closure == plan['closureIds'] and ids_hash(closure) == scope['closureIdsSha256']
    assert len(closure) == len(set(closure)) == scope['closureUnits']
    mandatory = set(plan['components']['mandatory-regressions']['ids'])
    assert len(mandatory) == scope['mandatoryRegressionUnits'] and mandatory <= set(closure)

    corpus = load(pinned(scope['corrected']))
    assert corpus['target'] == scope['target']
    path = Path(scope['corrected']['path']).with_name('paired-corpus.jsonl')
    rows = pinned(dict(corpus['outputs'][path.name], path=str(path)))
    target_hashes = {row['id']: row['targetUtf16Sha256'] for row in map(load, rows.splitlines())}
    assert len(target_hashes) == corpus['records'] and set(closure) <= target_hashes.keys()
    count = verify_receipts(read_receipts(review), set(closure), mandatory, target_hashes, expected_pins)
    print(f'{len(closure)} bound independent IDs, {len(mandatory)} mandatory regressions, {count} findings')


if __name__ == '__main__':
    main()
