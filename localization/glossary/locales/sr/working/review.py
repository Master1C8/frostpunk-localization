import json,pathlib,hashlib,sys,datetime
R=pathlib.Path(__file__).resolve().parents[1]; S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(b):return hashlib.sha256(b).hexdigest()
def sem(e):return h(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode())
s=json.loads(S.read_text());t=json.loads((R/'candidate.json').read_text())['entries']
mode,layer,dim,a,b=sys.argv[1:];a=int(a);b=int(b)
assert dim in ('fidelity','native'); assert 1<=a<=b<=316
if mode=='read':
 for i in range(a-1,b):
  e,v=s[i],t[i]
  print(f"{i+1} {e['id']}")
  if dim=='fidelity':print('EN '+e['term']+' | '+e['meaning'])
  print('SR '+v['term']+' | '+v['meaning'])
elif mode=='receipt':
 findings=json.loads(sys.stdin.read() or '[]')
 paths={'source':S,'target':R/'candidate.json','rules':pathlib.Path('localization/glossary/glossary-rules.md'),'decisions':R/'decisions.json','protocol':R/'working/review-protocol.json'}
 p=R/f'review/layer-{layer}/{dim}-{a:03}-{b:03}.json';p.parent.mkdir(parents=True,exist_ok=True)
 obj={'schemaVersion':1,'layer':layer,'reviewType':'self-review','dimension':dim,'reviewer':{'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','independent':False},'readAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'identities':{k:{'path':str(v.resolve()),'sha256':h(v.read_bytes())} for k,v in paths.items()},'coverage':[{'id':s[i]['id'],'ordinal':i+1,'sourceSemanticSha256':sem(s[i]),'targetSemanticSha256':sem(t[i]),'fields':['term','meaning'],'complete':True} for i in range(a-1,b)],'findings':findings,'unreadIds':[],'truncationGaps':[]}
 with p.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
 print(str(p),len(obj['coverage']))
else:raise ValueError(mode)
