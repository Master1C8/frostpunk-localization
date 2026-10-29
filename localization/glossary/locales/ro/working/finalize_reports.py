"""Serialize review evidence and validate its binding; never generate translations."""
import datetime
import hashlib
import json
from pathlib import Path

R = Path(__file__).resolve().parents[1]
S = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
FP = 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a'

def h(b):
    return hashlib.sha256(b).hexdigest()

def read(p):
    return json.loads(p.read_text())

def semantic(e):
    return h(json.dumps({k:e[k] for k in ('id', 'term', 'meaning')}, ensure_ascii=False, separators=(',', ':')).encode())

def write_new(p, d):
    assert not p.exists(), p
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n')

source = read(S)
candidate_path = R/'candidate.json'
candidate = read(candidate_path)
target = candidate['entries']
ids = [e['id'] for e in source]
assert h(S.read_bytes()) == RAW
assert set(candidate) == {'locale','sourceRawSha256','entries'}
assert candidate['locale'] == 'ro' and candidate['sourceRawSha256'] == RAW
assert len(source) == len(target) == len(set(ids)) == 316
assert ids == [e['id'] for e in target]
assert all(set(e) == {'id','term','meaning'} for e in target)
assert all(isinstance(e[k],str) and e[k].strip() for e in target for k in ('id','term','meaning'))
assert not any('\ufffd' in e[k] for e in target for k in ('term','meaning'))
assert read(R/'working/canonical-schema.json') == {'sourceLocale':'ro','entries':target}
assert target[2]['term'] == 'Lordul Craven'

rules_path = R.parents[1]/'glossary-rules.md'
refs = [S, R/'decisions.json', rules_path, R/'review/protocol.json']
identities = {str(p):h(p.read_bytes()) for p in refs}
identities[str(candidate_path)] = h(candidate_path.read_bytes())
model = {'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','serviceTier':'priority'}
assert read(R/'review/protocol.json')['model'] == model
timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

adjudication = read(R/'review/layer1-adjudication.json')
closure_ordinals = adjudication['dependencyClosureOrdinals']
closure = {ids[n-1] for n in closure_ordinals}
assert len(closure) == 36 and len(adjudication['corrections']) == 14
assert not adjudication['unresolvedFindings']
assert adjudication['afterCandidateSha256'] == identities[str(candidate_path)]
assert not read(R/'review/layer2-adjudication.json')['findings']
changed_ids = {e['id'] for e in adjudication['corrections']}
assert changed_ids <= closure

layers = []
for layer in ('layer1','layer2'):
    dimension_reports = {}
    receipt_refs = {}
    for dimension in ('fidelity','native'):
        original = {}
        repaired = {}
        for p in sorted((R/'review').glob(f'{layer}-{dimension}-*.json')):
            d = read(p)
            assert d['kind'] == 'actual-complete-self-review-read'
            assert d['layer'] == layer and d['dimension'] == dimension
            assert d['fields'] == ['term','meaning'] and d['targetFieldsRead']
            assert d['sourceFieldsRead'] == (dimension == 'fidelity')
            assert not d['unreadIds'] and d['truncated'] is False
            for ref in refs:
                assert d['identities'][str(ref)] == identities[str(ref)], (p, ref)
            receipt_refs[p.name] = h(p.read_bytes())
            bucket = repaired if 'repair1' in p.name else original
            for row in d['rows']:
                assert row['id'] not in bucket, (p,row['id'])
                bucket[row['id']] = (p.name,row)
        assert set(original) == set(ids)
        assert set(repaired) == (closure if layer == 'layer1' else set())
        rows = []
        for s,t in zip(source,target):
            repaired_here = layer == 'layer1' and s['id'] in closure
            name,row = (repaired if repaired_here else original)[s['id']]
            assert row['sourceSemanticSha256'] == semantic(s)
            assert row['targetSemanticSha256'] == semantic(t)
            # Dependency-invalidated receipts are replaced even where wording did not change.
            status = ('new-after-correction' if repaired_here else 'retained-unchanged') if layer == 'layer1' else 'new-full-second-layer'
            rows.append({**row,'receipt':name,'coverageDisposition':status})
        dimension_reports[dimension] = {
            'completeCurrentEntries':316,
            'retainedUnchangedEntries':280 if layer == 'layer1' else 0,
            'newOrRenewedEntries':36 if layer == 'layer1' else 316,
            'fields':['term','meaning'],
            'rows':rows,
            'unreadIds':[],
            'truncationGaps':[],
        }
    layer_report = {
        'schemaVersion':1,'locale':'ro','layer':layer,
        'reviewType':'full editorial self-review; same author, not independent',
        'timestampUtc':timestamp,'identities':identities,
        'receiptFiles':receipt_refs,
        'dimensions':dimension_reports,
        'correctionAdjudication':f'{layer}-adjudication.json',
        'correctionAdjudicationSha256':h((R/f'review/{layer}-adjudication.json').read_bytes()),
        'correctedEntryCount':14 if layer == 'layer1' else 0,
        'dependencyRenewedEntryCount':36 if layer == 'layer1' else 0,
        'currentUnresolvedFindings':[],
        'status':'complete-current-clean',
    }
    p = R/f'review/{layer}-current-coverage.json'
    write_new(p,layer_report)
    layers.append({'layer':layer,'path':str(p.relative_to(R)), 'sha256':h(p.read_bytes()),'entriesPerDimension':316,'status':'complete-current-clean'})

