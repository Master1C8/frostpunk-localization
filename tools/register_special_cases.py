#!/usr/bin/env python3
"""Bind discovered source risks to exact IDs and extracted dependencies."""
from pathlib import Path
import argparse
import json
from frostpunk_assets import file_digest, write_json
from validate_source import conditional_signature
from localization_special_registry import (date_month_dependencies,
    city_rename_dependencies, prototype_intro_dependencies,
    is_dynamic_source, refresh_unreviewed_case)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--refresh-case', choices=['FP-DYNAMIC'],
                    help='Refresh one unreviewed case and preserve all other decisions')
parser.add_argument('--check', action='store_true', help='Compare only; never write')
args=parser.parse_args()
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'localization/source/english-occurrences.jsonl'
rows=[json.loads(l) for l in SOURCE.open()]
calendar_ids=date_month_dependencies(rows)
rename_ids=city_rename_dependencies(rows)
prototype_ids=prototype_intro_dependencies(rows)
receipts=[]
for name in ['extraction-localizations.json','extraction-templates-archives-scenes-sequences.json',
             'extraction-common-textures-s3-animations-sounds-videos-custom_localizations-voices.json']:
 receipts+=json.loads((ROOT/'localization/assets'/name).read_text())['resources']
assets={(r['archive'],r['name']):r for r in receipts}
def dep(archive,name,locator):
 r=assets[(archive,name)]
 return {'resource':r['output'],'decodedSha256':r['sha256'],'locator':locator,'storage':r.get('storage','raw')}
def case(cid,title,category,predicate,observation,invariant,route,checks,dependencies,gaps):
 selected=[r for r in rows if predicate(r)]
 return {'id':cid,'title':title,'category':category,'sourceIds':[r['id'] for r in selected],
   'sourceValuesBinding':'english-occurrences.jsonl ID + valueSpan, pinned by sourceInventorySha256',
   'observation':observation,'invariant':invariant,'adaptationRoute':route,'acceptanceScenarios':checks,
   'nonTextDependencies':dependencies,'completenessLimits':gaps,
   'status':{'sourceAnalysis':'partial','editorial':'not-run','adapter':'not-run','structural':'source spans registered','runtimeVisual':'not-run'},
   'localeDecisions':{},'translationEntryGate':'needs-review'}
