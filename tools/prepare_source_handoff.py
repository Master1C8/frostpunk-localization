#!/usr/bin/env python3
"""Derive a bounded, classified source-table handoff without generating wording."""
from pathlib import Path
import collections
import argparse
import json
import re
import unicodedata
from frostpunk_assets import file_digest, write_json
from frostpunk_credits import DEFAULT_CONTRACT, contract_lines, protected_spans
from frostpunk_source_adjudication import DECISIONS, source_decision

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'localization/source';OUT.mkdir(exist_ok=True)
SOURCE=ROOT/'localization/assets/localizations/english.rows.jsonl'
TOKEN=re.compile(r'\{[^{}\n]+\}|\|[^|\n]*\||<[^<>\n]+>')

def stable_id(row): return 'english.lang:'+str(row['ordinal'])
def family(row):
 parts=row['key'].split('/')
 return '/'.join(parts[:2]) if parts[0]=='Generated' else parts[0]

def spans(row):
 text=row['value']; found=[]
 if row['key']=='CREDITS':
  return protected_spans(text,json.loads(DEFAULT_CONTRACT.read_text()))
 decision=source_decision(row)
 if decision and decision[0]['protectedPrefix']:
  prefix=decision[0]['protectedPrefix']
  found.append({'start':0,'end':len(prefix),'value':prefix,'kind':'source-deprecation-prefix'})
 for m in TOKEN.finditer(text):
  found.append({'start':m.start(),'end':m.end(),'value':m.group(),'kind':'format-control-or-placeholder'})
 if row['key'].startswith('UI/IntroSubtitles/'):
  for m in re.finditer(r'(?m)^\d+\n\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}',text):
   found.append({'start':m.start(),'end':m.end(),'value':m.group(),'kind':'subtitle-cue-index-and-timing'})
 found.sort(key=lambda x:x['start'])
 for a,b in zip(found,found[1:]):
  if a['end']>b['start']:raise ValueError('Overlapping protected spans')
 return found

