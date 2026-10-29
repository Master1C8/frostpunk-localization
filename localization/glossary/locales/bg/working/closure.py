import json,pathlib,hashlib,sys,datetime
b=pathlib.Path(__file__).resolve().parents[1]
s=json.loads(pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json').read_text());t=json.loads((b/'candidate.json').read_text())['entries'];indices=[15,20,22,33,217]
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
layer,dim,action=sys.argv[1:4]
if action=='read':
 print(layer,dim,'post-correction closure v3')
 for n in indices:
  e,g=s[n-1],t[n-1];print(n,e['id'])
  if dim=='fidelity':print('EN:',e['term'],'|',e['meaning'])
  print('BG:',g['term'],'|',g['meaning'])
else:
 prior=json.loads((b/'review'/f'{layer}-{dim}-001-0'+('64.json' if dim=='fidelity' else '96.json')).read_text()) if False else json.loads(next((b/'review').glob(f'{layer}-{dim}-001-*.json')).read_text())
 prior.update(targetRawSha256=hashlib.sha256((b/'candidate.json').read_bytes()).hexdigest(),timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),entries=[{'id':s[i-1]['id'],'sourceSemanticSha256':digest(s[i-1]),'targetSemanticSha256':digest(t[i-1])} for i in indices],findings=[],unread=[],truncationGaps=[],purpose='Actual post-layer-2 correction dependency closure reread in this layer and dimension; London/Londoners/New London/scenario/explicit repatriation return.')
 q=b/'review'/f'{layer}-{dim}-closure-v3.json';assert not q.exists();q.write_text(json.dumps(prior,ensure_ascii=False,indent=2)+'\n');print('Saved',q.name)
