"""Verify the complete source-classification delta and unchanged Russian artifact."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[4]
Q=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tools'))
from frostpunk_assets import parse_lang, build_lang
from validate_source import validate_target
from rebind_source_classification import verify_inventory_delta, OLD_SHA
from frostpunk_source_adjudication import DECISIONS

sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
read=lambda p:json.loads(Path(p).read_bytes())
rebind=read(Q/'classification-rebind.json')
old_raw=(ROOT/'localization/source/history'/OLD_SHA/'english-occurrences.jsonl').read_bytes()
new_path=ROOT/'localization/source/english-occurrences.jsonl'
old,new,changed=verify_inventory_delta(old_raw,new_path.read_bytes(),read(DECISIONS)['entries'])
assert sha(new_path)==rebind['sourceInventorySha256']
before=read(Q/'before-draft-manifest.json')
after=read(ROOT/'localization/locales/ru/build/draft-manifest.json')
assert before['artifactSha256']==after['artifactSha256']=='bf8dfa0cf92f6ed7f850f7bee49a1217c3c476145eb5f8840d05052035f7f39c'
assert before['artifact']==after['artifact'] and before['artifactBytes']==after['artifactBytes']
assert after['sourceInventorySha256']==rebind['sourceInventorySha256']
for field in ('authoredStrings','changedStrings','totalRecords','sourceLangSha256','sourceGlossaryRawSha256','authoredCreditsHeadings','authoredSubtitleCues'):
    assert before[field]==after[field]
assert after['knownDisplayCandidates']==22671 and after['heldClassificationUnits']==0
assert [b['path'] for b in before['batches']]==[b['path'] for b in after['batches']]
for a,b in zip(before['batches'],after['batches']):
    p=ROOT/b['path'];assert sha(p)==b['sha256'] and a['strings']==b['strings']
    original=subprocess.check_output(['git','show',rebind['historicalInputVersion']+':'+a['path']],cwd=ROOT)
    assert hashlib.sha256(original).hexdigest()==a['sha256']
    old_batch,new_batch=json.loads(original),read(p)
    assert old_batch['sourceInventorySha256']==OLD_SHA
    old_batch['sourceInventorySha256']=after['sourceInventorySha256']
    assert old_batch==new_batch
    for item in b.get('derivedInputs',[]):assert sha(ROOT/item['path'])==item['sha256']
for item in rebind['currentInputBindings']:assert sha(ROOT/item['path'])==item['afterSha256']
for path,expected in after['validationDependencies'].items():assert sha(ROOT/path)==expected
assert 'tools/frostpunk_source_adjudication.py' in after['validationDependencies']
assert 'localization/source/held-display-adjudication.json' in after['validationDependencies']
registry=read(ROOT/'localization/source/special-scenes.json')
previous_registry=read(Q/'before-special-scenes.json')
assert previous_registry['sourceInventorySha256']==OLD_SHA
previous_registry['sourceInventorySha256']=after['sourceInventorySha256']
assert previous_registry==registry
assert sum(bool(c.get('localeDecisions')) for c in registry['cases'])==8
stats=read(ROOT/'localization/source/statistics.json')
assert stats['occurrencesSha256']==after['sourceInventorySha256']
assert stats['displayCandidates']['records']==22671 and stats['held']['records']==0
assert sum(stats['roles'].values())==23475
contract=read(ROOT/'localization/source/preserve-exactly.json')
assert len(contract['wholeValueLocks'])==804
assert sha(ROOT/contract['sourceAdjudication']['path'])==contract['sourceAdjudication']['sha256']
original_path=ROOT/'localization/assets/localizations/english.lang'
target_path=ROOT/after['artifact']
assert sha(original_path)==after['sourceLangSha256']
assert sha(target_path)==after['artifactSha256']
source_raw,target_raw=original_path.read_bytes(),target_path.read_bytes()
source,target=parse_lang(source_raw),parse_lang(target_raw)
assert len(source)==len(target)==23475
assert build_lang(source)==source_raw and build_lang(target)==target_raw
for a,b in zip(source,target):
    assert a['ordinal']==b['ordinal'] and a['key']==b['key']
    assert source_raw[slice(*a['keySpan'])]==target_raw[slice(*b['keySpan'])]
validate_target(source,target)
for lock in contract['wholeValueLocks']:
    n=int(lock['id'].split(':')[1]);assert target[n]['value']==lock['value']==source[n]['value']
prefixes=[s for row in new for s in row['protectedSpans'] if s['kind']=='source-deprecation-prefix']
assert len(prefixes)==239
decisions=read(DECISIONS)['entries']
assert all(target[int(e['id'].split(':')[1])]['value']==source[int(e['id'].split(':')[1])]['value'] for e in decisions)
for row in new:
    assert row['key']==source[row['ordinal']]['key'] and row['value']==source[row['ordinal']]['value']
result={'schemaVersion':1,'sourceInventorySha256':after['sourceInventorySha256'],
        'previousInventorySha256':OLD_SHA,'sourceRowsCompared':23475,
        'classificationChanges':len(changed),'storedEnglishContentAndIdentityChanges':0,
        'preservedWholeValues':804,'newProtectedPrefixes':239,
        'knownDisplayCandidates':22671,'pendingLegacyProseValues':245,
        'sourceOnlyMarkersAndLayoutPlaceholders':240,'provisionalHeldRolesRemaining':0,
        'allRussianBatchesCompared':len(after['batches']),'russianWordingChanges':0,
        'artifactSha256':after['artifactSha256'],'russianArtifactBytes':'unchanged',
        'specialCaseObjectsAndDecisions':'all unchanged; only proven equivalent inventory binding updated',
        'sourceAndTargetRoundTrips':'byte exact','allRawKeysAndOrder':'exact',
        'fullCurrentProtectedValuesAndControls':'passed',
        'sourceConsumerSemanticIndependentRuntimeAcceptance':'not granted',
        'verifierSha256':sha(Path(__file__))}
encoded=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
with (Q/'mechanical-verification.json').open('xb') as f:f.write(encoded)
print(encoded.decode())
