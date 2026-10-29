import json,pathlib,sys,hashlib
root=pathlib.Path(__file__).resolve().parents[1]
src=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
assert hashlib.sha256(src.read_bytes()).hexdigest()=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
s=json.loads(src.read_text()); p=root/'candidate.json'
d=json.loads(p.read_text()) if p.exists() else {'locale':'sr','sourceRawSha256':hashlib.sha256(src.read_bytes()).hexdigest(),'entries':[]}
rows=[x.split('\t') for x in sys.stdin.read().splitlines() if x]
start=len(d['entries']); assert all(len(x)==2 and all(x) for x in rows)
for e,(t,m) in zip(s[start:start+len(rows)],rows): d['entries'].append({'id':e['id'],'term':t,'meaning':m})
assert len(d['entries'])==start+len(rows)
p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
(root/'working/size-export.json').write_text(json.dumps({'sourceLocale':'sr','entries':d['entries']},ensure_ascii=False,indent=2)+'\n')
cp={'draftedIds':[e['id'] for e in d['entries']],'sourceRawSha256':d['sourceRawSha256'],'targetSha256':hashlib.sha256(p.read_bytes()).hexdigest(),'draftCount':len(d['entries']),'fullReviewLayersCompleted':0}
(root/'working/checkpoint.json').write_text(json.dumps(cp,indent=2)+'\n')
print('Saved',len(d['entries']))
