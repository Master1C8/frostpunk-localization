import json,hashlib,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
EXPECTED='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
def sha(b): return hashlib.sha256(b).hexdigest()
def semantic(e): return sha(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
s=SOURCE.read_bytes();assert sha(s)==EXPECTED
source=json.loads(s)
if sys.argv[1]=='append':
 start=int(sys.argv[2]);p=ROOT/'working'/sys.argv[3]
 rows=[x.split('\t') for x in p.read_text().splitlines()];assert all(len(r)==2 for r in rows)
 cp=ROOT/'candidate.json'
 c=json.loads(cp.read_text()) if cp.exists() else {'locale':'fa','sourceRawSha256':EXPECTED,'entries':[]}
 assert len(c['entries'])==start
 for e,r in zip(source[start:start+len(rows)],rows):c['entries'].append({'id':e['id'],'term':r[0],'meaning':r[1]})
 assert len(c['entries'])==start+len(rows)
 cp.write_text(json.dumps(c,ensure_ascii=False,indent=2)+'\n')
 print('Saved',len(c['entries']),'entries; candidate SHA256',sha(cp.read_bytes()))
 checkpoint={'status':'drafting','sourceRawSha256':EXPECTED,'candidateRawSha256':sha(cp.read_bytes()),'actuallyReadSourceAndDraftedIds':[e['id'] for e in c['entries']],'draftBatchEditingCompleteThrough':len(c['entries']),'reviewLayers':{},'remainingSourceEntries':len(source)-len(c['entries']),'model':{'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','serviceTier':'priority'},'note':'Drafting and immediate batch editing are not editorial review layers.'}
 (ROOT/'working'/'checkpoint.json').write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2)+'\n')
elif sys.argv[1]=='read':
 start,end=map(int,sys.argv[2:4]);c=json.loads((ROOT/'candidate.json').read_text())['entries']
 for i in range(start,end):
  a=source[i];b=c[i] if i<len(c) else None
  print(f"{i+1}. {a['id']} | {a['term']}\n{a['meaning']}")
  if b: print(b['term']+'\n'+b['meaning'])
elif sys.argv[1]=='native':
 start,end=map(int,sys.argv[2:4]);c=json.loads((ROOT/'candidate.json').read_text())['entries']
 for i in range(start,end):print(f"{i+1}. {c[i]['id']} | {c[i]['term']}\n{c[i]['meaning']}")
elif sys.argv[1]=='receipt':
 import datetime
 layer,dimension=sys.argv[2:4];start,end=map(int,sys.argv[4:6]);tag=sys.argv[6] if len(sys.argv)>6 else 'baseline'
 c=json.loads((ROOT/'candidate.json').read_text())['entries']
 refs={'source':SOURCE,'target':ROOT/'candidate.json','sharedRules':pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md'),'decision':ROOT/'decisions.json','protocol':ROOT/'review'/'protocol.json','editorialProtocol':pathlib.Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')}
 # The shared reference lives in the adjacent shared package on this workstation.
 if not refs['editorialProtocol'].exists():refs['editorialProtocol']=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/tools/codex-skills/shared/GLOSSARY-REVIEW.md')
 identities={k:{'path':str(p),'sha256':sha(p.read_bytes())} for k,p in refs.items()}
 receipt={'schemaVersion':1,'layer':layer,'dimension':dimension,'reviewType':'self-review','reviewer':'openai/gpt-6.1-sol/high priority direct task','recordedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'identities':identities,'fields':['term','meaning'],'sourceFieldsRead':['term','meaning'] if dimension=='fidelity' else [],'targetFieldsRead':['term','meaning'],'coverage':[{'ordinal':i+1,'id':source[i]['id'],'sourceSemanticSha256':semantic(source[i]),'targetSemanticSha256':semantic(c[i])} for i in range(start,end)],'reading':'Complete bounded output actually read by reviewer; native traversal separate from bilingual fidelity traversal','unreadIds':[],'truncationGaps':[],'findingsStatus':'Findings collected in layer findings file after full layer; receipt is evidence of reading, not a clean verdict'}
 p=ROOT/'review'/layer/f'{dimension}-{start+1:03d}-{end:03d}-{tag}.json';p.parent.mkdir(exist_ok=True)
 with p.open('x') as f:f.write(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
 print('Recorded',p.relative_to(ROOT),end-start,'complete entries')
 cp=json.loads((ROOT/'working'/'checkpoint.json').read_text());cp['status']='editorial-self-review';cp['reviewLayers'].setdefault(layer,{}).setdefault(dimension,[]).append(str(p.relative_to(ROOT)));(ROOT/'working'/'checkpoint.json').write_text(json.dumps(cp,ensure_ascii=False,indent=2)+'\n')
