import json, hashlib, datetime
from pathlib import Path
B=Path(__file__).resolve().parent.parent
S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def objsha(x): return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def load(p): return json.loads(p.read_text())
def write(p,x):
    assert not p.exists(),p
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
source=load(S); candidate=load(B/'candidate.json'); entries=candidate['entries']; ids=[x['id'] for x in source]
assert sha(S)=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
assert set(candidate)=={'locale','sourceRawSha256','entries'} and candidate['locale']=='id' and candidate['sourceRawSha256']==sha(S)
assert len(source)==len(entries)==316 and len(set(ids))==316
assert [x['id'] for x in entries]==ids
assert all(set(x)=={'id','term','meaning'} and all(isinstance(x[k],str) and x[k].strip() for k in x) for x in entries)
assert load(B/'working/size-export.json')=={'sourceLocale':'id','entries':entries}
tsv=[]
for f in sorted((B/'working').glob('batch-*.tsv')):
    for line in f.read_text().splitlines():
        if line: tsv.append(line.split('\t'))
assert tsv==[[x['term'],x['meaning']] for x in entries]
protocol=load(B/'review/protocol.json'); ph=sha(B/'review/protocol.json')
for r in protocol['rules']: assert sha(Path(r['path']))==r['sha256']
change=load(B/'review/layer-1/correction-batch.json'); closure=change['dependencyClosureIds']; closure_set=set(closure)
assert len(closure)==len(closure_set)==17
ss={x['id']:x for x in source};tt={x['id']:x for x in entries}
occurrences=[]
for ch in change['changes']:
    i=ch['id']; needles={ss[i]['term'],tt[i]['term'],ch['before'],ch['after']}
    assert tt[i][ch['field']]==ch['after']
    for side,rows in [('English',source),('Indonesian',entries)]:
        for x in rows:
            if x['id']!=i and any(n.casefold() in (x['term']+' '+x['meaning']).casefold() for n in needles):
                assert x['id'] in closure_set
                occurrences.append({'changedId':i,'side':side,'consumerId':x['id']})
write(B/'review/dependency-validation.json',{
    'sourceRawSha256':sha(S),'targetRawSha256':sha(B/'candidate.json'),
    'correctionBatchSha256':sha(B/'review/layer-1/correction-batch.json'),
    'method':'Case-insensitive complete source/target term and changed-text occurrence search, followed by recorded editorial concept/referent closure review.',
    'occurrencesOutsideOwnEntry':occurrences,'occurrencesOutsideReviewedClosure':[],
    'rationaleClarification':'The correction-batch sentence claiming no other exact term occurrences was too broad: Hothouse/Rumah Kaca occurs in Industrial Hothouse and Organic Fertiliser. Both were already included and actually reread in the 17-entry closure. There are no additional occurrences outside that closure. No wording, rule or decision changes result from this clarification.'})
