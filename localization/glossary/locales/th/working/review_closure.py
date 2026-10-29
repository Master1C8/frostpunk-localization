import json,hashlib,sys,datetime
from pathlib import Path
P=Path(__file__).resolve().parents[1];S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(b):return hashlib.sha256(b).hexdigest()
def sem(e):return sha(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def identity(p):return {'path':str(p),'sha256':sha(p.read_bytes())}
cmd,layer,dim,part=sys.argv[1:5];part=int(part)
a=json.loads(S.read_bytes());b=json.loads((P/'working/draft-v2.json').read_bytes())['entries'];ordinals=json.loads((P/'review/layer-1/adjudication.json').read_bytes())['closureOrdinals'][(part-1)*34:part*34]
if cmd=='show':
 for n in ordinals:
  x,y=a[n-1],b[n-1];print(n,x['id'])
  if dim=='fidelity_concepts':print('EN '+x['term']+' | '+x['meaning'])
  print('TH '+y['term']+' | '+y['meaning'])
else:
 rules=[P.parents[1]/'glossary-rules.md',P/'decisions.json',P/'working/review_protocol.json',Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')]
 d={'kind':'editorial self-review; correction dependency closure reread; not independent','layer':layer,'dimension':dim,'fields':['term','meaning'],'source':identity(S),'targetSnapshot':identity(P/'working/draft-v2.json'),'rules':[identity(p) for p in rules],'readCoverage':[{'id':a[n-1]['id'],'sourceSemanticSha256':sem(a[n-1]),'targetSemanticSha256':sem(b[n-1])} for n in ordinals],'findings':[],'unreadIds':[],'truncationGaps':[],'recordedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 with (P/'review'/layer/(dim+'-closure-'+str(part)+'-draft-v2.json')).open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
 print('Recorded',layer,dim,'closure',part,len(ordinals))
