#!/usr/bin/env python3
"""Verify that the Vietnamese authoring replay resolves every recorded finding."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_vi_probe import pinned
from frostpunk_assets import parse_lang
from verify_vi_independent_review import closure_documents, exact_review_scope, reference


def value_sha256(value):
    return sha(value.encode('utf-16le', 'surrogatepass'))


def verify_adjudication(replay_ref):
    replay = load(pinned(replay_ref))
    review = load(pinned(replay['review']))
    scope, closure, mandatory = closure_documents(replay['closure'])
    assert replay['locale'] == review['locale'] == scope['locale'] == 'vi'
    assert scope['cycle'] == review['reviewCycle'] and replay['before'] == scope['target']
    assert review['scope']['closureManifestSha256'] == replay['closure']['sha256']
    assert review['scope']['candidateLangSha256'] == replay['before']['sha256']
    order, _ = exact_review_scope(replay['closure'], scope, closure, review.get('deltaPlan'))
    covered = review['reviewedIds']
    assert covered == order[:len(covered)] and review['pendingIds'] == order[len(covered):]
    assert set(review['mandatoryRegressionIds']) == set(covered) & mandatory
    findings = {}
    for item in review['receipts']:
        raw = pinned(item)
        assert len(raw) == item['bytes']
        batch = load(raw)
        for finding in batch['findings']:
            identity = finding['id']
            assert identity in batch['reviewedIds'] and identity not in findings
            findings[identity] = finding['reviewedTargetUtf16Sha256']
    assert len(findings) == review['findings']

    if scope['cycle'] == 1:
        refs = [replay['adjudication'], replay['contextualRepeats'], *replay['adjudicationContinuations'],
                replay['contextReferrals'], *replay.get('additionalContextReferrals', [])]
    else:
        assert replay['deltaPlan'] == review['deltaPlan']
        refs = replay['adjudicationInputs']
    corrected = {}
    retained = {}
    before = parse_lang(pinned(replay['before']))
    after = parse_lang(pinned(replay['after']))
    assert len(before) == len(after) == 23475
    values = {}
    changed = []
    for old, new in zip(before, after):
        assert (old['ordinal'], old['key']) == (new['ordinal'], new['key'])
        identity = f"english.lang:{old['ordinal']}"
        values[identity] = (value_sha256(old['value']), value_sha256(new['value']))
        if old['value'] != new['value']:
            changed.append(identity)
    for ref in refs:
        adjudication = load(pinned(ref))
        for item in adjudication['decisions']:
            identity = item['id']
            old, _ = values[identity]
            final_hash = item['afterUtf16Sha256']
            assert old == item['beforeUtf16Sha256'] and final_hash != old, identity
            if identity in corrected and corrected[identity] != final_hash:
                assert corrected[identity] == item['supersedesTargetUtf16Sha256'], identity
            corrected[identity] = final_hash
        for item in adjudication.get('retainedFindings', ()):
            identity = item['id']
            assert item['reason'].strip() and identity not in retained
            retained[identity] = item['reviewedTargetUtf16Sha256']
    assert set(corrected) == set(changed) and len(changed) == replay['changedLangRecords']
    assert all(values[i][1] == digest for i, digest in corrected.items())
    assert not set(retained) & set(corrected) and set(retained) <= findings.keys()
    unresolved = findings.keys() - corrected.keys() - retained.keys()
    if unresolved:
        raise ValueError('Findings lack adjudication: ' + ', '.join(sorted(unresolved)))
    assert all(values[i][0] == digest for i, digest in findings.items())
    assert all(values[i][0] == values[i][1] == digest for i, digest in retained.items())
    return {
        'replay': replay_ref, 'review': replay['review'], 'closure': replay['closure'],
        'before': replay['before'], 'after': replay['after'], 'coverageComplete': not review['pendingIds'],
        'findings': len(findings), 'retainedFindings': list(retained), 'changedLang': changed,
        'additionalDependencyChanges': [i for i in changed if i not in findings],
    }


def main():
    if not __debug__:
        raise RuntimeError('Adjudication verification requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a new verification receipt under dist/')
    result = verify_adjudication(reference(args.replay))
    with output.open('xb') as stream:
        stream.write(encode(result))
    print(f"{result['findings']} findings resolved, {len(result['changedLang'])} exact LANG changes")


if __name__ == '__main__':
    main()
