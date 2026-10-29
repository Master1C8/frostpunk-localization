import datetime,hashlib,json,pathlib
B=pathlib.Path(__file__).resolve().parents[1]
S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sem(x):return hashlib.sha256(json.dumps({k:x[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def read(p):return json.loads(p.read_text())
def write_new(p,d):
 with p.open('x') as f: f.write(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def link(p):return {'path':str(p.relative_to(B)),'sha256':h(p)}
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
source=read(S); candidate=read(B/'candidate.json');target=candidate['entries']
assert h(S)=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
assert h(B/'candidate.json')=='f0b83a0bdab4784dbc37460f9fc640f99b159ebaf79dd0afc2649598e090e293'
assert set(candidate)=={'locale','sourceRawSha256','entries'} and candidate['locale']=='sw' and candidate['sourceRawSha256']==h(S)
ids=[x['id'] for x in source];assert len(ids)==len(set(ids))==len(target)==316
assert [x['id'] for x in target]==ids
for row in target:
 assert set(row)=={'id','term','meaning'}
 assert all(isinstance(row[k],str) and row[k].strip() for k in row)
assert read(B/'working/size-export.json')=={'sourceLocale':'sw','entries':target}
current={'sourceRawSha256':h(S),'targetRawSha256':h(B/'candidate.json'),'rulesSha256':h(B.parents[1]/'glossary-rules.md'),'decisionSha256':h(B/'decisions.json'),'protocolSha256':h(B/'working/review-protocol.json'),'authorNotesSha256':h(B/'author-notes.json')}
expected={'rulesSha256':'c55839aea87caef725e59c03e6006f1e8ced9007204d9be49cc1f81373f06c45','decisionSha256':'1772d4bac3767fb59a99bfc95ce78159aa3ec6781f905c23707a9bc06eec0a7a','protocolSha256':'c7c99e74cf6df73ec2c1bfb9d81e5b71c1116a65eb04e6afe4d70aa5d6500310','authorNotesSha256':'683acdabf91b973f6255e13b8b50be4777e8f3a89dba0a63b64f086c93a5605a'}
assert all(current[k]==v for k,v in expected.items())
a1=read(B/'review/layer-1-adjudication.json');closure=set(a1['repairClosureIds']);assert len(closure)==46
assert len(a1['corrections'])==9 and not a1['remainingFindings']
current_sem={s['id']:(sem(s),sem(t)) for s,t in zip(source,target)}
a2={'schemaVersion':1,'layer':'layer-2','kind':'author-self-review adjudication','independent':False,'completeInitialCoverage':{'fidelity':316,'native':316},'createdAtUtc':now,'identities':current,'findings':[],'corrections':[],'remainingFindings':[],'observation':'A second distinct complete English/Swahili fidelity pass and a separate complete Swahili native pass were actually performed after layer-1 corrections. No new findings; valid variants retained. No candidate, decision, rule or protocol changes during layer 2.'}
layers={};receipt_links={}
for layer in ('layer-1','layer-2'):
 dims={}
 for dim in ('fidelity','native'):
  chosen={};initial_ids=[]
  for p in sorted((B/'review').glob(f'{layer}-{dim}-*-initial.json')):
   r=read(p);assert r['layer']==layer and r['dimension']==dim and not r['independent']
   assert r['completeFields'] and not r['unreadIds'] and not r['truncationGaps']
   assert r['fieldsRead']==(['source.term','source.meaning','target.term','target.meaning'] if dim=='fidelity' else ['target.term','target.meaning'])
   for key in ('sourceRawSha256','rulesSha256','decisionSha256','protocolSha256'):assert r['identities'][key]==current[key]
   if layer=='layer-2':assert r['identities']==current
   else:
    assert r['identities']['targetRawSha256']==a1['oldTargetRawSha256']
    assert r['identities']['authorNotesSha256']==a1['authorNotesEvolution']['oldSha256']
   receipt_links[p.name]=link(p)
   for row in r['coverage']:
    id=row['id'];assert id not in initial_ids;initial_ids.append(id)
    assert row['sourceSemanticSha256']==current_sem[id][0]
    if layer=='layer-1' and id in closure:continue
    assert row['targetSemanticSha256']==current_sem[id][1]
    chosen[id]={**row,'readReceipt':str(p.relative_to(B)),'coverageStatus':'retained-unchanged' if layer=='layer-1' else 'new-layer-read'}
  assert initial_ids==ids
  if layer=='layer-1':
   p=B/f'review/{layer}-{dim}-closure-repair.json';r=read(p)
   assert r['identities']==current and r['completeFields'] and not r['unreadIds'] and not r['truncationGaps']
   assert r['fieldsRead']==(['source.term','source.meaning','target.term','target.meaning'] if dim=='fidelity' else ['target.term','target.meaning'])
   assert len(r['coverage'])==46 and {row['id'] for row in r['coverage']}==closure
   receipt_links[p.name]=link(p)
   for row in r['coverage']:
    id=row['id'];assert (row['sourceSemanticSha256'],row['targetSemanticSha256'])==current_sem[id]
    assert id not in chosen
    chosen[id]={**row,'readReceipt':str(p.relative_to(B)),'coverageStatus':'new-closure-reread'}
  assert set(chosen)==set(ids)
  dims[dim]={'currentCleanCount':316,'retainedUnchangedCount':270 if layer=='layer-1' else 0,'newReadCount':46 if layer=='layer-1' else 316,'coverage':[chosen[id] for id in ids],'unreadIds':[],'truncationGaps':[],'remainingFindings':[]}
 layers[layer]={'kind':'author-self-review','independent':False,'status':'complete-clean-current','dimensions':dims}
write_new(B/'review/layer-2-adjudication.json',a2)
for layer in layers:layers[layer]['adjudication']=link(B/f'review/{layer}-adjudication.json')
size=read(B/'working/size-final.json');assert size['entries']==316 and size['sourceLocale']=='sw' and size['artifact']['sha256']==h(B/'working/size-export.json')
report={'schemaVersion':1,'locale':'sw','status':'complete-clean-current','createdAtUtc':now,'scope':'Owner-fixed approved English inventory of 316 entries; full-game expansion deferred. No publication or runtime acceptance.','reviewer':{'kind':'author-self-review','independent':False,'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','requestedServiceTier':'priority'},'identities':current,'sourceParsedFingerprintOwnerProvided':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a','externalEditorialProtocolSha256':'5319d645d57ec7abc0c2b136d42ce4d2b14ce1e7f2e64a621bc64d62d63ef03a','entryCount':316,'layers':layers,'immutableReadReceipts':list(receipt_links.values()),'findingsSummary':{'layer1CorrectedEntries':9,'layer1DependencyClosureRereadEntriesPerDimension':46,'layer2NewFindings':0,'remainingFindings':[]},'retentionBasis':'Layer-1 initial receipts are retained only for 270 entries whose complete source and target semantic hashes are unchanged and which lie outside the adjudicated 46-entry dependency closure. Existing normative author rules were unchanged; new mappings and explanations concerned corrected concepts within that closure. Both full dimensions of the closure were actually reread at current identities. Layer 2 read every entry in both dimensions at current identities.','sizeMeasurement':{'receipt':link(B/'working/size-final.json'),'export':link(B/'working/size-export.json'),'artifactTokens':size['artifact']['tokens'],'compactReferenceTokens':size['reference']['tokens'],'meaningTokens':size['meanings']['tokens'],'scope':size['scope'],'advisory':size['notice']},'structuralChecks':{'status':'passed','count':316,'uniqueIds':316,'sourceOrderPreserved':True,'allTermsAndMeaningsNonempty':True,'canonicalExportMatchesCandidate':True,'readReceiptCurrentCoverageVerified':True,'limit':'Structural/hash checks verify preservation and receipt consistency; the actual editorial reads are the separate self-review evidence.'},'unreadIds':[],'truncationGaps':[],'outstandingIssues':[],'sourceUncertainty':'Source uncertainty and unknown pronoun/gender evidence remain explicit; fixed glossary completeness does not assert full-game roster completeness.'}
write_new(B/'review/final-coverage.json',report)
checkpoint={'schemaVersion':1,'locale':'sw','phase':'complete','updatedAtUtc':now,'identities':current,'sourceReadIds':ids,'draftedAndImmediatelyEditedIds':ids,'completedSelfReviewLayers':2,'reviewLayers':{layer:{'fidelityReadIds':ids,'nativeReadIds':ids,'currentAfterRepairs':True} for layer in layers},'remainingSourceIds':[],'remainingReviewIds':[],'outstandingIssues':[],'finalCoverage':link(B/'review/final-coverage.json'),'compactWorkingReference':{'localeRulesAndStableMappings':'author-notes.json','approvedNamingDecision':'decisions.json','reviewProtocol':'working/review-protocol.json'},'note':'Both distinct complete self-review layers and each separate native pass are complete. Layer-1 nine corrections and full 46-entry dependency closure rereads are documented; layer-2 found no new issues. No further authored work is pending.'}
(B/'working/checkpoint.json').write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'entries':316,'candidateSha256':current['targetRawSha256'],'immutableReadReceipts':len(receipt_links),'layer1CurrentCoveragePerDimension':316,'layer1RetainedPerDimension':270,'layer1RereadPerDimension':46,'layer2CurrentCoveragePerDimension':316,'remainingFindings':0,'sizeArtifactTokens':size['artifact']['tokens'],'compactReferenceTokens':size['reference']['tokens'],'finalCoverage':str(B/'review/final-coverage.json')},indent=2))
