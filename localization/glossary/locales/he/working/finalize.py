"""Validate hash-bound editorial evidence and serialize the Hebrew handoff.

This utility never drafts or edits glossary wording. Editorial reads and findings
were completed by the same model before this structural accounting step.
"""
import json
import pathlib
import re
import tools as t

root = t.ROOT
source = t.source()
candidate = t.candidate()
target = candidate['entries']
ids = [e['id'] for e in source]
assert len(source) == len(target) == len(set(ids)) == 316
assert candidate['locale'] == 'he' and candidate['sourceRawSha256'] == t.RAW
assert list(candidate) == ['locale', 'sourceRawSha256', 'entries']
assert [e['id'] for e in target] == ids
assert all(set(e) == {'id', 'term', 'meaning'} for e in target)
assert all(isinstance(e[k], str) and e[k].strip() for e in target for k in ('id', 'term', 'meaning'))
assert all(re.search('[\u0590-\u05ff]', e[k]) for e in target for k in ('term', 'meaning'))
assert not any(re.search('[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]', e[k]) for e in target for k in ('term', 'meaning'))
by_id = {e['id']: e for e in target}
assert by_id['frostpunk-craven']['term'] == 'לורד קרייבן'
export = json.loads((root/'working/size-export.json').read_text())
assert export == {'sourceLocale': 'he', 'entries': target}

def link(p):
    p = pathlib.Path(p)
    return {'path': str(p.relative_to(root)) if p.is_relative_to(root) else str(p), 'sha256': t.sha(p.read_bytes())}

batch_path = root/'review/correction-batch-1.json'
batch = json.loads(batch_path.read_text())
closure = set(batch['dependencyClosureIds'])
changed = {e['id'] for e in batch['changedEntries']}
assert len(closure) == 53 and len(changed) == 11 and changed <= closure
assert batch['afterCandidateSha256'] == t.sha((root/'candidate.json').read_bytes())
assert all(t.semantic(e['after']) == t.semantic(by_id[e['id']]) for e in batch['changedEntries'])
source_by_id = {e['id']: e for e in source}

def read_receipt(p):
    d = json.loads(p.read_text())
    assert d['reviewType'] == 'self-review' and d['completeRead']
    assert d['unreadIds'] == [] and d['truncationGaps'] == []
    assert d['fieldsRead'] == ['id', 'term', 'meaning']
    assert d['sourceFieldsRead'] == (['id', 'term', 'meaning'] if d['dimension'] == 'fidelity' else [])
    assert d['ids'] == [e['id'] for e in d['entries']]
    for key, identity in d['identities'].items():
        if key != 'candidate':
            assert t.sha(pathlib.Path(identity['path']).read_bytes()) == identity['sha256'], (p, key)
    for e in d['entries']:
        assert e['sourceSemanticSha256'] == t.semantic(source_by_id[e['id']])
    return d

assessments = []
for layer in ('layer-1', 'layer-2'):
    dimensions = {}
    finding_ids = []
    for dim in ('fidelity', 'native'):
        original_paths = sorted((root/'review').glob(f'{layer}-{dim}-[0-9]*.json'))
        assert len(original_paths) == 5
        originals = [(p, read_receipt(p)) for p in original_paths]
        assert [i for _, d in originals for i in d['ids']] == ids
        coverage = {}
        for p, d in originals:
            for finding in d['findings']:
                finding_ids.append(finding.get('findingId', finding.get('id')))
            for e in d['entries']:
                if layer == 'layer-1' and e['id'] in closure:
                    continue
                assert e['targetSemanticSha256'] == t.semantic(by_id[e['id']]), (p, e['id'])
                coverage[e['id']] = {'id': e['id'], 'receipt': p.name, 'sourceSemanticSha256': e['sourceSemanticSha256'], 'targetSemanticSha256': e['targetSemanticSha256'], 'coverageOrigin': 'retained-unchanged' if layer == 'layer-1' else 'new-full-layer-read'}
        rechecks = []
        if layer == 'layer-1':
            p = root/'review'/f'layer-1-closure-batch-1-{dim}.json'
            d = read_receipt(p)
            assert set(d['ids']) == closure and d['findings'] == []
            assert d['identities']['candidate']['sha256'] == t.sha((root/'candidate.json').read_bytes())
            for e in d['entries']:
                assert e['targetSemanticSha256'] == t.semantic(by_id[e['id']])
                coverage[e['id']] = {'id': e['id'], 'receipt': p.name, 'sourceSemanticSha256': e['sourceSemanticSha256'], 'targetSemanticSha256': e['targetSemanticSha256'], 'coverageOrigin': 'new-dependency-closure-reread'}
            rechecks.append(link(p))
        else:
            assert all(d['findings'] == [] for _, d in originals)
            assert all(d['identities']['candidate']['sha256'] == t.sha((root/'candidate.json').read_bytes()) for _, d in originals)
        assert set(coverage) == set(ids)
        dimensions[dim] = {'completeCurrentEntries': 316, 'fields': ['term', 'meaning'], 'sourceFields': ['term', 'meaning'] if dim == 'fidelity' else [], 'retainedUnchanged': 263 if layer == 'layer-1' else 0, 'newCoverage': 53 if layer == 'layer-1' else 316, 'originalReceipts': [link(p) for p, _ in originals], 'closureRereadReceipts': rechecks, 'coverage': [coverage[i] for i in ids], 'unreadIds': [], 'truncationGaps': []}
    assessment = {'schemaVersion': 1, 'locale': 'he', 'layer': layer, 'reviewType': 'self-review', 'independent': False, 'status': 'complete-clean-current', 'candidate': link(root/'candidate.json'), 'sourceRawSha256': t.RAW, 'dimensions': dimensions, 'historicalFindingCount': 11 if layer == 'layer-1' else 0, 'findingsDisposition': 'All eleven findings accepted and corrected in one batch after both complete layer-1 traversals; the 53-entry dependency closure was then actually reread in both dimensions.' if layer == 'layer-1' else 'No new findings after a fresh complete English/Hebrew fidelity traversal and separate complete Hebrew-only traversal.', 'correctionBatch': link(batch_path) if layer == 'layer-1' else None, 'remainingFindings': []}
    out = root/'review'/f'{layer}-assessment.json'
    assert not out.exists()
    t.save(out, assessment)
    assessments.append(link(out))

