import json,hashlib,sys,datetime
from pathlib import Path
P=Path(__file__).resolve().parents[1]
S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(b): return hashlib.sha256(b).hexdigest()
def sem(e): return sha(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def identity(path):
 p=Path(path);return {'path':str(p),'sha256':sha(p.read_bytes())}
rules=[P.parents[1]/'glossary-rules.md',P/'decisions.json',P/'working/review_protocol.json',Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')]
cmd,layer,dim,snapshot,lo,hi=sys.argv[1:7]; lo=int(lo);hi=int(hi)
s=json.loads(S.read_bytes()); t=json.loads((P/snapshot).read_bytes())['entries']; assert len(s)==len(t)==316
if cmd=='show':
 for i in range(lo-1,hi):
  a,b=s[i],t[i]; assert a['id']==b['id']; print(f"{i+1} {a['id']}")
  if dim=='fidelity_concepts':print('EN '+a['term']+' | '+a['meaning'])
  print('TH '+b['term']+' | '+b['meaning'])
elif cmd=='receipt':
 finding=json.loads(sys.argv[7]) if len(sys.argv)>7 else []
 data={'kind':'editorial self-review; not independent','layer':layer,'dimension':dim,'fields':['term','meaning'],'rangeInclusive':[lo,hi],'source':identity(S),'targetSnapshot':identity(P/snapshot),'rules':[identity(p) for p in rules],'readCoverage':[{'id':s[i]['id'],'sourceSemanticSha256':sem(s[i]),'targetSemanticSha256':sem(t[i])} for i in range(lo-1,hi)],'findings':finding,'unreadIds':[],'truncationGaps':[],'recordedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 out=P/'review'/layer/(dim+'-'+str(lo).zfill(3)+'-'+str(hi).zfill(3)+'-'+Path(snapshot).stem+'.json');out.parent.mkdir(parents=True,exist_ok=True)
 with out.open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
 print('Recorded',layer,dim,lo,hi,len(finding),'findings')
