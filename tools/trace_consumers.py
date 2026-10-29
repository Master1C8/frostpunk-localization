#!/usr/bin/env python3
"""Record exact byte bindings of serialized @catalog references (not a full engine parser)."""
from pathlib import Path
import collections
import json
import re
from frostpunk_assets import file_digest, write_json
ROOT=Path(__file__).resolve().parents[1]
rows=[json.loads(l) for l in (ROOT/'localization/assets/localizations/english.rows.jsonl').open()]
keys={r['key']:'english.lang:'+str(r['ordinal']) for r in rows}
source_families={k.split('/')[0] for k in keys}
pattern=re.compile(rb'\x01@([^\x00]{1,4096})\x00')
counts=collections.Counter();matched=set();unknown=collections.Counter();files=0;refs=0;lookalikes=0;raw_matches=0
out=ROOT/'localization/source/consumer-references.jsonl'
with out.open('w') as f:
 for family in ['common','templates','archives','scenes','sequences']:
  for p in sorted((ROOT/'localization/assets'/family).rglob('*')):
   if not p.is_file() or p.suffix not in ['.bin','.binarytemplate','.binaryscene','.binarysequences','.configbin']:continue
   if p.stat().st_size>16*1024*1024:continue
   files+=1;data=p.read_bytes();hits=list(pattern.finditer(data))
   if not hits:continue
   sha=file_digest(p)
   for m in hits:
    raw_matches+=1
    key=m[1].decode('utf8','surrogateescape');sid=keys.get(key)
    if not sid and ('/' not in key or key.split('/')[0] not in source_families or any(ord(c)<32 for c in key)):
     lookalikes+=1
     continue
    if sid:matched.add(sid)
    else:unknown[key]+=1
    counts[family]+=1;refs+=1
    f.write(json.dumps({'resource':str(p.relative_to(ROOT)),'resourceSha256':sha,'sourceSpan':[m.start(),m.end()],
      'key':key,'catalogId':sid,'role':'preserve-exactly','evidence':'marker 01 + @key + NUL byte match; typed consumer semantics not fully decoded'},ensure_ascii=True,separators=(',',':'))+'\n')
write_json(ROOT/'localization/source/consumer-coverage.json',{'schemaVersion':1,'scannedBinaryResources':files,
 'rawMarkerMatches':raw_matches,'discardedNoncatalogMarkerLookalikes':lookalikes,
 'serializedReferenceOccurrences':refs,'byArchive':dict(counts),'matchedEnglishIds':len(matched),
 'englishIdsWithoutSuchReference':len(keys)-len(matched),'unknownReferenceKeys':len(unknown),'unknownOccurrences':sum(unknown.values()),
 'unmatchedEnglishIds':'not evidence of unused text; hardcoded lookups, generated keys and runtime reachability not fully mapped',
 'referenceLedgerSha256':file_digest(out),'classification':'all reference bytes technical; never translate @key',
 'unknownKeyExamples':[{'key':k,'count':v} for k,v in unknown.most_common(10)],'wholeConsumerGraph':'needs-review'})
print('Traced',refs,'reference occurrences to',len(matched),'English IDs;',len(unknown),'unresolved reference keys')
