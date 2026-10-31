"""Freeze current correction closure and exact independent follow-up delta."""
import hashlib
import json
from pathlib import Path
import re

from current_ru_review_corpus import collect_current
from ru_editorial_review_sets import build_closure, compare_corpora, delta_review
from ru_regression_catalog import resolve

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'localization/locales/ru/audit/semantic-20261101'
PREVIOUS=ROOT/'localization/locales/ru/review/editorial-cycle-1-20261101'
OUT=ROOT/'localization/locales/ru/review/editorial-cycle-2-20261101'
REG=ROOT/'localization/locales/ru/audit/regressions-20261101-v3'


def main():
    sha=lambda raw:hashlib.sha256(raw).hexdigest()
    encode=lambda value:(json.dumps(value,ensure_ascii=True,indent=2)+'\n').encode()
    bm=json.loads((BASE/'manifest.json').read_bytes())
    baseline=[json.loads(s) for s in (BASE/'paired-corpus.jsonl').read_bytes().splitlines()]
    current,meta,frozen=collect_current(ROOT,bm,baseline)
    pm=json.loads((PREVIOUS/'review-manifest.json').read_bytes())
    for ref in pm['outputs']:
        if sha((ROOT/ref['path']).read_bytes())!=ref['sha256']:
            raise ValueError('Previous immutable closure evidence differs')
    old={r['id']:r for r in [json.loads(s) for s in (PREVIOUS/'review-rows.jsonl').read_bytes().splitlines()]}
    previous=[old.get(r['id'],r) for r in baseline]
    corrected=compare_corpora(previous,current)
    proposal=json.loads((OUT/'authored-corrections.json').read_bytes())
    if set(corrected)!=set(proposal['translations']) or len(corrected)!=7:
        raise ValueError('Actual second correction delta differs')
    previous_closure=json.loads((PREVIOUS/'closure.json').read_bytes())
    plan=json.loads((PREVIOUS/'closure-plan.json').read_bytes())
    watch_pattern=re.compile(r'watch[\s_-]*towers?',re.I)
    watch_ids=[r['id'] for r in current if watch_pattern.search(r['source']) or watch_pattern.search(r.get('key') or '')]
    selector={'id':'watchtower-approved-building-and-generic-controls',
              'reason':'Enumerate singular/plural, joined/hyphenated/spaced source spellings and actual key owners. City-law building uses approved glossary term; generic military/Mountain Watchtower remains a separate descriptive referent.',
              'sourceRegex':[r'\bwatch[\s_-]*towers?\b'],'targetRegex':[r'Сторожев\w*\s+(?:башн\w*|вышк\w*)'],'sourceIds':watch_ids}
    plan['selectors'].append(selector)
    plan['selectors'].append({'id':'actual-source-difficulty-legacy-controls',
                              'reason':'Stored values, not Easy/Medium/Hard key names, determine wording; preserve the intentional easy value under Hard.',
                              'sourceIds':[r['id'] for r in current if (r.get('key') or '').startswith('UI/Tooltips/Difficulty/')]})
    # Extend complete context from actual inventory, not guessed ordinal ranges.
    groups=set(plan['completeGroups'])
    for identity in corrected:
        row=next(r for r in current if r['id']==identity);key=row['key']
        if '/Entries/' in key:
            first,rest=key.split('/Entries/',1);groups.add(first+'/Entries/'+rest.split('/')[0])
        else:groups.add('UI/Tooltips/Difficulty' if key.startswith('UI/Tooltips/Difficulty/') else key.rsplit('/',1)[0])
    groups={g for g in groups if not any(g.startswith(other+'/') for other in groups if other!=g)}
    plan.update(cycle=2,completeGroups=sorted(groups),cycleCorrectedIds=corrected,invalidatedIds=[])
    old_spec=ROOT/'localization/locales/ru/audit/regressions-20261101-v2/spec.json'
    spec=json.loads(old_spec.read_bytes())
    spec['previousSpec']={'path':str(old_spec.relative_to(ROOT)),'sha256':sha(old_spec.read_bytes()),'reason':'Retain prior4153 mandatory units and add source-bound corrective regressions/class selectors; no source/glossary changes.'}
    spec['instructionProvenance']['sha256']=sha((ROOT/'AGENTS.md').read_bytes())
    added=set(meta['changedIds'])|set(watch_ids)|{'english.lang:'+str(i) for i in (6075,17163,17165,17168)}
    spec['components'].append({'id':'consolidated-editorial-correction-regressions',
                               'rationale':'Actual corrected IDs from both cycles, all Watchtower source/key-owner variants and accepted Ice Crevasse identity controls; explicit source-linked selection, not a runtime visibility assertion.',
                               'sourceIds':[r['id'] for r in current if r['id'] in added],
                               'completeParentsOf':['english.lang:12270','english.lang:12272','english.lang:13766','english.lang:23289']})
    for item in spec['separateContextComponents']:
        if item['path'].endswith('revision-2/consumer-verification.json'):
            item['path']='localization/locales/ru/native-text/revision-3/consumer-verification.json'
    catalog=resolve(current,json.loads((ROOT/spec['specialScenes']['path']).read_bytes()),spec)
    catalog['inputs']={k:spec[k] for k in ('inventory','specialScenes','nativeInventory')}
    catalog['specSha256']=sha(encode(spec))
    closure=build_closure(baseline,current,plan,catalog['sourceIds'])
    removed=set(previous_closure['closureIds'])-set(closure['closureIds'])
    # No silent retirement: if any selected dependency disappears, reconcile explicitly.
    if removed:raise ValueError('Dependency retirement requires root adjudication: '+str(sorted(removed)))
    delta=delta_review([r['id'] for r in current],previous_closure,closure,corrected,[],{})
    selected=set(delta['reviewIds']);prev_by_id={r['id']:r for r in previous}
    rows=[dict(r,previousTarget=prev_by_id[r['id']]['target'],previousTargetUtf16Sha256=prev_by_id[r['id']]['targetUtf16Sha256']) for r in current if r['id'] in selected]
    suffix=lambda v:[re.search(r'[ \t\r]*$',line).group() for line in v.split('\n')]
    if any(r['key'] is not None and (r['source'].count('\n')!=r['target'].count('\n') or suffix(r['source'])!=suffix(r['target'])) for r in current):
        raise ValueError('Full corpus whitespace preservation differs')
    outputs={REG/'spec.json':encode(spec),REG/'catalog.json':encode(catalog),OUT/'closure-plan.json':encode(plan),
             OUT/'closure.json':encode(closure),OUT/'delta.json':encode(delta),
             OUT/'changed-ids.txt':('\n'.join(corrected)+'\n').encode(),
             OUT/'closure-ids.txt':('\n'.join(closure['closureIds'])+'\n').encode(),
             OUT/'review-ids.txt':('\n'.join(delta['reviewIds'])+'\n').encode(),
             OUT/'review-rows.jsonl':b''.join((json.dumps(r,ensure_ascii=True)+'\n').encode() for r in rows),
             OUT/'structural-verification.json':encode({'status':'passed','allUnits':23479,'secondCycleChanges':7,'totalChangesFromSemanticBaseline':len(meta['changedIds']),'newlinesAndLineSuffixes':'exact23475','sourceAndGlossary':'unchanged','nativeSha256':meta['nativeSha256'],'langSha256':meta['langSha256']})}
    for ref in pm['inputs']:
        p=ROOT/ref['path'] if not Path(ref['path']).is_absolute() else Path(ref['path'])
        frozen[p]=p.read_bytes()
    for p in [PREVIOUS/'review-manifest.json',PREVIOUS/'closure.json',PREVIOUS/'evidence/03-independent-diff/completion.json',
              PREVIOUS/'evidence/03-independent-diff/findings.json',OUT/'authored-corrections.json',OUT/'application-plan.json',
              ROOT/'AGENTS.md',ROOT/'tools/prepare_ru_editorial_cycle_2.py',ROOT/'tools/ru_regression_catalog.py',
              ROOT/'localization/locales/ru/native-text/revision-3/consumer-verification.json']:
        frozen[p]=p.read_bytes()
    manifest_path=OUT/'review-manifest.json'
    if REG.exists() or any(p.exists() for p in list(outputs)+[manifest_path]):
        raise ValueError('Existing cycle output requires reconciliation')
    pins=[]
    for p,raw in sorted(frozen.items()):
        if p.read_bytes()!=raw:raise ValueError('Input changed during freeze')
        pins.append({'path':str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),'sha256':sha(raw),'bytes':len(raw)})
    REG.mkdir()
    for p,raw in outputs.items():p.write_bytes(raw)
    manifest={'schemaVersion':1,'status':'immutable exact independent correction delta','current':meta,'cycle':2,
              'sourceSemanticUnitsRetained':23479,'previousIndependentClosureUnits':len(previous_closure['closureIds']),
              'closureUnits':len(closure['closureIds']),'mandatoryRegressionUnits':len(catalog['sourceIds']),
              'reviewUnits':len(rows),'correctedUnits':len(corrected),'newClosureUnits':len(delta['newClosureIds']),
              'explicitInvalidations':0,'retiredDependencies':[],'reviewSet':'exactly corrected IDs + newly added closure IDs; no blanket closure reread',
              'inputs':pins,'outputs':[{'path':str(p.relative_to(ROOT)),'sha256':sha(raw),'bytes':len(raw)} for p,raw in outputs.items()],
              'runtime':'owner-skipped; unchanged and unverified'}
    manifest_path.write_bytes(encode(manifest))
    print(json.dumps({k:manifest[k] for k in ('closureUnits','mandatoryRegressionUnits','reviewUnits','correctedUnits','newClosureUnits')}))


if __name__=='__main__':main()
