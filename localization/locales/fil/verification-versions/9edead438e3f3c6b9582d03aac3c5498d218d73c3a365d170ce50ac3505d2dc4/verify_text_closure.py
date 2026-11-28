"""Write and reproduce the Filipino logical text and audit coverage."""

import json

from build_es419_draft import case_values_sha256, verify_special_decisions
from frostpunk_credits import validate_credits
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from verify_continuation import atomic_json, binding, pinned
from verify_text import LOCALE, ROOT, SOURCE, apply_values, build_lang, load, parse_lang, read, sha, validate_target


CLOSURE_PACKET = {
    'case': 'SEMANTIC-CLOSURE', 'prefix': 'text-dependency-and-correction-closure',
    'ids': [], 'contextIds': [],
}


def verify_special_closure(state, proof, draft_proof, registry, draft, originals, values, reviewed):
    pins = state['pinnedInputs']
    decisions_pin = pins['specialSceneDecisions']
    decisions = load(pinned(ROOT / decisions_pin['path'], decisions_pin['sha256']))
    source_pins = proof['sourcePins']
    assert source_pins['sourceInventorySha256'] == pins['sourceInventory']['sha256']
    assert source_pins['englishLangSha256'] == pins['englishLang']['sha256']
    assert source_pins['preserveExactlySha256'] == pins['preservation']['sha256']
    assert pins['targetGlossary']['compactJsonSha256'] == proof['glossaryFilCompactJsonSha256']
    pinned(ROOT / 'localization/glossary/glossary.json', proof['glossarySourceRawSha256'])
    assert decisions['sourceDependencyEvidence'] == state['checkpoint']['baselineProof']
    assert decisions['sourceDependencyField'] == 'specialCaseDependencies'
    assert draft_proof['specialSceneDecisions'] == decisions_pin
    assert registry['sourceInventorySha256'] == pins['sourceInventory']['sha256']
    assert proof['registrySha256'] == pins['specialScenes']['sha256']
    cases = {case['id']: case for case in registry['cases']}
    assert len(cases) == len(registry['cases']) == 11
    draft_values = {row['id']: row['value'] for row in draft['lang']}
    fingerprints = {
        'sourceLangSha256': source_pins['englishLangSha256'],
        'sourceInventorySha256': source_pins['sourceInventorySha256'],
        'sourceGlossaryRawSha256': proof['glossarySourceRawSha256'],
        'targetGlossaryLayerSha256': proof['glossaryFilCompactJsonSha256'],
    }
    verify_special_decisions(
        {'siteLocale': 'fil', 'pretranslation': {'specialSceneDecisions': decisions_pin}},
        cases, draft['lang'], draft_values, fingerprints, pins['specialScenes']['sha256'], LOCALE,
    )
    resources = proof['specialCaseDependencies']
    assert set(resources) == {item['resource'] for case in cases.values()
                              for item in case['nonTextDependencies']}
    final_rows = [{**row, 'value': values[row['id']]} for row in draft['lang']]
    case_results = {}
    for identity, case in cases.items():
        assert set(case['sourceIds']) <= reviewed, identity
        for item in case['nonTextDependencies']:
            resource = resources[item['resource']]
            assert resource['decodedSha256'] == item['decodedSha256']
            assert resource['status'] in ('local bytes checked',
                                          'archived; decoded extraction receipt checked')
        case_results[identity] = {
            'idsReviewed': len(case['sourceIds']),
            'authoredDecisionTargetSha256': decisions['cases'][identity]['targetValuesSha256'],
            'finalTargetSha256': case_values_sha256(case, final_rows),
        }

    subtitle_results = {}
    for position, (track, count) in TRACKS.items():
        identity = f'english.lang:{position}'
        target = values[identity]
        wording = {str(item['index']): item['text'] for item in cues(target)}
        assert identity in cases['FP-SUBTITLE']['sourceIds'] and len(wording) == count
        assert apply_authored_cues(originals[identity], wording) == target
        subtitle_results[track] = {'id': identity, 'cues': count}
    assert sum(item['cues'] for item in subtitle_results.values()) == draft_proof['subtitleCues'] == 59
    credits = 'english.lang:330'
    assert cases['FP-CREDITS']['sourceIds'] == [credits]
    contract = load(pinned(SOURCE / 'credits-contract.json', source_pins['creditsContractSha256']))
    validate_credits(originals[credits], values[credits], contract)
    assert len(contract['editableSpans']) == draft_proof['creditSpans'] == 201
    return {
        'cases': case_results, 'sourceResourceCount': len(resources),
        'subtitleTracks': subtitle_results, 'creditSpans': len(contract['editableSpans']),
    }