cases=[
 case('FP-COND','Scenario-dependent text branches','conditional display grammar',lambda r:'|#if ' in r['value'],
      '99 table records contain #if/#else/#endif instructions; choices depend on scenario or game flags.',
      'Preserve predicates and branch identity; every branch must remain meaningful in its actual scenario.',
      'Keep opcodes exact; adapt branch prose together and test generated variants.',
      ['nogenerator=true selects the Brazier wording in ID 431; false selects Generator.',
       'Renaming a predicate must fail protected-token validation before packaging.'],
      [dep('common','configs/frostpunkgameconfig.bin','scenario state and registered game flags'),dep('common','configs/frostpunkdilemmasconfig.bin','dilemma consumer graph')],
      ['All matching source IDs collected; complete game-side flag reachability and branch evaluation not decoded.']),
 case('FP-DYNAMIC','Dynamic values, icons and assembled grammar','dynamic text',is_dynamic_source,
      'Resource names, counts, lists, citizens and time values are injected into complete phrases. Inline pipe tokens include icons and spacing.',
      'Preserve data and icon identities; target agreement must work for zero, one, many and long substituted values.',
      'Per-locale phrase/group adaptation with immutable placeholders and renderer checks.',
      ['Feed count 0/1/2 and long names into each affected surface.','Unknown icon or changed placeholder must reject before delivery.'],
      [dep('common','project.configbin','TextureAtlasTile definitions, dynamic formatter data'),dep('common','configs/frostpunkpopulationconfig.bin','population-dependent text')],
      ['Declared source dependencies include both protected date formats and all24 plain month labels; actual lookup, inflection and standalone-header reuse remain unverified.',
       'Complete formatter semantics and argument bounds need consumer review.']),
 case('FP-CINEMATIC','Conditioned ending and cinematic fragments','assembled literary text',lambda r:r['family']=='Generated/CinematicsConfig',
      '840 source fragments include rhetorical endings, dates and injected scenario statistics.',
      'Preserve the chronology, selected ending and combined meaning; table order is not playback order.',
      'Resolve sequence graph before locale wording; review each reachable assembled ending.',
      ['Positive and negative scenario outcomes assemble the corresponding ending.','Do not reorder fragments by alphabetical localization key.'],
      [dep('common','configs/frostpunkcinematicsconfig.bin','cinematic baskets/conditioned sequence nodes')],
      ['Full binary extracted; conditioned playback order and all reachable combinations remain unverified.']),
 case('FP-SUBTITLE','Four timed intro subtitle tracks','timed text',lambda r:r['key'].startswith('UI/IntroSubtitles/'),
      'Four SRT-like values contain 59 cues with fixed indices and timestamps.',
      'Keep cue identity/timing and narrative order; fit translated text to reading time and subtitle width.',
      'Dedicated cue-aware editing and timed in-game QA.',
      ['Caption prose edits preserve all 59 index/timing pairs.','Changing one timestamp fails the validator after a matching positive prose edit.'],
      [dep('videos',name,'paired intro video; exact cue/video alignment still needs playback') for name in ['intro_tla_wide.ogv','intro_ote_wide.ogv','intro_wide.ogv','intro_winterhome_wide.ogv']],
      ['Tracks fully extracted; actual playback, burned-in video text and sync not visually reviewed.']),
 case('FP-FOLIO','First Folio quotations and letter','verse and cultural allusion',lambda r:r['key'].startswith('Generated/WorldMapConfig/Artifacts/Memento14/'),
      'Three entries bind the First Folio object, a letter and two Shakespeare excerpts.',
      'Retain the attribution, quotation/letter distinction, winter/hope contrast and final mortality image.',
      'One linked literary adaptation per locale after approved terminology; do not treat the quoted lines independently.',
      ['Object title, description and full letter read consistently.','No omission of either quotation or the letter signature.'],
      [dep('textures-s3','ui/menu/endless/archives/old_photo_shakespeares.texture','artifact illustration')],
      ['Complete three-field table group read; artifact runtime layout not checked.']),
 case('FP-TRAIN','Crève-neige station encounter','cross-language joke/allusion',lambda r:r['key'].startswith('Generated/DilemmasConfig/Dilemmas/Builders Scenario - Frostland/Entries/49. EIC Train Station/'),
      'The full table group stages a misunderstood French term and a stationmaster laughing at the scouts.',
      'Keep the scouts misunderstanding the term; do not explain the joke before the choice and follow-up.',
      'Linked cultural adaptation with preserved choice IDs and outcome.',
      ['Question, reaction choice and follow-up preserve the same knowledge state.','A gloss must not spoil the staged misunderstanding.'],
      [dep('common','configs/frostpunkdilemmasconfig.bin','49. EIC Train Station source node and choices')],
      ['All table fields for the encounter read; source logic outcomes not fully parsed.']),
 case('FP-CREDITS','Formatted credits and immutable names','mixed legal/name content',lambda r:r['key']=='CREDITS',
      'One large value combines headers, personal names, companies, credits tags and third-party font licenses.',
      'Keep every personal name, legal notice and attribution; adapt only reviewed headings.',
      'Dedicated credits parser and explicit protected name/legal spans before editing.',
      ['All original names and legal text remain present in the rebuilt block.','Dropping one unchanged credit line fails exact protected-value validation.'],
      [dep('templates','ui/menu/mainmenucredits.binarytemplate','credits UI text consumer'),dep('templates','ui/menu/ingamemenucredits.binarytemplate','in-game credits consumer')],
      ['The 201-span source contract and adapter are integrated into the shared preservation validator; target wording, game loading and layout remain unverified.']),
 case('FP-AUNT-BERTHA','Suspicious engineer correspondence','name and alleged-code wordplay',
      lambda r:r['key'].startswith('Generated/DilemmasConfig/Dilemmas/Builders Scenario/Entries/[sB]S: [Letters] Spy/'),
      'An alleged aunt with a German-sounding name triggers suspicion; rearranged letters supposedly yield engineering and absurd phrases. The engineer correspondence itself is not supplied.',
      'Retain the allegation and paranoid false-positive joke, all four example phrases and the three responses. Do not confirm a spy, German nationality, actual kinship or a solved code.',
      'After glossary readiness, settle the meaningful-name choice and adapt the full group into Russian without inventing a letter corpus or an anagram of the name.',
      ['All example engineering and absurd phrases remain distinct and the evidence remains uncertain.',
       'Intercept, dismiss and censor responses retain their exact choice identities, prerequisites and effects.'],
      [dep('common','configs/frostpunkdilemmasconfig.bin','Builders [Letters] Spy event and response consumers')],
      ['All eight table fields read; no concrete encoded message or player-input puzzle established. Runtime branch semantics not decoded.']),
 case('FP-PLACEHOLDER-VERSE','Rhymed missing-text placeholder','verse and source defect',
      lambda r:r['key'].startswith('Generated/DilemmasConfig/Dilemmas/Builders Scenario/Entries/[sB]S: [Act III] Sickness overload/'),
      'The event description is a two-line rhymed developer placeholder; its choice description separately reports a dynamic death count.',
      'Preserve the fact that prose is missing and the verse is a placeholder; do not invent the absent sickness narrative or attach it to a character.',
      'Resolve a source-defect disposition, then adapt the complete display group and verse after glossary readiness.',
      ['The two-line placeholder remains recognizable and no new fictional event is invented.',
       'The occupants placeholder and Roundups prerequisite remain exact identities.'],
      [dep('common','configs/frostpunkdilemmasconfig.bin','Builders [Act III] Sickness overload event')],
      ['All six table fields read. The placeholder is not proof the event is unreachable.']),
 case('FP-REACTION-ALLUSIONS','Johnny and animal reaction lines','possible cultural allusions and voice attribution',
      lambda r:r['ordinal'] in range(19675,19680),
      'Five source lines span Automaton, Specialist and Worker pools; one mentions Johnny and another uses a first-person animal metaphor.',
      'Preserve anonymous pool attribution, machine sound, local first person, question and tone. Do not import a named external speaker, confirm an allusion, or turn the metaphor into a biological identity.',
      'Review and directly adapt all five source lines together after glossary readiness; reuse no existing official target wording.',
      ['Johnny remains mentioned rather than assigned as the speaker of every line.',
       'The lexical animal line and machine sound retain different functions.'],
      [dep('common','configs/frostpunkpopulationconfig.bin','population reaction pool consumer; exact trigger still unresolved')],
      ['All five complete fields read; external authorial intention and exact runtime trigger unverified.']),
 case('FP-CN-GREETINGS','Chinese festive greetings in the original English table','multilingual original text',
      lambda r:r['ordinal'] in [22486,22487],
      'Two Photo Mode studio greetings contain Chinese prose in the original English LANG table; Latin-only classification incorrectly locked them.',
      'Treat the displayed prose as original source content, retain studio attribution and distinct historical festive-year references, and do not convert them into current-year messages.',
      'Direct source-language adaptation after glossary readiness; validate Unicode-letter classification, multiline text and original resource identity.',
      ['Both Chinese greetings are classified as display text, while numeric/icon-only values stay protected.',
       'Preserve the two distinct messages and studio sender; do not fabricate game speakers.'],
      [dep('templates','ui/panels/general/photomodepanel.binarytemplate','Photo Mode UI; exact text binding still needs typed consumer tracing')],
      ['Both complete fields read; actual Photo Mode display bindings and layout remain unverified.']),
]
conditional_case=next(c for c in cases if c['id']=='FP-COND')
dynamic_case=next(c for c in cases if c['id']=='FP-DYNAMIC')
dynamic_case['dateMonthDependencyGroup']={
 'sourceIds':calendar_ids,
 'binding':'Both declared date placeholders and the complete long/short month key families; candidate source dependencies, not a decoded engine lookup.',
 'acceptance':'Review all26 fields together; test date inflection and standalone month headers before selecting target forms. Runtime not-run.'}
