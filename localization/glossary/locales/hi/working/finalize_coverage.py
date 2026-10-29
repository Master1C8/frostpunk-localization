"""Serialize and validate previously completed human-readable self-review coverage.

No linguistic assessment or wording generation occurs here.
"""
import datetime
import hashlib
import json
import pathlib
import unicodedata

B = pathlib.Path(__file__).resolve().parent.parent
S = pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
R = B.parents[1] / 'glossary-rules.md'
P = pathlib.Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')

def read(p):
    return json.loads(p.read_text())

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def sem(e):
    payload = {k: e[k] for k in ('id', 'term', 'meaning')}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def write(p, value):
    assert not p.exists(), f'Preserve existing immutable output: {p}'
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

source = read(S)
candidate = read(B / 'candidate.json')
target = candidate['entries']
ids = [e['id'] for e in source]
assert len(source) == len(target) == len(set(ids)) == 316
assert list(candidate) == ['locale', 'sourceRawSha256', 'entries']
assert candidate['locale'] == 'hi'
assert candidate['sourceRawSha256'] == sha(S) == '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
assert [e['id'] for e in target] == ids
for e in target:
    assert set(e) == {'id', 'term', 'meaning'}
    for k in ('term', 'meaning'):
        assert isinstance(e[k], str) and e[k].strip() == e[k] and e[k]
        assert not any(unicodedata.category(c) in ('Cc', 'Cs') for c in e[k])
        assert not any(c in e[k] for c in '\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069')
assert next(e['term'] for e in target if e['id'] == 'frostpunk-craven') == 'लॉर्ड क्रेवन'
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
identities = {
    'sourceRawSha256': sha(S),
    'sourceParsedFingerprint': 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',
    'targetRawSha256': sha(B / 'candidate.json'),
    'rulesSha256': sha(R),
    'decisionSha256': sha(B / 'decisions.json'),
    'protocolSha256': sha(P),
    'localProtocolSha256': sha(B / 'working/review-plan.json'),
    'authorNotesSha256': sha(B / 'author-notes.json'),
}
corrections = read(B / 'review/layer-1-correction-batch.json')
closure = set(corrections['dependencyClosureIds'])
assert closure == set(read(B / 'working/repair-ids.json')) and len(closure) == 51
before = read(B / 'working/draft-before-layer-1.json')['entries']
changed = [a['id'] for a, b in zip(before, target) if sem(a) != sem(b)]
assert changed == corrections['changedIds'] and len(changed) == 26
assert set(changed) <= closure
assert len(corrections['findings']) == 16
assert corrections['newTargetRawSha256'] == identities['targetRawSha256']
old_notes = read(B / 'working/author-notes-at-draft.json')
new_notes = read(B / 'author-notes.json')
old_status = old_notes.pop('status')
assert new_notes.pop('statusAtAuthoring') == old_status
new_notes.pop('reviewAcceptance')
assert old_notes == new_notes
# The correction script serialized this semantic snapshot, rather than copying
# the original bytes. Its raw hash therefore differs from the historical notes.
# Compare parsed editorial content above; historical receipts retain the original
# raw identity, and the correction record binds that identity to the status edit.
notes_continuity = dict(corrections['authorNotesContinuity'],
    snapshotRawSha256=sha(B / 'working/author-notes-at-draft.json'),
    snapshotKind='parsed original reserialized by correction script; not a byte copy',
    verifiedEditorialContentUnchanged=True)
assert identities['authorNotesSha256'] == corrections['authorNotesContinuity']['newRawSha256']
lookup = {a['id']: {'id': a['id'], 'sourceSemanticSha256': sem(a), 'targetSemanticSha256': sem(b)} for a, b in zip(source, target)}

def receipt(path, dimension, allow_old=False):
    d = read(path)
    assert d['dimension'] == dimension
    assert d['completeOutputRead'] and not d['truncationGaps'] and not d['unreadIds']
    assert d['fields'] == d['targetFieldsRead'] == ['term', 'meaning']
    assert d['sourceFieldsRead'] == (['term', 'meaning'] if dimension == 'fidelity' else [])
    for k, v in identities.items():
        if allow_old and k == 'targetRawSha256':
            assert d['inputIdentities'][k] == corrections['oldTargetRawSha256']
        elif allow_old and k == 'authorNotesSha256':
            assert d['inputIdentities'][k] == corrections['authorNotesContinuity']['oldRawSha256']
        else:
            assert d['inputIdentities'][k] == v, (path, k)
    assert d['ids'] == [e['id'] for e in d['entries']]
    return d

