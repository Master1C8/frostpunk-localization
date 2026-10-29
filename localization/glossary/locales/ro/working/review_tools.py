import json,hashlib,datetime
from pathlib import Path
R=Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/ro')
S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(b):return hashlib.sha256(b).hexdigest()
def sem(e):return h(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode())
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def data():return json.loads(S.read_text()),json.loads((R/'candidate.json').read_text())['entries']
def show(a,b,dimension):
 s,t=data()
 for n in range(a-1,b):
  print(f"{n+1} {s[n]['id']}")
  if dimension=='fidelity': print('EN '+s[n]['term']+' | '+s[n]['meaning'])
  print('RO '+t[n]['term']+' | '+t[n]['meaning'])
def receipt(layer,dimension,a,b,findings,note=''):
 s,t=data();p=R/'review'/f'{layer}-{dimension}-{a:03}-{b:03}.json';assert not p.exists(),p
 identities={str(x):h(x.read_bytes()) for x in [S,R/'candidate.json',R/'decisions.json',R/'review/protocol.json',R.parents[1]/'glossary-rules.md']}
 d={'kind':'actual-complete-self-review-read','layer':layer,'dimension':dimension,'reviewer':'same author; not independent','timestampUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'range':[a,b],'fields':['term','meaning'],'sourceFieldsRead':dimension=='fidelity','targetFieldsRead':True,'identities':identities,'rows':[{'id':s[n]['id'],'sourceSemanticSha256':sem(s[n]),'targetSemanticSha256':sem(t[n])} for n in range(a-1,b)],'findings':findings,'unreadIds':[],'truncated':False,'note':note}
 write(p,d);print('Receipt',p.name,len(d['rows']))
