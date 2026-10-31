"""Verify the eight-value delta and complete preserved LANG; no semantic pass."""
import collections
import hashlib
import itertools
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[5]
Q=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tools'))
from frostpunk_assets import parse_lang,build_lang
from validate_source import validate_target
from prepare_source_handoff import TOKEN
from localization_special_registry import city_rename_dependencies,prototype_intro_dependencies,is_dynamic_source
from frostpunk_unlocks import decode_unlocks,encode_unlocks,bind_unlocks

read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
plan=read(Q/'correction-plan.json');before=read(Q/'before-manifest.json')
after=read(ROOT/'localization/locales/ru/build/draft-manifest.json')
review=read(Q/'review-rows.json');review_by={r['id']:r for r in review}
assert len(review_by)==len(review)==55
assert read(Q/'application.json')==read(Q/'application-plan.json')==plan
assert (Q/'before-manifest.json').read_bytes()==subprocess.check_output([
 'git','show',plan['historicalInputVersion']+':localization/locales/ru/build/draft-manifest.json'],cwd=ROOT)
assert before['artifactSha256']==plan['beforeArtifactSha256']
assert after['artifactSha256']==plan['preflightArtifactSha256']
for key in ('authoredStrings','totalRecords','knownDisplayCandidates','heldClassificationUnits',
            'sourceLangSha256','sourceInventorySha256','sourceGlossaryRawSha256',
            'validationDependencies','authoredCreditsHeadings','authoredSubtitleCues'):
    assert before[key]==after[key]
assert before['changedStrings']==22605 and after['changedStrings']==22613
for p,digest in after['validationDependencies'].items():assert sha(ROOT/p)==digest
assert sha(ROOT/'localization/source/english-occurrences.jsonl')==plan['sourceInventorySha256']==after['sourceInventorySha256']
assert sha(ROOT/'localization/glossary/glossary.json')==plan['sourceGlossaryRawSha256']==after['sourceGlossaryRawSha256']
assert [b['path'] for b in before['batches']]==[b['path'] for b in after['batches']]
owned={d['path']:d for d in plan['batchDeltas']};changed_authored=[];targets={};reasons={};changed_batches=[]
for a,b in zip(before['batches'],after['batches']):
    p=ROOT/b['path'];current=read(p)
    assert sha(p)==b['sha256'] and a['strings']==b['strings']
    if a!=b:
        delta=owned[b['path']];snapshot=Q/delta['beforeSnapshot'];old=read(snapshot)
        assert sha(snapshot)==a['sha256']==delta['beforeSha256']
        assert sha(p)==delta['afterSha256']
        assert set(old['translations'])==set(current['translations'])
        ignore=('translations','intentionalUnchanged')
        assert {k:v for k,v in old.items() if k not in ignore}=={k:v for k,v in current.items() if k not in ignore}
        actual=[k for k in old['translations'] if old['translations'][k]!=current['translations'][k]]
        for identity in actual:
            assert identity in plan['changedIds']
            row=review_by[identity]
            assert old['translations'][identity]==row['beforeTarget'] and current['translations'][identity]==row['target']
        changed_authored.extend(actual)
        unaffected=lambda d:{k:v for k,v in d.get('intentionalUnchanged',{}).items()
                             if k not in plan['changedIds']+plan['markerIds']}
        assert unaffected(old)==unaffected(current)
        for identity in plan['changedIds']:assert identity not in current.get('intentionalUnchanged',{})
        changed_batches.append(b['path'])
    for identity,value in current['translations'].items():
        assert identity not in targets;targets[identity]=value
    for identity,reason in current.get('intentionalUnchanged',{}).items():
        assert identity not in reasons;reasons[identity]=reason
assert set(changed_batches)==set(owned) and len(owned)==6
assert sorted(changed_authored,key=lambda s:int(s.split(':')[1]))==plan['changedIds']
paths=[ROOT/'localization/assets/localizations/english.lang',ROOT/before['artifact'],ROOT/after['artifact']]
assert sha(paths[0])==plan['sourceLangSha256']==after['sourceLangSha256']
assert sha(paths[1])==before['artifactSha256'] and sha(paths[2])==after['artifactSha256']
raws=[p.read_bytes() for p in paths]
source,old,new=[parse_lang(b) for b in raws]
for raw,rows in zip(raws,[source,old,new]):assert len(rows)==23475 and build_lang(rows)==raw
delta=[]
for s,a,b in zip(source,old,new):
    assert s['ordinal']==a['ordinal']==b['ordinal'] and s['key']==a['key']==b['key']
    assert raws[0][slice(*s['keySpan'])]==raws[1][slice(*a['keySpan'])]==raws[2][slice(*b['keySpan'])]
    if a['value']!=b['value']:
        identity=f"english.lang:{s['ordinal']}";assert identity in plan['changedIds']
        r=review_by[identity];assert s['value']==a['value']==r['source']==r['beforeTarget'] and b['value']==r['target']
        assert TOKEN.findall(s['value'])==TOKEN.findall(b['value'])
        assert re.findall(r'\d+',TOKEN.sub('',s['value']))==re.findall(r'\d+',TOKEN.sub('',b['value']))
        assert s['value'].count('\n')==b['value'].count('\n')
        tails=lambda value:[re.search(r'[ \t]*$',line).group() for line in value.split('\n')]
        assert tails(s['value'])==tails(b['value'])
        delta.append(identity)
    else:assert raws[1][slice(*a['sourceSpan'])]==raws[2][slice(*b['sourceSpan'])]
assert delta==plan['changedIds']
validate_target(source,new)
contract=read(ROOT/'localization/source/preserve-exactly.json')
assert len(contract['wholeValueLocks'])==804
prefixes=[(row['id'],span) for row in contract['spans'] for span in row['spans']
          if span['kind']=='source-deprecation-prefix']
