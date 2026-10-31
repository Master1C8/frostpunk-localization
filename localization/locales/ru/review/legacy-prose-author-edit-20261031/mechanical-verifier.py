"""Verify all 245 legacy-prose edits against the immutable prior Russian build."""
import collections
import hashlib
import itertools
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[5]
Q=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tools'))
from frostpunk_assets import parse_lang,build_lang
from validate_source import validate_target
from localization_review_scope import complete_review_scope

read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
plan=read(Q/'final-correction-plan.json')
before=read(Q/'before-manifest.json')
after=read(ROOT/'localization/locales/ru/build/draft-manifest.json')
assert (Q/'before-manifest.json').read_bytes()==subprocess.check_output(['git','show',plan['historicalInputVersion']+':localization/locales/ru/build/draft-manifest.json'],cwd=ROOT)
assert before['artifactSha256']==plan['beforeArtifactSha256']
assert after['artifactSha256']==plan['preflightArtifactSha256']
expected={r['id']:r for r in read(Q/'final-edited-rows.json')}
assert len(expected)==245 and list(expected)==plan['changedIds']
owned={d['path']:d for d in plan['batchDeltas']}
assert len(owned)==12
assert [b['path'] for b in before['batches']]==[b['path'] for b in after['batches']]
changed_batches=[];changed_authored=[];targets={}
for old,new in zip(before['batches'],after['batches']):
    p=ROOT/new['path'];assert sha(p)==new['sha256'] and old['strings']==new['strings']
    current=read(p)
    if old!=new:
        d=owned[new['path']]
        snapshot=Q/d['beforeSnapshot']
        assert sha(snapshot)==old['sha256']==d['beforeSha256']
        assert new['sha256']==d['afterSha256']
        previous=read(snapshot)
        assert set(previous['translations'])==set(current['translations'])
        actual=[k for k in previous['translations'] if previous['translations'][k]!=current['translations'][k]]
        changed_authored+=actual
        for k in actual:
            assert k in expected
            assert previous['translations'][k]==expected[k]['beforeTarget']
            assert current['translations'][k]==expected[k]['target']
        ignored=('translations','intentionalUnchanged')
        assert {k:v for k,v in previous.items() if k not in ignored}=={k:v for k,v in current.items() if k not in ignored}
        previous_reasons={k:v for k,v in previous.get('intentionalUnchanged',{}).items() if k not in expected}
        assert previous_reasons==current.get('intentionalUnchanged',{})
        changed_batches.append(new['path'])
    for identity,value in current['translations'].items():
        assert identity not in targets
        targets[identity]=value
assert set(changed_batches)==set(owned)
assert sorted(changed_authored,key=lambda s:int(s.split(':')[1]))==plan['changedIds']
for key in ('authoredStrings','totalRecords','knownDisplayCandidates','heldClassificationUnits','sourceLangSha256','sourceInventorySha256','sourceGlossaryRawSha256','validationDependencies','authoredCreditsHeadings','authoredSubtitleCues'):
    assert before[key]==after[key]
assert before['changedStrings']==22360 and after['changedStrings']==22605
for path,digest in after['validationDependencies'].items():assert sha(ROOT/path)==digest
assert sha(ROOT/'localization/source/english-occurrences.jsonl')==after['sourceInventorySha256']==plan['sourceInventorySha256']
assert sha(ROOT/'localization/glossary/glossary.json')==after['sourceGlossaryRawSha256']==plan['sourceGlossaryRawSha256']
source_path=ROOT/'localization/assets/localizations/english.lang'
assert sha(source_path)==after['sourceLangSha256']==plan['sourceLangSha256']
paths=[source_path,ROOT/before['artifact'],ROOT/after['artifact']]
assert sha(paths[1])==before['artifactSha256'] and sha(paths[2])==after['artifactSha256']
raws=[p.read_bytes() for p in paths]
source,old_rows,new_rows=[parse_lang(raw) for raw in raws]
for raw,rows in zip(raws,[source,old_rows,new_rows]):
    assert len(rows)==23475 and struct.unpack_from('<II',raw)==(len(raw)-4,23475)
    assert build_lang(rows)==raw
