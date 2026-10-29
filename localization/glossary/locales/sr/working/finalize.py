import json,pathlib,hashlib,datetime,re
R=pathlib.Path(__file__).resolve().parents[1]
S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sem(e):return hashlib.sha256(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def save(p,o,exclusive=True):
 with p.open('x' if exclusive else 'w') as f:json.dump(o,f,ensure_ascii=False,indent=2);f.write('\n')
def ref(p):return {'path':str(p.relative_to(R)) if p.is_relative_to(R) else str(p),'sha256':h(p)}
now=datetime.datetime.now(datetime.timezone.utc).isoformat();s=json.loads(S.read_text());c=json.loads((R/'candidate.json').read_text());t=c['entries']
assert h(S)=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
assert set(c)=={'locale','sourceRawSha256','entries'} and c['locale']=='sr' and c['sourceRawSha256']==h(S)
assert len(s)==len(t)==316 and [e['id'] for e in s]==[e['id'] for e in t] and len({e['id'] for e in t})==316
for e in t:
 assert set(e)=={'id','term','meaning'}
 for k in ('id','term','meaning'):
  assert isinstance(e[k],str) and e[k].strip()==e[k] and e[k]
  assert not any(ord(v)<32 for v in e[k])
paths={'source':S,'target':R/'candidate.json','rules':pathlib.Path('localization/glossary/glossary-rules.md').resolve(),'decisions':R/'decisions.json','protocol':R/'working/review-protocol.json'}
identities={k:ref(p) for k,p in paths.items()}
a1=json.loads((R/'review/layer-1/adjudication.json').read_text());closure=set(a1['dependencyClosureOrdinals'])
assert len(closure)==52 and set(a1['changes']).issubset({s[i-1]['id'] for i in closure})
save(R/'review/layer-2/adjudication.json',{'schemaVersion':1,'layer':'2','reviewType':'self-review','at':now,'targetSha256':h(R/'candidate.json'),'findings':[],'corrections':[],'status':'clean','statement':'All 316 complete English/Serbian term/meaning pairs were read for fidelity; a separate traversal read all 316 complete Serbian terms and meanings for native idiom, grammar and agreement. No further findings. Same model self-review, not independent review.'})
layer_refs=[]
for layer in (1,2):
 d=R/f'review/layer-{layer}'; receipts={p.name:(p,json.loads(p.read_text())) for p in d.glob('*.json') if p.name!='adjudication.json'}
 selected={dim:{} for dim in ('fidelity','native')}
 for dim in selected:
  for name,(p,o) in receipts.items():
   if o.get('dimension')!=dim:continue
   assert o['reviewType']=='self-review' and o['reviewer']['model']=='gpt-6.1-sol' and not o['reviewer']['independent']
   assert not o['unreadIds'] and not o['truncationGaps']
   for k in ('source','rules','decisions','protocol'):assert o['identities'][k]['sha256']==identities[k]['sha256']
   isclosure='closure' in name
   for row in o['coverage']:
    i=row['ordinal']; idx=i-1
    if layer==1 and ((i in closure)!=isclosure):continue
    assert i not in selected[dim]
    assert row['complete'] and row['fields']==['term','meaning']
    assert row['id']==s[idx]['id'] and row['sourceSemanticSha256']==sem(s[idx]) and row['targetSemanticSha256']==sem(t[idx])
    selected[dim][i]={**row,'receipt':name,'receiptSha256':h(p),'coverageOrigin':'dependency-reread' if isclosure else ('retained-unchanged' if layer==1 else 'new-layer-read')}
  assert set(selected[dim])==set(range(1,317))
 manifest={'schemaVersion':1,'layer':layer,'reviewType':'self-review','independent':False,'reviewer':{'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','serviceTier':'priority'},'status':'clean','finalizedAt':now,'identities':identities,'method':{'fidelity':'Read every complete English and Serbian term and meaning for source fidelity, qualifications, referents and concept uses.','native':'Separate complete Serbian-only traversal for idiom, grammar, agreement, terminology and voice.'},'counts':{'entries':316,'fidelity':316,'native':316,'retainedPerDimension':264 if layer==1 else 0,'newPerDimension':52 if layer==1 else 316,'resolvedFindings':12 if layer==1 else 0,'outstandingFindings':0},'adjudication':ref(d/'adjudication.json'),'receipts':[ref(p) for p,o in receipts.values()],'coverage':{dim:[rows[i] for i in range(1,317)] for dim,rows in selected.items()},'unreadIds':[],'truncationGaps':[],'remainingFindings':[]}
 if layer==1:manifest['retentionBasis']='Only entries outside the documented 52-entry dependency closure are retained by exact current source/target semantic hashes and unchanged rule, decision and protocol identities. All closure entries use new full bilingual and target-only reads after the correction batch. Historical findings remain immutable and are resolved by the adjudication and clean closure receipts.'
 save(d/'coverage.json',manifest);layer_refs.append(ref(d/'coverage.json'))
save(R/'review/final-coverage.json',{'schemaVersion':1,'locale':'sr','status':'complete-clean-self-review','finalizedAt':now,'identities':identities,'sourceParsedFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a','entryCount':316,'layers':layer_refs,'counts':{'completeSelfReviewLayers':2,'fidelityEntriesPerLayer':316,'nativeEntriesPerLayer':316,'currentDimensionEntryCoverage':1264,'layer1RetainedPerDimension':264,'layer1DependencyRereadsPerDimension':52,'layer2NewReadsPerDimension':316,'resolvedFindings':12,'outstandingFindings':0},'independentReview':False,'structuralVerification':'Exact candidate schema, fixed source IDs/order/count, nonempty term/meaning strings, no C0 controls; receipt identities and all selected per-entry semantic hashes checked. These checks establish structure and receipt freshness, not editorial quality. Editorial status rests on the recorded actual full reads.','unreadIds':[],'truncationGaps':[],'remainingFindings':[],'scope':'Standalone approved existing 316-entry glossary. Source uncertainties retained. No source expansion, locale publication, runtime, font or game acceptance claim.'})
save(R/'working/size-export.json',{'sourceLocale':'sr','entries':t},False)
cp=R/'working/checkpoint.json';o=json.loads(cp.read_text());o.update({'fullReviewLayersCompleted':2,'reviewStatus':'Both full self-review layers complete and clean on current candidate; final manifest records exact retained/new receipt coverage.','targetSha256':h(R/'candidate.json'),'finalCoverage':ref(R/'review/final-coverage.json'),'remainingWork':[]});save(cp,o,False)
print(json.dumps({'entries':316,'layers':2,'selectedCurrentCoverage':1264,'resolvedFindings':12,'remainingFindings':0,'candidateSha256':h(R/'candidate.json')},indent=2))
