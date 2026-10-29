import json,hashlib
from pathlib import Path
ROOT=Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/ro')
SOURCE=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
def sha(b): return hashlib.sha256(b).hexdigest()
def semantic(e): return sha(json.dumps({k:e[k] for k in ['id','term','meaning']},ensure_ascii=False,separators=(',',':')).encode())
def write(p,d): p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def source():
 b=SOURCE.read_bytes();assert sha(b)==RAW;return json.loads(b)
def append(start,lines):
 s=source();p=ROOT/'candidate.json';d=json.loads(p.read_text()) if p.exists() else {'locale':'ro','sourceRawSha256':RAW,'entries':[]}
 assert len(d['entries'])==start
 rows=[l.split('\t') for l in lines.strip().splitlines()];assert all(len(x)==2 for x in rows)
 for e,(t,m) in zip(s[start:],rows): d['entries'].append({'id':e['id'],'term':t,'meaning':m})
 assert len(d['entries'])==start+len(rows)
 write(p,d);write(ROOT/'working/canonical-schema.json',{'sourceLocale':'ro','entries':d['entries']})
 write(ROOT/'working/checkpoint.json',{'locale':'ro','sourceRawSha256':RAW,'sourceCliFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a','candidateSha256':sha(p.read_bytes()),'actuallyReadSourceIds':[e['id'] for e in s[:len(d['entries'])]],'draftedAndImmediatelyEditedIds':[e['id'] for e in d['entries']],'formalReviewLayers':{},'remainingSourceIds':[e['id'] for e in s[len(d['entries']):]],'note':'Direct English-to-Romanian authoring; immediate drafting edits are not formal self-review layers.'})
 print('Saved',len(d['entries']),'entries',sha(p.read_bytes()))
