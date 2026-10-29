from pathlib import Path
import json,hashlib,sys,datetime
R=Path(__file__).resolve().parents[1]
S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(b): return hashlib.sha256(b).hexdigest()
def sem(x): return h(json.dumps({k:x[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode())
def identity():
 paths={'source':S,'rules':R.parents[1]/'glossary-rules.md','decision':R/'decisions.json','protocol':Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')}
 return {k:{'path':str(p),'sha256':h(p.read_bytes())} for k,p in paths.items()}
cmd=sys.argv[1]
if cmd=='freeze':
 name=sys.argv[2]; p=R/'review'/name;p.mkdir(parents=True,exist_ok=True)
 for filename,data in [('target.json',(R/'candidate.json').read_bytes()),('source.json',S.read_bytes())]:
  q=p/filename
  if q.exists():assert q.read_bytes()==data
  else:q.write_bytes(data)
 (p/'identities.json').write_text(json.dumps(identity(),indent=2)+'\n')
 print(name,h((p/'target.json').read_bytes()))
else:
 name,dim,start,end=sys.argv[2:6];start=int(start);end=int(end); p=R/'review'/name
 s=json.loads((p/'source.json').read_text());t=json.loads((p/'target.json').read_text())['entries']
 assert len(s)==len(t)==316
 if cmd=='read':
  print('READ',name,dim,start,end,'target',h((p/'target.json').read_bytes()))
  for i in range(start-1,end):
   a,b=s[i],t[i];assert a['id']==b['id']
   print(f"{i+1} {a['id']}")
   if dim=='fidelity':print('EN:',a['term'],'|',a['meaning'])
   print('EL:',b['term'],'|',b['meaning'])
  print('END COMPLETE',end-start+1,'entries')
 elif cmd=='receipt':
  out=p/f'{dim}-{start:03}-{end:03}.json';assert not out.exists()
  data={'layer':name,'reviewer':'same-model self-review','dimension':dim,'fields':['term','meaning'],'ordinals':[start,end],'readStatus':'complete','unreadIds':[],'truncationGaps':[],'identities':identity(),'sourceRawSha256':h((p/'source.json').read_bytes()),'targetRawSha256':h((p/'target.json').read_bytes()),'entries':[{'id':s[i]['id'],'sourceSemanticSha256':sem(s[i]),'targetSemanticSha256':sem(t[i])} for i in range(start-1,end)],'findings':json.loads(sys.argv[6]),'recordedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
  out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');print('receipt',out.name,len(data['entries']))
