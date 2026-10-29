"""Validate structure and recorded editorial coverage; does not review wording."""
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path('/Users/antonkrutov/Desktop/frostpunk')
BASE = ROOT / 'localization/glossary/locales/hu'
SOURCE = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
SOURCE_SHA = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'

def read(path):
    return json.loads(path.read_text())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def semantic(entry):
    fields = {key: entry[key] for key in ['id', 'term', 'meaning']}
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def save_new(path, value):
    with path.open('x') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

assert sha(SOURCE) == SOURCE_SHA
source = read(SOURCE)
candidate = read(BASE / 'candidate.json')
assert set(candidate) == {'locale', 'sourceRawSha256', 'entries'}
assert candidate['locale'] == 'hu' and candidate['sourceRawSha256'] == SOURCE_SHA
target = candidate['entries']
ids = [entry['id'] for entry in source]
assert len(ids) == len(set(ids)) == len(target) == 316
assert [entry['id'] for entry in target] == ids
for entry in target:
    assert set(entry) == {'id', 'term', 'meaning'}
    assert all(isinstance(entry[key], str) and entry[key].strip() for key in entry)
    assert not any(chr(code) in entry['term'] + entry['meaning'] for code in [0x061c, 0x200e, 0x200f, *range(0x202a, 0x202f), *range(0x2066, 0x206a)])
assert next(entry for entry in target if entry['id'] == 'frostpunk-craven')['term'] == 'Lord Craven'
source_semantics = {entry['id']: semantic(entry) for entry in source}
target_semantics = {entry['id']: semantic(entry) for entry in target}
candidate_sha = sha(BASE / 'candidate.json')
closure = read(BASE / 'working/correction-closure.json')
closure_ids = set(closure['ids'])
assert len(closure_ids) == 68
corrections = read(BASE / 'review/corrections-01.json')
assert corrections['candidateAfterRawSha256'] == candidate_sha
assert len(corrections['changes']) == 7

summaries = []
for number in [1, 2]:
    name = f'self-review-{number}'
    directory = BASE / 'review' / name
    dimensions = {}
    receipt_identities = {}
    for dimension in ['fidelity-concept', 'native-language']:
        original = {}
        replacement = {}
        receipts = sorted(directory.glob(f'*-{dimension}.json'))
        assert len(receipts) == (6 if number == 1 else 5)
        for path in receipts:
            receipt = read(path)
            assert receipt['layer'] == name and receipt['reviewerType'] == 'self-review'
            assert receipt['dimension'] == dimension
            assert receipt['fields'] == ['term', 'meaning']
            assert receipt['sourceFieldsRead'] == (dimension == 'fidelity-concept')
            assert receipt['targetFieldsRead'] and receipt['completeRead']
            assert not receipt['unreadIds'] and not receipt['truncationGaps']
            for identity, expected in receipt['inputIdentities'].items():
                identity_path = Path(identity)
                if not identity_path.is_absolute():
                    identity_path = ROOT / identity_path
                assert sha(identity_path) == expected, identity
            relative = str(path.relative_to(BASE))
            receipt_identities[relative] = sha(path)
            bucket = replacement if path.name.startswith('closure') else original
            for row in receipt['entries']:
                assert row['id'] not in bucket
                assert row['sourceSemanticSha256'] == source_semantics[row['id']]
                bucket[row['id']] = (row, relative)
        assert set(original) == set(ids)
        if number == 1:
            assert set(replacement) == closure_ids
        else:
            assert not replacement
        coverage = []
        retained = []
        new = []
        for identity in ids:
            use_replacement = number == 1 and identity in closure_ids
            row, receipt_path = (replacement if use_replacement else original)[identity]
            assert row['targetSemanticSha256'] == target_semantics[identity], identity
            is_retained = number == 1 and not use_replacement
            (retained if is_retained else new).append(identity)
            coverage.append({**row, 'receipt': receipt_path, 'coverageKind': 'retained-unchanged' if is_retained else 'new-current-read'})
        assert len(retained) == (248 if number == 1 else 0)
        assert len(new) == (68 if number == 1 else 316)
        dimensions[dimension] = {'completeCurrentCount': 316, 'retainedUnchangedCount': len(retained), 'newCurrentReadCount': len(new), 'retainedIds': retained, 'newReadIds': new, 'coverage': coverage, 'unreadIds': [], 'truncationGaps': []}
    findings_path = BASE / f'working/layer-{number}-findings.json'
    findings = read(findings_path)
    assert len(findings['findings']) == (7 if number == 1 else 0)
    summary = {'schemaVersion': 1, 'layer': name, 'reviewerType': 'self-review', 'independent': False, 'status': 'complete-clean-current', 'candidateRawSha256': candidate_sha, 'sourceRawSha256': SOURCE_SHA, 'inputIdentities': receipt['inputIdentities'], 'receiptFiles': receipt_identities, 'dimensions': dimensions, 'findingsRecord': {'path': str(findings_path.relative_to(BASE)), 'sha256': sha(findings_path), 'collected': len(findings['findings']), 'resolved': 7 if number == 1 else 0, 'outstanding': 0}, 'correctionHandling': '248 unchanged retained plus 68 dependency-closure rereads per dimension; superseded receipts preserved but excluded from clean coverage.' if number == 1 else 'Entire layer read the corrected candidate. No layer-2 receipts existed before correction; no layer-2 prior receipts were retained.', 'gaps': []}
    summary_path = directory / 'summary.json'
    save_new(summary_path, summary)
    summaries.append({'layer': name, 'path': str(summary_path.relative_to(BASE)), 'sha256': sha(summary_path), 'status': summary['status'], 'dimensions': {key: {field: value[field] for field in ['completeCurrentCount', 'retainedUnchangedCount', 'newCurrentReadCount']} for key, value in dimensions.items()}})