identities = read_receipt(root/'review/layer-2-fidelity-001-064.json')['identities']
notes = {
 'locale': 'he', 'status': 'complete-standalone-fixed-glossary', 'entryCount': 316,
 'provenance': {'source': identities['source'], 'sourceParsedFingerprint': 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a', 'candidate': link(root/'candidate.json'), 'rules': identities['rules'], 'decision': identities['decision'], 'protocol': identities['protocol'], 'editorialContract': identities['editorialContract'], 'authorship': 'Every Hebrew term and meaning was authored directly from the approved English by this same direct CLI worker; no other locale, translation service, pivot language, subagent, or recursive model task was used.', 'model': {'provider': 'openai', 'model': 'gpt-6.1-sol', 'reasoning': 'high', 'serviceTier': 'priority', 'selection': 'Explicit selected launch verified at task start; same selected model after context compaction.'}},
 'scope': 'Owner-approved existing 316 entries in exact source order. Full-game roster expansion is deferred. No English edits, publication, runtime/font acceptance, game testing, or deployment is included.',
 'localeRules': [
  'Use natural standard Hebrew, concise definitions, Hebrew maqaf and geresh/gershayim where appropriate. Mixed Latin identifiers retain their identity. No display-only bidi controls are inserted.',
  'Grammatical masculine in generic class plurals does not establish an individual identity or pronoun. Unestablished personal gender remains explicit; use passive, nominal, or balanced wording. Joint authors retain their plural voice.',
  'Explicit she/her and he/him evidence is retained. The Captain and Boss are scenario-bound roles, distinct from the appointed Foreman. Shared anonymous role labels never merge identities.',
  'Retain kinship, agency, qualifications, allegations and unconfirmed claims. The newspaper writer has an engineer husband; the writer remains ungendered. The Crown note attribution remains presumed.',
  'Preserve scenario, class, law/building/ability and item distinctions in definitions even when natural Hebrew terms coincide, as with the Prostheses item and Prosthetics law.',
  'Preserve all ordered temperature relationships and distinguish warmth, insulation, output efficiency, workplace safety and Generator stress.',
  'Personal and vessel names retain identity through natural Hebrew forms. The approved Craven surname form is exact and is not translated as a personality trait.'
 ],
 'fixedDecisions': [{'id': 'frostpunk-craven', 'term': 'לורד קרייבן', 'basis': 'Exact owner-approved form in unchanged decisions.json; ordinary Hebrew inflection is permitted.'}],
 'mappingIds': ['frostpunk-workers','frostpunk-engineers','frostpunk-convicts','frostpunk-raw-food','frostpunk-food-rations','frostpunk-steam-core','frostpunk-steam-pumps','frostpunk-tower-pumps','frostpunk-purpose','frostpunk-order','frostpunk-faith','frostpunk-infirmary','frostpunk-medical-post','frostpunk-care-house','frostpunk-house-of-healing','frostpunk-dispensary','frostpunk-coal-thumper','frostpunk-steam-coal-thumper','frostpunk-shrines','frostpunk-work-standardisation','frostpunk-endurance','frostpunk-survivor','frostpunk-endurance-dreadnought','frostpunk-hm-resolution','frostpunk-creve-neige','frostpunk-boss','frostpunk-foreman','frostpunk-captain'],
 'mappingNotes': ['The Coal Thumper family uses a stable functional Hebrew name; its definition explicitly requires gathering the surface piles and distinguishes it from a mine.', 'HM remains a Latin identity component; Crève-neige retains the exact original in parentheses alongside its Hebrew form.', 'Unknown-gender source authors remain separate. Owens/Baker retain joint plural voice; their names do not supply biography or pronouns.'],
 'temperatureOrderWarmToCold': [by_id['frostpunk-'+i]['term'] for i in ('comfortable','liveable','chilly','cold','very-cold','freezing')],
 'review': {'type': 'two distinct full self-review layers, same author/model; not independent review', 'layers': assessments, 'corrections': 11, 'dependencyClosureReread': 53, 'remainingFindings': []},
 'size': {'method': 'Project CLI glossary size on task-owned canonical-schema working/size-export.json', 'encoding': 'o200k_base', 'tokenizer': 'js-tiktoken 1.0.21', 'canonicalReferenceTokens': 13039, 'prettyArtifactTokens': 16837, 'meaningDiagnosticTokens': 6488, 'artifactBytes': 63545, 'artifact': link(root/'working/size-export.json'), 'scope': 'Text size only; not model usage or billed tokens. Advisory size warning retained; required source facts are not padded or removed.'},
 'limitations': ['Source uncertainty remains uncertainty.', 'Structural checks do not establish editorial quality or runtime rendering.', 'Integration and canonical commit are reserved to the root coordinator.']
}
notes['termMappings'] = [{'id': i, 'term': by_id[i]['term']} for i in notes.pop('mappingIds')]
t.save(root/'author-notes.json', notes)
final = {'schemaVersion': 1, 'locale': 'he', 'status': 'complete-clean-current', 'reviewType': 'self-review', 'independent': False, 'entryCount': 316, 'identities': identities, 'sourceParsedFingerprint': notes['provenance']['sourceParsedFingerprint'], 'candidate': link(root/'candidate.json'), 'authorNotes': link(root/'author-notes.json'), 'layers': assessments, 'currentCoveragePerLayer': {'fidelity': 316, 'native': 316}, 'layer1CoverageAccounting': {'retainedUnchangedPerDimension': 263, 'newClosureRereadPerDimension': 53, 'changedEntries': 11, 'unchangedRelatedEntriesReread': 42}, 'layer2CoverageAccounting': {'freshFidelityEntries': 316, 'freshNativeEntries': 316}, 'correctionBatch': link(batch_path), 'historicalBatchPendingStatusResolution': 'The immutable correction event records rechecks as pending at creation. Both layer-1 closure receipts and the later full layer-2 receipts now resolve that historical state; current per-entry semantic hashes were verified.', 'remainingFindings': [], 'unreadIds': [], 'truncationGaps': [], 'structure': {'countOrderIdsAndSchema': 'pass', 'nonemptyHebrewTermsAndMeanings': 'pass', 'noDisplayOnlyBidiControls': 'pass', 'approvedCravenForm': 'pass', 'sourceRulesDecisionProtocolIdentities': 'pass', 'currentSemanticReceiptCoverage': 'pass', 'sizeExportMatchesCandidate': 'pass', 'scope': 'Structural evidence only; editorial conclusions arise from the recorded actual reads.'}, 'size': notes['size'], 'scopeLimits': notes['limitations']}
out = root/'review/final-coverage.json'
assert not out.exists()
t.save(out, final)
checkpoint = json.loads((root/'working/checkpoint.json').read_text())
checkpoint.update({'status': 'complete-clean-current', 'candidateSha256': t.sha((root/'candidate.json').read_bytes()), 'layer2ActuallyRead': {'fidelity': ids, 'native': ids}, 'remaining': [], 'finalCoverage': link(out), 'sourceRulesDecisionProtocolIdentitiesVerifiedCurrent': True})
t.save(root/'working/checkpoint.json', checkpoint)
print(json.dumps({'entries':316, 'layers':2, 'fidelityPerLayer':316, 'nativePerLayer':316, 'correctedFindings':11, 'remainingFindings':0, 'candidateSha256':t.sha((root/'candidate.json').read_bytes()), 'finalCoverage':str(out)}, ensure_ascii=False))