dynamic_case['cityRenameDependencyGroup']={
 'sourceIds':rename_ids,
 'binding':'Locale-bound expected name13516 and all39 other exact New London labels. Internal objective keys, state and binary identities remain exact.',
 'acceptance':'Expected target name equals the approved locale city term and every bound target label; verify raw quest resources unchanged. An offline string-equality check does not establish an actual achievement trigger.'}
dynamic_case['prototypeIntroDependencyGroup']={
 'sourceIds':prototype_ids,
 'binding':'Complete three-field CustomScenario Intro; the source has four angle annotations. Their runtime substitution types are unverified, and existing non-Russian tables do not preserve every annotation identity universally.',
 'acceptance':'Translate the original prose without inventing source population/location types; preserve all four source annotations conservatively. Actual substitutions, inflection and consumer reachability remain needs-review.'}
dynamic_case['nonTextDependencies'].append(dep('common','configs/frostpunkquestsconfig.bin',
 'RenameCityQuestObjective854 expected-name catalog consumer; comparison and user-input normalization remain runtime-unverified'))
conditional_case['sourceAnomalies']=[{'id':r['id'],'issues':conditional_signature(r['value'])[2],
 'disposition':'Preserve the exact original control skeleton; renderer interpretation remains needs-review.'}
 for r in rows if conditional_signature(r['value'])[2]]
