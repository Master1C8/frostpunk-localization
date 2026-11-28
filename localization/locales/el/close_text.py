#!/usr/bin/env python3
"""Reproduce the corrected Greek logical text and its review coverage."""
import argparse
from collections import defaultdict
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

import audit_text as audit
import save_text_progress as save
import verify_text as text

REGRESSION = {
    'path': 'localization/locales/ru/audit/regressions-20261101-v3/catalog.json',
    'sha256': 'e19c0850a75d5873cfdc8521424d0999e282c1104d6a91746bd813ddbfaf2853',
}


def ids_hash(ids):
    return text.sha(''.join(identity + '\n' for identity in ids).encode())


def source_binding(state, name):
    path = 'localization/source/' + name
    return {'path': path, 'sha256': state['pinnedSourceInputs'][path]}


def read(binding):
    return json.loads(audit.read_pinned(binding))


def put(path, value):
    raw = audit.encode(value)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f'Existing output differs from replay: {path}')
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.closure-', delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.link(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    assert path.read_bytes() == raw


def replay_draft(state, attempt):
    prior = audit.read_pinned(state['verification'])
    current_code = text.sha(Path(text.__file__).read_bytes())
    assert json.loads(prior)['verifierSha256'] == current_code
    text.OUTPUT = attempt / 'closure-draft-replay'
    sys.argv[1:] = ['--locale', 'el']
    with redirect_stdout(io.StringIO()):
        draft = text.main(capture_draft=True)
    assert (text.OUTPUT / 'text-verification.json').read_bytes() == prior
    assert draft == read(state['semanticAudit']['baseline'])
    assert json.loads(prior)['authoredInputs'] == state['authoredInputs']
    return draft


def audit_corrections(state, inventory, rows, baseline, by_id, index):
    saved = state['semanticAudit']
    expected_bindings = {
        'siteLocale': 'el', 'baseline': saved['baseline'], 'inventory': inventory,
        'glossary': state['glossary'], 'model': state['model'],
    }
    corrections, reasons, parent_by_id = {}, defaultdict(list), {}
    covered = set()
    credits = None
    cinematic = []
    for number, binding in enumerate(saved['packets'], 1):
        packet = read(binding)
        scope = packet['scope']
        groups = scope['completeGroups']
        assert all(packet[k] == val for k, val in expected_bindings.items()), number
        assert scope == audit.next_scope(number, groups, rows, index, covered), number
        ids = scope['semanticIds']
        pairs = [
            {'id': identity, 'key': by_id[identity]['key'],
             'source': by_id[identity]['value'], 'target': baseline[identity]}
            for identity in ids
        ]
        assert packet['reviewRowsSha256'] == text.sha(audit.encode(pairs)), number
        for group in groups:
            for row in index[group]:
                parent_by_id[row['id']] = group
        decision = packet['decision']
        assert decision['reviewedIds'] == ids and decision['reviewNote'].strip(), number
        scope_ids = set(ids)
        delta = {}
        for item in decision['corrections']:
            identity = item['id']
            assert (identity in scope_ids and identity not in delta
                    and item['reason'].strip() and item['replacement'] != baseline[identity]), item
            delta[identity] = item['replacement']
            reasons[identity].append(item['reason'])
        corrections.update(delta)
        expected_special = {}
        if groups == ['CREDITS']:
            assert credits is None and not delta
            edits = decision['creditHeadingEdits']
            proof = audit.credits_evidence(state, pairs[0], edits)
            expected_special['FP-CREDITS'] = proof
            headings = dict(line.split('\t') for line in audit.read_pinned(proof['headings']).decode().splitlines())
            headings.update({edit['sourceHeading']: edit['replacement'] for edit in edits})
            contract = read(proof['contract'])
            identity = pairs[0]['id']
            value = text.apply_authored_headings(
                pairs[0]['source'], {span['id']: headings[span['source']]
                                     for span in contract['editableSpans']}, contract)
            assert text.sha(value.encode()) == proof['correctedCreditSha256']
            corrections[identity] = value
            reasons[identity].extend(edit['reason'] for edit in edits)
            credits = proof
        if {'General/LongDate', 'General/ShortDate'}.intersection(groups):
            expected_special['FP-DYNAMIC/dateMonths'] = audit.date_evidence(state, pairs, delta)
        if all(pair['key'].startswith('Generated/CinematicsConfig/Baskets/') for pair in pairs):
            evidence = audit.cinematic_evidence(state, pairs)
            expected_special['FP-CINEMATIC'] = evidence
            cinematic.extend(evidence['entries'])
        assert packet.get('specialEvidence', {}) == expected_special, number
        covered.update(ids)
    assert covered == by_id.keys() and saved['reviewedCount'] == len(covered) and credits
    return corrections, reasons, parent_by_id, credits, cinematic


