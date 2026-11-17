#!/usr/bin/env python3
"""Check the authorized reviewer's receipts against one exact Thai correction delta."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_th_probe import pinned
from ru_editorial_review_sets import delta_review, ids_hash
from verify_th_independent_review import read_receipts, verify_receipts


def local_ref(path):
    raw = path.read_bytes()
    return {'path':str(path.relative_to(ROOT)), 'sha256':sha(raw)}


def main():
    if not __debug__:
        raise RuntimeError('Delta receipt verification requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest_path, index_path, output = (p.resolve() for p in (args.manifest,args.index,args.output))
    dist = ROOT/'dist'
    assert all(p.is_relative_to(dist) and p != dist for p in (manifest_path,index_path,output))
    assert not output.exists()
    scope_ref, index_ref = local_ref(manifest_path), local_ref(index_path)
    scope, review = load(pinned(scope_ref)), load(pinned(index_ref))
    assert scope['locale']==review['locale']=='th' and scope['cycle']==review['reviewCycle']>=2
    cp = load((ROOT/'localization/CHECKPOINT.json').read_bytes())['locales']['th']['editorial']
    assert cp['independentReviewInput']['manifest']==scope_ref
    if scope['cycle']==2:
        assert scope['previousClosure']==cp['independentClosure']['manifest']
    authorized = cp['independentClosure']['reviewerLaunch']
    reviewer = review['reviewer']
    assert reviewer['sessionId']==authorized['sessionId'] and reviewer['inheritedHistory'] is False
    model = scope['reviewerModel']
    assert (reviewer['provider'],reviewer['model'],reviewer['reasoningEffort']) == (
        model['provider'],model['name'],model['reasoning'])
    assert authorized['model'] == {'provider':model['provider'],'model':model['name'],'reasoning':model['reasoning']}
    pins = {'closureManifestSha256':scope_ref['sha256'], 'candidateLangSha256':scope['target']['sha256']}
    assert all(review['scope'].get(k)==v for k,v in pins.items())
    pinned(scope['target'])
    corpus = load(pinned(scope['currentCorpus']))
    assert corpus['locale']=='th' and corpus['target']==scope['target']
    path = Path(scope['currentCorpus']['path']).with_name('paired-corpus.jsonl')
    paired = [load(line) for line in pinned(dict(corpus['outputs'][path.name],path=str(path))).splitlines()]
    order = [row['id'] for row in paired]
    by_id = {row['id']:row['targetUtf16Sha256'] for row in paired}
    assert len(order)==len(by_id)==corpus['records']==23479

    previous = load(pinned(scope['previousClosure']))
    old_ref, = [r for r in previous['outputs'] if Path(r['path']).name=='closure.json']
    old = load(pinned(old_ref))
    outputs = {Path(r['path']).name:r for r in scope['outputs']}
    new = load(pinned(outputs['closure.json']))
    delta = load(pinned(outputs['delta.json']))
    corrections = load(pinned(scope['corrections']))
    assert corrections['previousReviewManifest']==scope['previousClosure']
    assert corrections['afterLang']==scope['target'] and corrections['afterNative']==corpus['native']['authored']
    recomputed = delta_review(order,old,new,set(corrections['changedIds']),set(corrections['invalidatedIds']),
                             delta['retirementReasons'])
    assert recomputed==delta
    ids = pinned(outputs['review-ids.txt']).decode().splitlines()
    assert ids==delta['reviewIds'] and ids_hash(ids)==scope['reviewIdsSha256']
    assert len(ids)==scope['reviewUnits']==len(set(ids))
    assert len(new['closureIds'])==scope['newClosureUnits'] and new['closureIdsSha256']==scope['newClosureIdsSha256']
    rows = [load(line) for line in pinned(outputs['review-rows.jsonl']).splitlines()]
    assert [r['id'] for r in rows]==ids and all(r['targetUtf16Sha256']==by_id[r['id']] for r in rows)
    required = set(ids)
    mandatory = set(new['components']['mandatory-regressions']['ids'])
    assert len(mandatory)==scope['mandatoryRegressionUnits']
    assert len(mandatory.intersection(required))==scope['mandatoryInDelta']
    receipts = list(read_receipts(review))
    findings = verify_receipts(receipts,required,mandatory.intersection(required),by_id,pins)
    observations = sum(len(r.get('contextOnlyEditorialObservations', [])) for r in receipts)
    report = {'schemaVersion':1,'locale':'th','cycle':scope['cycle'],'scope':scope_ref,'target':scope['target'],
              'reviewerSessionId':reviewer['sessionId'],'reviewerModel':model,'reviewIndex':index_ref,
              'reviewedUnits':len(ids),'reviewIdsSha256':scope['reviewIdsSha256'],
              'currentClosureUnits':scope['newClosureUnits'],'currentClosureIdsSha256':scope['newClosureIdsSha256'],
              'mandatoryInDelta':scope['mandatoryInDelta'],'mandatoryRegressionsInCurrentClosure':len(mandatory),
              'findings':findings,'contextOnlyEditorialObservations':observations,
              'sourceRuntimeQuestions':list(dict.fromkeys(q for r in receipts for q in r.get('sourceRuntimeQuestions', []))),
              'clean':findings==0 and observations==0}
    with output.open('xb') as stream:
        stream.write(encode(report))
    assert load(output.read_bytes())==report
    print(f'{len(ids)} exact delta IDs, {findings} findings, {observations} context observations')


if __name__=='__main__':
    main()
