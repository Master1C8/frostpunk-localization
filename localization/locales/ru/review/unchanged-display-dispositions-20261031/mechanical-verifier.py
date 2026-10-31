"""Verify the six literal-placeholder repairs and 72 unchanged-value decisions.

This is a technical check against immutable inputs, not an editorial or runtime pass.
Run from the canonical project after rebuilding the bound Russian draft.
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
Q = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
from frostpunk_assets import parse_lang, build_lang
from validate_source import validate_target
from localization_review_scope import complete_review_scope

read = lambda p: json.loads(Path(p).read_bytes())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
plan = read(Q / 'correction-plan.json')
before = read(Q / 'before-manifest.json')
after = read(ROOT / 'localization/locales/ru/build/draft-manifest.json')
assert sha(Q / 'before-manifest.json') == plan['beforeManifestSha256']
assert (Q / 'before-manifest.json').read_bytes() == subprocess.check_output(
    ['git', 'show', plan['historicalInputVersion'] + ':localization/locales/ru/build/draft-manifest.json'], cwd=ROOT)
assert before['artifactSha256'] == plan['beforeArtifactSha256']
assert after['artifactSha256'] == plan['preflightArtifactSha256']
delta_by_path = {d['path']: d for d in plan['batchDeltas']}
assert len(delta_by_path) == 5
assert [b['path'] for b in before['batches']] == [b['path'] for b in after['batches']]
actual_batch_changes, authored_changes = [], []
targets = {}
for old, new in zip(before['batches'], after['batches']):
    p = ROOT / new['path']
    assert sha(p) == new['sha256']
    assert old['strings'] == new['strings']
    if old != new:
        d = delta_by_path[new['path']]
        assert old['sha256'] == d['beforeSha256'] and new['sha256'] == d['afterSha256']
        a, b = read(Q / d['beforeSnapshot']), read(p)
        assert sha(Q / d['beforeSnapshot']) == old['sha256']
        assert set(a['translations']) == set(b['translations'])
        changes = [k for k in a['translations'] if a['translations'][k] != b['translations'][k]]
        authored_changes.extend(changes)
        assert set(changes) <= set(plan['changedIds'])
        assert {k:v for k,v in a.items() if k not in ('translations','sourceAnomalies','intentionalUnchanged')} == {
            k:v for k,v in b.items() if k not in ('translations','sourceAnomalies','intentionalUnchanged')}
        actual_batch_changes.append(new['path'])
    for identity, value in read(p)['translations'].items():
        assert identity not in targets
        targets[identity] = value
assert set(actual_batch_changes) == set(delta_by_path)
assert sorted(authored_changes, key=lambda s:int(s.split(':')[1])) == plan['changedIds']
for field in ('authoredStrings','totalRecords','sourceLangSha256','sourceInventorySha256',
              'sourceGlossaryRawSha256','validationDependencies','authoredCreditsHeadings','authoredSubtitleCues'):
    assert before[field] == after[field]
assert before['changedStrings'] == 22354 and after['changedStrings'] == 22360
for name, expected in after['validationDependencies'].items(): assert sha(ROOT / name) == expected
for name, field in [('localization/source/english-occurrences.jsonl','sourceInventorySha256'),
                    ('localization/glossary/glossary.json','sourceGlossaryRawSha256'),
                    ('localization/assets/localizations/english.lang','sourceLangSha256')]:
    assert sha(ROOT / name) == after[field] == plan[field]
assert sha(ROOT / 'localization/glossary/locales/ru/draft.json') == plan['targetGlossaryDraftSha256']

paths = [ROOT / 'localization/assets/localizations/english.lang', ROOT / before['artifact'], ROOT / after['artifact']]
assert sha(paths[1]) == before['artifactSha256'] and sha(paths[2]) == after['artifactSha256']
raws = [p.read_bytes() for p in paths]
source, old_rows, new_rows = [parse_lang(raw) for raw in raws]
for raw, rows in zip(raws, [source, old_rows, new_rows]):
    assert len(rows) == 23475 and struct.unpack_from('<II', raw) == (len(raw)-4,23475)
    assert build_lang(rows) == raw
delta = []
token = re.compile(r'\{[^{}\n]+\}|\|[^|\n]*\||<[^<>\n]+>')
for s,a,b in zip(source, old_rows, new_rows):
    assert s['ordinal'] == a['ordinal'] == b['ordinal']
    assert s['key'] == a['key'] == b['key']
    assert raws[0][slice(*s['keySpan'])] == raws[1][slice(*a['keySpan'])] == raws[2][slice(*b['keySpan'])]
    if a['value'] != b['value']:
        identity = f"english.lang:{s['ordinal']}"
        assert identity in plan['changedIds'] and b['value'] == targets[identity]
        assert token.findall(s['value']) == token.findall(b['value']) == []
        assert re.findall(r'\d+',s['value']) == re.findall(r'\d+',b['value']) == []
        assert s['value'].count('\n') == b['value'].count('\n') == 0
        assert not re.search(r'\s$', b['value'])
        delta.append(identity)
    else:
        assert raws[1][slice(*a['sourceSpan'])] == raws[2][slice(*b['sourceSpan'])]
assert delta == plan['changedIds']
validate_target(source, new_rows)
inventory = [json.loads(line) for line in (ROOT / 'localization/source/english-occurrences.jsonl').read_bytes().splitlines()]
groups, scope = complete_review_scope(inventory, plan['completeClosureIds'], plan['completeGroups'])
review = read(Q / 'review-rows.json')
assert [r['id'] for r in review] == [r['id'] for r in scope] and len(review) == 16 and len(groups) == 4
for r in review:
    n = int(r['id'].split(':')[1])
    assert r['key'] == source[n]['key'] and r['source'] == source[n]['value']
    assert r['beforeTarget'] == old_rows[n]['value'] and r['target'] == new_rows[n]['value']
dispositions = read(Q / 'unchanged-candidate-dispositions.json')
assert len(dispositions) == 72 and len({r['id'] for r in dispositions}) == 72
counts = {kind:sum(r['disposition']==kind for r in dispositions) for kind in (
    'intentional-unchanged-visible','literal-source-placeholder-translated','needs-review')}
assert counts == {'intentional-unchanged-visible':51,'literal-source-placeholder-translated':6,'needs-review':15}
for r in dispositions:
    n = int(r['id'].split(':')[1])
    assert r['source'] == r['beforeTarget'] == source[n]['value'] == old_rows[n]['value']
    assert r['key'] == source[n]['key'] and r['target'] == new_rows[n]['value']
    assert isinstance(r['reason'],str) and r['reason'].strip()
unchanged_candidates = [r['id'] for r in inventory if r['role'] in ('display','mixed') and new_rows[r['ordinal']]['value']==r['value']]
assert len(unchanged_candidates) == 66
assert set(unchanged_candidates) == set(plan['intentionallyUnchangedVisible']) | set(plan['remainingUnresolvedDisplayIds'])
assert sum(r['role']=='held-display' for r in inventory) == 485
assert all(new_rows[r['ordinal']]['value']==r['value'] for r in inventory if r['role']=='held-display')
result = {'schemaVersion':1,'verifierSha256':sha(Path(__file__)),
          'beforeArtifactSha256':before['artifactSha256'],'artifactSha256':after['artifactSha256'],
          'changedIds':delta,'exactOrderedValueChanges':6,'unrelatedRecordChanges':0,
          'rawKeysAndOrder':'exact against original English and prior Russian LANG',
          'sourceOldNewBinaryRoundTrips':'byte exact','protectedValues':'all exact',
          'authoredStrings':after['authoredStrings'],'changedStrings':after['changedStrings'],
          'completeReviewParentCount':4,'completeReviewFieldBindings':16,
          'unchangedCandidateDecisions':counts,'remainingUnchangedCandidates':66,
          'heldDisplayUnchanged':485,'onlyChangedBatches':actual_batch_changes,
          'scope':'Technical verification; no full semantic, independent, visibility or runtime acceptance'}
out = (json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
with (Q / 'mechanical-verification.json').open('xb') as f:f.write(out)
print(out.decode())