def classify(row):
 v=row['value'];key=row['key']
 decision=source_decision(row)
 if decision:return decision[0]['role'],decision[1]
 if not v:return 'preserve-exactly','empty source cell'
 if '[DO NOT TRANSLATE]' in v:return 'preserve-exactly','explicit source do-not-translate marker'
 if re.search(r'\[NOT USED(?:[^\]]*)\]|\[TO BE REMOVED\]',v,re.I):return 'held-display','source deprecated marker; reachability unverified'
 if key=='TEST_LONG' or key.startswith('DEMO/'):return 'held-display','test/demo family; reachability unverified'
 if key=='CREDITS':
  contract_lines(v,json.loads(DEFAULT_CONTRACT.read_text()))
  return 'mixed','reviewed credits headings editable; names, legal text, styles and padding protected by credits-contract.json'
 if not any(unicodedata.category(c).startswith('L') for c in TOKEN.sub('',v)):
  return 'preserve-exactly','format-only or numeric source value; preserve literal display'
 return ('mixed' if spans(row) else 'display'),'typed localization-table value; key and markup remain technical'

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--source-only',action='store_true',help='Rebuild English handoff only; do not read or regenerate installed-locale comparisons')
 args=parser.parse_args()
 rows=[json.loads(l) for l in SOURCE.open()]
 assert len(rows)==23475 and len({r['key'] for r in rows})==len(rows)
 ledger=[];families=collections.defaultdict(list)
 for r in rows:
  role,reason=classify(r)
  record={'id':stable_id(r),'ordinal':r['ordinal'],'key':r['key'],'value':r['value'],'family':family(r),
          'role':role,'reason':reason,'sourceSpan':r['sourceSpan'],'keySpan':r['keySpan'],'valueSpan':r['valueSpan'],
          'keyPolicy':'preserve exact original bytes, order and occurrence identity','protectedSpans':spans(r)}
  ledger.append(record);families[record['family']].append(record)
 with (OUT/'english-occurrences.jsonl').open('w') as f:
  for r in ledger:f.write(json.dumps(r,ensure_ascii=True,separators=(',',':'))+'\n')
 # Every exact technical identity/value is present in this ledger, not inferred later.
 exact={'schemaVersion':1,'sourceSha256':file_digest(ROOT/'localization/assets/localizations/english.lang'),
        'sourceRowsSha256':file_digest(SOURCE),'orderedKeys':[{'id':r['id'],'key':r['key'],'sourceKeySpan':r['keySpan']} for r in ledger],
        'wholeValueLocks':[{'id':r['id'],'role':r['role'],'value':r['value']} for r in ledger if r['role'] not in ['display','mixed']],
        'spans':[{'id':r['id'],'spans':r['protectedSpans']} for r in ledger if r['protectedSpans']],
        'creditsContract':{'path':'localization/source/credits-contract.json','sha256':file_digest(DEFAULT_CONTRACT),
          'validator':'tools/frostpunk_credits.py:validate_credits; source offsets identify immutable context, target offsets may shift with translated headings'},
        'opaqueResources':'Every non-LANG resource is preserve-exactly during text-only edits; its complete SHA-256 is in the extraction manifest.'}
 exact['sourceAdjudication']={'path':str(DECISIONS.relative_to(ROOT)),'sha256':file_digest(DECISIONS)}
 write_json(OUT/'preserve-exactly.json',exact)
 sample=set()
 # Family endpoints plus a long value per family: a reproducible preliminary sample.
 for fam,rs in families.items():
  candidates=[r for r in rs if r['role'] in ['display','mixed']]
  if candidates:
   sample.update([candidates[0]['ordinal'],candidates[-1]['ordinal'],max(candidates,key=lambda r:len(r['value']))['ordinal']])
 # Known contextual groups and high-risk values are read together.
 for r in ledger:
  if r['key'].startswith('Generated/WorldMapConfig/Artifacts/Memento14/') or r['key'].startswith('Generated/DilemmasConfig/Dilemmas/Builders Scenario - Frostland/Entries/49. EIC Train Station/'):
   sample.add(r['ordinal'])
 sample.update([26,248,431,486,330,22046,22047,22048,22049,545,546])
 selected=[r for r in ledger if r['ordinal'] in sample]
 with (OUT/'literary-sample.jsonl').open('w') as f:
  for r in selected:f.write(json.dumps({k:r[k] for k in ['id','key','value','family','role']},ensure_ascii=True)+'\n')
 counts=collections.Counter(r['role'] for r in ledger)
 def measure(rs):
  values=[r['value'] for r in rs]
  cleaned=[]
  for r in rs:
   v=r['value']
   for s in reversed(r['protectedSpans']):v=v[:s['start']]+' '+v[s['end']:]
   cleaned.append(v)
  return {'records':len(rs),'nonempty':sum(bool(v) for v in values),'exactDistinctValues':len(set(values)),
          'rawWhitespaceWords':sum(len(v.split()) for v in values),'rawCharacters':sum(len(v) for v in values),
          'proseWhitespaceWords':sum(len(v.split()) for v in cleaned),'proseCharacters':sum(len(v) for v in cleaned),
          'exactDistinctRawWords':sum(len(v.split()) for v in set(values))}
 stats={'schemaVersion':1,'scope':'complete stored English LANG table, not a proven reachable whole-game corpus',
   'segmentation':'Python str.split whitespace; format-control and subtitle timing spans excluded only in prose totals',
   'roles':dict(counts),'allStored':measure(ledger),'displayCandidates':measure([r for r in ledger if r['role'] in ['display','mixed']]),
   'held':measure([r for r in ledger if r['role'].startswith('held')]),
   'protectedSpanCount':sum(len(r['protectedSpans']) for r in ledger),
   'families':{k:measure(v) for k,v in families.items()},'sample':measure(selected),
   'sampleIds':[r['id'] for r in selected], 'nonUtf8KeyCount':sum(any(0xdc80<=ord(c)<=0xdcff for c in r['key']) for r in ledger),
   'occurrencesSha256':file_digest(OUT/'english-occurrences.jsonl'), 'sampleSha256':file_digest(OUT/'literary-sample.jsonl')}
 write_json(OUT/'statistics.json',stats)
 if args.source_only:
  print(json.dumps({k:stats[k] for k in ['roles','allStored','displayCandidates','held','protectedSpanCount','sample','nonUtf8KeyCount']},indent=2))
  return
 # Compare installed tables to the exact English key set. No target wording is reused.
 keys={r['key'] for r in rows}; comparisons=[]
 for p in sorted((ROOT/'localization/assets/localizations').glob('*.rows.jsonl')):
  other=[json.loads(l) for l in p.open()]; ks={r['key'] for r in other}
  source_map={r['key']:r['value'] for r in rows}
  comparisons.append({'resource':p.name,'rows':len(other),'matchedEnglishKeys':len(ks&keys),'missingEnglishKeys':len(keys-ks),
      'extraKeys':len(ks-keys),'sameAsEnglishMatchedValues':sum(r['value']==source_map[r['key']] for r in other if r['key'] in source_map),
      'sha256':file_digest(p),'editorial':'not reviewed','runtime':'not-run','reuse':'technical reference only'})
 write_json(OUT/'installed-locales.json',comparisons)
 print(json.dumps({k:stats[k] for k in ['roles','allStored','displayCandidates','held','protectedSpanCount','sample','nonUtf8KeyCount']},indent=2))

if __name__=='__main__':main()
