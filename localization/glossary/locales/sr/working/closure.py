import json,pathlib,hashlib,sys,datetime
R=pathlib.Path(__file__).resolve().parents[1];S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(b):return hashlib.sha256(b).hexdigest()
def sem(e):return h(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode())
s=json.loads(S.read_text());t=json.loads((R/'candidate.json').read_text())['entries'];a=json.loads((R/'review/layer-1/adjudication.json').read_text());nums=a['dependencyClosureOrdinals']
mode,dim=sys.argv[1:]
if mode=='read':
 for n in nums:
  e,v=s[n-1],t[n-1];print(f"{n} {e['id']}")
  if dim=='fidelity':print('EN '+e['term']+' | '+e['meaning'])
  print('SR '+v['term']+' | '+v['meaning'])
else:
 paths={'source':S,'target':R/'candidate.json','rules':pathlib.Path('localization/glossary/glossary-rules.md'),'decisions':R/'decisions.json','protocol':R/'working/review-protocol.json','adjudication':R/'review/layer-1/adjudication.json'}
 obj={'schemaVersion':1,'layer':'1','reviewType':'self-review','dimension':dim,'reviewer':{'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','independent':False},'readAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'identities':{k:{'path':str(v.resolve()),'sha256':h(v.read_bytes())} for k,v in paths.items()},'coverage':[{'id':s[i-1]['id'],'ordinal':i,'sourceSemanticSha256':sem(s[i-1]),'targetSemanticSha256':sem(t[i-1]),'fields':['term','meaning'],'complete':True} for i in nums],'findings':json.loads(sys.stdin.read() or '[]'),'unreadIds':[],'truncationGaps':[]}
 with (R/f'review/layer-1/{dim}-closure-1.json').open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
 print('receipt',dim,len(nums))
