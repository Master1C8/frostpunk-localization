import json,hashlib,sys,datetime
from pathlib import Path
b=Path(__file__).resolve().parents[1];sf=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json');cf=b/'candidate.json';s=json.loads(sf.read_text());t=json.loads(cf.read_text())['entries'];ns=json.loads((b/'working/closure-1.json').read_text())['numbers'];H=lambda x:hashlib.sha256(x).hexdigest();sem=lambda x:H(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode());mode,dim=sys.argv[1:3]
if mode=='read':
 for n in ns:
  a,z=s[n-1],t[n-1]
  if dim=='fidelity':print(f"{n} {a['id']}\nEN {a['term']} | {a['meaning']}\nFIL {z['term']} | {z['meaning']}")
  else:print(f"{n} {z['id']} | {z['term']} | {z['meaning']}")
else:
 rows=[{'id':s[n-1]['id'],'sourceSemanticSha256':sem({k:s[n-1][k] for k in ['term','meaning']}),'targetSemanticSha256':sem({k:t[n-1][k] for k in ['term','meaning']}),'fields':['term','meaning'],'dimension':dim} for n in ns]
 r={'schemaVersion':1,'layer':'layer-1','reviewType':'self-review dependency reread','dimension':dim,'sourceRawSha256':H(sf.read_bytes()),'targetRawSha256':H(cf.read_bytes()),'protocolSha256':H((b/'review/protocol.json').read_bytes()),'identities':json.loads((b/'review/protocol.json').read_text())['identities'],'correctionRecord':'review/layer-1-corrections.json','readCoverage':rows,'unreadIds':[],'truncationGaps':[],'findings':[],'reviewedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 out=b/f'review/layer-1/repair-1-{dim}.json';assert not out.exists();out.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print('Closure reread receipt',dim,len(rows))
