import json,hashlib,sys,pathlib
base=pathlib.Path(__file__).resolve().parent.parent
src=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
raw=src.read_bytes(); assert hashlib.sha256(raw).hexdigest()=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
s=json.loads(raw)
out=base/'candidate.json'
c=json.loads(out.read_text()) if out.exists() else {'locale':'hu','sourceRawSha256':hashlib.sha256(raw).hexdigest(),'entries':[]}
start=int(sys.argv[1]); b=json.loads(pathlib.Path(sys.argv[2]).read_text()); assert len(c['entries'])==start
for e,t in zip(s[start:start+len(b)],b):
 assert len(t)==2 and all(isinstance(v,str) and v for v in t)
 c['entries'].append({'id':e['id'],'term':t[0],'meaning':t[1]})
assert len(c['entries'])==start+len(b)
out.write_text(json.dumps(c,ensure_ascii=False,indent=2)+'\n')
print('Saved',len(c['entries']),'entries; target SHA256',hashlib.sha256(out.read_bytes()).hexdigest())
