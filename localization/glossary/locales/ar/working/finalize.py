import datetime
import hashlib
import json
import pathlib
import re
from collections import Counter

B = pathlib.Path(__file__).resolve().parent.parent
S = pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
EXPECTED_SOURCE = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load(path):
    return json.loads(path.read_text())

def semantic(entry):
    return sha(json.dumps({k: entry[k] for k in ['id', 'term', 'meaning']}, ensure_ascii=False, separators=(',', ':')).encode())

def write_new(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

source = load(S)
candidate_path = B / 'candidate.json'
candidate = load(candidate_path)
target = candidate['entries']
assert sha(S.read_bytes()) == EXPECTED_SOURCE
assert set(candidate) == {'locale', 'sourceRawSha256', 'entries'}
assert candidate['locale'] == 'ar' and candidate['sourceRawSha256'] == EXPECTED_SOURCE
assert len(source) == len(target) == len({x['id'] for x in target}) == 316
assert [x['id'] for x in source] == [x['id'] for x in target]
assert all(set(x) == {'id', 'term', 'meaning'} for x in target)
assert all(isinstance(x[f], str) and x[f].strip() for x in target for f in ['id', 'term', 'meaning'])
assert not any(re.search('[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]', x[f]) for x in target for f in ['term', 'meaning'])
assert target[2]['term'] == 'اللورد كرافن'
assert load(B / 'working/size-export.json') == {'sourceLocale': 'ar', 'entries': target}

identities = load(B / 'review/layer-1/fidelity-001-064.json')['identities']
for identity in identities.values():
    assert sha(pathlib.Path(identity['path']).read_bytes()) == identity['sha256']

candidate_hash = sha(candidate_path.read_bytes())
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
coverage = {
    'kind': 'final-editorial-self-review-coverage',
    'locale': 'ar',
    'status': 'complete-clean',
    'scope': 'The owner-selected existing 316 entries only; source census expansion is deferred.',
    'independence': 'Two distinct full self-review layers by the same author and selected model; no independent reviewer.',
    'candidate': {'path': 'candidate.json', 'rawSha256': candidate_hash, 'entryCount': 316},
    'identities': identities,
    'reviewDimensions': {
        'fidelity': 'Actual complete English and Arabic terms and meanings, including semantic qualifications, referents, concept uses and distinctions.',
        'native': 'Separate actual traversal of complete Arabic terms and meanings for standard Arabic idiom, grammar, agreement, clarity and punctuation.'
    },
    'retentionRule': 'Retain an actually read entry only when source/target semantic hashes and rule/decision/protocol identities remain unchanged. The adjudicated concept closure supersedes prior receipts even for unchanged entries in that closure.',
    'layers': [],
    'remainingFindings': [],
    'unreadIds': [],
    'truncationGaps': [],
    'recordedAtUtc': now
}

for layer in ['layer-1', 'layer-2']:
    layer_dir = B / 'review' / layer
    full_receipts = sorted(p for p in layer_dir.glob('*.json') if re.match(r'(fidelity|native)-\d{3}-\d{3}\.json$', p.name))
    correction_receipts = sorted(layer_dir.glob('*-correction-closure.json'))
    penance_receipts = sorted(layer_dir.glob('*-penance-closure.json'))
    receipts = full_receipts + correction_receipts + penance_receipts
    adjudication = layer_dir / 'adjudication.json'
    out = {
        'layer': layer,
        'status': 'complete-clean',
        'reviewType': 'self-review',
        'fullTraversalCompletedBeforeLayerCorrectionBatch': True,
        'adjudication': {'path': str(adjudication.relative_to(B)), 'sha256': sha(adjudication.read_bytes())},
        'dimensions': {},
        'immutableReceipts': []
    }
    for dimension in ['fidelity', 'native']:
        selected = {}
        original_seen = []
        for receipt_path in receipts:
            receipt = load(receipt_path)
            if receipt['dimension'] != dimension:
                continue
            assert receipt['layer'] == layer
            assert receipt['identities'] == identities
            assert receipt['targetFieldsRead'] == ['term', 'meaning']
            assert receipt['sourceFieldsRead'] == (['term', 'meaning'] if dimension == 'fidelity' else [])
            assert receipt['unreadIds'] == receipt['truncationGaps'] == []
            relative = str(receipt_path.relative_to(B))
            out['immutableReceipts'].append({'path': relative, 'sha256': sha(receipt_path.read_bytes())})
            if receipt_path in full_receipts:
                original_seen.extend(x['id'] for x in receipt['entries'])
            for row in receipt['entries']:
                selected[row['id']] = {**row, 'receipt': relative}
        assert original_seen and len(original_seen) == len(set(original_seen)) == 316
        assert set(original_seen) == {x['id'] for x in source}
        final_rows = []
        for ordinal, (s, t) in enumerate(zip(source, target), 1):
            row = selected[s['id']]
            assert row['sourceSemanticSha256'] == semantic(s), (layer, dimension, ordinal, 'source')
            assert row['targetSemanticSha256'] == semantic(t), (layer, dimension, ordinal, 'target')
            final_rows.append({'ordinal': ordinal, **row})
        counts = Counter('finalCorrectionClosure' if 'penance-closure' in row['receipt'] else 'priorCorrectionClosure' if 'correction-closure' in row['receipt'] else 'originalFullTraversal' for row in final_rows)
        out['dimensions'][dimension] = {
            'currentCleanEntries': 316,
            'retainedUnchangedFromBeforeFinalCorrection': counts['originalFullTraversal'] + counts['priorCorrectionClosure'],
            'newlyRereadAfterFinalCorrection': counts['finalCorrectionClosure'],
            'receiptOriginCounts': dict(counts),
            'entries': final_rows
        }
    coverage['layers'].append(out)

size_path = B / 'review/target-size.json'
size = load(size_path)
coverage['structuralValidation'] = {
    'status': 'pass',
    'checks': ['Pinned English raw hash unchanged', '316 unique IDs in exact English order', 'Exact candidate schema and nonempty strings', 'Approved Craven form retained', 'No display-only bidi controls', 'All 1264 final entry/dimension/layer claims match current per-entry semantic hashes', 'All receipt identities current', 'Canonical-schema CLI size export matches final candidate'],
    'limit': 'Structural checks and hash binding do not perform or prove editorial review; actual read receipts record the separate editorial work.'
}
coverage['targetSize'] = {'path': str(size_path.relative_to(B)), 'sha256': sha(size_path.read_bytes()), 'tool': './vnrevival glossary size --file <working/size-export.json> --json'}

notes = {
    'locale': 'ar',
    'status': 'complete; two full clean editorial self-review layers',
    'entryCount': 316,
    'provenance': {
        'sourcePath': str(S),
        'sourceRawSha256': EXPECTED_SOURCE,
        'ownerSuppliedCliParsedFingerprint': 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',
        'candidateRawSha256': candidate_hash,
        'identities': identities,
        'model': {'provider': 'openai', 'model': 'gpt-6.1-sol', 'reasoning': 'high', 'serviceTier': 'priority', 'launchIdentity': identities['launch'], 'otherModelsOrTranslationServicesUsed': False},
        'authorship': 'Every Arabic term and meaning was directly authored from approved English. Scripts serialized, preserved order, hashed and validated; they did not generate wording.',
        'reviewAuthorship': 'Two distinct full self-review layers by the same author and selected model, each with complete bilingual fidelity and separate Arabic-only native traversals. No independence is claimed.'
    },
    'scope': 'Existing approved 316-entry glossary. English and other locales remain untouched. Roster expansion, game translation, runtime, fonts, testing, publication and deployment are outside this assignment.',
    'localeRules': [
        'Use natural Modern Standard Arabic, Arabic punctuation and guillemets around cited scenario titles where helpful. Mixed-script IEC and digits retain identity. Do not insert display-only bidi controls.',
        'Preserve personal-name identity through natural Arabic transliteration. The approved Lord Craven form is اللورد كرافن; its ordinary grammatical use does not introduce an etymology.',
        'Explicit he/him evidence licenses masculine references, without independently inventing biological sex. Preserve she/her evidence and scenario-specific speaker identities.',
        'For unestablished gender/pronouns, retain the explicit uncertainty and neutral nominal or signing-name constructions. Generic grammatical agreement in مَن is not a biographical gender assertion.',
        'Eleanor Owens and Francis Baker jointly author the prosthetic notes. Preserve their joint plural voice and unestablished gender/pronouns. Keep separate chemical-plant writers and their textual agency.',
        'Do not collapse scenario names, settlements, factions, population classes, buildings, resources, laws, abilities and named vehicles. Definitions retain overlapping uses and necessary distinctions.',
        'Carry qualifications such as alleged, presumed, unconfirmed, at least, temporary, conditional and scenario-limited into the target.',
        'Temperature labels agree with an implicit temperature category and retain the complete warm-to-cold ordering.'
    ],
    'stableMappings': {
        'Captain': 'القائد', 'Boss': 'الرئيس', 'Foreman': 'رئيس العمال',
        'Generator': 'المولّد', 'Steam Core': 'نواة بخارية', 'Core': 'القلب',
        'Workers': 'العمال', 'Engineers': 'المهندسون', 'Convicts': 'المحكومون',
        'Automaton': 'آلة ذاتية', 'Automata': 'آلات ذاتية', 'Scouts': 'الكشافة', 'Foragers': 'جامعو المؤن',
        'A New Home': 'موطن جديد', 'The Arks': 'الفُلك', 'Seedling Ark': 'فُلك الشتلات',
        'The Refugees': 'اللاجئون', 'Winterhome': 'وينترهوم', 'The Last Autumn': 'الخريف الأخير', 'On The Edge': 'على الحافة', 'The Rifts': 'الصدوع',
        'Endurance mode': 'الصمود', 'Endurance dreadnought': 'الدرادنوت «إنديورانس»',
        'Hope': 'الأمل', 'Discontent': 'السخط', 'Motivation': 'الحافز', 'Obedience': 'الطاعة', 'Devotion': 'التفاني', 'Efficiency': 'الكفاءة', 'Workplace Safety': 'سلامة العمل',
        'Order': 'النظام', 'Faith': 'الإيمان', 'Purpose': 'الغاية',
        'Prostheses objects': 'أطراف اصطناعية', 'Prosthetics law': 'الأطراف التعويضية',
        'Steam Pumps resource': 'المضخات البخارية', 'Tower Pumps stage': 'مضخات البرج',
        'Guard Station': 'مركز الحرس', 'Watchtower': 'برج المراقبة', 'Neighbourhood Watch': 'حراسة الأحياء',
        'House of Prayer': 'دار الصلاة', 'Chapel': 'المصلّى', 'House of Healing': 'دار الشفاء',
        'Evening Service': 'العبادة المسائية', 'Evening Prayers': 'صلوات المساء', 'Public Penance': 'الكفّارة العلنية'
    },
    'temperatureOrderWarmToCold': ['مريحة', 'صالحة للعيش', 'مائلة للبرودة', 'باردة', 'شديدة البرودة', 'متجمّدة'],
    'editorialCorrections': [
        'Layer 1: remove unsupported biological-sex addition for the Captain; preserve he/him evidence.',
        'Layer 1: translate assistant engineer as مهندسة مساعدة, preserving the engineering role.',
        'Layer 1: Londoners head to London; do not add a previous stay by saying return.',
        'Layer 1: hunger precedes starvation; do not add a fatal outcome.',
        'Layer 1: Evening Service is العبادة المسائية; avoid narrowing a generic service to a sacramental mass and align its Evening Prayers cross-reference.',
        'Layer 2: Public Penance is الكفّارة العلنية; avoid التكفير, which can mean declaring someone an unbeliever.'
    ],
    'regressionExamples': [
        'Pronoun evidence alone must not silently become a separate sex assertion.',
        'An assistant engineer is an engineer, not necessarily an assistant to an engineer.',
        'Do not infer return from travel toward a destination.',
        'Religious worship and punishment labels must not introduce a denomination-specific rite or accusation of unbelief absent from English.'
    ],
    'reviewCoverage': 'review/final-coverage.json',
    'remainingFindings': [],
    'limitations': ['Self-review is not independent review.', 'Fixed glossary coverage does not establish a complete game speaker census or runtime readiness.'],
    'recordedAtUtc': now
}
write_new(B / 'author-notes.json', notes)
coverage['authorNotes'] = {'path': 'author-notes.json', 'sha256': sha((B / 'author-notes.json').read_bytes())}
write_new(B / 'review/final-coverage.json', coverage)
print(json.dumps({'candidateSha256': candidate_hash, 'entries': 316, 'layers': [{k: v for k, v in l.items() if k in ['layer', 'status']} | {'dimensions': {d: {k: v for k, v in values.items() if k != 'entries'} for d, values in l['dimensions'].items()}} for l in coverage['layers']], 'size': size, 'remainingFindings': []}, ensure_ascii=False, indent=2))
