import hashlib,json,sys
from datetime import datetime,timezone
from pathlib import Path
r=Path(__file__).resolve().parent.parent
dim=sys.argv[1]
base=json.loads((r/f'review/L1-{dim}-001-064-initial.json').read_text())
s=json.loads(Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json').read_text())
t=json.loads((r/'candidate.json').read_text())['entries']
positions=json.loads((r/'review/L1-correction-batch.json').read_text())['dependencyClosurePositions']
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
base['recordedAt']=datetime.now(timezone.utc).isoformat()
base['targetRawSha256']=hashlib.sha256((r/'candidate.json').read_bytes()).hexdigest()
base['rows']=[{'position':i,'id':s[i-1]['id'],'sourceSemanticSha256':digest({k:s[i-1][k] for k in ('id','term','meaning')}),'targetSemanticSha256':digest(t[i-1])} for i in positions]
base['correctionBatch']='L1-correction-batch.json'
base['result']='Clean current dependency closure after actual complete reread.'
with (r/f'review/L1-{dim}-closure-correction-1.json').open('x') as f:json.dump(base,f,ensure_ascii=False,indent=2);f.write('\n')
print(dim,len(positions))