layer_summaries=[]
for layer in ['layer-1','layer-2']:
    folder=B/'review'/layer
    assert sha(folder/'current-candidate.json')==sha(B/'candidate.json')
    dimensions={}
    for dim in ['fidelity','native']:
        chosen={}; receipts=[]
        for f in sorted(folder.glob(dim+'-*.json')):
            d=load(f)
            assert d['layer']==layer and d['dimension']==dim and d['reviewType']=='self-review'
            assert d['readComplete'] and not d['unreadIds'] and not d['truncationGaps']
            assert d['sourceRawSha256']==sha(S) and d['protocolSha256']==ph
            assert d['ruleIdentities']==protocol['rules']
            is_closure='closure' in f.name
            expected_file=folder/('current-candidate.json' if is_closure or layer=='layer-2' else 'baseline-candidate.json')
            assert d['targetFileSha256']==sha(expected_file)
            for finding in d['findings']:
                assert layer=='layer-1' and finding['id'] in {x['id'] for x in change['changes']}
            selected=[]
            for r in d['entryCoverage']:
                i=r['id']
                if layer=='layer-1' and not is_closure and i in closure_set: continue
                assert i not in chosen and r['fields']==['term','meaning']
                assert r['sourceSemanticHash']==objsha({k:ss[i][k] for k in ['id','term','meaning']})
                assert r['targetSemanticHash']==objsha(tt[i])
                for k in ['term','meaning']:
                    assert r['sourceFieldHashes'][k]==objsha(ss[i][k]) and r['targetFieldHashes'][k]==objsha(tt[i][k])
                chosen[i]={'receipt':str(f.relative_to(B)), 'receiptSha256':sha(f),'sourceSemanticHash':r['sourceSemanticHash'],'targetSemanticHash':r['targetSemanticHash'],'fields':r['fields']}
                selected.append(i)
            receipts.append({'path':str(f.relative_to(B)),'sha256':sha(f),'retainedCurrentIds':selected})
        assert set(chosen)==set(ids)
        retained=[i for i in ids if layer=='layer-1' and i not in closure_set]
        new=[i for i in ids if i not in set(retained)]
        dimensions[dim]={'status':'complete-clean-current','count':316,'retainedUnchangedCount':len(retained),'retainedUnchangedIds':retained,'newCurrentReadCount':len(new),'newCurrentReadIds':new,'receipts':receipts,'coverage':[{'id':i,**chosen[i]} for i in ids],'unreadIds':[],'truncationGaps':[],'outstandingFindings':[]}
    summary={'locale':'id','layer':layer,'reviewType':'self-review','independenceClaimed':False,'sourceRawSha256':sha(S),'targetRawSha256':sha(B/'candidate.json'),'protocolSha256':ph,'ruleIdentities':protocol['rules'],'status':'complete-clean-current','dimensions':dimensions,'historicalFindingDisposition':('Five entries corrected in one adjudicated batch after the full layer; 17-entry dependency closure reread clean in both dimensions.' if layer=='layer-1' else 'Fresh full traversal of corrected candidate in each dimension; no new findings.'),'correctionBatch':str((B/'review/layer-1/correction-batch.json').relative_to(B)),'dependencyValidation':'review/dependency-validation.json'}
    finalpath=folder/'final-coverage.json';write(finalpath,summary)
    layer_summaries.append({'path':str(finalpath.relative_to(B)),'sha256':sha(finalpath),'status':summary['status'],'fidelityCount':316,'nativeCount':316})
size={'encoding':'o200k_base','method':'./vnrevival glossary size --file working/size-export.json (absolute task-owned path passed)','referenceTokens':12222,'fileTokens':16021,'meaningTokensDiagnosticSubset':5826,'status':'advisory warning','interpretation':'Local fixed-encoding text counts, not request usage or billing. Required facts and identity guidance retained; no padding introduced.'}
write(B/'author-notes.json',{
    'locale':'id','language':'Indonesian','scope':'Owner-directed existing fixed 316 entries only; full-game source roster expansion deferred.',
    'provenance':{'sourcePath':str(S),'sourceRawSha256':sha(S),'sourceParsedFingerprint':protocol['sourceParsedFingerprint'],'targetRawSha256':sha(B/'candidate.json'),'translationDirection':'English directly to Indonesian','author':'Single direct CLI model worker; manually authored translation and editorial judgments','model':'openai/gpt-6.1-sol','reasoning':'high','serviceTier':'priority','otherModelsServicesOrPivotLanguagesUsed':False,'scripts':'Only preservation, serialization, hashing, size measurement, read presentation and structural/receipt checks; no generated translation wording.'},
    'ruleIdentities':protocol['rules'],'protocol':{'path':'review/protocol.json','sha256':ph},
    'localeRules':[
        'Use concise standard Indonesian, with natural word order and ordinary affixation; preserve every qualification and function from the English meaning.',
        'Use the owner-approved Lord Craven exactly; retain personal-name identity, Sir and Lord, and natural Letnan for Lieutenant. Do not infer name etymology or biography.',
        'Indonesian pronouns are neutral. Preserve literal he/him or she/her as quoted source-evidence metadata when English establishes it; never infer gender from a name, kinship partner, anonymous role or shared label.',
        'Henry Wetherby, Frederick Stockton, Eleanor Owens and Francis Baker remain explicitly unestablished in gender/pronouns. Preserve the joint plural voice of Owens and Baker.',
        'Preserve actual kinship, who acts on whom, alleged versus confirmed facts, and separate anonymous speakers and scenario narrators.',
        'Title-case designated game terms and retain meaningful singular/plural aliases and emphatic final-law capitalization. Generic prose stays ordinary Indonesian.',
        'Differentiate population classes, building tiers, resources, laws and abilities, work safety versus efficiency, and active heating versus insulation.',
        'Maintain the full ordered temperature scale Nyaman > Layak Huni > Sejuk > Dingin > Sangat Dingin > Membeku.',
        'Keep named Dreadnought Endurance distinct from the play mode Daya Tahan; keep named institutions and vehicles identifiable.',
        'Use budi daya as two words. Foundry is a facility (Pabrik Peleburan); a newspaper letter writer is Penulis surat untuk surat kabar, without asserting a journalist role.'
    ],
    'stableMappings':{k:tt['frostpunk-'+k]['term'] for k in ['captain','boss','foreman','workers','engineers','children','convicts','frostland','great-frost','great-storm','new-home','arks-scenario','refugees-scenario','winterhome-scenario','last-autumn','on-the-edge','steam-core','core','steam-pumps','tower-pumps','raw-food','food-rations','hope','discontent','motivation','obedience','devotion','purpose','order','faith','labour','prostheses','prosthetics-law','care-house','house-of-healing','infirmary','medical-post','soup','gruel','overcrowding','crowded-quarters','evening-service','evening-prayers','overdrive','generator-stress','heat-zone','steam-hub','insulation','comfortable','liveable','chilly','cold','very-cold','freezing']},
    'editorialReview':{'method':'Two distinct complete self-review layers, each full bilingual fidelity/concept review plus a separate full Indonesian-only native traversal. No independent review claimed.','coverage':'review/final-coverage.json','layer1Corrections':5,'closureRechecked':17,'layer2NewFindings':0,'outstandingFindings':[]},
    'size':size,'sourceUncertainty':'All English uncertainty remains explicit; completion covers the approved fixed glossary and does not establish full-game roster completeness or runtime acceptance.'})
