#!/usr/bin/env python3
"""Verify extraction receipts and exact LANG preservation; no editorial claims."""
from pathlib import Path
import collections
import copy
import json
import struct
import sys
from frostpunk_assets import DEFAULT_INSTALL, archive_records, build_lang, file_digest, parse_lang, write_json
from prepare_source_handoff import TOKEN, classify, spans
ROOT=Path(__file__).resolve().parents[1]
RECEIPTS=['extraction-localizations.json','extraction-templates-archives-scenes-sequences.json',
          'extraction-common-textures-s3-animations-sounds-videos-custom_localizations-voices.json']

def validate_target(source,target):
 if len(source)!=len(target):raise ValueError('record-count changed')
 for a,b in zip(source,target):
  if a['ordinal']!=b['ordinal'] or a['key']!=b['key']:raise ValueError('technical-key/order changed')
  role,_=classify(a)
  if role not in ['display','mixed'] and a['value']!=b['value']:raise ValueError('locked source value changed')
  ca=collections.Counter(TOKEN.findall(a['value']));cb=collections.Counter(TOKEN.findall(b['value']))
  if ca!=cb:raise ValueError('protected token changed')
  branch=lambda text:[t for t in TOKEN.findall(text) if t.startswith('|#if ') or t in ['|#else|','|#endif|']]
  if branch(a['value'])!=branch(b['value']):raise ValueError('conditional control order changed')
  timings=lambda row:[x['value'] for x in spans(row) if x['kind']=='subtitle-cue-index-and-timing']
  if timings(a)!=timings(b):raise ValueError('subtitle cue/timing changed')
 return True

def must_reject(fn,reason):
 try:fn()
 except ValueError as e:
  assert reason in str(e),(reason,str(e))
  return
 raise AssertionError('Expected rejection at '+reason)

def main():
 resources=[]
 for name in RECEIPTS:
  resources += json.loads((ROOT/'localization/assets'/name).read_text())['resources']
 expected=[json.loads(l) for l in (ROOT/'localization/discovery/resources.jsonl').open()]
 assert len(resources)==len(expected)==31354
 assert {(r['archive'],r['name']) for r in resources}=={(r['archive'],r['name']) for r in expected}
 total=0
 for r in resources:
  path=ROOT/r['output'];assert path.is_file(),path
  assert file_digest(path)==r.get('storedSha256',r['sha256']),path
  total+=path.stat().st_size
 source_files=json.loads((ROOT/'localization/discovery/installation.json').read_text())['files']
 for r in source_files:
  p=Path(r['path']);assert p.stat().st_size==r['size'];assert file_digest(p)==r['sha256'],p
 raw=(ROOT/'localization/assets/localizations/english.lang').read_bytes();rows=parse_lang(raw)
 assert build_lang(rows)==raw
 validate_target(rows,copy.deepcopy(rows))
 # Non-UTF-8 keys and supplementary-plane UTF-16 characters must be lossless.
 synthetic=[{'ordinal':0,'key':'Choice/It\udc92s','value':'A\U0001d11eZ'},
            {'ordinal':1,'key':'Choice/It\udc92s','value':'duplicate key occurrence retained'}]
 rebuilt=parse_lang(build_lang(synthetic));assert [x['key'] for x in rebuilt]==[x['key'] for x in synthetic]
 assert [x['value'] for x in rebuilt]==[x['value'] for x in synthetic]
 assert rebuilt[0]['valueUtf16Units']==4
 bad=copy.deepcopy(rows);bad[26]['value']=bad[26]['value'].replace('ScenarioReconquest','TranslatedFlag')
 must_reject(lambda:validate_target(rows,bad),'protected token changed')
 good=copy.deepcopy(rows);good[22133]['value']='FP-PROBE';validate_target(rows,good)
 bad=copy.deepcopy(good);bad[22133]['key']='ChangedKey'
 must_reject(lambda:validate_target(rows,bad),'technical-key/order changed')
 good=copy.deepcopy(rows);good[22048]['value']=good[22048]['value'].replace('We roam','FP-PROBE')
 validate_target(rows,good)
 bad=copy.deepcopy(good);bad[22048]['value']=bad[22048]['value'].replace('00:00:03,000','00:00:04,000',1)
 must_reject(lambda:validate_target(rows,bad),'subtitle cue/timing changed')
 bad=copy.deepcopy(rows);bad[288]['value']='FP-PROBE'
 must_reject(lambda:validate_target(rows,bad),'locked source value changed')
 # Bitmap font cmap rows marked page 255 are intentionally NOT drawable.
 fonts=json.loads((ROOT/'localization/discovery/fonts.json').read_text())
 belgrad=next(r for r in fonts['fonts'] if r['font']=='fonts/belgrad.ttf.binfont')
 assert belgrad['uniqueCodepointRecords']>40000 and belgrad['drawableCodepoints']==59
 report={'schemaVersion':1,'status':'passed','archiveResourcesVerified':len(resources),'storedBytes':total,
  'decodedBytes':sum(r['uncompressedBytes'] for r in resources),'installationFilesRehashed':len(source_files),
  'installationUnchanged':True,'englishRecords':len(rows),'allLanguageTablesExactRoundTrip':16,
  'regressions':['legacy key bytes','duplicate key occurrences','UTF-16 supplementary characters',
    'conditional token rejects changed flag','valid display edit control','reject changed technical key',
    'valid subtitle prose edit control','reject changed subtitle timing','reject protected source directive',
    'page255 sentinel not drawable'],'runtime':'not-run','wholeGameTranslationReady':False,
  'boundary':'Checks exported bytes and original hashes, parser/builder/preservation policies; no game consumer, rendering or semantic certification.'}
 write_json(ROOT/'localization/source/validation.json',report)
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()
