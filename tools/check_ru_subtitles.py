#!/usr/bin/env python3
"""Check cue framing and the real draft builder using disposable input fixtures."""
import contextlib, copy, hashlib, io, json, shutil, tempfile
from pathlib import Path
import build_ru_draft as b
from frostpunk_assets import parse_lang
from frostpunk_subtitles import cues, frame, apply_authored_cues, TRACKS
from validate_source import validate_target
root = Path(__file__).resolve().parents[1]
m = json.loads((root/'localization/locales/ru/build/draft-manifest.json').read_text())
wp = root/'localization/locales/ru/special-cases/intro-subtitles.json'
w = json.loads(wp.read_text())
s = parse_lang((root/'localization/assets/localizations/english.lang').read_bytes())
t = parse_lang((root/m['artifact']).read_bytes())
results = []
def reject(name, fn, reason):
    try: fn()
    except ValueError as e:
        assert reason in str(e), (name, str(e))
        results.append({'test': name, 'result': 'passed', 'reason': str(e)})
    else: raise AssertionError(name)
for n in TRACKS:
    assert apply_authored_cues(s[n]['value'], w['tracks'][f'english.lang:{n}']['cues']) == t[n]['value']
    assert frame(s[n]['value']) == frame(t[n]['value'])
results.append({'test': '59 compiled cues and exact original framing', 'result': 'passed'})
words = w['tracks']['english.lang:22046']['cues']
for key, value in [('3', None), ('18', 'Лишняя реплика.'), ('3', 'Строка\n2'), ('3', '<b>Строка</b>')]:
    bad = dict(words)
    if value is None: bad.pop(key)
    else: bad[key] = value
    reject('invalid cue '+repr((key,value)), lambda: apply_authored_cues(s[22046]['value'], bad), 'coverage' if key == '18' or value is None else 'wording/control')
bad = copy.deepcopy(t)
bad[22046]['value'] = bad[22046]['value'].replace('00:00:03,000','00:00:03,001',1)
reject('timestamp tamper after valid prose control', lambda: validate_target(s,bad), 'subtitle cue/timing changed')
with tempfile.TemporaryDirectory(prefix='frostpunk-cue-fixture-') as d:
    f = Path(d).resolve()
    names = set(m['validationDependencies']) | {'localization/assets/localizations/english.lang','localization/source/english-occurrences.jsonl','localization/glossary/glossary.json','localization/glossary/locales/ru/draft.json','localization/locales/ru/special-cases/credits-headings.json',str(wp.relative_to(root))}
    names |= {str(p.relative_to(root)) for p in (root/'localization/locales/ru/batches').glob('*.json')}
    for name in names:
        p = f/name; p.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(root/name,p)
    b.ROOT = f; b.LOCALE = f/'localization/locales/ru'
    def run():
        with contextlib.redirect_stdout(io.StringIO()): b.main()
    run()
    fm = json.loads((b.LOCALE/'build/draft-manifest.json').read_text())
    assert fm['artifactSha256'] == m['artifactSha256']
    results.append({'test':'isolated complete builder positive control','result':'passed'})
    def save(obj): (f/wp.relative_to(root)).write_text(json.dumps(obj,ensure_ascii=False)+'\n')
    bad = copy.deepcopy(w); bad['tracks']['english.lang:22046']['sourceValueSha256']='0'*64; save(bad)
    reject('stale source value', run, 'source binding differs')
    bad = copy.deepcopy(w); bad['targetGlossaryDraftSha256']='0'*64; save(bad)
    reject('stale target glossary', run, 'source/locale/glossary binding differs')
    save(w); bp=b.LOCALE/'batches/013-intro-subtitles.json'; batch=json.loads(bp.read_text())
    batch['translations']['english.lang:22046']=t[22046]['value']; bp.write_text(json.dumps(batch))
    reject('dual direct/cue input',run,'both directly and as cues')
    batch['translations']={}; bp.write_text(json.dumps(batch))
    bad=copy.deepcopy(w); bad['tracks']['english.lang:22046']['cues']['3']='Время неопределённости.'; save(bad); run()
    fm=json.loads((b.LOCALE/'build/draft-manifest.json').read_text()); changed=parse_lang((f/fm['artifact']).read_bytes())
    assert cues(changed[22046]['value'])[2]['text']=='Время неопределённости.'
    assert frame(changed[22046]['value'])==frame(s[22046]['value'])
    results.append({'test':'sole cue-map edit survives normal full rebuild','result':'passed'})
report={'scope':'Mechanical checks only; no editorial/layout/runtime acceptance','artifactSha256':m['artifactSha256'],'wordingSha256':hashlib.sha256(wp.read_bytes()).hexdigest(),'validationDependencies':m['validationDependencies'],'harnessSha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'priorHarnessAttempts':'Initial ad hoc attempts used a wrong expected error and an unresolved macOS temp path; corrected in this harness. No product change.','tests':results}
(root/'localization/locales/ru/build/subtitle-adapter-checks.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(results,ensure_ascii=False,indent=2))
