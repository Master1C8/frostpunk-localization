import json,hashlib,pathlib
BASE=pathlib.Path(__file__).resolve().parent.parent
SRC=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
assert hashlib.sha256(SRC.read_bytes()).hexdigest()==RAW
source=json.loads(SRC.read_bytes()); pairs=[]
for p in sorted((BASE/'working').glob('batch-*.tsv')):
 for line in p.read_text().splitlines():
  pair=line.split('\t');assert len(pair)==2 and all(pair),(p,line);pairs.append(pair)
assert len(pairs)<=len(source)
entries=[dict(id=s['id'],term=t,meaning=m) for s,(t,m) in zip(source,pairs)]
def save(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
save(BASE/'candidate.json',dict(locale='id',sourceRawSha256=RAW,entries=entries))
save(BASE/'working/size-export.json',dict(sourceLocale='id',entries=entries))
save(BASE/'working/checkpoint.json',dict(sourceRawSha256=RAW,sourceParsedFingerprint='d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',draftedIds=[e['id'] for e in entries],draftEditedIds=[e['id'] for e in entries],reviewLayers={},remainingIds=[e['id'] for e in source[len(entries):]],candidateSha256=hashlib.sha256((BASE/'candidate.json').read_bytes()).hexdigest(),model='openai/gpt-6.1-sol',reasoning='high',serviceTier='priority',scope='Existing 316 entries only; no publication. Draft editing is not either full self-review layer.'))
print('drafted',len(entries),'remaining',len(source)-len(entries))
