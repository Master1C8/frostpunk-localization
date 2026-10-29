import json,hashlib,pathlib,sys,datetime
BASE=pathlib.Path(__file__).resolve().parent.parent
SRC=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(b): return hashlib.sha256(b).hexdigest()
def enc(x): return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def write(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
src=json.loads(SRC.read_text()); raw=sha(SRC.read_bytes())
assert raw=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
if sys.argv[1]=='append':
 start=int(sys.argv[2]); rows=pathlib.Path(sys.argv[3]).read_text().splitlines()
 p=BASE/'candidate.json'; obj=json.loads(p.read_text()) if p.exists() else {'locale':'ar','sourceRawSha256':raw,'entries':[]}
 assert len(obj['entries'])==start-1
 for i,line in enumerate(rows,start-1):
  term,meaning=line.split('\t'); assert term and meaning
  obj['entries'].append({'id':src[i]['id'],'term':term,'meaning':meaning})
 write(p,obj); write(BASE/'working/size-export.json',{'sourceLocale':'ar','entries':obj['entries']})
 print('draft',len(obj['entries']),'candidate sha256',sha(p.read_bytes()))
elif sys.argv[1]=='read':
 a,b=map(int,sys.argv[2:4]); mode=sys.argv[4]
 tgt=json.loads((BASE/'candidate.json').read_text())['entries'] if mode!='source' else None
 for i in range(a-1,b):
  s=src[i]; print(f'{i+1} {s["id"]}')
  if mode!='native': print('EN',s['term'],'|',s['meaning'])
  if tgt is not None: print('AR',tgt[i]['term'],'|',tgt[i]['meaning'])