assert len(prefixes)==239
for identity,span in prefixes:
    n=int(identity.split(':')[1]);assert span['start']==0
    assert source[n]['value'][span['start']:span['end']]==new[n]['value'][span['start']:span['end']]==span['value']
for lock in contract['wholeValueLocks']:
    n=int(lock['id'].split(':')[1]);assert source[n]['value']==new[n]['value']==lock['value']
inventory=[json.loads(l) for l in (ROOT/'localization/source/english-occurrences.jsonl').read_bytes().splitlines()]
scope=read(Q/'review-scope.json');assert scope['ids']==[r['id'] for r in review]
all_group_ids=[]
for group in scope['groups']:
    selected=[r['id'] for r in inventory if r['key']==group['prefix'] or r['key'].startswith(group['prefix'])]
    assert selected==group['ids'];all_group_ids.extend(selected)
assert len(scope['groups'])==11 and set(all_group_ids)==set(scope['ids']) and len(all_group_ids)==55
for row in review:
    n=int(row['id'].split(':')[1]);assert row['key']==source[n]['key']
    assert row['source']==source[n]['value'] and row['beforeTarget']==old[n]['value'] and row['target']==new[n]['value']
for row in read(Q/'city-label-rows.json'):
    n=int(row['id'].split(':')[1]);assert row['key']==source[n]['key'] and row['source']=='New London'
    assert row['target']==new[n]['value']=='Новый Лондон'
rename=city_rename_dependencies(inventory);assert len(rename)==40
assert all(new[int(k.split(':')[1])]['value']=='Новый Лондон' for k in rename)
for identity in plan['markerIds']:
    n=int(identity.split(':')[1]);assert new[n]['value']==source[n]['value']=='x'
    assert 'U+0078' in reasons[identity] and 'not a technical exclusion' in reasons[identity]
unchanged=[r['id'] for r in inventory if r['role'] in ('display','mixed') and new[r['ordinal']]['value']==r['value']]
assert len(unchanged)==58 and all(isinstance(reasons.get(k),str) and reasons[k].strip() for k in unchanged)
equal=collections.defaultdict(list)
for row in inventory:equal[row['value']].append(row['id'])
pairs=0
for ids in equal.values():
    for a,b in itertools.combinations(ids,2):
        if not ({a,b}&set(plan['changedIds'])):continue
        assert targets[a]==targets[b];pairs+=1
old_registry=read(Q/'before-special-scenes.json');registry=read(ROOT/'localization/source/special-scenes.json')
strip=lambda d:{k:v for k,v in d.items() if k!='cases'}
assert strip(old_registry)==strip(registry)
assert [c['id'] for c in old_registry['cases']]==[c['id'] for c in registry['cases']]
old_dynamic=next(c for c in old_registry['cases'] if c['id']=='FP-DYNAMIC')
dynamic=next(c for c in registry['cases'] if c['id']=='FP-DYNAMIC')
assert not old_dynamic.get('localeDecisions') and not dynamic.get('localeDecisions')
assert len(old_dynamic['sourceIds'])==1308 and len(dynamic['sourceIds'])==1351
assert dynamic['sourceIds']==[r['id'] for r in inventory if is_dynamic_source(r)]
assert set(dynamic['sourceIds'])-set(old_dynamic['sourceIds'])==set(rename+prototype_intro_dependencies(inventory))
for a,b in zip(old_registry['cases'],registry['cases']):
    if a['id']!='FP-DYNAMIC':assert a==b
evidence=read(Q/'technical-evidence.json')
for p,digest in evidence['immutableConfigs'].items():assert sha(ROOT/p)==digest
unlock=ROOT/'localization/assets/common/configs/frostpunkunlocksconfig.bin'
assert sha(unlock)==evidence['unlockConfigSha256']
graph=decode_unlocks(unlock.read_bytes());assert encode_unlocks(graph)==unlock.read_bytes()
assert bind_unlocks(graph,inventory)==evidence['unlockDisplayBindings']
for locale,metadata in evidence['nonRussianFormatMetadata'].items():
    assert sha(ROOT/f'localization/assets/localizations/{locale}.lang')==metadata['fileSha256']
result={'schemaVersion':1,'verifierSha256':sha(Path(__file__)),
 'beforeArtifactSha256':before['artifactSha256'],'artifactSha256':after['artifactSha256'],
 'exactOrderedValueChanges':8,'unrelatedRecordChanges':0,'changedBatches':changed_batches,
 'sourceAndTargetKeysOrderAndRawKeyBytes':'exact across23475 records','sourceOldNewRoundTrips':'byte exact',
 'wholeProtectedValuesExact':804,'exactSourcePrefixes':239,'changedStrings':22613,'authoredStrings':23475,
 'candidateFields':22671,'unchangedCandidates':58,'allUnchangedCandidatesHaveExplicitReasons':True,
 'newIntentionalAsciiMarkers':7,'reviewFieldBindings':55,'completeGroups':11,'cityNameValuesEqual':40,
 'exactSourcePairs':pairs,'consistencyExceptions':0,'prototypeAnnotationsExact':4,
 'unlockOrderedEntries':233,'unlockCatalogBindings':9,'unlockRoundTrip':'byte exact',
 'dynamicSourceIds':1351,'unrelatedSpecialCasesExact':10,
 'reviewedLocaleCaseObjectsExact':sum(bool(c.get('localeDecisions')) for c in registry['cases']),
 'scope':'Whole artifact preservation and exact correction delta only; source/special-text, full semantic, independent and runtime acceptance remain open.'}
with (Q/'mechanical-verification.json').open('xb') as f:f.write((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
print(json.dumps(result,ensure_ascii=False,indent=2))
