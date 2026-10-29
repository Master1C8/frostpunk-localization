from pathlib import Path
import json,hashlib
root=Path(__file__).resolve().parents[1]
src=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
b=src.read_bytes(); assert hashlib.sha256(b).hexdigest()=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
s=json.loads(b); rows=[]
for p in sorted((root/'working').glob('batch-*.tsv')):
 for l in p.read_text().splitlines():
  a=l.split('\t'); assert len(a)==2,(p,l); rows.append(a)
assert len(rows)<=len(s)
e=[{'id':x['id'],'term':t,'meaning':m} for x,(t,m) in zip(s,rows)]
o={'locale':'el','sourceRawSha256':hashlib.sha256(b).hexdigest(),'entries':e}
(root/'candidate.json').write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
(root/'working/size-export.json').write_text(json.dumps({'sourceLocale':'el','entries':e},ensure_ascii=False,indent=2)+'\n')
print('Saved',len(e),'entries',hashlib.sha256((root/'candidate.json').read_bytes()).hexdigest())
