from pathlib import Path
exec(Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/ro/working/review_tools.py').read_text())
def receipt_ids(layer,dimension,ordinals,tag,note,findings=None):
 s,t=data();p=R/'review'/f'{layer}-{dimension}-{tag}.json';assert not p.exists(),p
 refs=[S,R/'candidate.json',R/'decisions.json',R/'review/protocol.json',R.parents[1]/'glossary-rules.md']
 d={'kind':'actual-complete-self-review-read','layer':layer,'dimension':dimension,'reviewer':'same author; not independent','timestampUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'fields':['term','meaning'],'sourceFieldsRead':dimension=='fidelity','targetFieldsRead':True,'identities':{str(x):h(x.read_bytes()) for x in refs},'rows':[{'id':s[n-1]['id'],'sourceSemanticSha256':sem(s[n-1]),'targetSemanticSha256':sem(t[n-1])} for n in ordinals],'findings':findings or [],'unreadIds':[],'truncated':False,'note':note}
 write(p,d);print('Receipt',p.name,len(ordinals))
def show_ids(ordinals,dimension):
 s,t=data()
 for n in ordinals:
  print(f'{n} {s[n-1]["id"]}')
  if dimension=='fidelity':print('EN '+s[n-1]['term']+' | '+s[n-1]['meaning'])
  print('RO '+t[n-1]['term']+' | '+t[n-1]['meaning'])