def native_coverage(state, draft):
    semantic = state['semanticAudit']
    review = read(semantic['nativeReceipt'])
    ids = list(draft['nativeText'])
    assert review['siteLocale'] == 'el' and review['scope']['semanticIds'] == ids
    assert review['baseline'] == semantic['baseline'] and review['model'] == state['model']
    assert review['glossary'] == state['glossary']
    assert [row['id'] for row in review['decisions']] == ids
    assert len(ids) == semantic['nativeReviewedCount'] == 4
    inventory = {row['id']: row['value'] for row in map(
        json.loads, audit.read_pinned(review['sourceOccurrences']).splitlines()) if row['id'] in draft['nativeText']}
    roles = read(review['sourceRoleLedger'])
    role_text = {row['id']: row['value'] for row in roles['rows']
                 if row['category'] == 'confirmed-display-with-authored-adaptation'}
    decision = read(review['sourceDecision'])
    assert decision['ledgerSha256'] == review['sourceRoleLedger']['sha256']
    assert inventory == role_text == {row['id']: row['source'] for row in review['decisions']}
    assert {row['id']: row['target'] for row in review['decisions']} == draft['nativeText']
    assert all(row['reviewNote'].strip() for row in review['decisions'])
    return ids


def sample_dependencies(state, dynamic, before, after, by_id):
    rows = [{'id': i, 'key': by_id[i]['key'], 'target': after[i]}
            for i in dynamic['dateMonthDependencyGroup']['sourceIds']]
    samples = {'dates': audit.date_evidence(state, rows, {})['logicalExamples']}
    assert len(dynamic['cityRenameDependencyGroup']['sourceIds']) == 40
    city_ids = dynamic['cityRenameDependencyGroup']['sourceIds']
    assert len({after[i] for i in city_ids}) == 1 and all(after[i] == before[i] for i in city_ids)
    prototype = dynamic['prototypeIntroDependencyGroup']['sourceIds']
    assert len(prototype) == 3
    annotations = ['<starting population>', '<landing site>', '<goal>', '<region>']
    for field in (by_id['english.lang:4820']['value'], after['english.lang:4820']):
        assert re.findall(r'<[^<>]+>', field) == annotations
    samples['prototypeIntro'] = {'ids': prototype, 'annotations': annotations}

    def value(ordinal):
        return after[f'english.lang:{ordinal}']

    samples['templeAccess'] = [
        value(15861).replace('{Level}', value(level)) for level in range(12910, 12916)
    ]
    assert all(sample.startswith('Πρόσβαση στον Ναό: ') and '{Level}' not in sample
               for sample in samples['templeAccess'])
    samples['foodPromises'] = [
        value(i).replace('{count}', str(count))
        for i, days in ((9947, 3), (9958, 2), (9970, 2)) for count in (1, 21)
        if f'{days} ημέρες' in value(i) and '{count}' in value(i)
    ]
    assert len(samples['foodPromises']) == 6
    samples['reliefExpedition'] = [
        value(i).replace('{RequiredAgentCount}', str(count)).replace('{ExpeditionCost}', resource)
        for i, resource in ((14187, 'Ξυλεία'), (14189, 'Μερίδες τροφής'), (14191, 'Άνθρακα'))
        for count in (1, 3)
    ]
    assert all('{' not in sample for sample in samples['reliefExpedition'])
    samples['populationLabels'] = {
        str(i): [value(i).replace('{Count}', str(count)).replace('{LossCount}', str(count))
                 .replace('{ListOfTheLost}', 'Άλεξ').replace('{Time}', '24 ώρες') for count in (1, 21)]
        for i in (13481, 22559, 22563, 23175)
    }
    samples['timeLabels'] = {
        '22610': value(22610).replace('{Time}', '24 ώρες'),
        '22842': value(22842).replace('{Time}', '22:00'),
    }
    assert [value(i) for i in (4265, 4266, 4267, 4268)] == [
        'Η ζωή στον καταυλισμό',
        'Σκεφτείτε να υπογράψετε έναν νόμο που θα τονώσει το εργασιακό ηθικό',
        'ΓΙΑ ΝΑ ΔΟΥΜΕ ΤΙ ΜΠΟΡΟΥΜΕ ΝΑ ΚΑΝΟΥΜΕ',
        'ΟΧΙ ΤΩΡΑ',
    ]
    assert value(11223) == 'Καταλαβαίνω'
    return samples


