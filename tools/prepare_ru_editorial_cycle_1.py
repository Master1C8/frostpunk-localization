"""Freeze actual corrected resources and a reproducible first diff-review closure."""
import hashlib
import json
from pathlib import Path
import re

from current_ru_review_corpus import collect_current
from ru_editorial_review_sets import build_closure

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'localization/locales/ru/audit/semantic-20261101'
OUT = ROOT/'localization/locales/ru/review/editorial-cycle-1-20261101'


def main():
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    encode = lambda v: (json.dumps(v, ensure_ascii=True, indent=2)+'\n').encode()
    baseline_manifest = json.loads((BASE/'manifest.json').read_bytes())
    baseline_raw = (BASE/'paired-corpus.jsonl').read_bytes()
    if sha(baseline_raw) != baseline_manifest['outputs'][str((BASE/'paired-corpus.jsonl').relative_to(ROOT))]['sha256']:
        raise ValueError('Full audit baseline differs')
    baseline = [json.loads(s) for s in baseline_raw.splitlines()]
    current, metadata, frozen = collect_current(ROOT, baseline_manifest, baseline)
    application = json.loads((OUT/'application-plan.json').read_bytes())
    expected = {r['id'] for r in application['changes']} | {'native.__ustring:20365028'}
    if set(metadata['changedIds']) != expected or len(expected) != 112:
        raise ValueError('Actual resource delta differs from accepted batch')
    mandatory_path = ROOT/baseline_manifest['regressionCatalog']
    mandatory = json.loads(mandatory_path.read_bytes())['sourceIds']
    by_id = {r['id']:r for r in current}
    groups = sorted({by_id[i]['key'].rsplit('/',1)[0] for i in expected if by_id[i].get('key') and '/Entries/' not in by_id[i]['key']})
    # A full parent already contains its descendant group; retain the actual union.
    groups = [g for g in groups if not any(g.startswith(other+'/') for other in groups if g != other)]
    selectors = [
        {'id':'boss-foreman-address', 'reason':'Approved Boss title and distinct Foreman/overseer concepts; address and inflections across all stored variants.', 'sourceRegex':[r'\bBoss\b',r'\bForem[ae]n\b'], 'targetRegex':[r'\b(?:Шеф|Босс)\w*']},
        {'id':'guard-security-post-distinction', 'reason':'Guard Station must not collapse into Security Outpost; include names, inflections and joined key variants.', 'sourceRegex':[r'\bGuard(?:[\s_-]*(?:Station|Post|Tower|s))?\b',r'\bSecurity[\s_-]*Outpost\b'], 'targetRegex':[r'Пост(?:а|у|ом|е|ы|ов|ам|ами|ах)?\s+(?:стражи|охраны)']},
        {'id':'technology-tree-variants', 'reason':'Tech Tree and Technology Tree source variants share the approved interface name.', 'sourceRegex':[r'\bTech(?:nology)?[\s_-]*Tree\b'], 'targetRegex':[r'Древ[оа-я]*\s+технолог']},
        {'id':'ice-crevasse-toponym', 'reason':'Rescue objective and full place/expedition/event context must use the same Ice Crevasse identity.', 'sourceRegex':[r'Ice[\s_-]*Crevasse'], 'targetRegex':[r'Ледян\w*\s+(?:расщелин|расселин)']},
        {'id':'resource-quantity-class', 'reason':'Bound every numeric/resource construction, including variable counts and explicit source units; preserve resource kinds and count-neutral Russian measures.', 'sourceRegex':[r'(?:\d|\{[^}]+\})[\s\S]{0,90}\b(?:Wood|Steel|Coal|Fuel)\b',r'\b(?:Wood|Steel|Coal|Fuel)\b[\s\S]{0,90}(?:\d|\{[^}]+\})'], 'targetRegex':[r'(?:\d|\{[^}]+\})\s+(?:Древесин|Стал[ьи]|Угл[яь]|Топлив)'], 'sourceIds':['english.lang:'+str(i) for i in (7984,8028)]},
        {'id':'untyped-transport-class', 'reason':'Review every target vehicle-transport root against source; explicit vehicle controls must retain supported means.', 'targetRegex':[r'\b[А-Яа-яЁё]*(?:вез|вёз|везл|воз|еха|езд)[А-Яа-яЁё]*\b'], 'sourceIds':['english.lang:'+str(i) for i in (3006,4364,4393,4411,4449,9235,11165,15729,18269,7638,7808,8231,8339,8798)]},
        {'id':'capability-modality-risk', 'reason':'Preserve actual quantity rate versus upper bound, conditional desire, potential settlement help and generator normal-necessity scope.', 'sourceIds':['english.lang:'+str(i) for i in (13,12611,12612,14372,19890,19992,19738,19741,19771,19773)], 'sourceRegex':[r'\bboosted to\b',r'\bgladly go to hell\b']},
        {'id':'neighbour-identity', 'reason':'Neighbour relationship must remain explicit without inventing identity/gender; include both spelling variants and nearby labels.', 'sourceRegex':[r'\bneighbou?r(?:s|hood)?\b']},
        {'id':'welcome-chronology', 'reason':'Prior shipboard welcome is completed; Company liaison referent and original final whitespace remain exact.', 'sourceRegex':[r'\bwelcomed you aboard\b']},
        {'id':'strike-persuasive-agency', 'reason':'Representatives convince workers; inspect all repeated negotiation/persuasion formulations.', 'sourceRegex':[r'\bconvince (?:them|the workers|workers)\b',r'\bworkers.{0,8}representatives\b']},
        {'id':'conditional-ration-allegations', 'reason':'Alleged conditional actors must remain accusation subjects without converting complaints into proven facts.', 'sourceIds':['english.lang:4170'], 'sourceRegex':[r'\b(?:militia|overseers)\b[\s\S]{0,140}\b(?:rations|abuse)\b']},
        {'id':'administration-count-identity', 'reason':'Actual stored plural controls displayed wording even under Singular name key.', 'sourceRegex':[r'\bAdministration clerks?\b'], 'sourceIds':['english.lang:'+str(i) for i in range(13510,13518)]},
    ]
    native_context = [
        'localization/locales/ru/native-text/revision-2/consumer-verification.json',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json',
    ]
    for ref in baseline_manifest['frozenContext']:
        if any(word in ref['path'].lower() for word in ('native', 'compiled', 'fallback')):
            native_context.append(ref['path'])
    native_context = sorted(set(native_context))
    context_files = [{'path':p,'sha256':sha((ROOT/p).read_bytes()),'reason':'Source-bound native role/consumer evidence; context only, not additional translation units.'} for p in native_context]
    plan = {'schemaVersion':1,'cycle':1,'completeGroups':groups,'selectors':selectors,
            'contextIds':['english.lang:'+str(i) for i in (12612,19992)],
            'runtimeIds':['english.lang:'+str(i) for i in (13416,23176,23179,21603,21631,21642,21646,21648)],
            'nativeContext':{'native.__ustring:20365028':{'unitIds':[r['id'] for r in current if r['key'] is None],'files':native_context}},
            'contextFiles':context_files,'cycleCorrectedIds':metadata['changedIds'],'invalidatedIds':[]}
    closure = build_closure(baseline,current,plan,mandatory)
    before = {r['id']:r for r in baseline}
    selected = set(closure['closureIds'])
    rows = [dict(r,baselineTarget=before[r['id']]['target'],baselineTargetUtf16Sha256=before[r['id']]['targetUtf16Sha256']) for r in current if r['id'] in selected]
    finding_data = json.loads((BASE/'evidence/02-semantic-review/findings.json').read_bytes())
    adjudication = {'schemaVersion':1,'reviewerSessionId':finding_data['reviewerSessionId'],'allFindingsAccepted':True,
                    'wordingAuthoredBy':'coordinator','sourceOrGlossaryChanges':False,
                    'findings':[{'id':f['id'],'sourceIds':f['sourceIds'],'status':'accepted and applied',
                                 'objectiveReason':f['observation'],'preservationRequirement':f['correctionRequirement'],
                                 'verification':'Every named ID belongs to actual112-unit resource delta; complete replacement wording and source-controlled whitespace checked before application.'} for f in finding_data['findings']]}
    if {i for f in finding_data['findings'] for i in f['sourceIds']} != expected:
        raise ValueError('Adjudicated finding scope differs')
    for path in [mandatory_path, BASE/'manifest.json', BASE/'evidence/02-semantic-review/completion.json',
                 BASE/'evidence/02-semantic-review/findings.json',OUT/'application-plan.json',OUT/'authored-corrections.json']:
        frozen[path]=path.read_bytes()
    for ref in baseline_manifest['frozenContext']:
        path=ROOT/ref['path']; frozen[path]=path.read_bytes()
    for path in [Path('/Users/antonkrutov/.codex/instructions/game-localization-audit-workflow.md'),
                 Path('/Users/antonkrutov/.codex/instructions/game-localization-prompt.md'),
                 ROOT/'tools/current_ru_review_corpus.py',ROOT/'tools/ru_editorial_review_sets.py',
                 ROOT/'tools/localization_input_fingerprints.py',ROOT/'tools/sign_ru_native_candidate.py']:
        frozen[path]=path.read_bytes()
    outputs = {OUT/'closure-plan.json':encode(plan), OUT/'closure.json':encode(closure),
               OUT/'adjudication.json':encode(adjudication),
               OUT/'review-rows.jsonl':b''.join((json.dumps(r,ensure_ascii=True)+'\n').encode() for r in rows),
               OUT/'changed-ids.txt':('\n'.join(closure['changedIds'])+'\n').encode(),
               OUT/'closure-ids.txt':('\n'.join(closure['closureIds'])+'\n').encode()}
    suffix=lambda v:[re.search(r'[ \t\r]*$',line).group() for line in v.split('\n')]
    whitespace_errors=[r['id'] for r in current if r['key'] is not None and (r['source'].count('\n')!=r['target'].count('\n') or suffix(r['source'])!=suffix(r['target']))]
    if whitespace_errors:
        raise ValueError('Full-corpus whitespace preservation differs: '+str(whitespace_errors))
    verification={'status':'passed','actualChangedUnits':len(expected),'langChangedUnits':111,'nativeChangedUnits':1,
                  'allLangRecords':23475,'completeUnits':23479,'protectedAndOrderedReadBack':'passed',
                  'allSourceLineSuffixesAndNewlineCounts':'exact across23475 fields','glossaryAndSource':'unchanged',
                  'metadata':metadata,'semanticAcceptanceInferred':False}
    outputs[OUT/'structural-verification.json']=encode(verification)
    manifest_path=OUT/'review-manifest.json'
    if any(p.exists() for p in list(outputs)+[manifest_path]):
        raise ValueError('Existing immutable review outputs require reconciliation')
    pins=[]
    for path,raw in sorted(frozen.items()):
        if path.read_bytes()!=raw:
            raise ValueError('Pinned input changed during preparation')
        name=str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        pins.append({'path':name,'sha256':sha(raw),'bytes':len(raw)})
    for path,raw in outputs.items():
        path.write_bytes(raw)
    manifest={'schemaVersion':1,'status':'immutable first independent diff review input','locale':'ru',
              'baselineCompleteSemanticUnits':23479,'current':metadata,'changedUnits':112,'closureUnits':len(rows),
              'mandatoryRegressionUnits':len(mandatory),'firstCycleReviewSet':'entire closure including mandatory regressions',
              'inputs':pins,'outputs':[{'path':str(p.relative_to(ROOT)),'sha256':sha(raw),'bytes':len(raw)} for p,raw in outputs.items()],
              'runtime':'owner-skipped; static acceptance does not establish load/render/install',
              'writeBoundary':'Files independent, manifest last; no rollback transaction claim'}
    manifest_path.write_bytes(encode(manifest))
    print(json.dumps({'changed':112,'closure':len(rows),'regressions':len(mandatory),'langSha256':metadata['langSha256'],'nativeSha256':metadata['nativeSha256'],'frozenInputs':len(pins)}))


if __name__ == '__main__':
    main()
