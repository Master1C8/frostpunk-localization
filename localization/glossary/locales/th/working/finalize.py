"""Serialize handoff metadata and verify structure/receipt identities, not wording."""
import datetime
import hashlib
import json
from pathlib import Path

P = Path(__file__).resolve().parents[1]
S = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
PARSED = 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def semantic(e):
    return hashlib.sha256(json.dumps({k: e[k] for k in ('id', 'term', 'meaning')}, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def identity(p):
    return {'path': str(p), 'sha256': sha(p)}

def write(p, d):
    with p.open('x') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write('\n')

source = json.loads(S.read_bytes())
candidate = json.loads((P / 'candidate.json').read_bytes())
target = candidate['entries']
assert sha(S) == RAW
assert set(candidate) == {'locale', 'sourceRawSha256', 'entries'}
assert candidate['locale'] == 'th' and candidate['sourceRawSha256'] == RAW
assert len(source) == len(target) == 316
assert [e['id'] for e in source] == [e['id'] for e in target]
assert len({e['id'] for e in target}) == 316
for e in target:
    assert set(e) == {'id', 'term', 'meaning'}
    assert all(isinstance(e[k], str) and e[k].strip() for k in e)
    assert not any(ord(c) < 32 or 0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069 for k in ('term', 'meaning') for c in e[k])
assert target[2]['term'] == 'ลอร์ดเครเวน'
assert (P / 'candidate.json').read_bytes() == (P / 'working/draft-v2.json').read_bytes()
adjudication = json.loads((P / 'review/layer-1/adjudication.json').read_bytes())
closure = set(adjudication['closureIds'])
assert len(closure) == 68 and len(adjudication['changes']) == 16
assert not adjudication['unresolvedFindings']
source_hashes = {e['id']: semantic(e) for e in source}
target_hashes = {e['id']: semantic(e) for e in target}
dimensions = ('fidelity_concepts', 'native_idiom_grammar_agreement')
layers = []
receipts_catalog = []
all_rule_sets = []
for layer in ('layer-1', 'layer-2'):
    current = {d: {} for d in dimensions}
    for path in sorted((P / 'review' / layer).glob('*.json')):
        if path.name == 'adjudication.json':
            continue
        r = json.loads(path.read_bytes())
        assert r['layer'] == layer and r['fields'] == ['term', 'meaning']
        assert r['source']['sha256'] == RAW
        assert sha(Path(r['targetSnapshot']['path'])) == r['targetSnapshot']['sha256']
        assert not r['unreadIds'] and not r['truncationGaps']
        for rule in r['rules']:
            assert sha(Path(rule['path'])) == rule['sha256']
        all_rule_sets.append(r['rules'])
        rel = str(path.relative_to(P))
        receipts_catalog.append({'path': rel, 'sha256': sha(path), 'layer': layer, 'dimension': r['dimension'], 'readEntries': len(r['readCoverage']), 'historicalFindings': len(r['findings'])})
        is_closure = '-closure-' in path.name
        for row in r['readCoverage']:
            id_ = row['id']
            assert row['sourceSemanticSha256'] == source_hashes[id_]
            if layer == 'layer-1' and id_ in closure and not is_closure:
                continue
            assert row['targetSemanticSha256'] == target_hashes[id_]
            assert id_ not in current[r['dimension']]
            if r['findings']:
                assert all(f['id'] in closure for f in r['findings'])
            current[r['dimension']][id_] = {'receipt': rel, 'coverage': 'retained-unchanged' if layer == 'layer-1' and not is_closure else 'new-current-read'}
    dimension_coverage = {}
    for d in dimensions:
        assert set(current[d]) == set(source_hashes)
        retained = sum(v['coverage'] == 'retained-unchanged' for v in current[d].values())
        assert retained == (248 if layer == 'layer-1' else 0)
        dimension_coverage[d] = {
            'completeEntries': 316, 'retainedUnchangedEntries': retained,
            'newCurrentReadEntries': 316 - retained,
            'fields': ['term', 'meaning'],
            'sourceFieldsActuallyRead': ['term', 'meaning'] if d == 'fidelity_concepts' else [],
            'targetFieldsActuallyRead': ['term', 'meaning'],
            'entries': [{'id': e['id'], 'sourceSemanticSha256': source_hashes[e['id']], 'targetSemanticSha256': target_hashes[e['id']], **current[d][e['id']]} for e in source],
        }
    layers.append({'layer': layer, 'kind': 'editorial self-review', 'independent': False, 'status': 'complete-clean-current', 'dimensions': dimension_coverage, 'unreadIds': [], 'truncationGaps': [], 'unresolvedFindings': []})
assert all(r == all_rule_sets[0] for r in all_rule_sets)
assert len(receipts_catalog) == 24

size = {
    'command': './vnrevival glossary size --file /Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/th/working/size-export-final.json --json',
    'cwd': '/Users/antonkrutov/Desktop/SiteForMods',
    'provenance': 'Values recorded from the successful final project CLI output.',
    'entries': 316, 'sourceLocale': 'th',
    'tokenizer': {'package': 'js-tiktoken', 'version': '1.0.21', 'encoding': 'o200k_base'},
    'artifact': {'sha256': 'c5acd5bac3e130a18973898ec44810da1ca7ac824fe23f795f88ab64d178a8af', 'bytes': 96771, 'tokens': 18857},
    'reference': {'sha256': '77ac1219435b3478daca9a0f1c38d23a2ff0dd62661d4872c8e5362a91e0cdb5', 'tokens': 14742},
    'meaningsTokens': 8055,
    'notice': 'Substantial context use. Largest descriptions and repeated guidance were reviewed; required facts retained.',
    'scope': 'Fixed-encoding text size only; not request telemetry, billing, or speed.'
}
assert sha(P / 'working/size-export-final.json') == size['artifact']['sha256']
write(P / 'working/final-size.json', size)

notes = {
    'locale': 'th', 'scope': 'Standalone translation of the existing approved 316 entries. Full-game roster expansion is deferred by the owner.',
    'source': {**identity(S), 'cliParsedFingerprintProvidedAndCheckedDuringLocaleWork': PARSED, 'sourceLocale': 'en'},
    'candidate': identity(P / 'candidate.json'),
    'method': 'All Thai wording authored directly from the complete approved English term and meaning by the same author. Scripts only serialize authored wording and validate structure, identities and coverage. No other locale translation was read.',
    'execution': {
        'requestedProvider': 'openai', 'requestedModel': 'gpt-6.1-sol', 'requestedReasoning': 'high', 'requestedServiceTier': 'priority',
        'observedLocalConfiguration': 'gpt-6.1-sol with high reasoning; local service_tier was default. Actual request service tier is not independently established here; root collects CLI telemetry.',
        'workersOrRecursiveModelLaunches': 0, 'translationServicesOrPivotLanguages': False,
    },
    'rulesAndDecisions': all_rule_sets[0],
    'localeRules': [
        'Use concise standard Thai. Thai terms do not mechanically mark English plural, case, gender or possession; preserve meaningful English distinctions in the meaning.',
        'Retain the exact owner-approved ลอร์ดเครเวน. Preserve identity in other personal names through natural Thai forms; do not derive biography, gender, pronouns or etymology from names.',
        'Keep explicit he/him and she/her evidence as exact evidence labels. Unestablished gender and pronouns remain explicitly neutral. Preserve joint plural voice for Owens and Baker, kinship, agency and event-specific speaker identity.',
        'English singular/plural aliases for Guard Station, Child Shelter and Security Outpost share natural unmarked Thai terms; meanings explicitly retain the plural law-name distinction.',
        'Workers as a population class is กรรมกร; generic workers may be คนงาน or แรงงาน. Engineers, convicts, children, citizens and automatons remain distinct.',
        'Separate scenario titles, settlements, resources, building functions, laws, abilities, technology tiers and special transport names even when their labels overlap.',
        'Preserve source uncertainty: Morton’s first-project belief is not established fact; the Saffron Cloud’s existence/use is unconfirmed; anonymous speakers and separate narrators are not merged.',
        'Keep all ordered temperature states and explicit neighboring relationships. No display-only bidi controls were introduced.',
    ],
    'conceptMappings': {
        'generatorAndComponents': ['เครื่องกำเนิดความร้อน', 'แกนไอน้ำ', 'แกนกลาง', 'ปั๊มไอน้ำ', 'ปั๊มหอคอย'],
        'purposePaths': ['จุดมุ่งหมาย', 'ระเบียบ', 'ศรัทธา'],
        'temperatureWarmestToColdest': ['อบอุ่นสบาย', 'อยู่ได้', 'เย็น', 'หนาว', 'หนาวจัด', 'เยือกแข็ง'],
        'foodAndTreatmentDistinctions': ['ซุป', 'โจ๊กเหลว', 'สถานดูแล', 'สถานเยียวยา', 'แขนขาเทียม', 'อวัยวะเทียม'],
        'enduranceDistinction': {'mode': 'ทรหด', 'namedDreadnought': 'เดรดนอต “เอ็นดูแรนซ์”'},
        'researchOrder': ['กระดานเขียนแบบ', 'เครื่องเขียนแบบ', 'เครื่องคำนวณกล', 'เครื่องผลต่าง', 'การสร้างต้นแบบอัตโนมัติ'],
        'deliberateLatinEvidenceOrIdentity': ['he/him', 'she/her', 'IEC', 'HM Resolution'],
    },
    'stableTermMappings': [{'id': e['id'], 'term': e['term']} for e in target],
    'editorialWork': {
        'draft': 'Five coherent batches (64, 64, 64, 64, 60), each followed by immediate fidelity and native editing.',
        'layer1': 'Full forward paired English/Thai traversal, then separate full Thai-only traversal. Collected findings were adjudicated in one 16-entry correction batch; the 68-entry dependency closure was actually reread in both dimensions.',
        'layer2': 'Distinct full paired English/Thai traversal in reverse batch order, then a separate full Thai-only traversal in reverse batch order, on corrected draft-v2. No further findings.',
        'independence': 'Both layers are self-review by the author, not independent editorial review.',
        'receiptManifest': 'review/final-coverage.json',
    },
    'size': 'working/final-size.json',
    'outstandingFindings': [],
    'handoff': 'Candidate only. Canonical glossary-translations.json and English remain untouched. Root performs integration and commits. Structure checks do not establish runtime, font, visual or independent editorial acceptance.',
}
write(P / 'author-notes.json', notes)

final = {
    'locale': 'th', 'status': 'complete-clean-current-self-review',
    'recordedUtc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'source': {**identity(S), 'cliParsedFingerprint': PARSED},
    'candidate': identity(P / 'candidate.json'),
    'authorNotes': identity(P / 'author-notes.json'),
    'rulesDecisionsAndProtocol': all_rule_sets[0],
    'entries': 316, 'independentReview': False,
    'readMethod': 'Actual complete bounded term/meaning reads; fidelity includes both languages, native dimension is a separate target-only traversal. Drafting is not counted as either full review layer.',
    'layers': layers, 'receipts': receipts_catalog,
    'correctionHistory': {
        'adjudication': {'path': 'review/layer-1/adjudication.json', 'sha256': sha(P / 'review/layer-1/adjudication.json')},
        'changedEntries': 16, 'dependencyClosureEntries': 68,
        'retention': 'For each layer-1 dimension, exactly 248 unchanged entries retain draft-v1 receipts. The complete 68-entry dependency closure uses new draft-v2 reread receipts. Layer 2 reads every current entry anew in each dimension.',
        'historicalFindingsRecords': 18, 'unresolvedFindings': [],
    },
    'structuralValidation': {
        'status': 'passed',
        'checks': ['source raw hash', '316 unique ordered source IDs', 'exact candidate and entry schemas', 'nonempty term and meaning', 'no control or display bidi characters', 'exact Craven decision form', 'candidate equals reviewed draft-v2 bytes', 'all current semantic hashes and rule identities match receipts', 'complete 316 entries in both dimensions of both layers', 'final canonical-schema export hash'],
        'limits': 'Structure and hash checks establish identity/coverage bookkeeping only. Editorial judgments come from actual reads; neither independent review nor game runtime is claimed.',
    },
    'size': {'path': 'working/final-size.json', 'sha256': sha(P / 'working/final-size.json')},
    'unreadIds': [], 'truncationGaps': [], 'outstandingFindings': [],
}
write(P / 'review/final-coverage.json', final)
checkpoint_path = P / 'working/checkpoint.json'
checkpoint = json.loads(checkpoint_path.read_bytes())
checkpoint['reviewState'] = {'layer1': {'status': 'complete-clean-current', 'fidelityComplete': 316, 'nativeComplete': 316, 'retainedPerDimension': 248, 'newClosurePerDimension': 68}, 'layer2': {'status': 'complete-clean-current', 'fidelityComplete': 316, 'nativeComplete': 316, 'newPerDimension': 316}}
checkpoint['currentCandidateSha256'] = sha(P / 'candidate.json')
checkpoint['finalCoverage'] = identity(P / 'review/final-coverage.json')
checkpoint['remainingWork'] = []
checkpoint['handoffStatus'] = 'Ready for root integration; no canonical or Git mutation performed.'
checkpoint_path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2) + '\n')
print('PASS: 316 ordered entries; two current complete self-review layers, each covering both dimensions.')
print('Layer 1 per dimension: 248 retained + 68 reread. Layer 2 per dimension: 316 new reads.')
print('Final candidate SHA256:', sha(P / 'candidate.json'))
