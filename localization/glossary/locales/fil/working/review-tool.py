import json,hashlib,sys,datetime
from pathlib import Path
b=Path(__file__).resolve().parents[1];sfile=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json');s=json.loads(sfile.read_text());cfile=b/'candidate.json';c=json.loads(cfile.read_text());t=c['entries']; H=lambda x:hashlib.sha256(x).hexdigest();sem=lambda x:H(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
a=sys.argv; mode,layer,dim,start,end=a[1:6];start=int(start);end=int(end)
if mode=='read':
 for i in range(start-1,end):
  e,f=s[i],t[i]
  if dim=='fidelity': print(f"{i+1} {e['id']}\nEN {e['term']} | {e['meaning']}\nFIL {f['term']} | {f['meaning']}")
  else:print(f"{i+1} {f['id']} | {f['term']} | {f['meaning']}")
else:
 finding=json.loads(a[6]) if len(a)>6 else []
 p=b/'review'/layer;p.mkdir(exist_ok=True)
 identity=json.loads((b/'review/protocol.json').read_text())['identities']
 rows=[{'id':s[i]['id'],'sourceSemanticSha256':sem({'term':s[i]['term'],'meaning':s[i]['meaning']}),'targetSemanticSha256':sem({'term':t[i]['term'],'meaning':t[i]['meaning']}),'fields':['term','meaning'],'dimension':dim} for i in range(start-1,end)]
 receipt={'schemaVersion':1,'layer':layer,'reviewType':'self-review','dimension':dim,'sourceRawSha256':H(sfile.read_bytes()),'targetRawSha256':H(cfile.read_bytes()),'protocolSha256':H((b/'review/protocol.json').read_bytes()),'identities':identity,'readCoverage':rows,'unreadIds':[],'truncationGaps':[],'findings':finding,'reviewedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 out=p/f'{dim}-{start:03}-{end:03}.json';assert not out.exists();out.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
 cp=json.loads((b/'working/checkpoint.json').read_text());cp['selfReview'][layer][dim]+=[r['id'] for r in rows];cp['phase']=f'{layer} {dim} through {end}';(b/'working/checkpoint.json').write_text(json.dumps(cp,ensure_ascii=False,indent=2)+'\n');print('Receipt',out.name,len(rows))