size_path = BASE / 'working/final-size.json'
size = read(size_path)
manifest = {'schemaVersion': 1, 'locale': 'hu', 'status': 'complete-clean-current', 'entryCount': 316, 'reviewerType': 'two-distinct-full-self-review-layers', 'independentReview': False, 'source': {'path': str(SOURCE), 'rawSha256': SOURCE_SHA, 'cliParsedFingerprint': 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a'}, 'candidate': {'path': 'candidate.json', 'rawSha256': candidate_sha}, 'authorNotes': {'path': 'author-notes.json', 'sha256': sha(BASE / 'author-notes.json')}, 'inputIdentities': receipt['inputIdentities'], 'layers': summaries, 'corrections': {'path': 'review/corrections-01.json', 'sha256': sha(BASE / 'review/corrections-01.json'), 'resolvedFindings': 7, 'dependencyClosureEntryCount': 68, 'dependencyClosureIds': closure['ids'], 'layer1RereadInBothDimensions': True, 'layer2FullCorrectedCandidateReadInBothDimensions': True}, 'outstandingFindings': [], 'unreadIds': [], 'truncationGaps': [], 'structuralValidation': {'status': 'passed', 'checks': ['fixed 316 source IDs and source order', 'exact candidate schema and nonempty strings', 'source raw SHA256 unchanged', 'approved Lord Craven term', 'no display-only bidi controls', 'all selected current per-entry source/target semantic hashes match', 'all rule/decision/protocol/author-note identities match', 'both complete dimensions in both layers'], 'limitation': 'Structural and receipt checks verify recorded coverage and identities; editorial assessments come from the actual self-review reads.'}, 'size': {'path': 'working/final-size.json', 'sha256': sha(size_path), 'exportPath': 'working/size-export.json', 'exportSha256': sha(BASE / 'working/size-export.json'), 'measurement': size}, 'completedUtc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
save_new(BASE / 'review/final-coverage.json', manifest)
checkpoint = read(BASE / 'working/checkpoint.json')
checkpoint.update({'phase': 'complete-clean-current', 'remainingWork': [], 'candidateSha256': candidate_sha, 'finalCoverage': {'path': 'review/final-coverage.json', 'sha256': sha(BASE / 'review/final-coverage.json')}, 'outstandingFindings': [], 'updatedUtc': manifest['completedUtc']})
(BASE / 'working/checkpoint.json').write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'entryCount': 316, 'candidateRawSha256': candidate_sha, 'layers': summaries, 'resolvedFindings': 7, 'outstandingFindings': 0}, ensure_ascii=False))
