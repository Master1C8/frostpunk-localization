"""Validate serialization and bind completed human-model self-reads to final artifacts.

This helper does not translate, generate wording, or infer editorial acceptance.
The acceptance statements below record the actual completed reads of this task.
"""
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
EXPECTED_SOURCE = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
EXPECTED_TARGET = '61bf1dc3a6ff2b1e6798a1f07bcd6d82ba28bb07aed87ae6cf53c7e2f1fe57bc'
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def semantic(entry):
    return sha(json.dumps({k: entry[k] for k in ('id', 'term', 'meaning')},
                          ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')).encode())


def ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


assert sha(SOURCE.read_bytes()) == EXPECTED_SOURCE
candidate_path = ROOT / 'candidate.json'
assert sha(candidate_path.read_bytes()) == EXPECTED_TARGET
source = load(SOURCE)
candidate = load(candidate_path)
assert set(candidate) == {'locale', 'sourceRawSha256', 'entries'}
assert candidate['locale'] == 'fa' and candidate['sourceRawSha256'] == EXPECTED_SOURCE
entries = candidate['entries']
ids = [entry['id'] for entry in source]
assert len(source) == len(entries) == len(set(ids)) == 316
assert [entry['id'] for entry in entries] == ids
for entry in entries:
    assert set(entry) == {'id', 'term', 'meaning'}
    assert all(isinstance(entry[k], str) and entry[k].strip() for k in entry)
    text = entry['term'] + entry['meaning']
    assert not any(char in text for char in '\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069')
    assert not any(char in text for char in '\u0643\u064a')
assert entries[ids.index('frostpunk-craven')]['term'] == 'لرد کریون'

identities = load(ROOT / 'review/layer-2/native-257-316-baseline.json')['identities']
for identity in identities.values():
    assert sha(Path(identity['path']).read_bytes()) == identity['sha256']

size = load(ROOT / 'working/final-size-report.json')
export = load(ROOT / 'working/final-size.json')
assert export == {'sourceLocale': 'fa', 'entries': entries}
assert size['entries'] == 316 and size['sourceLocale'] == 'fa'
assert size['artifact']['sha256'] == sha((ROOT / 'working/final-size.json').read_bytes())

layer1_findings_path = ROOT / 'review/layer-1-findings.json'
findings1 = load(layer1_findings_path)
assert findings1['correctedCandidateSha256'] == EXPECTED_TARGET
assert findings1['dependencyClosure'] == ids
assert len(findings1['correctedIds']) == 32
findings1['status'] = 'resolved; full conservative 316-entry dependency closure actually reread in both dimensions'
findings1['resolvedAt'] = NOW
findings1['postCorrectionOpenFindings'] = []
for finding in findings1['findings']:
    finding['adjudication'] = 'accepted; corrected in single batch; complete dependency closure reread in fidelity and native dimensions; resolved'
    if finding['id'] == 'F4':
        finding['entries'] = [i for i in findings1['correctedIds'] if i not in {
            'frostpunk-captain', 'frostpunk-craven', 'frostpunk-collins'}]
write(layer1_findings_path, findings1)

layer2_findings_path = ROOT / 'review/layer-2-findings.json'
write(layer2_findings_path, {
    'layer': 'layer-2', 'reviewType': 'self-review',
    'reviewer': 'Same direct openai/gpt-6.1-sol/high priority task; not independent',
    'status': 'complete; no findings after full bilingual fidelity and separate Persian-only native traversals',
    'candidateSha256': EXPECTED_TARGET, 'recordedAt': NOW,
    'findings': [], 'correctionBatch': None, 'openFindings': [],
    'retainedValidVariants': [
        'Preserved source simplification in Charcoal Kiln rather than adding unsupported technical detail.',
        'Retained the valid concise Ultimatum and Favour UI forms; complete meanings carry the required concepts.',
        'Retained natural identity-preserving personal and vehicle forms and the exact owner-approved Craven term.',
        'Retained explicit unestablished gender/pronouns, joint plural authorship, source attribution and ordered temperature distinctions.'
    ],
    'unreadIds': [], 'truncationGaps': []
})

layer_refs = []
for layer, tag, findings_path in (
    ('layer-1', 'corrected', layer1_findings_path),
    ('layer-2', 'baseline', layer2_findings_path),
):
    dimensions = {}
    for dimension in ('fidelity', 'native'):
        paths = sorted((ROOT / 'review' / layer).glob(f'{dimension}-*-{tag}.json'))
        assert len(paths) == 5
        coverage = []
        for path in paths:
            receipt = load(path)
            assert receipt['layer'] == layer and receipt['dimension'] == dimension
            assert receipt['reviewType'] == 'self-review'
            assert receipt['identities'] == identities
            assert receipt['targetFieldsRead'] == ['term', 'meaning']
            assert receipt['sourceFieldsRead'] == (['term', 'meaning'] if dimension == 'fidelity' else [])
            assert not receipt['unreadIds'] and not receipt['truncationGaps']
            for row in receipt['coverage']:
                i = row['ordinal'] - 1
                assert row['id'] == ids[i]
                assert row['sourceSemanticSha256'] == semantic(source[i])
                assert row['targetSemanticSha256'] == semantic(entries[i])
            coverage.extend(receipt['coverage'])
        assert [row['id'] for row in coverage] == ids
        assert [row['ordinal'] for row in coverage] == list(range(1, 317))
        dimensions[dimension] = {
            'status': 'complete-clean', 'completeEntryCount': 316,
            'completeFields': ['term', 'meaning'],
            'receipts': [ref(path) for path in paths],
            'newlyReadIds': ids, 'retainedIds': [],
            'newlyReadCount': 316, 'retainedCount': 0,
            'perEntrySemanticHashes': 'Pinned in linked immutable receipts and verified against current source and target',
            'unreadIds': [], 'truncationGaps': [], 'openFindings': []
        }
    manifest = {
        'schemaVersion': 1, 'locale': 'fa', 'layer': layer,
        'reviewType': 'self-review', 'independent': False,
        'reviewer': 'Same direct openai/gpt-6.1-sol/high priority task',
        'status': 'complete-clean', 'completedAt': NOW, 'identities': identities,
        'findings': ref(findings_path), 'dimensions': dimensions,
        'readSequence': 'Complete bilingual fidelity traversal, then distinct complete Persian-only native traversal',
        'baselineDisposition': (
            'Original layer-1 baseline receipts superseded; zero baseline reads retained. All 316 entries were actually reread in both dimensions after the one correction batch.'
            if layer == 'layer-1' else
            'Distinct second layer started after layer-1 correction closure. All 316 entries read anew in both dimensions; no corrections required.'
        ),
        'openFindings': [], 'unreadIds': [], 'truncationGaps': []
    }
    path = ROOT / 'review' / f'{layer}-final.json'
    write(path, manifest)
    layer_refs.append(ref(path))

structural = {
    'schemaVersion': 1, 'locale': 'fa', 'status': 'pass', 'checkedAt': NOW,
    'candidateSha256': EXPECTED_TARGET, 'sourceSha256': EXPECTED_SOURCE,
    'entryCount': 316,
    'checks': [
        'Exact candidate schema, complete nonempty term/meaning fields, unique immutable source IDs and source order',
        'Approved source raw hash and reviewed candidate raw hash unchanged',
        'No display-only bidi controls or Arabic kaf/yeh substitutions',
        'Exact owner-approved Craven form',
        'All 20 final read receipts match current raw identities and every current per-entry semantic hash',
        'Separate complete fidelity and native coverage in each of the two layers',
        'CLI canonical-schema size export equals current candidate entries'
    ],
    'limitation': 'Structure, hashes and coverage linkage only; editorial judgments come from actual model self-reads, not this script. No runtime or visual claim.'
}
structural_path = ROOT / 'review/structural-checks.json'
write(structural_path, structural)

final_path = ROOT / 'review/final-coverage.json'
write(final_path, {
    'schemaVersion': 1, 'locale': 'fa', 'status': 'complete-clean',
    'completedAt': NOW, 'entryCount': 316,
    'reviewType': 'Two distinct full editorial self-review layers by the same direct task',
    'independent': False, 'identities': identities, 'layers': layer_refs,
    'coverageSummary': {
        layer: {'fidelity': {'newlyRead': 316, 'retained': 0, 'complete': 316},
                'native': {'newlyRead': 316, 'retained': 0, 'complete': 316}}
        for layer in ('layer-1', 'layer-2')
    },
    'correctionAccounting': {
        'layer1FindingGroups': 4, 'correctedEntryCount': 32,
        'singleCorrectionBatch': 'working/corrections-layer-1.tsv',
        'dependencyClosureCount': 316,
        'layer1OriginalBaselineReceiptsRetained': 0,
        'layer1PostCorrectionReread': 'All 316 complete entries in both dimensions',
        'layer2Corrections': 0,
        'noLayer2PreCorrectionReceipts': 'Layer 2 began only after the corrected layer-1 closure was complete'
    },
    'structuralChecks': ref(structural_path),
    'sizeReport': ref(ROOT / 'working/final-size-report.json'),
    'openFindings': [], 'unreadIds': [], 'truncationGaps': [],
    'sourceUncertainty': 'Preserved; unestablished identities/pronouns remain explicit and neutral. Editorial completion does not resolve intentionally unestablished source facts.',
    'scopeLimit': 'Only the existing 316-entry glossary; no source expansion, locale publication, canonical merge, game testing, fonts or runtime acceptance'
})

notes_path = ROOT / 'author-notes.json'
notes = load(notes_path)
notes['status'] = 'complete; two full distinct self-review layers clean'
notes['candidateRawSha256'] = EXPECTED_TARGET
notes['provenance'] = {
    'authorship': 'All 316 terms and meanings translated directly from the approved English by this task; no pivot language, external service, delegation or generated wording',
    'drafting': 'Five coherent source batches: 64, 64, 64, 64, 60; full bounded reads and immediate batch editing',
    'editorial': 'Two distinct full self-review layers, each with complete bilingual fidelity/concept-use reading and a separate complete Persian-only native traversal',
    'corrections': 'Four finding groups, one 32-entry meaning correction batch, then actual full 316-entry closure rereads in both dimensions; second layer required no changes',
    'independence': 'Same model and task throughout; self-review, not independent review',
    'sourceRules': identities['sharedRules'], 'ownerDecision': identities['decision'],
    'reviewProtocol': identities['protocol'], 'editorialProtocol': identities['editorialProtocol']
}
notes['reviewCoverage'] = ref(final_path)
notes['sizeReports'] = {
    'final': ref(ROOT / 'working/final-size-report.json'),
    'tokenizer': size['tokenizer'],
    'canonicalCompactTokens': size['reference']['tokens'],
    'prettyExportTokens': size['artifact']['tokens'],
    'notice': size['notice'],
    'adjudication': 'All descriptions and repeated guidance were actually read in both review layers. Required source facts and qualifications retained; no padding added to meet a size target.',
    'limitation': 'Local text size only; not model usage or billed tokens'
}
notes['outstandingEditorialIssues'] = []
write(notes_path, notes)

checkpoint_path = ROOT / 'working/checkpoint.json'
checkpoint = load(checkpoint_path)
checkpoint['status'] = 'complete'
checkpoint['candidateRawSha256'] = EXPECTED_TARGET
checkpoint['remainingSourceEntries'] = 0
checkpoint['remainingWork'] = []
checkpoint['completedAt'] = NOW
checkpoint['finalCoverage'] = ref(final_path)
checkpoint['authorNotes'] = ref(notes_path)
checkpoint['note'] = 'All 316 entries drafted and immediately edited. Two distinct complete current self-review layers verified. Drafting excluded from review coverage. No independent-review claim.'
write(checkpoint_path, checkpoint)

print(json.dumps({'status': 'complete-clean', 'entries': 316,
                  'selfReviewLayers': 2, 'currentReadReceipts': 20,
                  'correctedEntries': 32, 'openEditorialFindings': 0,
                  'candidateSha256': EXPECTED_TARGET,
                  'compactTokens': size['reference']['tokens'],
                  'sizeNotice': size['notice']['level']}, ensure_ascii=False))
