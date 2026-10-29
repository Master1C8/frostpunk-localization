import json,hashlib,sys
from pathlib import Path
R=Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/vi')
S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
sha=lambda b:hashlib.sha256(b).hexdigest()
hobj=lambda x:sha(json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode())
s=json.loads(S.read_text());d=json.loads((R/'candidate.json').read_text());t=d['entries']
assert sha(S.read_bytes())==d['sourceRawSha256']
selection=json.loads((R/'working/layer1-closure.json').read_text())
ordinals=selection['ordinals']
op,dim,part=sys.argv[1:4];part=int(part);nums=ordinals[(part-1)*48:part*48]
assert nums
if op=='read':
 for n in nums:
  a=s[n-1];b=t[n-1]
  if dim=='fidelity':print(f"{n}|{a['id']}\nEN {a['term']} — {a['meaning']}\nVI {b['term']} — {b['meaning']}")
  else:print(f"{n}|{b['id']}|{b['term']}|{b['meaning']}")
elif op=='receipt':
 paths=['/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md','/Users/antonkrutov/Desktop/SiteForMods/docs/GLOSSARY-WORKFLOW.md','/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md',str(R/'decisions.json'),str(R/'author-notes.json')]
 v={'schemaVersion':1,'layer':'layer1','dimension':dim,'reviewType':'author self-review; not independent','model':'openai/gpt-6.1-sol','reasoning':'high','sourceRawSha256':sha(S.read_bytes()),'sourceCliFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a','candidateRawSha256':sha((R/'candidate.json').read_bytes()),'inputs':{p:sha(Path(p).read_bytes()) for p in paths},'fields':['term','meaning'],'reviewedEntries':[{'ordinal':n,'id':s[n-1]['id'],'sourceSemanticSha256':hobj(s[n-1]),'targetSemanticSha256':hobj(t[n-1])} for n in nums],'actualEditorialObservation':sys.argv[4],'closureIdentity':sha((R/'working/layer1-closure.json').read_bytes()),'unreadIds':[],'truncationGaps':[]}
 p=R/'review'/f'layer1-{dim}-closure-{part:02}.json';assert not p.exists();p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n');print('saved',p.name,'entries',len(nums))