credits_case=next(c for c in cases if c['id']=='FP-CREDITS')
credits_case['sourceContract']={'path':'localization/source/credits-contract.json',
 'sha256':file_digest(ROOT/'localization/source/credits-contract.json'),'editableSpans':201,
 'targetValidator':'tools/frostpunk_credits.py:validate_credits'}
report={'schemaVersion':1,'game':'Frostpunk','contentVersion':'1.6.1','sourceInventory':'localization/source/english-occurrences.jsonl',
 'sourceInventorySha256':file_digest(SOURCE),'discoveryCoverage':{'completeMechanicalFamilies':'all 31,354 archive entries and all 23,475 English records inventoried',
 'semanticRead':'Original 162-record preliminary sample plus the completed stored-source speaker census and bounded complete-field follow-ups; no exhaustive special-scene absence claim',
 'inspectedFamilies':'every catalog family represented in the sample except intentionally held test/demo content; credits separately read',
 'pending':['complete scene/branch semantics','visual text in 4,149 texture resources; outside the current Russian text-only request','video burned-in text/audio meaning; outside the current Russian text-only request','hardcoded executable text; six Lua files already have a separate scoped read receipt'],
 'absenceClaims':'No claim that the registered groups exhaust every language-dependent mechanic.'},'cases':cases}
target=ROOT/'localization/source/special-scenes.json'
if target.exists():
 previous=json.loads(target.read_text())
 if args.refresh_case:
  report=refresh_unreviewed_case(previous, report, args.refresh_case)
 elif any(c.get('localeDecisions') for c in previous['cases']):
  raise ValueError('Reconcile and preserve accepted locale decisions before regenerating the registry')
elif args.refresh_case:
 raise ValueError('Scoped refresh requires the existing canonical registry')
if args.check:
 if not target.exists() or json.loads(target.read_text())!=report:
  raise SystemExit('Generated registry differs; no files written')
 print('Generated registry matches; no files written')
 raise SystemExit(0)
if args.refresh_case:
 # Keep readable Unicode from the existing reviewed cases; only legacy
 # surrogateescaped bytes need JSON escapes. Encode before opening the output.
 encoded=(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8','backslashreplace')
 target.write_bytes(encoded)
else:
 write_json(target,report)
print([(x['id'],len(x['sourceIds'])) for x in cases])
