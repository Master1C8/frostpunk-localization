import json,hashlib,pathlib,sys,datetime
BASE=pathlib.Path(__file__).resolve().parents[1]
SOURCE=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def semantic(x): return hashlib.sha256(json.dumps({k:x[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def save(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
assert digest(SOURCE)==RAW
src=json.loads(SOURCE.read_text())
p=BASE/'candidate.json'
if sys.argv[1]=='batch':
 start=int(sys.argv[2]); rows=pathlib.Path(sys.argv[3]).read_text().splitlines(); old=json.loads(p.read_text())['entries'] if p.exists() else []
 assert len(old)==start-1
 for i,row in enumerate(rows,start-1):
  term,meaning=row.split('|',1); old.append({'id':src[i]['id'],'term':term.strip(),'meaning':meaning.strip()})
 save(p,{'locale':'sw','sourceRawSha256':RAW,'entries':old})
 save(BASE/'working/size-export.json',{'sourceLocale':'sw','entries':old})
 save(BASE/'working/checkpoint.json',{'phase':'draft','model':'openai/gpt-6.1-sol','reasoning':'high','serviceTier':'priority','sourceRawSha256':RAW,'candidateSha256':digest(p),'sourceReadIds':[x['id'] for x in src[:len(old)]],'draftedAndImmediatelyEditedIds':[x['id'] for x in old],'completedSelfReviewLayers':[],'remainingSourceIds':[x['id'] for x in src[len(old):]],'note':'Drafting coverage only; no editorial review-layer credit. First automatic compaction preceded checkpoint creation; source 1–64 coverage restored from actual read summary.'})
 print('saved',len(old),'candidate',digest(p))
elif sys.argv[1]=='read':
 a,b=map(int,sys.argv[2:4]); target=json.loads(p.read_text())['entries'] if p.exists() else []
 for i in range(a-1,b):
  x=src[i]; print(f"{i+1} {x['id']}\nEN {x['term']} | {x['meaning']}")
  if sys.argv[4:] and sys.argv[4]=='pair': print('SW '+target[i]['term']+' | '+target[i]['meaning'])
elif sys.argv[1]=='native':
 a,b=map(int,sys.argv[2:4]); target=json.loads(p.read_text())['entries']
 for i in range(a-1,b): print(f"{i+1} {target[i]['id']}\n{target[i]['term']} | {target[i]['meaning']}")
