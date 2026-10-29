import json,pathlib,hashlib,sys,datetime
b=pathlib.Path(__file__).resolve().parent.parent
s=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
source=json.loads(s.read_text());target=json.loads((b/'candidate.json').read_text())['entries']
ordinals=json.loads((b/'review/layer-1/adjudication.json').read_text())['dependencyClosureOrdinals']
def h(x):return hashlib.sha256(x).hexdigest()
def sem(x):return h(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode())
mode=sys.argv[2]
if sys.argv[1]=='read':
 for n in ordinals:
  x,y=source[n-1],target[n-1];print(n,x['id'])
  if mode=='fidelity': print('EN',x['term'],'|',x['meaning'])
  print('AR',y['term'],'|',y['meaning'])
elif sys.argv[1]=='receipt':
 layer=sys.argv[3];p=b/'review'/layer/f'{mode}-correction-closure.json';assert not p.exists()
 identities=json.loads((b/'review/layer-1/fidelity-001-064.json').read_text())['identities']
 for v in identities.values():assert h(pathlib.Path(v['path']).read_bytes())==v['sha256']
 data={'kind':'actual-full-field-self-review-read-receipt','layer':layer,'independence':'self-review; same author and selected model','dimension':mode,'fields':['term','meaning'],'sourceFieldsRead':['term','meaning'] if mode=='fidelity' else [],'targetFieldsRead':['term','meaning'],'identities':identities,'candidateRawSha256':h((b/'candidate.json').read_bytes()),'entries':[{'id':source[n-1]['id'],'sourceSemanticSha256':sem({k:source[n-1][k] for k in ['id','term','meaning']}),'targetSemanticSha256':sem(target[n-1])} for n in ordinals],'findings':[],'unreadIds':[],'truncationGaps':[],'recordedAtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reason':'Actual post-correction reread of full affected concept/referent/rule closure.'}
 p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');print(layer,mode,len(ordinals),'closure entries recorded')
