"""Apply eight coordinator-authored values and explain seven literal x markers.

This is a one-use, source-bound correction. It creates immutable before inputs
and a recovery plan before changing existing batches; it has no multi-file rollback.
It neither accepts the full corpus nor proves runtime consumers.
"""
import copy
import hashlib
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
from frostpunk_unlocks import decode_unlocks,encode_unlocks,bind_unlocks
from localization_special_registry import city_rename_dependencies,prototype_intro_dependencies
from rebind_source_classification import write_rebind_outputs

VERSION='a6dd988cd83f8256768678647b3a759c9ced04b6'
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(Path(p).read_bytes())
encoded=lambda d:(json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode('utf-8','backslashreplace')
def create(name,data):
    with (Q/name).open('xb') as f:f.write(data if isinstance(data,bytes) else encoded(data))

# Wording is authored by the assigned coordinator, directly from the English fields.
WORDS={
 2999:'Надзиратель с волнением сообщает об угрозах со стороны рабочих: «Сэр, группа рабочих грубо меня оскорбила и пригрозила расправой после выговора, который они получили от меня. На следующий день меня ждала записка, прибитая к моему столу: „Твой час близок“ — и рисунок висельника. Нас меньше, и помощи поблизости нет. Скоро рабочие вцепятся нам в глотки, если мы ничего не предпримем! Дайте нам оружие, чтобы защититься, и мы удержим их в узде».',
 4820:'Спасаясь бегством, мы покинули <starting population> и пересекли море, чтобы добраться до замёрзшего севера. По пути нашу колонну накрыла метель и разметала её.\n\nЛишь горстке из нас удалось добраться до <landing site>. \n\nНаша цель — <goal>. Нам следует сосредоточить усилия на ней и обыскать <region>, чтобы её достичь.\n\nЧто бы мы ни делали, теперь нужно готовиться к худшему: привычный нам мир рухнул.',
 13516:'Новый Лондон',
 18727:'Панель катаклизма',
 18728:'Дерево идеологии',
 18729:'Кнопка социальных технологий',
 18730:'Кнопка дерева технологий',
 18731:'Панель технологий открыта',
}
MARKERS=[20264,20269,20274,20279,20284,20647,20652]
MARKER_REASON=('Intentional unchanged original ASCII x (U+0078), a one-character source placeholder in this distinct scalar /1 node. '
 'The complete five-field parent was read; its real Specialist/Worker lines remain translated separately. '
 'Preserve the literal placeholder without inventing absent dialogue or substituting Cyrillic х. '
 'This is a visible-source-content disposition, not a technical exclusion, invisibility finding or runtime pass. '
 'See localization/locales/ru/review/final-unchanged-candidates-20261031/current-decision.json.')

assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()==VERSION
assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=ROOT)
source_raw=(ROOT/'localization/assets/localizations/english.lang').read_bytes()
source=parse_lang(source_raw)
inventory_raw=(ROOT/'localization/source/english-occurrences.jsonl').read_bytes()
inventory=[json.loads(l) for l in inventory_raw.splitlines()]
manifest_path=ROOT/'localization/locales/ru/build/draft-manifest.json'
before_raw=manifest_path.read_bytes();before=json.loads(before_raw)
assert before_raw==subprocess.check_output(['git','show',VERSION+':'+str(manifest_path.relative_to(ROOT))],cwd=ROOT)
assert sha(source_raw)==before['sourceLangSha256'] and sha(inventory_raw)==before['sourceInventorySha256']
old_raw=(ROOT/before['artifact']).read_bytes();assert sha(old_raw)==before['artifactSha256']
old=parse_lang(old_raw);target=copy.deepcopy(old)
for n,value in WORDS.items():
    assert source[n]['value']==old[n]['value']
    assert TOKEN.findall(source[n]['value'])==TOKEN.findall(value)
    assert source[n]['value'].count('\n')==value.count('\n')
    tails=lambda s:[re.search(r'[ \t]*$',line).group() for line in s.split('\n')]
    assert tails(source[n]['value'])==tails(value)
    target[n]['value']=value
for n in MARKERS:assert source[n]['value']==old[n]['value']=='x'
validate_target(source,target)
built=build_lang(target);assert build_lang(parse_lang(built))==built
assert [n for n,(a,b) in enumerate(zip(old,target)) if a['value']!=b['value']]==list(WORDS)

selected={13516,*range(18727,18736)}
groups=[]
for n in [2999,4820,*MARKERS]:
    prefix=source[n]['key'].rsplit('/',1)[0]+'/'
    ids=[r['id'] for r in inventory if r['key'].startswith(prefix)]
    groups.append({'prefix':prefix,'ids':ids})
    selected.update(int(k.split(':')[1]) for k in ids)
groups.extend([{'prefix':source[13516]['key'],'ids':['english.lang:13516']},
               {'prefix':'Generated/UnlocksConfig/Unlocks/','ids':[f'english.lang:{n}' for n in range(18727,18736)]}])
assert len(selected)==55 and len(groups)==11
def review_row(n):return {'id':inventory[n]['id'],'key':source[n]['key'],'source':source[n]['value'],
                         'beforeTarget':old[n]['value'],'target':target[n]['value']}