def finish(state_path, state, ordered, draft, draft_proof, proof, registry, preservation,
           locks, values, originals, unchanged, reviewed, corrections, adapter):
    lang_ids = [row['id'] for row in ordered]
    native_ids = proof['preparedNativeIds']
    semantic = lang_ids + native_ids
    editable = [identity for identity in lang_ids if identity not in locks]
    assert len(semantic) == len(set(semantic)) == len(reviewed) == 23479
    assert set(semantic) == reviewed == values.keys() == originals.keys()
    prepared = draft_proof['coveredEditableIds']
    assert len(prepared) == len(editable) == len(set(editable)) == 22671
    assert set(prepared) == set(editable)
    assert draft_proof['nativeIds'] == native_ids
    assert len(set(lang_ids) & locks.keys()) == draft_proof['wholeValueLocks'] == 804
    assert all(values[identity] == value == originals[identity] for identity, value in locks.items())
    eligible = set(editable + native_ids)
    assert unchanged.keys() <= values.keys()
    assert unchanged.keys() & eligible == {i for i in eligible if originals[i] == values[i]}
    assert all(isinstance(reason, str) and reason.strip() for reason in unchanged.values())

    pins = state['pinnedInputs']
    source = parse_lang(pinned(ROOT / pins['englishLang']['path'], pins['englishLang']['sha256']))
    assert [(r['ordinal'], r['key'], r['value']) for r in source] == [
        (r['ordinal'], r['key'], r['value']) for r in ordered
    ]
    target = [row.copy() for row in source]
    spans = {row['id']: row['spans'] for row in preservation['spans']}
    editable_values = {identity: values[identity] for identity in editable}
    unchanged_lang = {identity: unchanged[identity] for identity in editable if identity in unchanged}
    apply_values(editable_values, unchanged_lang, source, target, spans, locks)
    validate_target(source, target)
    compiled = build_lang(target)
    assert [(r['ordinal'], r['key'], r['value']) for r in parse_lang(compiled)] == [
        (r['ordinal'], r['key'], r['value']) for r in target
    ]
    for identity in native_ids:
        value = values[identity]
        value.encode('utf-16le')
        assert value and '\0' not in value
        assert value.endswith(' ') == originals[identity].endswith(' ')

    final_receipt_pin = state['coverage']['semanticIdsAndReceipt']
    last = load(pinned(ROOT / final_receipt_pin['path'], final_receipt_pin['sha256']))
    assert last['coveredSemanticIds'] == semantic
    assert last['correctedLangSha256'] == sha(compiled)
    dependencies = verify_special_closure(
        state, proof, draft_proof, registry, draft, originals, values, reviewed,
    )
    initial = {row['id']: row['value'] for row in draft['lang']} | draft['native']
    delta = [[identity, initial[identity], values[identity]] for identity in semantic
             if initial[identity] != values[identity]]
    assert {row[0] for row in delta} <= corrections <= set(editable + native_ids) - locks.keys()
    artifact = {
        'locale': 'fil',
        'lang': [{'id': identity, 'key': row['key'], 'value': row['value']}
                 for identity, row in zip(lang_ids, target)],
        'native': {identity: values[identity] for identity in native_ids},
        'intentionalUnchangedLang': unchanged_lang,
        'intentionalUnchangedNative': {identity: unchanged[identity] for identity in native_ids
                                       if identity in unchanged},
    }
    outputs = {
        'editableCoverage': ('text/editable-coverage.json', editable),
        'semanticCoverage': ('text/semantic-coverage.json', semantic),
        'finalArtifact': ('text/final-logical-text.json', artifact),
    }
    replay = state['status'] == 'text-complete'
    written = {}
    for field, (relative, content) in outputs.items():
        written[field] = write_verified(relative, content, replay)
    closure = {
        'locale': 'fil', 'status': 'text-complete',
        'pinnedInputs': pins, 'baselineProof': state['checkpoint']['baselineProof'],
        'completeDraftVerification': state['checkpoint']['completeDraftVerification'],
        'finalSemanticPacket': final_receipt_pin, 'semanticAudit': state['semanticAudit'],
        'closureVerifier': adapter,
        'outputs': {field: {'path': outputs[field][0], 'sha256': digest}
                    for field, digest in written.items()},
        'langRecords': len(lang_ids), 'editableLangRecords': len(editable),
        'nativeIds': native_ids, 'wholeValueLangLocks': draft_proof['wholeValueLocks'],
        'compiledLangSha256': sha(compiled), 'specialTextDependencies': dependencies,
        'correctedIds': [identity for identity in semantic if identity in corrections],
        'netCorrectionIds': [row[0] for row in delta],
        'netCorrectionSha256': sha(json.dumps(delta, ensure_ascii=True, separators=(',', ':')).encode()),
        'independentEditorialReview': 'pending separate authorization',
        'runtime': 'unrun', 'rendering': 'unrun', 'package': 'outside text scope',
    }
    relative = 'text/text-closure.json'
    written['closureReceipt'] = write_verified(relative, closure, replay)
    fields = {field: item[0] for field, item in outputs.items()} | {'closureReceipt': relative}
    assert read(state_path) == state, 'Continuation changed during closure verification'
    if replay:
        assert all(state[field] == path for field, path in fields.items())
        assert state['fileHashes'] == written
    else:
        atomic_json(state_path, dict(state, **fields, fileHashes=written, status='text-complete',
                                    phase='text-complete', nextPacket=None))
    print(f'Verified closure of {len(semantic)} semantic IDs and {len(delta)} net corrections.')


def write_verified(relative, content, replay):
    path = LOCALE / relative
    expected = (json.dumps(content, indent=2, ensure_ascii=True) + '\n').encode()
    if replay or path.exists():
        assert path.read_bytes() == expected, path
    else:
        atomic_json(path, content)
        assert path.read_bytes() == expected, path
    return sha(expected)
