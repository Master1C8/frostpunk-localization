import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def filehash(path): return hashlib.sha256(path.read_bytes()).hexdigest()
layer, dimension, start, end, tag = sys.argv[1:]
start, end = int(start), int(end)
source = json.loads(SOURCE.read_text())
target = json.loads((ROOT/'candidate.json').read_text())['entries']
rules = Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md')
receipt = {
 'schemaVersion':1,'layer':layer,'dimension':dimension,'kind':'editorial self-review',
 'reviewer':{'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','serviceTier':'priority'},
 'recordedAt':datetime.now(timezone.utc).isoformat(),
 'sourceRawSha256':filehash(SOURCE), 'sourceParsedFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',
 'targetRawSha256':filehash(ROOT/'candidate.json'),
 'identities':{'sharedSourceRules':filehash(rules),'decisions':filehash(ROOT/'decisions.json'),'protocol':filehash(ROOT/'working/review-protocol.json')},
 'fieldsRead':(['source.term','source.meaning','target.term','target.meaning'] if dimension=='fidelity' else ['target.term','target.meaning']),
 'rows':[], 'unreadIds':[], 'truncationGaps':[],
 'method':'Complete displayed rows read by the task model; receipt serialization and hashes do not perform editorial review.',
 'findingsLedger':f'{layer}-findings.json'
}
for i in range(start-1,end):
 s,t=source[i],target[i]
 assert s['id']==t['id']
 receipt['rows'].append({'position':i+1,'id':s['id'],'sourceSemanticSha256':digest({k:s[k] for k in ('id','term','meaning')}),'targetSemanticSha256':digest(t)})
out=ROOT/'review'/f'{layer}-{dimension}-{start:03d}-{end:03d}-{tag}.json'
with out.open('x') as f: f.write(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
print(str(out.relative_to(ROOT)))
