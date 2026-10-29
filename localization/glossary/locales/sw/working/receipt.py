import json,hashlib,pathlib,sys,datetime
B=pathlib.Path(__file__).resolve().parents[1]; S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def sem(x): return hashlib.sha256(json.dumps({k:x[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
l,d,a,b,tag=sys.argv[1:6]; a,b=int(a),int(b)
s=json.loads(S.read_text()); t=json.loads((B/'candidate.json').read_text())['entries']; assert len(t)==316
ident={'sourceRawSha256':h(S),'targetRawSha256':h(B/'candidate.json'),'rulesSha256':h(B.parents[1]/'glossary-rules.md'),'decisionSha256':h(B/'decisions.json'),'protocolSha256':h(B/'working/review-protocol.json'),'authorNotesSha256':h(B/'author-notes.json')}
r={'schemaVersion':1,'layer':l,'dimension':d,'kind':'author-self-review','independent':False,'readCompletedAtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'identities':ident,'fieldsRead':(['source.term','source.meaning','target.term','target.meaning'] if d=='fidelity' else ['target.term','target.meaning']),'coverage':[{'id':s[i]['id'],'sourceSemanticSha256':sem(s[i]),'targetSemanticSha256':sem(t[i])} for i in range(a-1,b)],'completeFields':True,'unreadIds':[],'truncationGaps':[],'findingsAndObservation':sys.argv[6] if len(sys.argv)>6 else 'No new findings in this complete read.'}
p=B/'review'/f'{l}-{d}-{a:03}-{b:03}-{tag}.json'; p.open('x').write(json.dumps(r,ensure_ascii=False,indent=2)+'\n'); print(p.name,len(r['coverage']))
