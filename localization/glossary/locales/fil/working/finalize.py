from pathlib import Path
import json, hashlib
from datetime import datetime, timezone
B=Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/fil')
S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text())
def put(p,d): p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def sem(e): return hashlib.sha256(json.dumps({k:e[k] for k in ['term','meaning']},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def link(p): return {'path':str(p.relative_to(B)),'sha256':h(p)}
s=load(S); c=load(B/'candidate.json'); entries=c['entries']; ids=[e['id'] for e in s]; src={e['id']:e for e in s}; tgt={e['id']:e for e in entries}
assert len(ids)==len(set(ids))==len(entries)==316
assert ids==[e['id'] for e in entries]
assert set(c)=={'locale','sourceRawSha256','entries'} and c['locale']=='fil' and c['sourceRawSha256']==h(S)
assert all(set(e)=={'id','term','meaning'} and all(isinstance(e[k],str) and e[k].strip() for k in e) for e in entries)
p=load(B/'review/protocol.json'); corr=load(B/'review/layer-1-corrections.json'); closure=set(corr['invalidatedIds']); changed={e['id'] for e in corr['changes']}
assert len(closure)==53 and len(changed)==15 and changed<=closure and corr['afterTargetRawSha256']==h(B/'candidate.json')
for identity in p['identities'].values():
 path=Path(identity['path'])
 if not path.is_absolute(): path=Path('/Users/antonkrutov/Desktop/frostpunk')/path
 assert h(path)==identity['sha256'],str(path)
now=datetime.now(timezone.utc).isoformat()
report={'schemaVersion':1,'locale':'fil','status':'complete-clean-self-review','reviewType':'Two distinct full editorial self-review layers by the same author; not independent review','sourceRawSha256':h(S),'targetRawSha256':h(B/'candidate.json'),'protocol':link(B/'review/protocol.json'),'identities':p['identities'],'entryCount':316,'fields':['term','meaning'],'layers':{},'correctionHistory':link(B/'review/layer-1-corrections.json'),'correctionResolution':{'historicalRecordStatus':'The immutable correction record captures the pre-reread state. Both dependency dimensions are now complete.','changedEntryCount':15,'dependencyClosureCount':53,'ruleChanges':[],'decisionChanges':[],'currentOutstandingFindings':[]},'unreadIds':[],'truncationGaps':[],'structuralValidation':'Exact candidate keys, 316 unique source IDs in original order, nonempty term/meaning; structural checks do not establish editorial quality.','sizeReport':link(B/'review/size-report.json'),'completedAt':now}
for layer in ['layer-1','layer-2']:
 report['layers'][layer]={'status':'clean-current','dimensions':{}}
 for dim in ['fidelity','native']:
  current={}; retained=[]; new=[]; receipts=[]
  paths=sorted((B/'review'/layer).glob(dim+'-*.json'))
  assert len(paths)==5
  for path in paths:
   d=load(path); assert d['dimension']==dim and d['layer']==layer
   assert d['sourceRawSha256']==h(S) and d['protocolSha256']==h(B/'review/protocol.json') and d['identities']==p['identities']
   assert not d['unreadIds'] and not d['truncationGaps']
   if layer=='layer-2': assert not d['findings'] and d['targetRawSha256']==h(B/'candidate.json')
   receipts.append(link(path))
   for row in d['readCoverage']:
    i=row['id']; assert row['fields']==['term','meaning'] and row['dimension']==dim
    assert row['sourceSemanticSha256']==sem(src[i])
    if layer=='layer-1' and i in closure: continue
    assert row['targetSemanticSha256']==sem(tgt[i])
    assert i not in current; current[i]=row
    (retained if layer=='layer-1' else new).append(i)
  if layer=='layer-1':
   path=B/'review'/layer/('repair-1-'+dim+'.json'); d=load(path)
   assert not d['findings'] and not d['unreadIds'] and not d['truncationGaps']
   assert d['targetRawSha256']==h(B/'candidate.json') and d['sourceRawSha256']==h(S)
   assert d['identities']==p['identities'] and d['protocolSha256']==h(B/'review/protocol.json')
   assert {r['id'] for r in d['readCoverage']}==closure
   receipts.append(link(path))
   for row in d['readCoverage']:
    i=row['id']; assert row['sourceSemanticSha256']==sem(src[i]) and row['targetSemanticSha256']==sem(tgt[i])
    assert row['fields']==['term','meaning'] and row['dimension']==dim and i not in current
    current[i]=row; new.append(i)
  assert set(current)==set(ids)
  report['layers'][layer]['dimensions'][dim]={'status':'complete-clean-current','count':len(current),'receipts':receipts,'retainedCount':len(retained),'retainedIds':[i for i in ids if i in retained],'newReadCount':len(new),'newReadIds':[i for i in ids if i in new],'currentCoverage':[current[i] for i in ids],'unreadIds':[],'truncationGaps':[],'outstandingFindings':[]}
# All historical findings were accepted in the one adjudicated correction batch.
for path in (B/'review/layer-1').glob('*.json'):
 for f in load(path)['findings']:
  fids=f.get('ids',[f.get('id')]); assert set(fids)<=changed
put(B/'review/final-coverage.json',report)
n=load(B/'author-notes.json')
n['mappings']={e['id']:{'en':src[e['id']]['term'],'fil':e['term']} for e in entries}
n['finalCandidate']={'count':316,'sha256':h(B/'candidate.json'),'complete':True}
n['reviewStatus']='Two distinct full self-review layers complete and clean on the current candidate; each includes complete bilingual fidelity and separate complete Filipino-only reading. Not independent review.'
n['reviewEvidence']=link(B/'review/final-coverage.json')
n['corrections']={'adjudicatedBatches':1,'changedEntries':15,'rereadDependencyClosure':53,'record':link(B/'review/layer-1-corrections.json')}
n['size']={'report':link(B/'review/size-report.json'),'referenceTokens':14570,'candidateFileTokens':18410,'encoding':'o200k_base','interpretation':'Text size only; not usage or billing. Largest five complete paired descriptions reviewed again after measurement. No compression: explicit speaker, role, kinship and care-function qualifications are required source facts.'}
n['outstandingIssues']=[]
put(B/'author-notes.json',n)
cp=load(B/'working/checkpoint.json'); cp.update({'phase':'complete','candidateSha256':h(B/'candidate.json'),'candidateRawSha256':h(B/'candidate.json'),'sourceRawSha256':h(S),'remaining':[],'invalidatedIds':[],'finalCoverage':link(B/'review/final-coverage.json'),'completedAt':now})
put(B/'working/checkpoint.json',cp)
print(json.dumps({'status':'PASS','entries':316,'changedEntries':15,'closureReread':53,'layer1':{'fidelity':316,'native':316,'retainedPerDimension':263,'newPerDimension':53},'layer2':{'fidelity':316,'native':316,'newPerDimension':316},'outstandingFindings':0,'candidateSha256':h(B/'candidate.json'),'finalCoverageSha256':h(B/'review/final-coverage.json')},indent=2))