def main():
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument('--attempt', type=Path, required=True)
    args = command.parse_args()
    attempt = args.attempt.resolve(strict=True)
    assert attempt.parent == save.ROOT / 'dist/cli-continue-20261125/el'
    checkpoint = save.LOCALE / 'continuation.json'
    state = save.read(checkpoint)
    assert (state['status'], state['phase']) in {
        ('continue', 'semantic-correction-closure'), ('text-complete', 'text-complete'),
    }
    assert state['model'] == {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium'}
    draft = replay_draft(state, attempt)
    inventory = source_binding(state, 'english-occurrences.jsonl')
    rows = list(map(json.loads, audit.read_pinned(inventory).splitlines()))
    by_id = {row['id']: row for row in rows}
    ordered = list(by_id)
    assert len(ordered) == len(rows) == 23475
    assert [(row['id'], row['key']) for row in draft['lang']] == [
        (row['id'], row['key']) for row in rows]
    baseline = {row['id']: row['value'] for row in draft['lang']}
    indexes = text.index_review_groups(rows)
    corrections, reasons, parents, credits, cinematic = audit_corrections(
        state, inventory, rows, baseline, by_id, indexes)
    reviewed = native_coverage(state, draft)

    followups_path = save.LOCALE / 'closure-decisions.json'
    followups = save.read(followups_path)
    merged = baseline | corrections
    for ordinals, old, new, reason in followups['corrections']:
        assert old and new and old != new and reason.strip()
        for ordinal in ordinals:
            identity = ordered[ordinal]
            wording = merged[identity]
            assert wording.count(old) == 1, (identity, old, wording)
            merged[identity] = wording.replace(old, new, 1)
            reasons[identity].append(reason)
    changes = {i: value for i, value in merged.items() if value != baseline[i]}
    assert changes.keys() == reasons.keys()
    assert all(unicodedata.is_normalized('NFC', val) for val in changes.values())
    protection = read(source_binding(state, 'preserve-exactly.json'))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in protection['spans']}
    assert not changes.keys() & locks.keys()
    assert len(locks) == 804
    editable = [i for i in ordered if i not in locks]
    draft_report = read(state['verification'])
    assert set(editable) == set(draft_report['authoredLangIds']) - locks.keys()
    assert len(editable) == 22671 and not draft_report['pendingDisplayLangIds']
    semantic = ordered + reviewed
    assert len(semantic) == len(set(semantic)) == 23479

    target = [{**row, 'value': baseline[row['id']]} for row in rows]
    unchanged = {i: ' '.join(reasons[i]) for i, value in changes.items() if value == by_id[i]['value']}
    text.apply_values(changes, unchanged, rows, target, spans, locks)
    compiled = text.build_lang(target)
    decoded = text.parse_lang(compiled)
    text.validate_target(rows, decoded)
    assert [(row['key'], row['value']) for row in decoded] == [
        (row['key'], merged[row['id']]) for row in rows]
    assert all(merged[i] == value for i, value in locks.items())
    for ordinal in text.TRACKS:
        assert text.frame(rows[ordinal]['value']) == text.frame(decoded[ordinal]['value'])

    registry_binding = source_binding(state, 'special-scenes.json')
    registry = read(registry_binding)
    cases = {case['id']: case for case in registry['cases']}
    assert registry['sourceInventorySha256'] == inventory['sha256']
    samples = sample_dependencies(state, cases['FP-DYNAMIC'], baseline, merged, by_id)
    case_proofs = {}
    for case_id, case in cases.items():
        ids = case['sourceIds']
        assert len(ids) == len(set(ids)) and set(ids) <= by_id.keys()
        case_proofs[case_id] = {
            'count': len(ids), 'sourceIdsSha256': ids_hash(ids),
            'beforeSha256': text.sha(audit.encode([[i, baseline[i]] for i in ids])),
            'afterSha256': text.sha(audit.encode([[i, merged[i]] for i in ids])),
            'changedIds': [i for i in ids if i in changes],
        }
    regressions = read(REGRESSION)
    required = regressions['sourceIds']
    assert len(required) == len(set(required)) == regressions['count'] == 4284
    assert ids_hash(required) == regressions['idsSha256']
    for section in regressions['components']:
        ids = section['sourceIds']
        assert len(ids) == len(set(ids)) == section['count']
        assert ids_hash(ids) == section['idsSha256']
    assert set(required) == {i for section in regressions['components'] for i in section['sourceIds']}

    followup_ids = {f'english.lang:{i}' for group in followups['bindings'] for i in group['ids']}
    notes_path = save.LOCALE / 'audit-followups.md'
    changed_english = {by_id[i]['value'] for i in changes}
    repetitions = defaultdict(list)
    for row in rows:
        if row['value'] in changed_english:
            repetitions[row['value']].append(row['id'])
    repeated_ids = {i for ids in repetitions.values() if len(ids) > 1 for i in ids}
    variant_groups = {parents[i] for i in changes.keys() | followup_ids | repeated_ids}
    components = {
        'changed': set(changes),
        'completeContext': {r['id'] for group in variant_groups for r in indexes[group]},
        'exactEnglishRepetitions': repeated_ids,
        'glossaryAndReferents': followup_ids,
        'specialSceneAndNativeBindings': {i for case in cases.values() for i in case['sourceIds']} | set(reviewed),
        'mandatoryRegressions': set(required),
    }
    delta = set().union(*components.values())
    assert delta <= set(semantic)
    closure_ids = [i for i in semantic if i in delta]
    closure_rows = [
        {'id': i, 'key': by_id[i]['key'], 'source': by_id[i]['value'],
         'before': baseline[i], 'after': merged[i], 'correctionReasons': reasons.get(i, [])}
        for i in closure_ids if i in by_id
    ]
    native_review = read(state['semanticAudit']['nativeReceipt'])
    closure_rows.extend({'id': item['id'], 'source': item['source'],
                         'before': item['target'], 'after': item['target'],
                         'reviewNote': item['reviewNote']} for item in native_review['decisions'])
    assert [row['id'] for row in closure_rows] == closure_ids

    final = {
        'siteLocale': 'el',
        'lang': [{'id': row['id'], 'key': row['key'], 'value': merged[row['id']]} for row in rows],
        'nativeText': draft['nativeText'],
    }
    folder = save.LOCALE / 'final-text'
    folder.mkdir(exist_ok=True)
    outputs = {}
    for key, name, value in (
        ('editableCoverage', 'editable-coverage.json', editable),
        ('semanticCoverage', 'semantic-coverage.json', semantic),
        ('finalArtifact', 'text.json', final),
        ('closureRows', 'closure-rows.json', closure_rows),
    ):
        path = folder / name
        put(path, value)
        outputs[key] = {'path': str(path.relative_to(save.LOCALE)),
                        'sha256': text.sha(path.read_bytes())}
    receipt = {
        'siteLocale': 'el', 'status': 'passed', 'model': state['model'],
        'draftVerification': state['verification'], 'draftBaseline': state['semanticAudit']['baseline'],
        'inventory': inventory, 'sourceBinding': state['sourceBinding'], 'glossary': state['glossary'],
        'auditPackets': state['semanticAudit']['packets'],
        'nativeAudit': state['semanticAudit']['nativeReceipt'],
        'editorialFollowups': save.pin(followups_path),
        'followupsFromDrafting': save.pin(notes_path),
        'regressionCatalog': REGRESSION,
        'adapter': save.pin(Path(__file__)),
        'artifacts': outputs.copy(),
        'coverage': {'lang': len(ordered), 'editable': len(editable), 'native': len(reviewed),
                     'locksExact': len(locks), 'reviewed': len(semantic), 'closure': len(closure_ids)},
        'orderedClosureIdsSha256': ids_hash(closure_ids),
        'components': {
            key: {'count': len(ids), 'idsSha256': ids_hash([i for i in semantic if i in ids]),
                  'orderedIds': [i for i in semantic if i in ids]}
            for key, ids in components.items()
        },
        'followupBindings': followups['bindings'],
        'specialCases': {'registry': registry_binding, 'cases': case_proofs,
                         'credits': credits, 'cinematicEntries': cinematic,
                         'introCues': sum(count for _, count in text.TRACKS.values()),
                         'staticDependencySamples': samples},
        'inMemoryLangSha256': text.sha(compiled),
        'independentEditorialAcceptance': 'pending',
        'runtimeRenderingAndPackage': 'not-run',
    }
    path = folder / 'closure-receipt.json'
    put(path, receipt)
    outputs['closureReceipt'] = {'path': str(path.relative_to(save.LOCALE)),
                                 'sha256': text.sha(path.read_bytes())}
    del outputs['closureRows']
    completion = {
        'status': 'text-complete', 'phase': 'text-complete', 'nextPacket': None,
        'fullCoordinatorSemanticAudit': 'complete',
        'independentEditorialAcceptance': 'pending', 'runtimeRenderingAndPackage': 'not-run',
        **{k: pin['path'] for k, pin in outputs.items()},
        'fileHashes': {k: pin['sha256'] for k, pin in outputs.items()},
    }
    if state['status'] == 'text-complete':
        assert all(state[k] == value for k, value in completion.items())
    else:
        save.write_checkpoint(checkpoint, state | completion)
    print(json.dumps(receipt['coverage'] | {
        'changedLangRecords': len(changes), 'mandatoryRegressions': len(required),
        'creditSpans': len(credits['reviewedSpanIds']), 'auditPackets': len(state['semanticAudit']['packets']),
    }))


if __name__ == '__main__':
    main()