# CLI result transcribed from the completed read-only local command, not request usage.
size = {
    'command':'/Users/antonkrutov/Desktop/SiteForMods/vnrevival glossary size --file /Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/ro/working/canonical-schema.json --json',
    'exitCode':0,'entries':316,'sourceLocale':'ro',
    'tokenizer':{'package':'js-tiktoken','version':'1.0.21','encoding':'o200k_base'},
    'artifact':{'sha256':'8f901bed6ec1ff3d4058d160f3af301c25df5a323fb7c03fb55f5e294cd37d94','bytes':59246,'tokens':17672},
    'reference':{'sha256':'76232e0f11096a033e1cf3830f1f2b8f54b401f8f285cf8d322203370e9ff025','tokens':13873,'format':'source-reference-v1: compact JSON {sourceLocale,entries:[{id,term,meaning}]}, original order, no trailing newline'},
    'meaningsTokens':7259,
    'notice':'Substantial context use. Advisory only; required facts and distinctions retained after complete editorial reviews.',
    'scope':'Local fixed-encoding text count; not model request usage or billed tokens.',
    'evidence':'Transcription of actual successful CLI output for this exact export.',
}
assert h((R/'working/canonical-schema.json').read_bytes()) == size['artifact']['sha256']
write_new(R/'working/size-report.json',size)

