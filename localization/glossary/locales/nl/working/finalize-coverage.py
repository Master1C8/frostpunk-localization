"""Link actual editorial read receipts; this script performs structural checks only."""
import collections
import datetime
import hashlib
import json
import pathlib
import unicodedata

P = pathlib.Path(__file__).resolve().parent.parent
SOURCE = pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RULES = pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_text())

def write(path, data, immutable=False):
    if immutable:
        assert not path.exists(), path
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')

def semantic(entry):
    raw = json.dumps({k: entry[k] for k in ('id', 'term', 'meaning')}, ensure_ascii=False, separators=(',', ':')).encode()
    return hashlib.sha256(raw).hexdigest()

def link(path):
    return {'path': str(path.relative_to(P)), 'sha256': sha(path)}

now = datetime.datetime.now(datetime.timezone.utc).isoformat()
source = load(SOURCE)
candidate = load(P / 'candidate.json')
target = candidate['entries']
ids = [e['id'] for e in source]
assert sha(SOURCE) == '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
assert len(source) == len(target) == len(set(ids)) == 316
assert [e['id'] for e in target] == ids
assert set(candidate) == {'locale', 'sourceRawSha256', 'entries'}
assert candidate['locale'] == 'nl' and candidate['sourceRawSha256'] == sha(SOURCE)
for e in target:
    assert set(e) == {'id', 'term', 'meaning'}
    for field in ('term', 'meaning'):
        text = e[field]
        assert isinstance(text, str) and text.strip() == text and text
        assert unicodedata.normalize('NFC', text) == text
        assert not any(ch in text for ch in '\ufffd\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069')
assert target[2]['term'] == 'lord Craven'
assert [e['term'] for e in target[301:307]] == ['Behaaglijk', 'Leefbaar', 'Fris', 'Koud', 'Zeer koud', 'IJskoud']
identities = {
    'sourceRawSha256': sha(SOURCE),
    'targetArtifactSha256': sha(P / 'candidate.json'),
    'protocolSha256': sha(P / 'review/protocol.json'),
    'ruleSha256': sha(RULES),
    'decisionSha256': sha(P / 'decisions.json'),
    'referenceSha256': sha(P / 'working/reference.json'),
}
source_hashes = {e['id']: semantic(e) for e in source}
target_hashes = {e['id']: semantic(e) for e in target}
correction1 = load(P / 'review/layer-1-corrections.json')
correction2 = load(P / 'review/layer-2-corrections.json')
closure1 = set(correction1['dependencyClosureIds'])
closure2 = set(correction2['dependencyClosureIds'])
assert len(closure1) == 30 and len(closure2) == 24
assert correction1['afterTargetSha256'] == correction2['beforeTargetSha256']
assert correction2['afterTargetSha256'] == identities['targetArtifactSha256']
cache = {}

def receipt(path):
    if path not in cache:
        data = load(path)
        assert data['readStatus'] == 'complete'
        assert data['unreadIds'] == data['truncationGaps'] == []
        assert data['actualFieldsRead'] == ['term', 'meaning']
        for key in identities:
            if key != 'targetArtifactSha256':
                assert data[key] == identities[key], (path, key)
        snapshot = path.parent / data['snapshotFile']
        assert sha(snapshot) == data['snapshotSha256']
        assert load(snapshot)['entries'] == data['entries']
        for row in data['entries']:
            assert row['sourceSemanticSha256'] == source_hashes[row['id']]
            assert semantic({'id': row['id'], **row['target']}) == row['targetSemanticSha256']
            if data['dimension'] == 'bilingual':
                assert semantic({'id': row['id'], **row['source']}) == row['sourceSemanticSha256']
        cache[path] = data
    return cache[path]

layers = []
for layer in ('layer-1', 'layer-2'):
    output = {
        'schemaVersion': 1,
        'locale': 'nl',
        'layer': layer,
        'reviewType': 'full editorial self-review; same author/model; not independent',
        'status': 'complete-clean-current',
        **identities,
        'fields': ['term', 'meaning'],
        'sourceParsedFingerprint': 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',
        'reusePolicy': 'Whole-artifact target hashes identify the versions actually read. Only per-entry semantic-hash-matching receipts outside invalidated closures are retained; each invalidated closure has a new actual reread in both dimensions.',
        'dimensions': {},
        'unreadIds': [], 'truncationGaps': [], 'remainingFindings': [],
        'recordedAt': now,
    }
    for dimension in ('bilingual', 'native'):
        original = {}
        for path in sorted((P / 'review' / layer).glob(f'{dimension}-*.receipt.json')):
            for row in receipt(path)['entries']:
                assert row['id'] not in original
                original[row['id']] = (path, row)
        assert set(original) == set(ids)
        replacements = {}
        if layer == 'layer-1':
            path = P / 'review/layer-1-recheck' / f'{dimension}-closure.receipt.json'
            rows = receipt(path)['entries']
            assert {r['id'] for r in rows} == closure1
            replacements.update({r['id']: (path, r, 'earlier-correction-reread-retained') for r in rows})
        path = P / 'review' / (layer + '-final-recheck') / f'{dimension}-closure.receipt.json'
        rows = receipt(path)['entries']
        assert {r['id'] for r in rows} == closure2
        replacements.update({r['id']: (path, r, 'final-correction-reread-new') for r in rows})
        effective = []
        counts = collections.Counter()
        for entry_id in ids:
            if entry_id in replacements:
                path, row, origin = replacements[entry_id]
            else:
                path, row = original[entry_id]
                origin = 'original-full-pass-retained'
            data = receipt(path)
            assert row['targetSemanticSha256'] == target_hashes[entry_id], (layer, dimension, entry_id)
            assert not any(f['id'] == entry_id for f in data['findings'])
            counts[origin] += 1
            effective.append({
                'id': entry_id,
                'sourceSemanticSha256': row['sourceSemanticSha256'],
                'targetSemanticSha256': row['targetSemanticSha256'],
                'receipt': link(path),
                'coverageOrigin': origin,
                'fields': ['term', 'meaning'],
            })
        assert sum(counts.values()) == 316
        output['dimensions'][dimension] = {
            'completeCurrentEntries': 316,
            'coverageCounts': dict(counts),
            'originalPassRetainedCount': counts['original-full-pass-retained'],
            'rereadReplacementCount': counts['earlier-correction-reread-retained'] + counts['final-correction-reread-new'],
            'latestCorrectionRetainedCount': 316 - counts['final-correction-reread-new'],
            'latestCorrectionNewCount': counts['final-correction-reread-new'],
            'dimensionsRead': data['dimensionsRead'],
            'entries': effective,
        }
    manifest = P / 'review' / f'{layer}-current-coverage.json'
    write(manifest, output, immutable=True)
    layers.append({**link(manifest), 'layer': layer, 'status': output['status'], 'bilingualEntries': 316, 'nativeEntries': 316})

