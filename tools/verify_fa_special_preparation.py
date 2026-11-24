#!/usr/bin/env python3
"""Verify and report source-bound Persian special preparations without writing outputs."""
import json
import os
from pathlib import Path

from build_es419_draft import ROOT, apply_values, batch_scope, case_values_sha256, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_cinematics import build_report
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import apply_authored_cues
from prepare_source_handoff import TOKEN
from validate_source import validate_target


def load(path):
    return json.loads(Path(path).read_bytes())


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def pin(ref):
    raw = Path(ref['path']).read_bytes()
    assert sha(raw) == ref['sha256'], ref['path']
    return raw


def targets(record):
    rows = record['targets']
    values = {row['id']: row['target'] for row in rows}
    assert len(values) == len(rows), 'Duplicate authored occurrence'
    unchanged = {row['id']: row['intentionalUnchanged'] for row in rows if 'intentionalUnchanged' in row}
    return values, unchanged


def verify_preparation():
    if not __debug__:
        raise SystemExit('Run the Persian preparation verifier with assertions enabled.')
    os.chdir(ROOT)
    locale = Path('localization/locales/fa')
    workflow = load(locale / 'workflow-binding.json')
    binding = json.loads(pin(workflow['sourceBinding']))
    refs = {item['path']: item for item in binding['inputs']}
    glossary = workflow['glossary']
    canonical_glossary = json.loads(pin(glossary['canonicalSource']))
    layer = load(glossary['canonicalTranslationFile'])['fa']
    ordered = {item['id']: layer[item['id']] for item in canonical_glossary}
    assert len(layer) == len(ordered) == glossary['entryCount']
    assert sha(compact(ordered)) == glossary['translationLayerSha256']
    assert workflow['model'] == {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium'}

    source_ref = refs['localization/assets/localizations/english.lang']
    registry_ref = refs['localization/source/special-scenes.json']
    inventory_ref = refs['localization/source/english-occurrences.jsonl']
    registry = json.loads(pin(registry_ref))
    assert registry['sourceInventorySha256'] == inventory_ref['sha256']
    source_raw = pin(source_ref)
    source = parse_lang(source_raw)
    assert len(source) == binding['orderedLangCount'] and build_lang(source) == source_raw
    target = [row.copy() for row in source]
    protection = json.loads(pin(refs['localization/source/preserve-exactly.json']))
    assert protection['sourceSha256'] == source_ref['sha256']
    locks = {item['id']: item['value'] for item in protection['wholeValueLocks']}
    spans = {item['id']: item['spans'] for item in protection['spans']}

    groups = locale/'special-cases'
    case_refs = {case['id']:case for case in registry['cases']}
    sheets = sorted(groups.glob('*-preparation.json'))
    assert sheets
    covers = {}
    used_ids = set()
    occurrence_paths = {}
    changed_ids = set()
    sheet_refs = []
    for path in sheets:
        record = load(path)
        assert (record['siteLocale'], record['sourceLocale']) == ('fa', 'en')
        assert record['sourceRegistry'] == registry_ref
        assert record['sourceLang'] == source_ref
        assert record['sourceInventory'] == inventory_ref
        assert record['localeGlossarySha256'] == glossary['translationLayerSha256']
        assert record['modelSelection'] == workflow['model']
        sheet_refs.append({'path':str(path),'sha256':sha(path.read_bytes())})
        for case in record.get('cases', [record]):
            case_id = case['caseId']
            shared = case_refs[case_id]
            assert case_id not in covers
            covers[case_id] = case
            if case_id == 'FP-CREDITS':
                contract = json.loads(pin(case['creditsContract']))
                assert case['authoredSpans'].keys() == {span['id'] for span in contract['editableSpans']}
                identity = case['id']
                value = apply_authored_headings(source[330]['value'],case['authoredSpans'],contract)
                assert sha(value.encode()) == case['targetValueSha256']
                values = {identity:value}
                unchanged = {}
                target[330]['value'] = value
            elif case_id == 'FP-SUBTITLE':
                values = {}
                unchanged = {}
                for track in case['tracks']:
                    identity = track['id']
                    assert identity not in values, 'Duplicate subtitle track'
                    index = ordinal(identity)
                    values[identity] = apply_authored_cues(source[index]['value'],track['cues'])
                apply_values(values, unchanged, source, target, spans, locks)
            else:
                values, unchanged = targets(case)
                apply_values(values, unchanged, source, target, spans, locks)
            assert list(values) == shared['sourceIds'] and used_ids.isdisjoint(values)
            assert case_values_sha256(shared,source) == case['sourceValuesSha256']
            assert case_values_sha256(shared,target) == case['targetValuesSha256']
            used_ids.update(values)
            occurrence_paths.update(dict.fromkeys(values, str(path)))
            changed_ids.update(values.keys()-unchanged.keys())
    partials = sorted(groups.glob('*-partial.json'))
    digits_map = str.maketrans('۰۱۲۳۴۵۶۷۸۹', '0123456789')
    partial_refs = []
    subsets = {}
    shared_references = []
    cinematic_graph = None
    cinematic_baskets = set()
    for path in partials:
        data = load(path)
        parent = data['parentCaseId']
        assert parent in case_refs and parent not in covers
        assert data['sourceRegistry'] == registry_ref and data['sourceLang'] == source_ref
        assert data['sourceInventory'] == inventory_ref
        assert data['localeGlossarySha256'] == glossary['translationLayerSha256']
        assert data['modelSelection'] == workflow['model']
        assert data['siteLocale'] == 'fa' and data['sourceLocale'] == 'en'
        values, unchanged = targets(data)
        assert len(values) == data['dispositionCount'] and len(values)-len(unchanged)==data['changedCount']
        assert values.keys() <= set(case_refs[parent]['sourceIds']) and used_ids.isdisjoint(values)
        if 'basketNames' in data:
            assert parent == 'FP-CINEMATIC'
            assert cinematic_baskets.isdisjoint(data['basketNames']), 'Cinematic basket authored twice'
            if cinematic_graph is None:
                graph_ref = refs['localization/source/cinematic-structure.json']
                historical = json.loads(pin(graph_ref))
                dep, = case_refs['FP-CINEMATIC']['nonTextDependencies']
                binary = pin({'path': dep['resource'], 'sha256': dep['decodedSha256']})
                inventory = [json.loads(line) for line in pin(inventory_ref).splitlines()]
                cinematic_graph = build_report(binary, inventory, inventory_ref['sha256'])
                assert cinematic_graph == dict(historical, sourceInventorySha256=inventory_ref['sha256'])
            assert data['cinematicGraph'] == graph_ref
            _, owned = batch_scope({'cinematicBaskets': data['basketNames']}, case_refs, cinematic_graph, source)
            cinematic_baskets.update(data['basketNames'])
            shared = data.get('sharedWording', {})
            assert values.keys().isdisjoint(shared)
            assert values.keys() | shared.keys() == owned, 'Incomplete cinematic basket membership'
            shared_references.extend((identity, owner, str(path)) for identity, owner in shared.items())
        bindings = data.get('numberedGlossarySpans', {})
        shadow = values.copy()
        for identity, number_binding in bindings.items():
            key = number_binding['glossaryId']
            digits = number_binding['localizedDigits']
            value = values[identity]
            assert value.count(digits) == 1 and digits in layer[key]['term'] in value
            assert all(digits not in token for token in TOKEN.findall(value))
            shadow[identity] = value.replace(digits, digits.translate(digits_map), 1)
        apply_values(shadow, unchanged, source, target, spans, locks)
        for identity in bindings:
            target[ordinal(identity)]['value'] = values[identity]
        subsets.setdefault(parent, []).append((data, values))
        used_ids.update(values)
        occurrence_paths.update(dict.fromkeys(values, str(path)))
        changed_ids.update(values.keys()-unchanged.keys())
        partial_refs.append({'case':parent,'path':str(path),'sha256':sha(path.read_bytes()),'dispositions':len(values)})
    for identity, owner, referring_path in shared_references:
        assert referring_path != owner == occurrence_paths.get(identity), 'Stale shared wording reference'
    assert validate_target(source,target)
    merged = build_lang(target)
    reread = parse_lang(merged)
    assert len(reread)==len(source) and build_lang(reread)==merged
    assert {f"english.lang:{a['ordinal']}" for a,b in zip(source,reread) if a['value']!=b['value']} == changed_ids

    condition = case_refs['FP-COND']
    sheets = subsets['FP-COND']
    conditional_ids = sorted({identity for _, values in sheets for identity in values}, key=ordinal)
    assert conditional_ids == condition['sourceIds']
    variants = sum(data['detached']['variantCount'] for data, _ in sheets)
    source_anomalies = {key for data, _ in sheets for key in data['detached'].get('skippedSourceAnomalies', {})}
    assert source_anomalies == {'english.lang:8473', 'english.lang:22371'}
    decision_path = groups/'conditional-decision.json'
    decision = load(decision_path)
    assert decision['caseId'] == condition['id']
    assert decision['sourceRegistry'] == registry_ref and decision['sourceLang'] == source_ref
    assert decision['sourceInventory'] == inventory_ref
    assert decision['localeGlossarySha256'] == glossary['translationLayerSha256']
    assert decision['modelSelection'] == workflow['model']
    assert decision['wording'] == [entry for entry in partial_refs if entry['case'] == 'FP-COND']
    assert decision['sourceValuesSha256'] == case_values_sha256(condition, source)
    assert decision['targetValuesSha256'] == case_values_sha256(condition, reread)
    assert decision['preparedLangDispositions'] == len(conditional_ids)
    assert decision['detachedVariantCount'] == variants

    all_references = {
        'completedWording': sheet_refs,
        'conditionalDecision': {'path': str(decision_path), 'sha256': sha(decision_path.read_bytes())},
        'partialWording': partial_refs,
    }
    result = {
        'preparedLangDispositions': len(used_ids),
        'changedLangValues': len(changed_ids),
        'combinedWithPartialProbeSha256': sha(merged),
        'registeredCoverage': {
            identity: {'present': len(used_ids.intersection(case['sourceIds'])), 'total': len(case['sourceIds'])}
            for identity, case in case_refs.items()
        },
        **all_references,
    }
    cinematic = case_refs['FP-CINEMATIC']
    if used_ids.issuperset(cinematic['sourceIds']):
        assert cinematic_graph is not None
        assembled_parts = []
        empty_baskets = []
        for basket in cinematic_graph['baskets']:
            if not basket['entries']:
                empty_baskets.append(basket['name'])
                continue
            assert basket['name'] in cinematic_baskets, 'Missing typed cinematic basket'
            for entry in basket['entries']:
                for part in entry['parts']:
                    lines = []
                    for line in part['lines']:
                        identity = line['sourceId']
                        row = reread[ordinal(identity)]
                        assert row['key'] == line['catalogReference'][1:]
                        lines.append([identity, row['value']])
                    assembled_parts.append([basket['name'], entry['name'], part['index'], lines])
        assembled_ids = [identity for _, _, _, lines in assembled_parts for identity, _ in lines]
        assert len(assembled_ids) == len(set(assembled_ids))
        assert set(assembled_ids) == set(cinematic['sourceIds'])
        result['cinematicClosure'] = {
            'sourceValuesSha256': case_values_sha256(cinematic, source),
            'targetValuesSha256': case_values_sha256(cinematic, reread),
            'serializedAssemblySha256': sha(compact(assembled_parts)),
            'parts': len(assembled_parts),
            'basketSlots': len(cinematic_graph['bindings']['basketSlots']),
            'basketsWithWording': len(cinematic_baskets),
            'emptySourceBaskets': empty_baskets,
        }
    if all(item['present'] == item['total'] for item in result['registeredCoverage'].values()):
        assert len(used_ids) == binding['distinctSpecialSourceIds']
        dynamic = case_refs['FP-DYNAMIC']
        result['dynamicClosure'] = {
            'sourceValuesSha256': case_values_sha256(dynamic, source),
            'targetValuesSha256': case_values_sha256(dynamic, reread),
            'sourceDispositions': len(dynamic['sourceIds']),
        }
    return source, target, used_ids, spans, locks, result


def main():
    *_, result = verify_preparation()
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