mapping_suffixes = [
    'captain','craven','workers','engineers','convicts','amputees','scouts','foragers',
    'frostland','new-london','winterhome','new-home','arks-scenario','last-autumn','on-the-edge',
    'iec','generator','steam-core','coal','wood','steel','raw-food','food-rations',
    'structural-profiles','steam-exchangers','steel-composites','steam-pumps','tower-pumps',
    'prostheses','prosthetics-law','hope','discontent','motivation','obedience','devotion',
    'overdrive','generator-stress','heat-zone','steam-hub','heaters','seedling-ark',
    'order','faith','labour','cookhouse','watchtower','guard-station','neighbourhood-watch','patrol',
    'steam-boiler','foragers-quarters','chapel','house-of-prayer','evening-service','evening-prayers',
    'peoples-militia','foreman','boss','soup','gruel','crowded-quarters','overcrowding',
    'wetherby','stockton','owens','baker','third-colony','hephaestus','prometheus',
    'endurance','endurance-dreadnought','comfortable','liveable','chilly','cold','very-cold','freezing',
]
source_by_id = {e['id']:e for e in source}
target_by_id = {e['id']:e for e in target}
notes = {
    'schemaVersion':1,'locale':'ro','scope':'Standalone fixed 316-entry English-to-Romanian glossary; no roster expansion or full-game localization readiness claim.',
    'authorship':'All Romanian terms and meanings authored directly from the approved English by the selected model. Scripts only serialized, copied authored fields, hashed and checked structure/receipts. No pivot language, other locale translation, service, child agent or recursive model launch.',
    'model':model,
    'modelVerification':'Actual session turn_context and task launch configuration verified before authoring; session 01a1870f-a096-7ad0-8ada-0ee60b2d0979. Same selected model used after supported context compaction.',
    'source':{'path':str(S),'rawSha256':RAW,'cliParsedFingerprint':FP,'entries':316,'immutableIdsAndOrder':True},
    'candidateSha256':identities[str(candidate_path)],
    'rules':{'path':str(rules_path),'sha256':identities[str(rules_path)]},
    'decisions':{'path':str(R/'decisions.json'),'sha256':identities[str(R/'decisions.json')]},
    'protocol':{'path':'review/protocol.json','sha256':identities[str(R/'review/protocol.json')]},
    'localeRules':[
        'Use standard Romanian with ș/ț comma-below diacritics, natural case/article inflection and Romanian quotation marks „…”. No display-only bidi controls.',
        'Treat labels as reusable headwords; inflect references naturally. Capitalization distinguishes named game labels/classes from ordinary common-noun senses where relevant.',
        'Use exactly the owner-approved Lordul Craven, with ordinary grammar and inflection. Preserve other personal identities, familiar names and explicit source titles; do not infer biography or etymology.',
        'Explicit masculine/feminine source evidence stays explicit. Unestablished personal gender/pronouns stay unestablished. Persoana/persoanele supplies grammatical agreement without asserting a personal gender.',
        'Henry Wetherby, Frederick Stockton, Eleanor Owens, Francis Baker and the unnamed uncertain writers remain neutral. Owens and Baker retain joint plural voice. Keep James as addressee and the newspaper writer’s husband as the engineer.',
        'Keep scenario narrators, anonymous event identities, explicit kinship and agency separate. Captain and Boss masculine evidence does not establish the identity of all scenario leaders.',
        'Preserve population-class distinctions, named settlement versus generic senses, scenario versus object names and item/law/building/ability functions. Do not interchange resource Steam Pumps with Tower Pumps or a Steam Core with the Generator construction Core.',
        'Keep Hope, Discontent, Motivation, Obedience, Devotion, stress, fuel, heating and insulation conceptually separate. The warmth order is Confortabil > Locuibil > Răcoros > Rece > Foarte rece > Glacial.',
        'Retain all uncertainty and restrictions: alleged weapons, unconfirmed first-Generator belief, safer designated child jobs, all ongoing strikes, universal surveillance/service, and law-specific health/disability conditions.',
        'Translate transparent location/object names where natural; retain opaque personal names and the separate named Dreadnoughts. Hefaistos/Prometeu are established Romanian mythological forms without added etymology; Dreadnought „Endurance” remains distinct from mode Rezistență.',
        'Prefer concise complete definitions; retain source editorial instructions and diagnostic distinctions rather than padding, sanitizing, or omitting facts.',
    ],
    'stableMappings':[{'id':'frostpunk-'+suffix,'sourceTerm':source_by_id['frostpunk-'+suffix]['term'],'targetTerm':target_by_id['frostpunk-'+suffix]['term']} for suffix in mapping_suffixes],
    'editorialReview':{'type':'two distinct full self-review layers; not independent review','layer1':{'initialFullDimensions':['fidelity','native'],'correctedEntries':14,'renewedDependencyClosure':36,'retainedUnchangedPerDimension':280},'layer2':{'freshFullFidelityEntries':316,'separateFullNativeEntries':316,'findings':0},'coverage':'review/final-coverage.json','remainingFindings':[]},
    'provenance':{
        'requiredReferencesRead':'Required project/master AGENTS, sitefor-mods instructions, focused vn-glossary-localize skill contracts, editorial glossary workflow, project manifest, shared source rules and Romanian decisions read. Cross-linked identical glossary-review aliases deduplicated by hash. No end-to-end runtime manuals.',
        'focusedContractHashes':{'COMMON':'0a3395e91ea72d756816a352a536d93fee48f94e1231904d5c7b2e6bc05dc541','WORKFLOW':'77a04e28614479ed38c4c524edb84cfb8c93054e4f8db30961156c0bc2fa076f','GLOSSARY-REVIEW':'5319d645d57ec7abc0c2b136d42ce4d2b14ce1e7f2e64a621bc64d62d63ef03a','CHARACTERS':'140cbbb3d598f8255e1442a8b13bfd24f6f0253934a68c486fe2b9821ac27de1'},
        'cliPreparation':['glossary guide','glossary work frostpunk ro (missing canonical target entries expected before authoring)'],
        'cliSizeReport':'working/size-report.json',
        'reviewReceiptHashAlgorithm':'SHA256 of compact UTF-8 JSON {id,term,meaning}, ensure_ascii=False, separators=(comma,colon). Receipt artifact hashes refer to exact on-disk bytes.',
    },
    'outstandingIssues':[],
    'limitations':['Editorial self-reviews do not establish independent review or runtime/font acceptance.','CLI/structural checks establish count, identity and evidence binding, not semantic quality.','Canonical publication/merge is reserved to the root coordinator.'],
}
write_new(R/'author-notes.json',notes)

