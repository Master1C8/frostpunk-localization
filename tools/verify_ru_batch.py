import argparse,hashlib,json,pathlib,re,subprocess,sys
r=pathlib.Path('/Users/antonkrutov/Desktop/frostpunk')
sys.path.insert(0,str(r/'tools'))
from frostpunk_assets import parse_lang
from prepare_source_handoff import TOKEN
from validate_source import validate_target
from localization_review_scope import complete_review_scope
p=argparse.ArgumentParser();p.add_argument('batch');p.add_argument('review');p.add_argument('output');p.add_argument('--same-english-exceptions');p.add_argument('--complete-group',action='append');args=p.parse_args()
read=lambda p:json.loads(pathlib.Path(p).read_text())
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
bp=r/args.batch;q=r/args.review;t=read(bp)['translations']
m=read(r/'localization/locales/ru/build/draft-manifest.json');old=read(q/'before-manifest.json')
assert (q/'before-manifest.json').read_bytes()==subprocess.check_output(['git','show','HEAD:localization/locales/ru/build/draft-manifest.json'],cwd=r)
assert m['batches'][:-1]==old['batches'];assert m['batches'][-1]['path']==args.batch
for k,v in m['validationDependencies'].items():assert sha(r/k)==v,k
for k,v in [('localization/assets/localizations/english.lang','sourceLangSha256'),('localization/source/english-occurrences.jsonl','sourceInventorySha256'),('localization/glossary/glossary.json','sourceGlossaryRawSha256')]:assert sha(r/k)==m[v],k
a=[json.loads(l) for l in (r/'localization/source/english-occurrences.jsonl').read_text().splitlines()];by={x['id']:x for x in a}
src=parse_lang((r/'localization/assets/localizations/english.lang').read_bytes());prev=parse_lang((r/old['artifact']).read_bytes());new=parse_lang((r/m['artifact']).read_bytes())
assert len(a)==len(src)==len(prev)==len(new)==23475
assert [x['key'] for x in src]==[x['key'] for x in prev]==[x['key'] for x in new]
assert all(x['value']==src[i]['value'] for i,x in enumerate(a))
assert sha(r/m['artifact'])==m['artifactSha256'];assert sha(r/old['artifact'])==old['artifactSha256']
delta={a[i]['id'] for i,(x,y) in enumerate(zip(prev,new)) if x['value']!=y['value']}
assert delta=={k for k,v in t.items() if v!=prev[by[k]['ordinal']]['value']}
assert m['authoredStrings']==old['authoredStrings']+len(t)
assert m['changedStrings']==old['changedStrings']+len(delta)
validate_target(src,new)
all_t={};owners={};reuse=[]
# Explicit context exceptions bind both IDs, both literal values and prior owner.
# All other same-English pairs remain strict; unused exceptions are rejected.
def matches_exception(e, new_id, prior_id, source, new_target, prior_target, prior_owner):
 return (e['newId']==new_id and e['priorId']==prior_id and e['source']==source
  and e['newTarget']==new_target and e['priorTarget']==prior_target
  and e['priorBatch']==prior_owner['path'] and e['priorBatchSha256']==prior_owner['sha256'])
exception_doc=read(r/args.same_english_exceptions) if args.same_english_exceptions else None
expected_exceptions={};observed_exceptions=[]
if exception_doc is not None:
 assert exception_doc['schemaVersion']==1
 assert exception_doc['batch']==args.batch and exception_doc['batchSha256']==sha(bp)
 assert exception_doc['sourceInventorySha256']==m['sourceInventorySha256']
 for e in exception_doc['cases']:
  pair=(e['newId'],e['priorId']);assert pair not in expected_exceptions
  assert e['newId'] in t and e['priorId'] not in t
  assert by[e['newId']]['key']==e['newSourceKey'] and by[e['priorId']]['key']==e['priorSourceKey']
  assert by[e['newId']]['value']==by[e['priorId']]['value']==e['source']
  expected_exceptions[pair]=e
for z in m['batches']:
 assert sha(r/z['path'])==z['sha256'],z['path']
 for k,v in read(r/z['path']).get('translations',{}).items():
  assert k not in all_t,k
  all_t[k]=v;owners[k]=z
for k,v in t.items():
 s=by[k]['value'];assert new[by[k]['ordinal']]['value']==v,k
 assert re.findall(r'[+-]?\d+(?:-\d+)?%?',s)==re.findall(r'[+-]?\d+(?:-\d+)?%?',v),k
 assert s.count('\n')==v.count('\n'),k
 assert re.search(r'\s*$',s).group()==re.search(r'\s*$',v).group(),k
 assert TOKEN.findall(s)==TOKEN.findall(v),k
 for j,w in all_t.items():
  if by[j]['value']==s:
   if v!=w:
    e=expected_exceptions.get((k,j))
    assert e is not None and matches_exception(e,k,j,s,v,w,owners[j]),('same-English conflict',k,j)
    observed_exceptions.append(e)
   elif j not in t:reuse.append({'id':j,'newId':k,'batch':owners[j]['path'],'batchSha256':owners[j]['sha256']})
assert set(expected_exceptions)=={(e['newId'],e['priorId']) for e in observed_exceptions},'Unused context exception'
groups,ps=complete_review_scope(a,t,args.complete_group)
parents=[group+'/' for group in groups]
D=[x for x in a if x['family']=='Generated/DilemmasConfig']
prefixes={}
for prefix in ['Generated/DilemmasConfig/Dilemmas/Consequences/',"Generated/DilemmasConfig/Dilemmas/CustomScenario - Diplomacy/Entries/[Diplomacy] Children's Mine - ",'Generated/DilemmasConfig/Dilemmas/CustomScenario - Diplomacy/Entries/[Diplomacy] Seedling Farm - ']:
 s=[x for x in a if x['key'].startswith(prefix)]
 prefixes[prefix]={'total':len(s),'dispositions':sum(x['id'] in all_t for x in s),'unprocessed':sum(x['id'] not in all_t for x in s)}
v={'parents':parents,'parentFields':len(ps),'reusedRootAuthoredMappings':reuse,'generatedDilemmasDispositions':sum(x['id'] in all_t for x in D),'remainingGeneratedDilemmasFields':sum(x['id'] not in all_t for x in D),'artifact':m['artifact'],'artifactSha256':m['artifactSha256'],'authoredStrings':m['authoredStrings'],'changedStrings':m['changedStrings'],'exactOwnedOrderedValueChanges':len(delta),'intentionalUnchanged':len(t)-len(delta),'sourceTokenKinds':sorted(set(tok for k in t for tok in TOKEN.findall(by[k]['value']))),'prefixes':prefixes,'verifierSha256':sha(__file__)}
v['sameEnglishConsistencyExceptions']=observed_exceptions
v['explicitCompleteGroups']=args.complete_group
v['scopeResolverSha256']=sha(r/'tools/localization_review_scope.py')
v['originVerifierSha256']='0bd5dbe02606480005074f41b6b33f2726286afb34d77d61e86a1b485844543e'
v['baseVerifierSha256']='e25d854ec7356c63d5d4418d5f4347173f583a4ee6d3717d227f7ee4b77b8a25'
pathlib.Path(args.output).write_text(json.dumps(v,indent=2)+'\n')
print(json.dumps({k:v for k,v in v.items() if k not in ('parents','reusedRootAuthoredMappings','prefixes')},indent=2));print('complete groups/parents',len(parents),'exact prior reuse pairs',len(reuse));print('Ordered delta, readback, protection, whitespace, numeric order, exact reuse and dependency checks passed.')