token=re.compile(r'\{[^{}\n]+\}|\|[^|\n]*\||<[^<>\n]+>')
line_tails=lambda s:[re.search(r'[ \t]*$',v).group() for v in s.split('\n')]
delta=[]
for s,a,b in zip(source,old_rows,new_rows):
    assert s['ordinal']==a['ordinal']==b['ordinal'] and s['key']==a['key']==b['key']
    assert raws[0][slice(*s['keySpan'])]==raws[1][slice(*a['keySpan'])]==raws[2][slice(*b['keySpan'])]
    if a['value']!=b['value']:
        identity=f"english.lang:{s['ordinal']}";assert identity in expected
        e=expected[identity]
        assert s['value']==a['value']==e['source']==e['beforeTarget']
        assert b['value']==e['target'] and b['value'].startswith(e['protectedPrefix'])
        assert collections.Counter(token.findall(s['value']))==collections.Counter(token.findall(b['value']))
        assert re.findall(r'[+-]?\d+(?:-\d+)?%?',token.sub('',s['value']))==re.findall(r'[+-]?\d+(?:-\d+)?%?',token.sub('',b['value']))
        assert s['value'].count('\n')==b['value'].count('\n')
        assert re.match(r'^\n*',s['value']).group()==re.match(r'^\n*',b['value']).group()
        assert line_tails(s['value'])==line_tails(b['value'])
        assert re.search('[А-Яа-яЁё]',token.sub('',b['value'][len(e['protectedPrefix']):]))
        delta.append(identity)
    else:
        assert raws[1][slice(*a['sourceSpan'])]==raws[2][slice(*b['sourceSpan'])]
assert delta==plan['changedIds']
validate_target(source,new_rows)
contract=read(ROOT/'localization/source/preserve-exactly.json')
assert len(contract['wholeValueLocks'])==804
for lock in contract['wholeValueLocks']:
    n=int(lock['id'].split(':')[1]);assert new_rows[n]['value']==source[n]['value']==lock['value']
assert sum(bool(r['protectedPrefix']) for r in expected.values())==239
inventory=[json.loads(line) for line in (ROOT/'localization/source/english-occurrences.jsonl').read_bytes().splitlines()]
scope=read(Q/'complete-review-scope.json')
groups,covered=complete_review_scope(inventory,scope['ids'],scope['groups'])
review=read(Q/'final-review-rows.json')
assert len(review)==271 and len(groups)==81 and [r['id'] for r in covered]==[r['id'] for r in review]
for r in review:
    n=int(r['id'].split(':')[1]);assert r['key']==source[n]['key'] and r['source']==source[n]['value']
    assert r['beforeTarget']==old_rows[n]['value'] and r['target']==new_rows[n]['value']
repair=read(Q/'repair-review-closure.json')
assert len(repair['rows'])==87 and len(repair['groups'])==15
for r in repair['rows']:assert r==next(x for x in review if x['id']==r['id'])
equal_source=collections.defaultdict(list)
for r in inventory:equal_source[r['value']].append(r['id'])
pair_count=0
for group in equal_source.values():
    for a,b in itertools.combinations(group,2):
        if not ({a,b}&expected.keys()):continue
        assert targets[a]==targets[b]
        pair_count+=1
assert pair_count==218
views=read(Q/'quantity-views.json')['views']
assert len(views)==35
for v in views:
    e=expected[v['id']];prefix=e['protectedPrefix']
    names=re.findall(r'\{([^{}]+)\}',e['source']);assert set(names)==set(v['values'])
    assert set(v['values'].values()) <= {0,1,2,5,21}
    def render(value):
        value=value[len(prefix):]
        value=re.sub(r'\{([^{}]+)\}',lambda match:str(v['values'][match[1]]),value)
        return re.sub(r'\|#[^|]+\|','',value)
    assert v['source']==render(e['source']) and v['target']==render(e['target'])
unchanged=[r['id'] for r in inventory if r['role'] in ('display','mixed') and new_rows[r['ordinal']]['value']==r['value']]
assert len(unchanged)==66
result={'schemaVersion':1,'verifierSha256':sha(Path(__file__)),
        'beforeArtifactSha256':before['artifactSha256'],'artifactSha256':after['artifactSha256'],
        'exactOrderedValueChanges':245,'unrelatedRecordChanges':0,'changedBatches':changed_batches,
        'sourceAndTargetKeysOrderAndRawKeyBytes':'exact across23475 records',
        'sourceOldNewBinaryRoundTrips':'byte exact','currentWholeProtectedValuesExact':804,'exactSourcePrefixes':239,
        'changedStrings':22605,'authoredStrings':23475,'candidateFields':22671,'unchangedCandidates':66,
        'fullReviewFieldBindings':271,'completeGroups':81,'postRepairClosureFields':87,
        'exactSourcePairs':218,'consistencyExceptions':0,'quantityViewBindings':35,
        'scope':'Technical whole-artifact/delta/protection verification; paired/native reading is separate coordinator evidence. No final source, full semantic, independent or runtime acceptance.'}
encoded=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
with (Q/'mechanical-verification.json').open('xb') as f:f.write(encoded)
print(encoded.decode())