notes_path = P / 'author-notes.json'
notes = load(notes_path)
notes['reviewStatus'] = 'Complete: two distinct full editorial SELF-REVIEW layers, each 316/316 bilingual plus a separate 316/316 native traversal. Six adjudicated findings corrected; dependency closures actually reread in both dimensions. Same author/model; not independent.'
notes['provenance'].update({
    'targetArtifactSha256': identities['targetArtifactSha256'],
    'protocolSha256': identities['protocolSha256'],
    'referenceSha256': identities['referenceSha256'],
    'finalCoverageFile': 'review/final-coverage.json',
    'reviewLayerFiles': [x['path'] for x in layers],
    'correctionFiles': ['review/layer-1-corrections.json', 'review/layer-2-corrections.json'],
    'sourcePath': str(SOURCE),
    'authorship': 'All Dutch wording manually authored from the approved English in this direct task. Scripts serialize, hash, count, link and structurally validate only.',
})
notes['size'] = {'cliMeasurementFile': 'working/final-size.json', 'referenceTokens': 11759, 'rawExportTokens': 15555, 'workingReferenceTokens': 467, 'encoding': 'o200k_base', 'noticeAdjudication': 'Largest descriptions and repeated character guidance were actually read in both complete layers. Explicit uncertainty, joint authorship, agency, kinship and scenario distinctions require this content; no size-driven loss of facts or padding.'}
notes['outstandingIssues'] = []
notes['acceptanceScope'] = 'Editorial acceptance of the fixed approved 316 entries only. No claim of expanded full-game source coverage, runtime acceptance, translation integration or publication.'
write(notes_path, notes)

structural = {
    'status': 'passed', 'scope': 'Structural checks only; not an editorial or runtime audit.',
    'entryCount': 316, 'idsUnique': True, 'idsAndOrderMatchSource': True,
    'exactCandidateSchema': True, 'allTermsAndMeaningsNonempty': True,
    'nfc': True, 'noReplacementCharactersOrDisplayBidiControls': True,
    'approvedCravenForm': True, 'orderedTemperatureLabels': True,
    'currentEffectiveReceiptHashesVerified': True,
    'sourceRawSha256': sha(SOURCE), 'candidateSha256': sha(P / 'candidate.json'),
}
write(P / 'review/structural-validation.json', structural, immutable=True)
final = {
    'schemaVersion': 1, 'locale': 'nl', 'status': 'complete-clean-current',
    'reviewType': 'Two distinct full editorial SELF-REVIEW layers; same author/model; not independent.',
    **identities,
    'sourceParsedFingerprint': 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',
    'entryCount': 316, 'fields': ['term', 'meaning'],
    'model': notes['provenance']['model'],
    'layers': layers,
    'correctionBatches': [link(P / 'review/layer-1-corrections.json'), link(P / 'review/layer-2-corrections.json')],
    'resolvedFindingCount': 6, 'remainingFindings': [], 'unreadIds': [], 'truncationGaps': [],
    'authorNotes': link(notes_path),
    'structuralValidation': link(P / 'review/structural-validation.json'),
    'sizeMeasurement': link(P / 'working/final-size.json'),
    'interpretation': 'Each layer manifest selects exactly 316 current semantic-hash-matching receipts per dimension. Original full traversals remain immutable, including resolved findings. Correction closure rereads supersede their invalidated coverage. Structural linking does not generate or substitute for editorial reading.',
    'scope': notes['acceptanceScope'], 'recordedAt': now,
}
write(P / 'review/final-coverage.json', final, immutable=True)
checkpoint = load(P / 'working/checkpoint.json')
checkpoint.update(status='Complete: 316/316 Dutch entries, both full self-review layers current and clean in both dimensions.', targetSha256=identities['targetArtifactSha256'], pendingInvalidatedIds=[], remaining=[], updatedAt=now, finalCoverage=link(P / 'review/final-coverage.json'))
checkpoint['receiptPaths'] = [str(q.relative_to(P)) for q in sorted((P / 'review').rglob('*.receipt.json'))]
write(P / 'working/checkpoint.json', checkpoint)
print(json.dumps({'entries': 316, 'status': final['status'], 'candidateSha256': identities['targetArtifactSha256'], 'layers': [{k: v for k, v in x.items() if k != 'sha256'} for x in layers], 'remainingFindings': 0}, ensure_ascii=False))
