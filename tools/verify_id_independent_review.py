#!/usr/bin/env python3
"""Verify the first Indonesian independent review against its exact closure."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_id_vn_package import REVIEWER_MODEL
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from ru_editorial_review_sets import ids_hash
from verify_vi_independent_review import native_values, reference, scope_output, verify_review_batches


def verify(index, authorization, closure_ref):
    scope = load(pinned(closure_ref))
    if (scope['locale'], scope['cycle']) != ('id', 1):
        raise ValueError('The first review must bind the first Indonesian closure')
    if index['locale'] != 'id' or index['reviewCycle'] != scope['cycle']:
        raise ValueError('Review index belongs to another locale or cycle')
    reviewer = authorization['reviewer']
    if (authorization['locale'] != 'id' or authorization['closure'] != closure_ref
            or not authorization['authorizationEvidence'].strip() or index['reviewer'] != reviewer
            or reviewer.get('inheritedHistory') is not False or not reviewer.get('sessionId', '').strip()
            or any(reviewer.get(key) != value for key, value in REVIEWER_MODEL.items())):
        raise ValueError('The independently authorized Indonesian reviewer does not match the review')

    ordered = scope_output(closure_ref, scope, 'closure-ids.txt').decode().splitlines()
    closure = load(scope_output(closure_ref, scope, 'closure.json'))
    mandatory = load(scope_output(closure_ref, scope, 'mandatory-regressions.json'))['ids']
    selected = set(ordered)
    assert ordered == closure['closureIds'] and ids_hash(ordered) == scope['closureIdsSha256']
    assert len(selected) == len(ordered) == scope['units']['closure']
    assert len(set(mandatory)) == len(mandatory) == scope['units']['mandatoryRegressions']
    assert ids_hash(mandatory) == scope['mandatoryIdsSha256'] and set(mandatory) <= selected

    values = {f"english.lang:{row['ordinal']}": row['value'] for row in parse_lang(pinned(scope['target']))}
    values.update(native_values(scope))
    assert len(values) == scope['units']['semanticCoverage']
    hashes = {identity: sha(value.encode('utf-16le', 'surrogatepass')) for identity, value in values.items()}
    rows = [load(line) for line in scope_output(closure_ref, scope, 'review-rows.jsonl').splitlines()]
    assert [row['id'] for row in rows] == ordered
    assert all(values[row['id']] == row['target'] and hashes[row['id']] == row['targetUtf16Sha256'] for row in rows)
    pins = {
        'closureManifestSha256': closure_ref['sha256'],
        'candidateLangSha256': scope['target']['sha256'],
        'candidateNativeSha256': scope['native']['sha256'],
    }
    assert index['scope'] == pins
    findings = verify_review_batches(index, [reviewer], selected, set(mandatory), hashes, pins)
    return {
        'schemaVersion': 1, 'locale': 'id', 'cycle': scope['cycle'],
        'closure': closure_ref, 'target': scope['target'], 'native': scope['native'],
        'fontCoverage': scope['fonts'], 'glossaryLayerSha256': scope['glossaryLayerSha256'],
        'reviewer': reviewer, 'reviewedUnits': len(ordered), 'reviewIdsSha256': ids_hash(ordered),
        'currentClosureIdsSha256': scope['closureIdsSha256'],
        'mandatoryIdsSha256': scope['mandatoryIdsSha256'],
        'mandatoryRegressionsInCurrentClosure': len(mandatory),
        'mandatoryRegressionsReviewedThisCycle': len(mandatory),
        'findings': findings, 'clean': findings == 0,
    }


def main():
    if not __debug__:
        raise RuntimeError('Independent review validation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--authorization', type=Path, required=True)
    parser.add_argument('--closure', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if output.exists() or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a new review verification receipt under dist/')
    index_ref, authorization_ref, closure_ref = map(reference, (args.index, args.authorization, args.closure))
    result = verify(load(pinned(index_ref)), load(pinned(authorization_ref)), closure_ref)
    result.update(index=index_ref, authorization=authorization_ref)
    with output.open('xb') as stream:
        stream.write(encode(result))
    print(f"{result['reviewedUnits']} exact IDs; {result['findings']} findings")


if __name__ == '__main__':
    main()
