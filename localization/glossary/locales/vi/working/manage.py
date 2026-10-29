import json,hashlib,sys
from pathlib import Path
ROOT=Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/vi')
SOURCE=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(b):return hashlib.sha256(b).hexdigest()
def hobj(x):return sha(json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode())
def load(p):return json.loads(p.read_text())
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
s=load(SOURCE);s=s if isinstance(s,list) else s['entries']
assert sha(SOURCE.read_bytes())=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
if sys.argv[1]=='append':
 start=int(sys.argv[2]); rows=load(ROOT/'working'/sys.argv[3]); p=ROOT/'candidate.json'
 d=load(p) if p.exists() else {'locale':'vi','sourceRawSha256':sha(SOURCE.read_bytes()),'entries':[]}
 assert len(d['entries'])==start-1
 for src,pair in zip(s[start-1:],rows):
  assert len(pair)==2 and all(isinstance(v,str) and v.strip() for v in pair)
  d['entries'].append({'id':src['id'],'term':pair[0],'meaning':pair[1]})
 put(p,d);put(ROOT/'working/size-export.json',{'sourceLocale':'vi','entries':d['entries']})
 print('saved',len(d['entries']),'candidate',sha(p.read_bytes()))
elif sys.argv[1]=='read':
 mode=sys.argv[2];a=int(sys.argv[3]);b=int(sys.argv[4]);target=load(ROOT/'candidate.json')['entries'] if mode!='source' else []
 for i in range(a-1,b):
  x=s[i]
  if mode=='source': print(f"{i+1}|{x['id']}|{x['term']}|{x['meaning']}")
  elif mode=='fidelity':
   y=target[i];print(f"{i+1}|{x['id']}\nEN {x['term']} — {x['meaning']}\nVI {y['term']} — {y['meaning']}")
  else:
   y=target[i];print(f"{i+1}|{y['id']}|{y['term']}|{y['meaning']}")
elif sys.argv[1]=='receipt':
 layer,dim,a,b,note=sys.argv[2:];a=int(a);b=int(b);target=load(ROOT/'candidate.json')['entries'];paths=['/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md','/Users/antonkrutov/Desktop/SiteForMods/docs/GLOSSARY-WORKFLOW.md','/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md',str(ROOT/'decisions.json'),str(ROOT/'author-notes.json')]
 receipt={'schemaVersion':1,'layer':layer,'dimension':dim,'reviewType':'author self-review; not independent','model':'openai/gpt-6.1-sol','reasoning':'high','sourceRawSha256':sha(SOURCE.read_bytes()),'sourceCliFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a','candidateRawSha256':sha((ROOT/'candidate.json').read_bytes()),'inputs':{p:sha(Path(p).read_bytes()) for p in paths},'fields':['term','meaning'],'reviewedEntries':[{'ordinal':i+1,'id':s[i]['id'],'sourceSemanticSha256':hobj(s[i]),'targetSemanticSha256':hobj(target[i])} for i in range(a-1,b)],'actualEditorialObservation':note,'unreadIds':[],'truncationGaps':[]}
 p=ROOT/'review'/f'{layer}-{dim}-{a:03}-{b:03}.json';assert not p.exists();put(p,receipt);print('receipt',p.name,sha(p.read_bytes()))