structure = {
    'schemaVersion':1,'timestampUtc':timestamp,'scope':'structure and evidence binding only; not editorial review',
    'sourceRawSha256':RAW,'candidateSha256':identities[str(candidate_path)],
    'entryCount':316,'uniqueIds':316,'exactSourceOrder':True,'allTermsAndMeaningsNonempty':True,
    'candidateSchemaExact':True,'canonicalExportMatches':True,'cravenMatchesRecordedApprovedForm':True,
    'sourceUnchanged':True,'allCurrentReviewSemanticHashesMatch':True,'immutableReceiptHashesRecorded':True,
    'missingIds':[],'extraIds':[],'outstandingIssues':[],
}
write_new(R/'review/structural-validation.json',structure)

final = {
    'schemaVersion':1,'locale':'ro','status':'complete-current-clean-self-review',
    'reviewType':'Two distinct full editorial self-review layers; same author; no claim of independence.',
    'timestampUtc':timestamp,'identities':identities,'sourceCliFingerprint':FP,'entries':316,
    'requiredDimensions':{'fidelity':'Every complete English and Romanian term and meaning; concept uses, identity, qualifications and referents.','native':'Separate traversal of every complete Romanian term and meaning for idiom, grammar and agreement.'},
    'layers':layers,
    'layer1CorrectionAccounting':{'correctedEntryCount':14,'renewedDependencyClosureCount':36,'retainedUnchangedCountPerDimension':280,'newCountPerDimension':36,'correctedIds':[i for i in ids if i in changed_ids],'renewedDependencyClosureIds':[i for i in ids if i in closure],'adjudication':'review/layer1-adjudication.json','historicalFindingIdErrata':'Two historical finding-label typos resolved explicitly in layer1-adjudication.json; immutable original receipts retained.'},
    'layer2Accounting':{'newFullCoveragePerDimension':316,'retainedEarlierLayerReads':0,'newFindings':0,'adjudication':'review/layer2-adjudication.json'},
    'currentCoverage':{'layer1Fidelity':316,'layer1Native':316,'layer2Fidelity':316,'layer2Native':316},
    'unreadIds':[],'truncationGaps':[],'remainingFindings':[],
    'authorNotes':{'path':'author-notes.json','sha256':h((R/'author-notes.json').read_bytes())},
    'structuralValidation':{'path':'review/structural-validation.json','sha256':h((R/'review/structural-validation.json').read_bytes())},
    'sizeReport':{'path':'working/size-report.json','sha256':h((R/'working/size-report.json').read_bytes()),'compactReferenceTokens':13873,'artifactTokens':17672,'artifactBytes':59246},
    'acceptanceBoundary':'Fixed 316-entry glossary editorial self-review only. No canonical merge, publication, source expansion, runtime or font acceptance.',
}
write_new(R/'review/final-coverage.json',final)
checkpoint = {
    'locale':'ro','status':'complete','sourceRawSha256':RAW,'sourceCliFingerprint':FP,
    'candidateSha256':identities[str(candidate_path)],'model':model,
    'actuallyReadDraftedImmediateEditedIds':ids,
    'formalReview':{'layer1':{'fidelityIds':ids,'nativeIds':ids,'retainedUnchangedPerDimension':280,'renewedDependencyClosureIds':[i for i in ids if i in closure]},'layer2':{'freshFidelityIds':ids,'separateNativeIds':ids}},
    'rulesSha256':identities[str(rules_path)],'decisionsSha256':identities[str(R/'decisions.json')],
    'compactWorkingReference':'author-notes.json','finalCoverage':'review/final-coverage.json',
    'remaining':[],'unreadIds':[],'truncationGaps':[],
}
(R/'working/checkpoint.json').write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'entries':316,'candidateSha256':identities[str(candidate_path)],'layer1':{'fidelity':316,'native':316,'retainedPerDimension':280,'renewedPerDimension':36},'layer2':{'fidelity':316,'native':316},'unresolvedFindings':0,'compactReferenceTokens':13873},indent=2))
