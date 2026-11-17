#!/usr/bin/env python3
"""Verify extraction receipts and exact LANG preservation; no editorial claims."""
from pathlib import Path
import collections
import argparse
import copy
import hashlib
import json
import re
import struct
import sys
from frostpunk_assets import DEFAULT_INSTALL, archive_records, build_lang, file_digest, parse_lang, write_json
from prepare_source_handoff import TOKEN, classify, spans
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings, validate_credits
from frostpunk_source_adjudication import DECISIONS, validate_source_prefix
from frostpunk_locale_formats import format_adaptation_applied
ROOT=Path(__file__).resolve().parents[1]
RECEIPTS=['extraction-localizations.json','extraction-templates-archives-scenes-sequences.json',
          'extraction-common-textures-s3-animations-sounds-videos-custom_localizations-voices.json']

def conditional_signature(value):
 # Record the original skeleton, including existing source anomalies. This is
 # preservation, not permission to repair the original renderer syntax.
 controls=[];scoped=collections.defaultdict(collections.Counter);issues=[]
 frames=[];condition_index=0
 for match in TOKEN.finditer(value):
  token=match.group();payload=token[1:-1] if token.startswith('|') else ''
  if payload=='#if' or payload.startswith('#if '):
   if frames:issues.append(('nested if',len(controls)))
   if not payload[4:].strip():issues.append(('empty if',len(controls)))
   frames.append({'index':condition_index,'branch':0,'seenElse':False});condition_index+=1;controls.append(token)
  elif payload=='#elif' or payload.startswith('#elif '):
   if not frames or frames[-1]['seenElse'] or not payload[6:].strip():issues.append(('unmatched or empty elif',len(controls)))
   if frames:frames[-1]['branch']+=1
   controls.append(token)
  elif payload=='#else':
   if not frames or frames[-1]['seenElse']:issues.append(('unmatched else',len(controls)))
   if frames:frames[-1]['branch']+=1;frames[-1]['seenElse']=True
   controls.append(token)
  elif payload=='#endif':
   if not frames:issues.append(('unmatched endif',len(controls)))
   else:frames.pop()
   controls.append(token)
  else:scoped[tuple((f['index'],f['branch']) for f in frames)][token]+=1
 if frames:issues.append(('unclosed if',tuple(f['index'] for f in frames)))
 return controls,dict(scoped),issues

def validate_target(source,target,format_adaptations=None):
 if len(source)!=len(target):raise ValueError('record-count changed')
 adaptations = format_adaptations or {}
 for a,b in zip(source,target):
  if a['ordinal']!=b['ordinal'] or a['key']!=b['key']:raise ValueError('technical-key/order changed')
  role,_=classify(a)
  if a['key']=='CREDITS':validate_credits(a['value'],b['value'],json.loads(DEFAULT_CONTRACT.read_text()))
  adapted = format_adaptation_applied(a,b['value'],adaptations)
  if role not in ['display','mixed'] and a['value']!=b['value'] and not adapted:raise ValueError('locked source value changed')
  validate_source_prefix(a,b)
  ca=collections.Counter(TOKEN.findall(a['value']));cb=collections.Counter(TOKEN.findall(b['value']))
  if ca!=cb:raise ValueError('protected token changed')
  # Retain numbered percent markers independently of brace/icon parsing. The
  # original corpus has Workers: %1/%2; losing a percent sign keeps the digits
  # unchanged and therefore escapes the draft compiler's plain-number guard.
  # This conservative lexical guard does not establish an active consumer.
  percent_markers=lambda value:collections.Counter(re.findall(r'%\d+',value))
  if percent_markers(a['value'])!=percent_markers(b['value']):raise ValueError('numbered-percent marker changed')
  if conditional_signature(a['value'])!=conditional_signature(b['value']):raise ValueError('conditional-scoped protected token changed')
  # Source-bound credits spans cannot be regenerated from an edited target value.
  # Only subtitle fields own timed-cue checks; credits have their dedicated adapter above.
  timings=lambda row:[x['value'] for x in spans(row) if x['kind']=='subtitle-cue-index-and-timing'] if row['key'].startswith('UI/IntroSubtitles/') else []
  if timings(a)!=timings(b):raise ValueError('subtitle cue/timing changed')
 return True