write(B/'review/structural-validation.json',{'status':'pass','scope':'Structure and evidence identity only; not an editorial or runtime test.','sourceRawSha256':sha(S),'targetRawSha256':sha(B/'candidate.json'),'count':316,'uniqueIds':316,'sourceOrderPreserved':True,'allTermsAndMeaningsNonempty':True,'candidateSchemaExact':True,'sizeExportSchemaExactAndSameEntries':True,'batchSourcesMatchCandidate':True,'rulesAndDecisionsUnchanged':True,'receiptHashesAndCurrentSemanticCoverageVerified':True,'size':size})
write(B/'review/final-coverage.json',{'locale':'id','status':'complete-clean-current','reviewType':'two distinct full self-review layers','independenceClaimed':False,'sourceRawSha256':sha(S),'sourceParsedFingerprint':protocol['sourceParsedFingerprint'],'targetRawSha256':sha(B/'candidate.json'),'entryCount':316,'fields':['term','meaning'],'dimensions':['fidelity','native'],'protocol':{'path':'review/protocol.json','sha256':ph},'ruleIdentities':protocol['rules'],'layers':layer_summaries,'corrections':{'changedEntryCount':5,'dependencyClosureCount':17,'layer1RetainedPerDimension':299,'layer1NewCurrentPerDimension':17,'layer2RetainedPerDimension':0,'layer2NewCurrentPerDimension':316,'adjudication':'review/layer-1/correction-batch.json','dependencyValidation':'review/dependency-validation.json'},'authorNotes':{'path':'author-notes.json','sha256':sha(B/'author-notes.json')},'structuralValidation':{'path':'review/structural-validation.json','sha256':sha(B/'review/structural-validation.json')},'unreadIds':[],'truncationGaps':[],'outstandingFindings':[],'limitations':['Self-review, not independent review.','Fixed 316-entry standalone glossary scope; broader source census, runtime and visual gates remain outside this assignment.'],'recordedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()})
c=load(B/'working/checkpoint.json');c.update({'status':'complete','candidateSha256':sha(B/'candidate.json'),'sourceReadIds':ids,'draftedIds':ids,'draftEditedIds':ids,'reviewProgress':{'layer1':{'fidelityIds':ids,'nativeIds':ids,'retainedPerDimension':299,'newCurrentPerDimension':17,'status':'complete-clean-current'},'layer2':{'fidelityIds':ids,'nativeIds':ids,'retainedPerDimension':0,'newCurrentPerDimension':316,'status':'complete-clean-current'}},'remainingIds':[],'outstandingFindings':[],'finalCoverage':{'path':'review/final-coverage.json','sha256':sha(B/'review/final-coverage.json')},'authorNotes':{'path':'author-notes.json','sha256':sha(B/'author-notes.json')}});(B/'working/checkpoint.json').write_text(json.dumps(c,ensure_ascii=False,indent=2)+'\n')
print('PASS: 316 entries; exact schema/order; unchanged source/rules/decision; both dimensions current 316/316 in both self-review layers.')
print('Candidate SHA256:',sha(B/'candidate.json'))
print('Final coverage SHA256:',sha(B/'review/final-coverage.json'))
