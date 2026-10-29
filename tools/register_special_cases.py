#!/usr/bin/env python3
"""Bind discovered source risks to exact IDs and extracted dependencies."""
from pathlib import Path
import json
from frostpunk_assets import file_digest, write_json
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'localization/source/english-occurrences.jsonl'
rows=[json.loads(l) for l in SOURCE.open()]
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
 case('FP-DYNAMIC','Dynamic values, icons and assembled grammar','dynamic text',lambda r:'{' in r['value'] or any(t in r['value'] for t in ['|Point|','|Danger|','|_4|','|_|']),
      'Resource names, counts, lists, citizens and time values are injected into complete phrases. Inline pipe tokens include icons and spacing.',
      'Preserve data and icon identities; target agreement must work for zero, one, many and long substituted values.',
      'Per-locale phrase/group adaptation with immutable placeholders and renderer checks.',
      ['Feed count 0/1/2 and long names into each affected surface.','Unknown icon or changed placeholder must reject before delivery.'],
      [dep('common','project.configbin','TextureAtlasTile definitions, dynamic formatter data'),dep('common','configs/frostpunkpopulationconfig.bin','population-dependent text')],
      ['Source selector is exact, but complete formatter semantics and argument bounds need consumer review.']),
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
      ['Entire field currently held immutable; fine-grained heading/name classification pending.']),
]
report={'schemaVersion':1,'game':'Frostpunk','contentVersion':'1.6.1','sourceInventory':'localization/source/english-occurrences.jsonl',
 'sourceInventorySha256':file_digest(SOURCE),'discoveryCoverage':{'completeMechanicalFamilies':'all 31,354 archive entries and all 23,475 English records inventoried',
 'semanticRead':'162 stratified table records, 5,127 raw whitespace words; preliminary only',
 'inspectedFamilies':'every catalog family represented in the sample except intentionally held test/demo content; credits separately read',
 'pending':['complete scene/branch semantics','visual text in 4,149 texture resources','video burned-in text/audio meaning','hardcoded executable text and complete Lua consumer semantics'],
 'absenceClaims':'No claim that these seven groups exhaust every language-dependent mechanic.'},'cases':cases}
write_json(ROOT/'localization/source/special-scenes.json',report)
print([(x['id'],len(x['sourceIds'])) for x in cases])
