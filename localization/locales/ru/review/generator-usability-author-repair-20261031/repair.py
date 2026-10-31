"""One source-comment-bound correction of Winterhome Generator usability.

Run --apply once, build with the ordinary compiler, then --verify once.
The write plan precedes five authored files; there is no multi-file rollback.
"""
import argparse
import collections
import copy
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
from rebind_source_classification import write_rebind_outputs

VERSION='636dd0506b768f3b61dbf936153f940205824253'
NOTE='localization/source/review/catalog-metadata-20261031/annotations.json'
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
digest=lambda raw:hashlib.sha256(raw).hexdigest()
encode=lambda d:(json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode('utf-8','backslashreplace')
def create(name,data):
    with (Q/name).open('xb') as f:f.write(data if isinstance(data,bytes) else encode(data))


def select(rows):
    # Require the actual subject/predicate. Mere co-occurrence of Generator and
    # operational would wrongly select12710, where the Repair Station is operational.
    return [r['id'] for r in rows if re.search(r'\bthe Generator is operational\b',r['value'],re.I)
            and 'winterhome' in r['key'].casefold()]


def apply():
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()==VERSION
    assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=ROOT)
    source_raw=(ROOT/'localization/assets/localizations/english.lang').read_bytes()
    source=parse_lang(source_raw)
    inventory_raw=(ROOT/'localization/source/english-occurrences.jsonl').read_bytes()
    inventory=[json.loads(l) for l in inventory_raw.splitlines()]
    expected=[1020,10620,10621,10625,10626,10650,10651,10675,10676,10701,12700,12701,12703,12705,12707,21953]
    ids=[f'english.lang:{n}' for n in expected]
    assert select(inventory)==ids and 'english.lang:12710' not in ids
    note=next(r for r in read(ROOT/NOTE) if r['numericId']==18691)
    assert note['sourceId']=='english.lang:1020' and 'it might be switched off' in note['stringSlots'][0]
    manifest_raw=(ROOT/'localization/locales/ru/build/draft-manifest.json').read_bytes()
    manifest=json.loads(manifest_raw)
    old_raw=(ROOT/manifest['artifact']).read_bytes();assert digest(old_raw)==manifest['artifactSha256']
    old=parse_lang(old_raw);new=copy.deepcopy(old)
    captions=[1020,10621,10626,10651,10676,10701,12701,12703,12705,12707]
    for n in captions:
        assert source[n]['value']=='The Generator is operational' and old[n]['value']=='Генератор работает'
        new[n]['value']='Генератор можно использовать'
    for n in [10620,10625,10650,10675]:
        # The assigned coordinator authors the new complete predicate. The tool
        # retains the exact reviewed remainder; it never retranslates neighbors.
        before='Сэр, Генератор снова работает'
        assert old[n]['value'].startswith(before)
        new[n]['value']='Сэр, Генератор снова можно использовать'+old[n]['value'][len(before):]
    before='Генератор снова исправен, и его можно безопасно включить.'
    assert old[12700]['value'].startswith(before)
    new[12700]['value']='Генератор снова можно использовать, и его можно безопасно включить.'+old[12700]['value'][len(before):]
    before='Когда Генератор работает,'
    assert old[21953]['value'].startswith(before)
    new[21953]['value']='Когда Генератор можно использовать,'+old[21953]['value'][len(before):]
    assert [n for n,(a,b) in enumerate(zip(old,new)) if a['value']!=b['value']]==expected
    validate_target(source,new)
    built=build_lang(new);assert build_lang(parse_lang(built))==built
    groups=[];review_ids=set()
    for n in [1020,10621,10626,10651,10676,10701,12701,12703,12705,12707,21953,12711]:
        prefix=source[n]['key'] if n==21953 else source[n]['key'].rsplit('/',1)[0]+'/'
        members=[r['id'] for r in inventory if r['key']==prefix or r['key'].startswith(prefix)]
        groups.append({'prefix':prefix,'ids':members});review_ids.update(members)
    assert len(review_ids)==37 and len(groups)==12
    review=[{'id':r['id'],'key':r['key'],'source':r['value'],'beforeTarget':old[r['ordinal']]['value'],
             'target':new[r['ordinal']]['value']} for r in inventory if r['id'] in review_ids]
    pending={};frozen={};deltas=[];found=set()
    for p in sorted((ROOT/'localization/locales/ru/batches').glob('*.json')):
        raw=p.read_bytes();d=json.loads(raw);selected=set(ids)&d['translations'].keys()
        if not selected:continue
        assert raw==subprocess.check_output(['git','show',VERSION+':'+str(p.relative_to(ROOT))],cwd=ROOT)
        assert not (selected&found);found.update(selected)
        for identity in selected:d['translations'][identity]=new[int(identity.split(':')[1])]['value']
        pending[p]=encode(d);frozen[p]=raw
        deltas.append({'path':str(p.relative_to(ROOT)),'beforeSnapshot':'before-'+p.name,
                       'beforeSha256':digest(raw),'afterSha256':digest(pending[p])})
    assert found==set(ids) and len(pending)==5
    plan={'schemaVersion':1,'historicalInputVersion':VERSION,'sourceLangSha256':digest(source_raw),
          'sourceInventorySha256':digest(inventory_raw),'sourceGlossaryRawSha256':manifest['sourceGlossaryRawSha256'],
          'beforeArtifactSha256':manifest['artifactSha256'],'preflightArtifactSha256':digest(built),
          'changedIds':ids,'contextIds':[r['id'] for r in review],'groups':groups,'batchDeltas':deltas,
          'sourceAnnotation':{'path':NOTE,'sha256':sha(ROOT/NOTE),'numericId':18691},
          'reason':'The original author explicitly distinguishes usable from running or fully serviceable. Apply to the same Winterhome Generator capability predicate and its exact repetitions; do not transfer this context to other operational subjects.',
          'negativeSelectorControl':'12710 concerns the operational Repair Station and remains unchanged.',
          'writeBoundary':'Recovery plan first; five authored files; completion receipt last; no multi-file rollback.'}
    create('before-manifest.json',manifest_raw)
    for p,raw in frozen.items():create('before-'+p.name,raw)
    create('correction-plan.json',plan);create('review-rows.json',review)
    write_rebind_outputs(pending,frozen,Q/'application.json',encode(plan))
    print(json.dumps({'appliedValues':16,'batches':5,'contextFields':37,'preflightArtifactSha256':digest(built)}))


