import json,hashlib,pathlib,sys,datetime
B=pathlib.Path(__file__).resolve().parent.parent
S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(b):return hashlib.sha256(b).hexdigest()
def objsha(x):return sha(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def write(p,x):
 assert not p.exists(),p
 p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
rules=[pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md'),B/'decisions.json',pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/docs/GLOSSARY-WORKFLOW.md'),pathlib.Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')]
if sys.argv[1]=='init':
 for name in ['layer-1','layer-2']:
  d=B/'review'/name;d.mkdir(exist_ok=True)
  (d/'baseline-candidate.json').write_bytes((B/'candidate.json').read_bytes())
 p=B/'review/protocol.json'
 write(p,dict(version=1,kind='Two distinct full editorial self-review layers; no independence claimed',model='openai/gpt-6.1-sol',reasoning='high',serviceTier='priority',dimensions={'fidelity':'Read complete English and Indonesian term and meaning for every entry; check semantic/concept uses, scope, agency, evidence and referents.','native':'Separate complete Indonesian-only traversal of term and meaning; check idiom, grammar, agreement and term consistency.'},corrections='Collect the full layer before adjudicating one correction batch. Changes require actual dependency-closure rereads in both dimensions of both layers. Unchanged hashes alone do not prove editorial quality.',rules=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in rules],sourceRawSha256=sha(S.read_bytes()),sourceParsedFingerprint='d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',fields=['term','meaning'],truncationPolicy='No receipt for truncated or unread fields. Output ranges contain whole entries.'))
 print('Frozen both layer baselines; protocol',sha(p.read_bytes()))
else:
 action,layer,dim,a,z=sys.argv[1:6];a=int(a);z=int(z)
 ss=json.loads(S.read_bytes());p=B/'review'/layer/'current-candidate.json';p=p if p.exists() else B/'review'/layer/'baseline-candidate.json';tt=json.loads(p.read_bytes())['entries']
 indices=list(range(a-1,z))
 if action.endswith('-closure'):
  closure=json.loads((B/'review/layer-1/correction-batch.json').read_text())['dependencyClosureIds']
  indices=[i for i,s in enumerate(ss) if s['id'] in closure]
 if action.startswith('read'):
  for i in indices:
   s,t=ss[i],tt[i];assert s['id']==t['id']
   print(f"{i+1} {s['id']}")
   if dim=='fidelity':print('EN:',s['term'],'|',s['meaning'])
   print('ID:',t['term'],'|',t['meaning'])
 elif action.startswith('receipt'):
  note=json.loads(sys.argv[6]); rows=[]
  for i in indices:
   s,t=ss[i],tt[i]
   rows.append(dict(id=s['id'],fields=['term','meaning'],sourceFieldHashes={k:objsha(s[k]) for k in ['term','meaning']},targetFieldHashes={k:objsha(t[k]) for k in ['term','meaning']},sourceSemanticHash=objsha({k:s[k] for k in ['id','term','meaning']}),targetSemanticHash=objsha(t)))
  write(B/'review'/layer/(f'{dim}-closure-current.json' if action.endswith('-closure') else f'{dim}-{a:03}-{z:03}.json'),dict(layer=layer,reviewType='self-review',dimension=dim,readComplete=True,unreadIds=[],truncationGaps=[],sourceRawSha256=sha(S.read_bytes()),targetFileSha256=sha(p.read_bytes()),protocolSha256=sha((B/'review/protocol.json').read_bytes()),ruleIdentities=[dict(path=str(p),sha256=sha(p.read_bytes())) for p in rules],entryCoverage=rows,findings=note,recordedAt=datetime.datetime.now(datetime.timezone.utc).isoformat()))
  print('Immutable receipt saved:',layer,dim,a,z)
