#!/usr/bin/env python3
"""Verify exact Vietnamese independent review coverage and correction deltas."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_vi_probe import pinned
from frostpunk_assets import parse_lang
from ru_editorial_review_sets import delta_review, ids_hash
from verify_th_independent_review import verify_receipts


def reference(path):
    path = (ROOT / path).resolve()
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def scope_output(scope_ref, scope, filename):
    record = scope['outputs'][filename]
    path = Path(scope_ref['path']).with_name(filename)
    raw = pinned({'path': str(path), 'sha256': record['sha256']})
    assert len(raw) == record['bytes'], path
    return raw


def closure_documents(scope_ref):
    scope = load(pinned(scope_ref))
    assert scope['locale'] == 'vi'
    closure = load(scope_output(scope_ref, scope, 'closure.json'))
    ordered = scope_output(scope_ref, scope, 'closure-ids.txt').decode().splitlines()
    assert ordered == closure['closureIds'] and len(ordered) == len(set(ordered)) == scope['units']['closure']
    assert ids_hash(ordered) == closure['closureIdsSha256'] == scope['closureIdsSha256']
    mandatory = load(scope_output(scope_ref, scope, 'mandatory-regressions.json'))['ids']
    assert mandatory == closure['components']['mandatory-regressions']['ids']
    assert set(mandatory) <= set(ordered) and len(mandatory) == scope['units']['mandatoryRegressions']
    assert ids_hash(mandatory) == scope['mandatoryIdsSha256']
    return scope, closure, set(mandatory)


def native_values(item):
    document = load(pinned(item['native']))
    edits = {row['id']: row['target'] for row in document['edits']}
    assert len(edits) == len(document['edits']) and edits.keys().isdisjoint(document['intentionalUnchanged'])
    return {**edits, **{key: data['value'] for key, data in document['intentionalUnchanged'].items()}}


def changed_between(old, new, order, native_order):
    before, after = (parse_lang(pinned(item['target'])) for item in (old, new))
    assert len(before) == len(after) == len(order) - len(native_order)
    result = []
    for key, a, b in zip(order, before, after):
        assert a['key'] == b['key'] and a['ordinal'] == b['ordinal'] and key == f"english.lang:{a['ordinal']}"
        if a['value'] != b['value']:
            result.append(key)

    left, right = (native_values(item) for item in (old, new))
    assert left.keys() == right.keys() == set(native_order)
    result.extend(i for i in native_order if left[i] != right[i])
    return result


def exact_review_scope(scope_ref, scope, closure, delta_ref):
    if scope['cycle'] == 1:
        if delta_ref is not None:
            raise ValueError('The first independent cycle covers the full closure')
        return closure['closureIds'], None
    if delta_ref is None:
        raise ValueError('A later cycle requires its reproducible correction delta')
    plan = load(pinned(delta_ref))
    assert plan['currentClosure'] == scope_ref
    previous_ref = plan['previousClosure']
    previous, old_closure, _ = closure_documents(previous_ref)
    assert previous['baseline'] == scope['baseline'] and previous['cycle'] + 1 == scope['cycle']
    old_review = load(pinned(plan['previousVerification']))
    assert old_review['locale'] == 'vi' and old_review['closure'] == previous_ref
    assert (old_review['target'], old_review['native']) == (previous['target'], previous['native'])
    assert old_review['currentClosureIdsSha256'] == previous['closureIdsSha256']
    baseline = load(pinned(scope['baseline']))
    source = [load(line)['id'] for line in pinned(baseline['inventory']).splitlines()]
    order = source + baseline['nativeDisplayIds']
    assert len(order) == len(set(order)) == scope['units']['semanticCoverage']
    corrected = changed_between(previous, scope, order, baseline['nativeDisplayIds'])
    invalidations = plan['invalidated']
    assert set(invalidations) <= set(old_closure['closureIds'])
    assert all(item['reason'].strip() and pinned(item['evidence']) for item in invalidations.values())
    exact = delta_review(order, old_closure, closure, corrected, invalidations, plan['retirementReasons'])
    assert plan['reviewIds'] == exact['reviewIds']
    return exact['reviewIds'], exact


def validate(index, verified_reviewer, scope_ref, delta_ref=None):
    scope, closure, mandatory = closure_documents(scope_ref)
    assert index['locale'] == scope['locale'] == 'vi' and index['reviewCycle'] == scope['cycle']
    assert index['reviewer'] == verified_reviewer and verified_reviewer['inheritedHistory'] is False
    assert verified_reviewer['sessionId'].strip() and verified_reviewer['provider'] == 'openai'
    if 'astra' in verified_reviewer['model'].casefold():
        raise ValueError('Astra localization review is prohibited')
    assert index.get('deltaPlan') == delta_ref
    review_ids, delta = exact_review_scope(scope_ref, scope, closure, delta_ref)
    pins = {
        'closureManifestSha256': scope_ref['sha256'],
        'candidateLangSha256': scope['target']['sha256'],
        'candidateNativeSha256': scope['native']['sha256'],
    }
    assert index['scope'] == pins
    values = {f"english.lang:{row['ordinal']}": row['value'] for row in parse_lang(pinned(scope['target']))}
    values.update(native_values(scope))
    assert len(values) == scope['units']['semanticCoverage'] == 23479
    hashes = {identity: sha(value.encode('utf-16le', 'surrogatepass')) for identity, value in values.items()}
    rows = [load(line) for line in scope_output(scope_ref, scope, 'review-rows.jsonl').splitlines()]
    assert [row['id'] for row in rows] == closure['closureIds']
    for row in rows:
        assert values[row['id']] == row['target'] and hashes[row['id']] == row['targetUtf16Sha256']
    selected = set(review_ids)
    receipts = [load(pinned(item)) for item in index['receipts']]
    assert receipts and all(receipt['reviewedIds'] for receipt in receipts)
    assert all(f['id'] in receipt['reviewedIds'] for receipt in receipts for f in receipt['findings'])
    findings = verify_receipts(receipts, selected, selected & mandatory, hashes, pins)
    return {
        'schemaVersion': 1, 'locale': 'vi', 'cycle': scope['cycle'], 'closure': scope_ref,
        'target': scope['target'], 'native': scope['native'], 'reviewer': verified_reviewer,
        'reviewedUnits': len(review_ids), 'reviewIdsSha256': ids_hash(review_ids),
        'currentClosureIdsSha256': scope['closureIdsSha256'],
        'mandatoryRegressionsInCurrentClosure': len(mandatory),
        'mandatoryRegressionsReviewedThisCycle': len(selected & mandatory),
        'findings': findings, 'clean': findings == 0, 'delta': delta,
    }


def main():
    if not __debug__:
        raise RuntimeError('Independent review validation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--verified-reviewer', type=Path, required=True,
                        help='Coordinator receipt of the separately authorized reviewer and actual model')
    parser.add_argument('--closure', type=Path, required=True)
    parser.add_argument('--delta-plan', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if output.exists() or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a new verification receipt under dist/')
    index_ref, reviewer_ref, scope_ref = map(reference, (args.index, args.verified_reviewer, args.closure))
    evidence = load(pinned(reviewer_ref))
    assert evidence['locale'] == 'vi' and evidence['authorizationEvidence'].strip()
    model_verification = load(pinned(evidence['modelVerification']))
    assert model_verification['reviewer'] == evidence['reviewer']
    delta_ref = reference(args.delta_plan) if args.delta_plan else None
    verified = validate(load(pinned(index_ref)), evidence['reviewer'], scope_ref, delta_ref)
    verified.update(reviewIndex=index_ref, reviewerEvidence=reviewer_ref, deltaPlan=delta_ref)
    with output.open('xb') as stream:
        stream.write(encode(verified))
    print(f"{verified['reviewedUnits']} IDs verified, {verified['findings']} findings")


if __name__ == '__main__':
    main()