def verify():
    plan=read(Q/'correction-plan.json');before=read(Q/'before-manifest.json')
    after=read(ROOT/'localization/locales/ru/build/draft-manifest.json')
    assert read(Q/'application.json')==read(Q/'application-plan.json')==plan
    assert before['artifactSha256']==plan['beforeArtifactSha256'] and after['artifactSha256']==plan['preflightArtifactSha256']
    source_raw=(ROOT/'localization/assets/localizations/english.lang').read_bytes()
    old_raw=(ROOT/before['artifact']).read_bytes();new_raw=(ROOT/after['artifact']).read_bytes()
    source,old,new=[parse_lang(raw) for raw in [source_raw,old_raw,new_raw]]
    assert digest(source_raw)==plan['sourceLangSha256']==after['sourceLangSha256']
    assert digest(old_raw)==before['artifactSha256'] and digest(new_raw)==after['artifactSha256']
    for raw,rows in zip([source_raw,old_raw,new_raw],[source,old,new]):assert len(rows)==23475 and build_lang(rows)==raw
    assert before['changedStrings']==after['changedStrings']==22613
    invariant=['authoredStrings','totalRecords','knownDisplayCandidates','heldClassificationUnits','sourceInventorySha256',
               'sourceGlossaryRawSha256','validationDependencies','authoredCreditsHeadings','authoredSubtitleCues']
    for key in invariant:assert before[key]==after[key]
    for path,value in after['validationDependencies'].items():assert sha(ROOT/path)==value
    assert sha(ROOT/'localization/source/english-occurrences.jsonl')==after['sourceInventorySha256']==plan['sourceInventorySha256']
    assert sha(ROOT/'localization/glossary/glossary.json')==after['sourceGlossaryRawSha256']==plan['sourceGlossaryRawSha256']
    assert sha(ROOT/plan['sourceAnnotation']['path'])==plan['sourceAnnotation']['sha256']
    expected={r['id']:r for r in read(Q/'review-rows.json')};delta=[]
    for s,a,b in zip(source,old,new):
        assert s['ordinal']==a['ordinal']==b['ordinal'] and s['key']==a['key']==b['key']
        assert source_raw[slice(*s['keySpan'])]==old_raw[slice(*a['keySpan'])]==new_raw[slice(*b['keySpan'])]
        identity=f"english.lang:{s['ordinal']}"
        if a['value']!=b['value']:
            assert identity in plan['changedIds'] and a['value']==expected[identity]['beforeTarget'] and b['value']==expected[identity]['target']
            assert TOKEN.findall(s['value'])==TOKEN.findall(b['value'])
            assert re.findall(r'\d+',TOKEN.sub('',s['value']))==re.findall(r'\d+',TOKEN.sub('',b['value']))
            assert a['value'].count('\n')==b['value'].count('\n')
            tails=lambda text:[re.search(r'[ \t]*$',line).group() for line in text.split('\n')]
            assert tails(a['value'])==tails(b['value']);delta.append(identity)
        else:assert old_raw[slice(*a['sourceSpan'])]==new_raw[slice(*b['sourceSpan'])]
    assert delta==plan['changedIds']
    validate_target(source,new)
    contract=read(ROOT/'localization/source/preserve-exactly.json')
    assert len(contract['wholeValueLocks'])==804
    for row in contract['wholeValueLocks']:
        n=int(row['id'].split(':')[1]);assert source[n]['value']==new[n]['value']==row['value']
    prefixes=[(r['id'],s) for r in contract['spans'] for s in r['spans'] if s['kind']=='source-deprecation-prefix']
    assert len(prefixes)==239
    for identity,span in prefixes:
        n=int(identity.split(':')[1]);assert new[n]['value'][span['start']:span['end']]==span['value']
    owned={d['path']:d for d in plan['batchDeltas']};authored_delta=[];all_targets={}
    assert [r['path'] for r in before['batches']]==[r['path'] for r in after['batches']]
    changed_batches=[]
    for a,b in zip(before['batches'],after['batches']):
        p=ROOT/b['path'];current=read(p);assert sha(p)==b['sha256'] and a['strings']==b['strings']
        if a!=b:
            d=owned[b['path']];snapshot=Q/d['beforeSnapshot'];previous=read(snapshot)
            assert sha(snapshot)==a['sha256']==d['beforeSha256'] and sha(p)==d['afterSha256']
            assert snapshot.read_bytes()==subprocess.check_output(['git','show',VERSION+':'+b['path']],cwd=ROOT)
            assert {k:v for k,v in current.items() if k!='translations'}=={k:v for k,v in previous.items() if k!='translations'}
            assert set(current['translations'])==set(previous['translations'])
            authored_delta.extend(k for k in current['translations'] if current['translations'][k]!=previous['translations'][k])
            changed_batches.append(b['path'])
        for identity,value in current['translations'].items():assert identity not in all_targets;all_targets[identity]=value
    assert set(changed_batches)==set(owned)
    assert sorted(authored_delta,key=lambda s:int(s.split(':')[1]))==plan['changedIds']
    inventory=[json.loads(l) for l in (ROOT/'localization/source/english-occurrences.jsonl').read_bytes().splitlines()]
    assert select(inventory)==plan['changedIds']
    for row in expected.values():
        n=int(row['id'].split(':')[1]);assert row['key']==source[n]['key'] and row['source']==source[n]['value']
        assert row['beforeTarget']==old[n]['value'] and row['target']==new[n]['value']
    selected=[]
    for group in plan['groups']:
        ids=[r['id'] for r in inventory if r['key']==group['prefix'] or r['key'].startswith(group['prefix'])]
        assert ids==group['ids'];selected.extend(ids)
    assert len(selected)==len(set(selected))==37 and set(selected)==set(plan['contextIds'])
    same=collections.defaultdict(list)
    for row in inventory:same[row['value']].append(row['id'])
    pairs=0
    for group in same.values():
        for a,b in itertools.combinations(group,2):
            if not ({a,b}&set(plan['changedIds'])):continue
            assert all_targets[a]==all_targets[b];pairs+=1
    unchanged=[r['id'] for r in inventory if r['role'] in ('display','mixed') and new[r['ordinal']]['value']==r['value']]
    assert len(unchanged)==58
    result={'schemaVersion':1,'verifierSha256':sha(Path(__file__)),'beforeArtifactSha256':before['artifactSha256'],
            'artifactSha256':after['artifactSha256'],'exactOrderedValueChanges':16,'unrelatedRecordChanges':0,
            'keysOrderAndRawKeyBytes':'exact across23475 records','sourceOldNewRoundTrips':'byte exact',
            'wholeProtectedValuesExact':804,'exactSourcePrefixes':239,'authoredStrings':23475,'changedStrings':22613,
            'candidateFields':22671,'intentionalUnchangedCandidates':58,'contextFields':37,'completeGroups':12,
            'strictExactSourcePairs':pairs,'consistencyExceptions':0,'sourceAnnotationNumericId':18691,
            'repairStationNegativeControl':'12710/12711 source and target record bytes unchanged',
            'scope':'Static exact correction/protection proof, not full semantic, independent or runtime acceptance.'}
    create('mechanical-verification.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--apply',action='store_true');group.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    apply() if args.apply else verify()
