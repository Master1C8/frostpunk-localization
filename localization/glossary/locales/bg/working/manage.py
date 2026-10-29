import json,hashlib,sys,pathlib,datetime
BASE=pathlib.Path(__file__).resolve().parents[1]
SRC=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
def digest(v): return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
assert sha(SRC)==RAW
source=json.loads(SRC.read_text()); source=source if isinstance(source,list) else source['entries']
def write(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
cmd=sys.argv[1]
if cmd=='build':
 rows=[]
 for p in sorted((BASE/'working').glob('batch-*.txt')):
  for line in p.read_text().splitlines():
   if line.strip():
    term,meaning=line.split(' | ',1);rows.append({'id':source[len(rows)]['id'],'term':term,'meaning':meaning})
 write(BASE/'candidate.json',{'locale':'bg','sourceRawSha256':RAW,'entries':rows})
 write(BASE/'working/size-export.json',{'sourceLocale':'bg','entries':rows})
 print('Draft entries:',len(rows),'candidate SHA256:',sha(BASE/'candidate.json'))
elif cmd=='read':
 mode=sys.argv[2];start=int(sys.argv[3]);end=int(sys.argv[4]);target=json.loads((BASE/'candidate.json').read_text())['entries']
 for i in range(start-1,end):
  e=source[i];t=target[i] if i<len(target) else None
  print(str(i+1)+' '+e['id'])
  if mode in ['source','fidelity']:print('EN:',e['term'],'|',e['meaning'])
  if mode in ['native','fidelity']:print('BG:',t['term'],'|',t['meaning'])
elif cmd=='receipt':
 layer,dimension,start,end=sys.argv[2:6];start=int(start);end=int(end)
 target=json.loads((BASE/'candidate.json').read_text())['entries']
 paths={'rules':BASE.parents[1]/'glossary-rules.md','decisions':BASE/'decisions.json','protocol':pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/tools/codex-skills/shared/GLOSSARY-REVIEW.md')}
 r={'schemaVersion':1,'layer':layer,'reviewer':'author self-review; not independent','model':'openai/gpt-6.1-sol','reasoning':'high','dimension':dimension,'fields':['term','meaning'],'sourceRawSha256':RAW,'sourceCliParsedFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a','targetRawSha256':sha(BASE/'candidate.json'),'identities':{k:{'path':str(v),'sha256':sha(v)} for k,v in paths.items()},'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'entries':[{'id':source[i]['id'],'sourceSemanticSha256':digest(source[i]),'targetSemanticSha256':digest(target[i])} for i in range(start-1,end)],'findings':json.loads(sys.argv[6]) if len(sys.argv)>6 else [],'unread':[],'truncationGaps':[]}
 p=BASE/'review'/f'{layer}-{dimension}-{start:03}-{end:03}.json';assert not p.exists();write(p,r);print('Saved',p.name,sha(p))
