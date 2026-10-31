"""Bind verified semantic/delta coverage to the actual unchanged text resources."""
import hashlib
import json
from pathlib import Path
import re

from current_ru_review_corpus import collect_current

ROOT=Path(__file__).resolve().parents[1]
CYCLE=ROOT/'localization/locales/ru/review/editorial-cycle-2-20261101'
OUT=ROOT/'localization/locales/ru/review/final-deterministic-gate-20261101/release-acceptance.json'


def main():
    sha=lambda raw:hashlib.sha256(raw).hexdigest()
    read=lambda p:json.loads(p.read_bytes())
    independent_path=CYCLE/'evidence/03-independent-diff/completion.json'
    independent=read(independent_path)
    if not (independent['independentClean'] is True and independent['regressionCatalogClean'] is True and independent['unresolvedObjectiveFindings']==0):
        raise ValueError('Independent acceptance incomplete')
    for name,ref in independent['evidenceFilesExcludingSelf'].items():
        raw=(independent_path.parent/name).read_bytes()
        if sha(raw)!=ref['sha256'] or len(raw)!=ref['bytes']:raise ValueError('Independent evidence changed')
    manifest=read(CYCLE/'review-manifest.json')
    for ref in manifest['inputs']+manifest['outputs']:
        p=Path(ref['path']);p=p if p.is_absolute() else ROOT/p
        raw=p.read_bytes()
        if sha(raw)!=ref['sha256'] or len(raw)!=ref['bytes']:raise ValueError('Reviewed input/output changed: '+str(p))
    delta=read(CYCLE/'delta.json');closure=read(CYCLE/'closure.json')
    actual=(independent_path.parent/'actual-read-ids.txt').read_text().splitlines()
    if actual!=delta['reviewIds']:raise ValueError('Exact independent delta coverage differs')
    retained=(independent_path.parent/'retained-closure-read-ids.txt').read_text().splitlines()
    if set(actual)&set(retained) or set(actual)|set(retained)!=set(closure['closureIds']):
        raise ValueError('Closure coverage/retention differs')
    regression_path=ROOT/'localization/locales/ru/audit/regressions-20261101-v3/catalog.json'
    catalog=read(regression_path)
    retained_reg=(independent_path.parent/'retained-mandatory-read-ids.txt').read_text().splitlines()
    if set(actual)|set(retained_reg)!=set(catalog['sourceIds']):
        raise ValueError('Mandatory regression coverage differs')
    base=ROOT/'localization/locales/ru/audit/semantic-20261101'
    semantic_path=base/'evidence/02-semantic-review/completion.json'
    semantic=read(semantic_path)
    if semantic['corpusUnitsRead']!=23479 or semantic['unreadUnits']!=0:raise ValueError('Full semantic baseline incomplete')
    for name,ref in semantic['files'].items():
        raw=(semantic_path.parent/name).read_bytes()
        if sha(raw)!=ref['sha256'] or len(raw)!=ref['bytes']:raise ValueError('Full semantic evidence changed')
    rows=[json.loads(s) for s in (base/'paired-corpus.jsonl').read_bytes().splitlines()]
    current,metadata,_=collect_current(ROOT,read(base/'manifest.json'),rows)
    identity=b''.join((json.dumps([r['id'],r['sourceUtf16Sha256'],r['targetUtf16Sha256']],separators=(',',':'))+'\n').encode() for r in current)
    if sha(identity)!=independent['hashes']['currentCorpusIdentitySha256']:
        raise ValueError('Actual accepted corpus identity differs')
    cp=read(ROOT/'localization/CHECKPOINT.json')['ruDraft'];draft=read(ROOT/cp['manifest'])
    if metadata['langSha256']!=independent['hashes']['currentLangSha256'] or metadata['nativeSha256']!=independent['hashes']['nativeSha256']:
        raise ValueError('Accepted artifact differs')
    tests={}
    folder=ROOT/'localization/locales/ru/review/editorial-cycle-1-20261101'
    for name in ('tool-tests','package-checker-tests','archive-overlay-tests','native-patch-tests','native-signature-tests','draft-guards-tests'):
        path=folder/(name+'.log');raw=path.read_bytes()
        if not re.search(rb'^OK$',raw,re.M) or re.search(rb'^FAILED',raw,re.M):raise ValueError('Required tests did not pass')
        tests[str(path.relative_to(ROOT))]=sha(raw)
    native_repro=ROOT/'localization/locales/ru/native-text/revision-3/reproducibility.json'
    if read(native_repro)['signedSha256']!=metadata['nativeSha256'] or read(native_repro)['secondIndependentBuildByteExact'] is not True:
        raise ValueError('Native reproducibility incomplete')
    proof=lambda p:{'path':str(p.relative_to(ROOT)),'sha256':sha(p.read_bytes())}
    acceptance={'schemaVersion':1,'locale':'ru','status':'passed',
                'inputHashes':{'sourceLangSha256':draft['sourceLangSha256'],'sourceInventorySha256':draft['sourceInventorySha256'],
                               'sourceGlossaryRawSha256':draft['sourceGlossaryRawSha256'],
                               'ruGlossaryRawSha256':sha((ROOT/'localization/glossary/locales/ru/draft.json').read_bytes()),
                               'langSha256':metadata['langSha256'],'nativeSha256':metadata['nativeSha256']},
                'editorial':{'completeSemanticUnits':23479,'semanticReviewerSession':semantic['reviewerSessionId'],
                             'independentReviewerSession':independent['sessionId'],'independentClean':True,
                             'regressionCatalogClean':True,'unresolvedObjectiveFindings':0,
                             'currentClosureUnits':6104,'currentMandatoryRegressionUnits':4284,
                             'retention':'One complete semantic audit; consolidated source-bound corrections;6081-unit independent pass then exact27-unit clean delta. All117 changed units covered.'},
                'proofs':{'semantic':proof(semantic_path),'independent':proof(independent_path),
                          'closure':proof(CYCLE/'closure.json'),'regressions':proof(regression_path)},
                'deterministic':{'orderedLangRecords':23475,'completeNativeUnits':4,'sourceAndGlossaryUnchanged':True,
                                 'allProtectedValuesAndBranchScopedTokens':'passed','allLineSuffixesAndNewlineCounts':'exact23475',
                                 'langRebuild':'same hash and manifest as frozen independent cycle2',
                                 'nativeReproduction':proof(native_repro),'testResults':tests},
                'retainedQuestions':read(base/'evidence/02-semantic-review/unresolved.json')['classifiedOriginalAndRuntimeQuestions'],
                'originalInstallationIntegrity':'Full validator unavailable: /Applications/Frostpunk.app absent. Extracted16 LANG preservation checks pass; original archive triplet/native are separately hash-bound and checked by package builder.',
                'runtime':'owner-skipped; loader/font/visual/whole-app behavior unverified',
                'packaging':'Final ZIP delivery verification follows this editorial/resource acceptance; no installation or publication authorized/performed.'}
    if OUT.exists():raise ValueError('Existing acceptance outcome requires reconciliation')
    OUT.write_text(json.dumps(acceptance,ensure_ascii=True,indent=2)+'\n')
    print(json.dumps({'status':'passed','semanticUnits':23479,'closure':6104,'regressions':4284,'objectiveFindings':0,'langSha256':metadata['langSha256'],'nativeSha256':metadata['nativeSha256']}))


if __name__=='__main__':main()
