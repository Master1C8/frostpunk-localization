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


def correction_delta(scope_ref, scope, closure, plan, *, prepare=False):
    assert plan['currentClosure'] == scope_ref
    previous_ref = plan['previousClosure']
    corrections = load(pinned(scope['corrections']))
    assert corrections['previousClosure'] == previous_ref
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
    assert corrected == closure['changedIds']
    invalidations = plan['invalidated']
    if 'invalidationsInput' in plan:
        assert load(pinned(plan['invalidationsInput'])) == invalidations
    assert set(invalidations) <= set(old_closure['closureIds'])
    assert all(item['reason'].strip() and pinned(item['evidence']) for item in invalidations.values())
    retired = plan.get('retirementReasons', {})
    if prepare:
        current = set(closure['closureIds'])
        removed = set(old_closure['closureIds']) - current
        memberships = {identity: [] for identity in removed}
        for name, component in old_closure['components'].items():
            for identity in removed.intersection(component['ids']):
                memberships[identity].append(name)
        assert not removed.intersection(set(corrected) | set(invalidations))
        assert all(memberships.values())
        retired = {
            identity: 'Unchanged value outside the recomputed dependency closure. Previous components: '
            + ', '.join(memberships[identity]) + '.'
            for identity in order if identity in removed
        }
    return delta_review(order, old_closure, closure, corrected, invalidations, retired)


def exact_review_scope(scope_ref, scope, closure, delta_ref):
    if scope['cycle'] == 1:
        if delta_ref is not None:
            raise ValueError('The first independent cycle covers the full closure')
        return closure['closureIds'], None
    if delta_ref is None:
        raise ValueError('A later cycle requires its reproducible correction delta')
    plan = load(pinned(delta_ref))
    exact = correction_delta(scope_ref, scope, closure, plan)
    assert plan['reviewIds'] == exact['reviewIds']
    return exact['reviewIds'], exact


def verify_review_batches(index, reviewers, selected, mandatory, hashes, pins):
    primary, *continuations = reviewers
    if index.get('reviewerContinuations', []) != continuations:
        raise ValueError('Independent reviewer continuations differ from verified sessions')
    by_session = {reviewer['sessionId']: slot for slot, reviewer in enumerate(reviewers)}
    if len(by_session) != len(reviewers) or '' in by_session:
        raise ValueError('Missing or repeated independent reviewer session')

    receipts = []
    last_slot = -1
    for item in index['receipts']:
        raw = pinned(item)
        if len(raw) != item['bytes']:
            raise ValueError('Independent review receipt size differs')
        receipt = load(raw)
        ids = receipt['reviewedIds']
        identity = receipt.get('reviewer', primary)
        slot = by_session.get(identity['sessionId'])
        if slot is None or identity != reviewers[slot] or slot not in (last_slot, last_slot + 1):
            raise ValueError('Unexpected reviewer assignment or continuation order')
        last_slot = slot
        if not ids or any(key not in selected for key in ids):
            raise ValueError('Empty or out-of-scope independent review batch')
        if receipt['reviewedTargetHashes'] != {key: hashes[key] for key in ids}:
            raise ValueError('Independent review batch target hashes differ')
        if receipt['unresolved'] != []:
            raise ValueError('Independent review batch has unresolved items')
        if any(finding['id'] not in ids for finding in receipt['findings']):
            raise ValueError('Independent finding does not belong to its review batch')
        receipts.append(receipt)
    if last_slot != len(reviewers) - 1:
        raise ValueError('Verified reviewer assignment is missing its receipts')
    return verify_receipts(receipts, selected, mandatory, hashes, pins)


def validate(index, verified_reviewer, scope_ref, delta_ref=None, *, continuations=()):
    scope, closure, mandatory = closure_documents(scope_ref)
    assert index['locale'] == scope['locale'] == 'vi' and index['reviewCycle'] == scope['cycle']
    assert index['reviewer'] == verified_reviewer and verified_reviewer['inheritedHistory'] is False
    assert verified_reviewer['sessionId'].strip() and verified_reviewer['provider'] == 'openai'
    if 'astra' in verified_reviewer['model'].casefold():
        raise ValueError('Astra localization review is prohibited')
    model_fields = ('provider', 'model', 'reasoningEffort', 'inheritedHistory')
    for reviewer in continuations:
        if any(reviewer[key] != verified_reviewer[key] for key in model_fields):
            raise ValueError('Reviewer continuation changes the verified model or context policy')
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
    findings = verify_review_batches(
        index, [verified_reviewer, *continuations], selected, selected & mandatory, hashes, pins)
    return {
        'schemaVersion': 1, 'locale': 'vi', 'cycle': scope['cycle'], 'closure': scope_ref,
        'target': scope['target'], 'native': scope['native'], 'reviewer': verified_reviewer,
        'reviewerContinuations': list(continuations),
        'reviewedUnits': len(review_ids), 'reviewIdsSha256': ids_hash(review_ids),
        'currentClosureIdsSha256': scope['closureIdsSha256'],
        'mandatoryRegressionsInCurrentClosure': len(mandatory),
        'mandatoryRegressionsReviewedThisCycle': len(selected & mandatory),
        'findings': findings, 'clean': findings == 0, 'delta': delta,
    }


def load_verified_reviewer(evidence, scope_ref):
    if (evidence['locale'] != 'vi' or evidence['closure'] != scope_ref
            or not evidence['authorizationEvidence'].strip()):
        raise ValueError('Independent reviewer authorization is missing or bound to a different closure')
    model_verification = load(pinned(evidence['modelVerification']))
    if model_verification['reviewer'] != evidence['reviewer']:
        raise ValueError('Independent reviewer model evidence differs')
    return evidence['reviewer']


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
    reviewer = load_verified_reviewer(evidence, scope_ref)
    continuations = [load_verified_reviewer(load(pinned(item)), scope_ref)
                     for item in evidence.get('continuations', [])]
    delta_ref = reference(args.delta_plan) if args.delta_plan else None
    verified = validate(load(pinned(index_ref)), reviewer, scope_ref, delta_ref, continuations=continuations)
    verified.update(reviewIndex=index_ref, reviewerEvidence=reviewer_ref, deltaPlan=delta_ref)
    with output.open('xb') as stream:
        stream.write(encode(verified))
    print(f"{verified['reviewedUnits']} IDs verified, {verified['findings']} findings")


if __name__ == '__main__':
    main()
