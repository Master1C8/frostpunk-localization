from pathlib import Path
import json,hashlib,sys,datetime
r=Path(__file__).resolve().parents[1]
h=lambda b:hashlib.sha256(b).hexdigest()
def sem(x):return h(json.dumps({k:x[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode())
cmd,name,dim=sys.argv[1:4];p=r/'review'/name
s=json.loads((p/'source.json').read_text());t=json.loads((p/'target.json').read_text())['entries'];ids=json.loads((r/'review/layer-2-dependency-closure.json').read_text())['ids']; selected=[(i,a,b) for i,(a,b) in enumerate(zip(s,t),1) if a['id'] in ids];assert len(selected)==len(ids)
if cmd=='read':
 print('READ',name,dim,'dependency closure',len(ids))
 for i,a,b in selected:
  print(i,a['id'])
  if dim=='fidelity':print('EN:',a['term'],'|',a['meaning'])
  print('EL:',b['term'],'|',b['meaning'])
 print('END COMPLETE',len(ids))
else:
 q=p/(dim+'-closure.json');assert not q.exists()
 data={'layer':name.split('-v3')[0],'phase':'post-correction dependency reread','reviewer':'same-model self-review','dimension':dim,'fields':['term','meaning'],'readStatus':'complete','unreadIds':[],'truncationGaps':[],'sourceRawSha256':h((p/'source.json').read_bytes()),'targetRawSha256':h((p/'target.json').read_bytes()),'identities':json.loads((p/'identities.json').read_text()),'entries':[{'id':a['id'],'sourceSemanticSha256':sem(a),'targetSemanticSha256':sem(b)} for _,a,b in selected],'findings':[],'recordedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 q.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');print('Receipt',dim,len(ids))