def must_reject(fn,reason):
 try:fn()
 except ValueError as e:
  assert reason in str(e),(reason,str(e))
  return
 raise AssertionError('Expected rejection at '+reason)

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--preservation-only',action='store_true',help='Validate extracted LANG files and preservation regressions without refreshing installation or full resource-integrity claims.')
 args=parser.parse_args()
 resources=[]
 for name in RECEIPTS:
  resources += json.loads((ROOT/'localization/assets'/name).read_text())['resources']
 expected=[json.loads(l) for l in (ROOT/'localization/discovery/resources.jsonl').open()]
 assert len(resources)==len(expected)==31354
 assert {(r['archive'],r['name']) for r in resources}=={(r['archive'],r['name']) for r in expected}
 source_files=json.loads((ROOT/'localization/discovery/installation.json').read_text())['files']
 total=0
 if not args.preservation_only:
  for r in source_files:
   if not Path(r['path']).is_file():raise FileNotFoundError('Original installation unavailable; full integrity audit not run: '+r['path'])
  for r in resources:
   path=ROOT/r['output'];assert path.is_file(),path
   assert file_digest(path)==r.get('storedSha256',r['sha256']),path
   total+=path.stat().st_size
  for r in source_files:
   p=Path(r['path']);assert p.stat().st_size==r['size'];assert file_digest(p)==r['sha256'],p
 lang_count=0
 for r in resources:
  if r['archive']=='localizations' and r['name'].endswith('.lang'):
   data=(ROOT/r['output']).read_bytes()
   assert hashlib.sha256(data).hexdigest()==r['sha256'],r['name']
   assert build_lang(parse_lang(data))==data,r['name']
   lang_count+=1
 assert lang_count==16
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
 scoped_source=[{'ordinal':0,'key':'UI/BranchProbe','value':'|#if TLA|A {Count}|#else|B {Time}|#endif|'}]
 scoped_good=copy.deepcopy(scoped_source);scoped_good[0]['value']='|#if TLA|FP-PROBE {Count}|#else|FP-PROBE {Time}|#endif|'
 validate_target(scoped_source,scoped_good)
 scoped_bad=copy.deepcopy(scoped_good);scoped_bad[0]['value']='|#if TLA|FP-PROBE {Time}|#else|FP-PROBE {Count}|#endif|'
 must_reject(lambda:validate_target(scoped_source,scoped_bad),'conditional-scoped protected token changed')
 good=copy.deepcopy(rows);good[22133]['value']='FP-PROBE';validate_target(rows,good)
 # Use the actual numbered-marker field and preserve all earlier guards. A
 # matching positive prose edit passes; removing only '%' must be rejected.
 percent_good=copy.deepcopy(rows)
 assert rows[23031]['value']=='Workers: %1/%2'
 percent_good[23031]['value']='FP-PROBE: %1/%2'
 validate_target(rows,percent_good)
 percent_bad=copy.deepcopy(percent_good)
 percent_bad[23031]['value']='FP-PROBE: 1/%2'
 must_reject(lambda:validate_target(rows,percent_bad),'numbered-percent marker changed')
 assert re.findall(r'%\d+',rows[22915]['value'])==[] # ordinary 100% is not indexed
 # A real visible Chinese greeting must not be locked merely for lacking Latin letters.
 for ordinal in [22486,22487]:
  assert rows[ordinal]['key'].startswith('UI/OtherPanels/PhotoMode/')
  assert classify(rows[ordinal])[0]=='display'
  good_nonlatin=copy.deepcopy(rows);good_nonlatin[ordinal]['value']='FP-PROBE'
  validate_target(rows,good_nonlatin)
 assert classify({'key':'UI/Probe','value':'|Point| 123'})[0]=='preserve-exactly'
 contract=json.loads(DEFAULT_CONTRACT.read_text())
 good_credits=copy.deepcopy(rows)
 good_credits[330]['value']=apply_authored_headings(rows[330]['value'],{'english.lang:330/line:23/span:0':'FP-PROBE'},contract)
 validate_target(rows,good_credits)
 bad_credits=copy.deepcopy(good_credits)
 bad_credits[330]['value']=bad_credits[330]['value'].replace('Łukasz Juszczyk','FP-PROBE',1)
 must_reject(lambda:validate_target(rows,bad_credits),'credit protected line changed')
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
 report={'schemaVersion':1,'status':'passed','scope':'extracted LANG preservation only' if args.preservation_only else 'full extracted-resource and original-installation integrity plus LANG preservation',
  'archiveResourcesVerified':None if args.preservation_only else len(resources),'storedBytes':None if args.preservation_only else total,
  'decodedBytes':None if args.preservation_only else sum(r['uncompressedBytes'] for r in resources),'installationFilesRehashed':0 if args.preservation_only else len(source_files),
  'installationUnchanged':None if args.preservation_only else True,'englishRecords':len(rows),'allLanguageTablesExactRoundTrip':lang_count,
  'regressions':['legacy key bytes','duplicate key occurrences','UTF-16 supplementary characters',
    'conditional token rejects changed flag','valid per-branch display edit','reject placeholder moved across conditional branches',
    'valid display edit control','non-Latin visible greeting edits accepted','numeric/icon-only value remains locked',
    'actual numbered-percent prose edit accepted','reject lost percent with unchanged digits','ordinary trailing percentage is not indexed',
    'valid reviewed credit heading edit','reject changed protected credit name','reject changed technical key',
    'valid subtitle prose edit control','reject changed subtitle timing','reject protected source directive',
    'page255 sentinel not drawable'],'runtime':'not-run','wholeGameTranslationReady':False,
  'boundary':'LANG byte hashes/round trips and preservation regressions; full resource/original hashes only in full mode. No game consumer, rendering or semantic certification.'}
 report['sourceConditionalAnomalies']=[{'id':'english.lang:'+str(r['ordinal']),'key':r['key'],'issues':conditional_signature(r['value'])[2]} for r in rows if conditional_signature(r['value'])[2]]
 report['inputs']={'englishLangSha256':hashlib.sha256(raw).hexdigest(),
  'sourceInventorySha256':file_digest(ROOT/'localization/source/english-occurrences.jsonl'),
  'preserveExactlySha256':file_digest(ROOT/'localization/source/preserve-exactly.json'),
  'sourceAdjudicationSha256':file_digest(DECISIONS),
  'creditsContractSha256':file_digest(DEFAULT_CONTRACT),
  'codeSha256':{name:file_digest(ROOT/'tools'/name) for name in ['frostpunk_assets.py','prepare_source_handoff.py','frostpunk_source_adjudication.py','frostpunk_credits.py','validate_source.py']}}
 write_json(ROOT/'localization/source'/('preservation-validation.json' if args.preservation_only else 'validation.json'),report)
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()
