import json,pathlib,hashlib,sys,datetime
B=pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/hi')
S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
R=pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md')
P=pathlib.Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sem(e):return hashlib.sha256(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def identities():return {'sourceRawSha256':sha(S),'sourceParsedFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a','targetRawSha256':sha(B/'candidate.json'),'rulesSha256':sha(R),'decisionSha256':sha(B/'decisions.json'),'protocolSha256':sha(P),'localProtocolSha256':sha(B/'working/review-plan.json'),'authorNotesSha256':sha(B/'author-notes.json')}
s=json.loads(S.read_text());t=json.loads((B/'candidate.json').read_text())['entries'];mode=sys.argv[1]
if mode in ('read','selected'):
 layer,dim=sys.argv[2],sys.argv[3]
 if mode=='read':
  lo,hi=int(sys.argv[4]),int(sys.argv[5]);indices=list(range(lo-1,hi))
 else:
  selected=json.loads((B/'working/repair-ids.json').read_text());indices=[i for i,e in enumerate(s) if e['id'] in selected];lo,hi=1,len(indices)
 ids=[]
 for i in indices:
  e,v=s[i],t[i];assert e['id']==v['id'];ids.append(e['id'])
  print(f"{i+1} {e['id']}")
  if dim=='fidelity':print('EN TERM: '+e['term']+'\nEN MEANING: '+e['meaning'])
  print('HI TERM: '+v['term']+'\nHI MEANING: '+v['meaning']+'\n')
 pending=dict(layer=layer,dimension=dim,range=[lo,hi],ids=ids,inputIdentities=identities(),entries=[{'id':s[i]['id'],'sourceSemanticSha256':sem(s[i]),'targetSemanticSha256':sem(t[i])} for i in indices],selectionMode=mode,sourceIndices=[i+1 for i in indices],fields=['term','meaning'],sourceFieldsRead=['term','meaning'] if dim=='fidelity' else [],targetFieldsRead=['term','meaning'])
 (B/'working/pending-read.json').write_text(json.dumps(pending,ensure_ascii=False,indent=2)+'\n')
elif mode=='receipt':
 pending=json.loads((B/'working/pending-read.json').read_text());assert pending['inputIdentities']==identities();pending.update(kind='editorial-self-review-read-receipt',reviewer='same-author; self-review, not independent',completedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),completeOutputRead=True,truncationGaps=[],unreadIds=[],findings=json.loads(sys.argv[2]));d=B/'review'/('layer-'+pending['layer']);d.mkdir(parents=True,exist_ok=True);p=d/(pending['dimension']+'-'+str(pending['range'][0]).zfill(3)+'-'+str(pending['range'][1]).zfill(3)+'.json');assert not p.exists();p.write_text(json.dumps(pending,ensure_ascii=False,indent=2)+'\n');print('Recorded',str(p))