manifests = []
for layer in (1, 2):
    dimensions = {}
    for dim in ('fidelity', 'native'):
        selected = {}
        superseded = []
        for path in sorted((B / f'review/layer-{layer}').glob(f'{dim}-*.json')):
            d = receipt(path, dim, allow_old=(layer == 1))
            if layer == 2:
                assert not d['findings']
            for entry in d['entries']:
                i = entry['id']
                if layer == 1 and i in closure:
                    superseded.append({'id': i, 'receipt': str(path.relative_to(B)), 'receiptSha256': sha(path)})
                    continue
                assert i not in selected
                assert entry == lookup[i]
                assert not any(f['id'] == i for f in d['findings'])
                selected[i] = dict(entry, receipt=str(path.relative_to(B)), receiptSha256=sha(path), coverageOrigin='retained-unchanged' if layer == 1 else 'new-full-layer-read')
        if layer == 1:
            assert len(selected) == 265 and len(superseded) == 51
            path = B / f'review/layer-1-repair/{dim}-001-051.json'
            d = receipt(path, dim)
            assert set(d['ids']) == closure and not d['findings']
            for entry in d['entries']:
                i = entry['id']
                assert i not in selected and entry == lookup[i]
                selected[i] = dict(entry, receipt=str(path.relative_to(B)), receiptSha256=sha(path), coverageOrigin='new-complete-dependency-repair-read')
        assert set(selected) == set(ids) and len(selected) == 316
        dimensions[dim] = {
            'completeCurrentEntries': 316,
            'retainedUnchangedEntries': 265 if layer == 1 else 0,
            'newlyReadEntries': 51 if layer == 1 else 316,
            'fields': ['term', 'meaning'],
            'sourceFieldsRead': ['term', 'meaning'] if dim == 'fidelity' else [],
            'targetFieldsRead': ['term', 'meaning'],
            'entries': [selected[i] for i in ids],
            'supersededCoverage': superseded,
            'unreadIds': [], 'truncationGaps': [], 'outstandingFindings': [],
        }
    manifest = {
        'kind': 'current-editorial-self-review-coverage', 'layer': layer, 'locale': 'hi',
        'reviewer': 'same author; distinct full self-review layer, not independent',
        'status': 'clean-current', 'assembledAt': now, 'inputIdentities': identities,
        'dimensions': dimensions,
        'authorNotesContinuity': notes_continuity,
        'retentionBasis': 'Unchanged per-entry source/target semantic hashes and unchanged rules/decisions/protocol. Author-notes change is status-only, verified against immutable snapshot.' if layer == 1 else 'Fresh complete post-correction read of every English/Hindi pair, then a separate fresh complete Hindi-only traversal.',
    }
    path = B / f'review/layer-{layer}-current.json'
    write(path, manifest)
    manifests.append({'layer': layer, 'path': str(path.relative_to(B)), 'sha256': sha(path), 'status': 'clean-current', 'fidelityEntries': 316, 'nativeEntries': 316})

write(B / 'review/structural-validation.json', {
    'kind': 'structure-only-validation', 'completedAt': now, 'inputIdentities': identities,
    'entryCount': 316, 'checks': ['exact source IDs and order', 'exact candidate and entry fields', 'nonempty trimmed term and meaning', 'source raw hash', 'no control/surrogate or display-only bidi controls', 'approved Craven form', 'receipt semantic hashes and complete current coverage', '26 changed entries within 51-entry dependency closure', 'author-notes editorial content continuity'],
    'editorialLimitation': 'These checks validate structure and evidence identities; language acceptance comes from actual self-review receipts.',
})
write(B / 'review/final-coverage.json', {
    'kind': 'final-glossary-editorial-self-review-coverage', 'locale': 'hi',
    'status': 'complete-clean-current', 'completedAt': now, 'entryCount': 316,
    'scope': 'Owner-authorized existing 316 approved English entries; source expansion deferred.',
    'inputIdentities': identities, 'reviewType': 'Two distinct complete same-author self-review layers; no independent review claimed.',
    'layers': manifests,
    'corrections': {'path': 'review/layer-1-correction-batch.json', 'sha256': sha(B / 'review/layer-1-correction-batch.json'), 'findingsResolved': 16, 'changedEntries': 26, 'dependencyClosureEntries': 51, 'layer1RetainedPerDimension': 265, 'layer1NewRepairReadsPerDimension': 51, 'layer2NewReadsPerDimension': 316},
    'sourceUncertainty': 'Approved uncertainty retained explicitly, including unestablished gender/pronouns, presumed authorship, and unconfirmed weapon existence/use.',
    'unreadIds': [], 'truncationGaps': [], 'outstandingFindings': [],
    'structuralValidation': 'review/structural-validation.json',
})
export = {'sourceLocale': 'hi', 'entries': [dict(a, term=b['term'], meaning=b['meaning']) for a, b in zip(source, target)]}
(B / 'working/size-export.json').write_text(json.dumps(export, ensure_ascii=False, indent=2) + '\n')
checkpoint = read(B / 'working/checkpoint.json')
checkpoint.update(stage='Complete: 316 translated; both full self-review layers clean and current; coverage assembled', updatedAt=now, sourceReadIds=ids, draftedIds=ids, reviewedIds=ids, remaining=[], candidateRawSha256=identities['targetRawSha256'], formalReadCoverage='See review/final-coverage.json and linked per-entry manifests', layer1={'fidelityCurrent':316, 'nativeCurrent':316, 'retainedPerDimension':265, 'repairRereadPerDimension':51}, layer2={'fidelityActuallyRead':316,'nativeActuallyRead':316}, finalCoveragePath='review/final-coverage.json', finalCoverageSha256=sha(B / 'review/final-coverage.json'))
(B / 'working/checkpoint.json').write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'entries':316, 'candidateSha256':identities['targetRawSha256'], 'layers':'2 complete clean same-author self-review layers', 'layer1RetainedPerDimension':265,'layer1RepairPerDimension':51,'layer2NewPerDimension':316,'outstandingFindings':0}))
