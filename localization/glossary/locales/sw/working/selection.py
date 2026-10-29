import json,pathlib,sys,hashlib,datetime
B=pathlib.Path(__file__).resolve().parents[1];S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
s=json.loads(S.read_text());t=json.loads((B/'candidate.json').read_text())['entries'];a=json.loads((B/'review/layer-1-adjudication.json').read_text());inds=a['repairClosureOrdinals']; mode=sys.argv[1]
if mode in ('fidelity','native'):
 for n in inds:
  e,f=s[n-1],t[n-1];print(n,e['id'])
  if mode=='fidelity':print('EN',e['term'],'|',e['meaning'])
  print('SW',f['term'],'|',f['meaning'])
elif mode=='receipt':
 d=sys.argv[2]
 def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
 def sem(e):return hashlib.sha256(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 r={'schemaVersion':1,'layer':'layer-1','dimension':d,'kind':'author-self-review','independent':False,'readCompletedAtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'identities':{'sourceRawSha256':h(S),'targetRawSha256':h(B/'candidate.json'),'rulesSha256':h(B.parents[1]/'glossary-rules.md'),'decisionSha256':h(B/'decisions.json'),'protocolSha256':h(B/'working/review-protocol.json'),'authorNotesSha256':h(B/'author-notes.json')},'fieldsRead':['source.term','source.meaning','target.term','target.meaning'] if d=='fidelity' else ['target.term','target.meaning'],'coverage':[{'id':s[i-1]['id'],'sourceSemanticSha256':sem(s[i-1]),'targetSemanticSha256':sem(t[i-1])} for i in inds],'completeFields':True,'unreadIds':[],'truncationGaps':[],'findingsAndObservation':sys.argv[3]}
 (B/f'review/layer-1-{d}-closure-repair.json').open('x').write(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(d,len(inds))
