import json,pathlib,sys,hashlib
p=pathlib.Path(__file__).resolve().parent.parent
src=json.loads(pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json').read_text())
n=int(sys.argv[1]); start=(n-1)*64
rows=[x.split('\t') for x in (p/f'working/batch-{n:02}.tsv').read_text().splitlines()]
assert len(rows)==min(64,len(src)-start) and all(len(x)==2 for x in rows)
f=p/'candidate.json'; data=json.loads(f.read_text()); assert len(data['entries'])==start
for s,(t,m) in zip(src[start:],rows):data['entries'].append(dict(id=s['id'],term=t,meaning=m))
f.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
(p/'working/size-export.json').write_text(json.dumps({'sourceLocale':'nl','entries':data['entries']},ensure_ascii=False,indent=2)+'\n')
c=json.loads((p/'working/checkpoint.json').read_text());c.update(actuallyReadSourceIds=[e['id'] for e in src[:start+len(rows)]],draftedIds=[e['id'] for e in data['entries']],candidateSha256=hashlib.sha256(f.read_bytes()).hexdigest(),draftBatchImmediateEdit=f'Batches 1–{n}: complete bilingual fidelity and Dutch grammar check during drafting; not full editorial review layers.')
(p/'working/checkpoint.json').write_text(json.dumps(c,ensure_ascii=False,indent=2)+'\n')
print('Saved',len(data['entries']))