review=[review_row(n) for n in sorted(selected)]
rename=city_rename_dependencies(inventory)
assert len(rename)==40 and all(target[int(k.split(':')[1])]['value']=='Новый Лондон' for k in rename)
assert prototype_intro_dependencies(inventory)==['english.lang:4819','english.lang:4820','english.lang:4821']
unlock_path=ROOT/'localization/assets/common/configs/frostpunkunlocksconfig.bin'
unlock_raw=unlock_path.read_bytes();graph=decode_unlocks(unlock_raw)
assert encode_unlocks(graph)==unlock_raw
bindings=bind_unlocks(graph,inventory);assert len(bindings)==9
technical={'sourceInventorySha256':sha(inventory_raw),'unlockConfigSha256':sha(unlock_raw),
 'unlockConfigBytes':len(unlock_raw),'unlockEntries':len(graph['entries']),'unlockRoundTrip':'byte exact',
 'unlockDisplayBindings':bindings,'cityNameDependencyIds':rename,
 'prototypeAnnotations':TOKEN.findall(source[4820]['value']),
 'immutableConfigs':{},'nonRussianFormatMetadata':{}}
for filename in ['frostpunkquestsconfig.bin','frostpunkcustomscenariosconfig.bin']:
    p=ROOT/'localization/assets/common/configs'/filename
    technical['immutableConfigs'][str(p.relative_to(ROOT))]=sha(p.read_bytes())
for locale in ['french','german']:
    p=ROOT/f'localization/assets/localizations/{locale}.lang'
    raw=p.read_bytes();rows=parse_lang(raw)
    assert len({r['key'] for r in rows})==len(rows)
    by_key={r['key']:r['value'] for r in rows}
    expected=by_key[source[13516]['key']]
    assert expected!=source[13516]['value']
    assert all(by_key[source[int(k.split(':')[1])]['key']]==expected for k in rename)
    technical['nonRussianFormatMetadata'][locale]={
      'fileSha256':sha(raw),'expectedNameDiffersFromEnglish':True,'all40CityValuesEqualExpected':True,
      'expectedNameValueSha256':sha(expected.encode('utf-8','surrogateescape')),
      'unlockKeyPresent':{str(n):source[n]['key'] in by_key for n in range(18727,18732)},
      'unlockValueEqualsEnglish':{str(n):by_key.get(source[n]['key'])==source[n]['value']
                                 for n in range(18727,18732) if source[n]['key'] in by_key},
      'prototypeAngleAnnotationsEqualEnglish':TOKEN.findall(by_key[source[4820]['key']])==TOKEN.findall(source[4820]['value']),
      'wordingUsedAsTranslationSource':False}

pending={};frozen={};deltas=[];found=set()
for p in sorted((ROOT/'localization/locales/ru/batches').glob('*.json')):
    raw=p.read_bytes();d=json.loads(raw);relevant=[n for n in [*WORDS,*MARKERS] if f'english.lang:{n}' in d['translations']]
    if not relevant:continue
    assert raw==subprocess.check_output(['git','show',VERSION+':'+str(p.relative_to(ROOT))],cwd=ROOT)
    for n in relevant:
        identity=f'english.lang:{n}';assert identity not in found;found.add(identity)
        if n in WORDS:
            d['translations'][identity]=WORDS[n]
            if identity in d.get('intentionalUnchanged',{}):del d['intentionalUnchanged'][identity]
        else:d.setdefault('intentionalUnchanged',{})[identity]=MARKER_REASON
    pending[p]=encoded(d);frozen[p]=raw
    deltas.append({'path':str(p.relative_to(ROOT)),'beforeSnapshot':'before-'+p.name,
                   'beforeSha256':sha(raw),'afterSha256':sha(pending[p])})
assert len(found)==15 and len(pending)==6
plan={'schemaVersion':1,'historicalInputVersion':VERSION,'sourceLangSha256':sha(source_raw),
      'sourceInventorySha256':sha(inventory_raw),'sourceGlossaryRawSha256':before['sourceGlossaryRawSha256'],
      'beforeArtifactSha256':before['artifactSha256'],'preflightArtifactSha256':sha(built),
      'changedIds':[f'english.lang:{n}' for n in WORDS],'markerIds':[f'english.lang:{n}' for n in MARKERS],
      'batchDeltas':deltas,'writeBoundary':'Recovery plan first, six files then completion receipt; no multi-file rollback.'}
create('before-manifest.json',before_raw)
create('before-special-scenes.json',(ROOT/'localization/source/special-scenes.json').read_bytes())
for p,raw in frozen.items():create('before-'+p.name,raw)
create('correction-plan.json',plan)
create('review-scope.json',{'groups':groups,'ids':[r['id'] for r in review],
                         'supplementalCityLabelIds':[k for k in rename if k!='english.lang:13516']})
create('review-rows.json',review)
create('city-label-rows.json',[review_row(int(k.split(':')[1])) for k in rename])
create('technical-evidence.json',technical)
write_rebind_outputs(pending,frozen,Q/'application.json',encoded(plan))
print(json.dumps({'appliedValues':len(WORDS),'markerDispositions':len(MARKERS),'batches':len(pending),
                  'reviewFields':len(review),'groups':len(groups),'preflightArtifactSha256':sha(built)}))
