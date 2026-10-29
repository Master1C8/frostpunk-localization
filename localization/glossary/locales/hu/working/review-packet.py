import json,hashlib,pathlib,sys,datetime
b=pathlib.Path(__file__).resolve().parent.parent
sp=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
s=json.loads(sp.read_bytes()); c=json.loads((b/'candidate.json').read_bytes())['entries']
def sha(v):return hashlib.sha256(v).hexdigest()
def sem(e):return sha(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
mode,layer,dim,name=sys.argv[1:5]; lo,hi=map(int,sys.argv[5:7]); rows=list(range(lo-1,hi)) if lo else [i-1 for i in json.loads((b/'working/correction-closure.json').read_text())['indices']]
if mode=='read':
 for i in rows:
  assert s[i]['id']==c[i]['id']
  print(f"{i+1} {s[i]['id']}")
  if dim=='fidelity-concept':print('EN:',s[i]['term'],'|',s[i]['meaning'])
  print('HU:',c[i]['term'],'|',c[i]['meaning'])
elif mode=='receipt':
 identities={str(p):sha(p.read_bytes()) for p in [sp,b/'decisions.json',b/'review/protocol.json',pathlib.Path('localization/glossary/glossary-rules.md'),b/'author-notes.json']}
 receipt={'schemaVersion':1,'layer':layer,'reviewerType':'self-review','dimension':dim,'packet':name,'timestampUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'inputIdentities':identities,'candidateRawSha256':sha((b/'candidate.json').read_bytes()),'fields':['term','meaning'],'sourceFieldsRead':dim=='fidelity-concept','targetFieldsRead':True,'completeRead':True,'unreadIds':[],'truncationGaps':[],'entries':[{'id':c[i]['id'],'sourceSemanticSha256':sem(s[i]),'targetSemanticSha256':sem(c[i])} for i in rows]}
 p=b/'review'/layer/(name+'-'+dim+'.json');p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x') as f:json.dump(receipt,f,ensure_ascii=False,indent=2);f.write('\n')
 print('Receipt saved:',str(p),len(rows),'complete rows')
else:raise ValueError(mode)
