"""Build and verify the Bulgarian logical-text delivery from its sealed audit."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import unicodedata

import adjudicate_semantic as adjudication
from build_es419_draft import case_values_sha256
from frostpunk_credits import validate_credits
from frostpunk_subtitles import frame
from prepare_es419_editorial_closure import has_term, inflected, spellings, words
from ru_editorial_review_sets import build_closure

audit = adjudication.audit
save = adjudication.save
v = adjudication.validate
load_ref = adjudication.load_ref
LOCALE = save.LOCALE
CHECKPOINT = adjudication.replay.CHECKPOINT


def encode(value):
    return v.encode(value, errors='backslashreplace')


def utf16(value):
    return v.sha(value.encode('utf-16le', 'surrogatepass'))


def reference(name, data):
    return {'path': name, 'sha256': v.sha(data)}


def persist(payloads, verify):
    for name, data in payloads.items():
        path = LOCALE / name
        if verify or path.exists():
            assert path.read_bytes() == data, path
    if not verify:
        for name, data in payloads.items():
            adjudication.replay.retain_bytes(LOCALE / name, data)


def draft_inputs(checkpoint):
    baseline = load_ref(checkpoint['semanticAudit']['baseline'])
    proof = checkpoint['verification']
    report = load_ref(proof)
    for field in ('verification', 'pins', 'additionalPins', 'authoredInputs', 'specialSceneDecisions'):
        assert baseline[field] == checkpoint[field], field
    assert baseline['authoredInputs'] == report['authoredInputs']
    assert all(report[key] == value for key, value in checkpoint['pins'].items())
    v.pin(LOCALE / 'validate_text.py', proof['verifierSha256'])
    v.pin(LOCALE / 'replay_ordinary.py', proof['incrementalVerifierSha256'])
    audit.pinned(baseline['adapter'])
    audit.pinned(baseline['specialSceneDecisions'])
    reasons = {}
    for name, digest in baseline['authoredInputs'].items():
        data = v.pin(LOCALE / name, digest)
        if name.startswith('packets/'):
            local_reasons = v.load(data).get('intentionalUnchanged', {})
            assert reasons.keys().isdisjoint(local_reasons)
            reasons.update(local_reasons)

    pins = checkpoint['pins']
    bindings = {}
    for name, digest in {
        '../../assets/localizations/english.lang': pins['sourceLangSha256'],
        '../../source/english-occurrences.jsonl': pins['sourceInventorySha256'],
        '../../source/special-scenes.json': pins['specialRegistrySha256'],
        '../../glossary/glossary.json': pins['sourceGlossaryRawSha256'],
        **checkpoint['additionalPins'],
    }.items():
        bindings[name] = v.pin(LOCALE / name, digest)
    glossary = v.load(bindings['../../glossary/glossary.json'])
    layer = v.read(LOCALE / '../../glossary/glossary-translations.json')['bg']
    assert list(layer) == [term['id'] for term in glossary] and len(layer) == 328
    assert v.sha(json.dumps(layer, ensure_ascii=False, separators=(',', ':')).encode()) == pins['targetGlossaryLayerSha256']
    return baseline, report, reasons, bindings, glossary, layer


def corrections(checkpoint, corpus, proposals, receipts, baseline_ref):
    decisions = {item['id']: item for ref in receipts for item in load_ref(ref)['decisions']}
    assert decisions.keys() == proposals.keys()
    revised = {identity: row['target'] for identity, row in corpus.items()}
    for identity, decision in decisions.items():
        if decision['decision'] != 'reject':
            revised[identity] = decision['target']

    path = LOCALE / 'correction-followups.json'
    ref = audit.reference(path)
    followups = load_ref(ref)
    assert followups['locale'] == 'bg' and followups['baseline'] == baseline_ref
    edits = {}
    for edit in followups['edits']:
        identity = edit['id']
        assert identity not in edits and corpus[identity]['role'] != 'preserve-exactly'
        assert edit['reason'].strip() and edit['after'].strip()
        assert set(edit['relatedIds']) <= corpus.keys() - {identity}
        assert len(set(edit['relatedIds'])) == len(edit['relatedIds'])
        previous = revised[identity]
        assert edit['before'] != edit['after'] and previous.count(edit['before']) == 1, identity
        assert utf16(previous) == edit['previousUtf16Sha256'], identity
        revised[identity] = previous.replace(edit['before'], edit['after'], 1)
        edits[identity] = edit

    changed = {}
    for identity, row in corpus.items():
        if row['target'] != revised[identity]:
            decision = decisions.get(identity, {})
            edit = edits.get(identity, {})
            changed[identity] = {
                'id': identity, 'beforeUtf16Sha256': utf16(row['target']), 'target': revised[identity],
                'relatedIds': sorted(set(decision.get('relatedIds', [])) | set(edit.get('relatedIds', []))),
            }
    overlay = {'baseline': baseline_ref, 'adjudicationReceipts': receipts,
               'followups': ref, 'edits': list(changed.values())}
    if 'correctionApplication' in checkpoint['semanticAudit']:
        assert checkpoint['semanticAudit']['correctionApplication']['followups'] == ref
    return revised, changed, overlay


def rebuild(baseline, report, reasons, bindings, corpus, revised, layer):
    english = bindings['../../assets/localizations/english.lang']
    source = v.parse_lang(english)
    frozen_raw = audit.pinned(baseline['outputs']['target.lang'])
    frozen = v.parse_lang(frozen_raw)
    assert v.sha(frozen_raw) == report['partialLangRoundTripSha256']
    inventory = [v.load(line) for line in bindings['../../source/english-occurrences.jsonl'].splitlines()]
    protection = v.load(bindings['../../source/preserve-exactly.json'])
    locks = {item['id']: item['value'] for item in protection['wholeValueLocks']}
    spans = {item['id']: item['spans'] for item in protection['spans']}
    assert len(source) == len(frozen) == len(inventory) == len(protection['orderedKeys']) == 23475
    assert len(locks) == 804 and len(spans) == 2002
    assert v.build_lang(source) == english
    assert len(corpus) == 23479
    assert [row['id'] for row in inventory] == list(corpus)[:23475]
    editable = [row['id'] for row in inventory if row['id'] not in locks]
    assert len(editable) == 22671 and editable == report['editableLangIds']
    assert editable == load_ref(baseline['outputs']['editable-coverage.json'])
    assert report['pendingDisplayLangIds'] == []
    assert set(locks) == {identity for identity, row in corpus.items() if row['role'] == 'preserve-exactly'}

    for original, old, exported, lock_key in zip(source, frozen, inventory, protection['orderedKeys']):
        identity = exported['id']
        row = corpus[identity]
        key, value = row['key'], row['source']
        assert identity == lock_key['id'] == f"english.lang:{original['ordinal']}"
        assert original['ordinal'] == old['ordinal'] == exported['ordinal']
        assert original['key'] == old['key'] == exported['key'] == lock_key['key'] == key
        assert original['value'] == exported['value'] == value and old['value'] == row['target']
        assert row['role'] == exported['role']
        assert exported['protectedSpans'] == spans.get(identity, [])
        left, right = lock_key['sourceKeySpan']
        assert english[left:right] == key.encode('utf-8', 'surrogateescape')

    baseline_equal = set(editable) - set(report['changedLangIds'])
    assert baseline_equal == {identity for identity in editable if corpus[identity]['target'] == corpus[identity]['source']}
    mandatory = load_ref(baseline['outputs']['mandatory-regressions.json'])
    assert baseline_equal == set(mandatory['localeSourceEqualIds'])
    equal_ids = {identity for identity in editable if revised[identity] == corpus[identity]['source']}
    assert equal_ids <= baseline_equal <= reasons.keys()
    retained = {identity: reasons[identity] for identity in editable if identity in equal_ids}
    target = [row.copy() for row in source]
    v.apply_values({identity: revised[identity] for identity in editable}, retained, source, target, spans, locks)
    assert all(revised[identity] == value == target[v.ordinal(identity)]['value'] for identity, value in locks.items())
    v.validate_target(source, target)
    rebuilt = v.build_lang(target)
    decoded = v.parse_lang(rebuilt)
    fields = ('ordinal', 'key', 'value')
    assert [tuple(row[field] for field in fields) for row in decoded] == [
        tuple(row[field] for field in fields) for row in target]
    assert v.build_lang(decoded) == rebuilt
    v.validate_target(source, decoded)
    bad = list(decoded)
    bad[22048] = dict(bad[22048], value=bad[22048]['value'].replace('00:00:03,000', '00:00:04,000', 1))
    assert bad[22048]['value'] != decoded[22048]['value']
    v.must_reject(lambda: v.validate_target(source, bad), 'subtitle cue/timing changed')

    cases = {case['id']: case for case in v.load(bindings['../../source/special-scenes.json'])['cases']}
    assert len(cases) == 11 and cases.keys() == report['caseCoverage'].keys()
    authored = set(report['authoredLangIds'])
    memberships = defaultdict(list)
    for case_id, case in cases.items():
        ids = case['sourceIds']
        assert len(ids) == len(set(ids))
        retained_locks = [identity for identity in ids if identity not in authored]
        assert set(retained_locks) <= locks.keys(), case_id
        assert report['caseCoverage'][case_id] == {
            'covered': len(ids) - len(retained_locks), 'total': len(ids), 'pendingIds': retained_locks,
        }
        for identity in ids:
            memberships[identity].append(case_id)
    for identity, row in corpus.items():
        assert row['cases'] == memberships[identity]

    assert set(report['cueCounts']) == set(cases['FP-SUBTITLE']['sourceIds'])
    for identity, count in report['cueCounts'].items():
        index = v.ordinal(identity)
        assert count == v.TRACKS[index][1]
        assert frame(source[index]['value']) == frame(decoded[index]['value'])
    assert sum(report['cueCounts'].values()) == 59

    credits = v.read(LOCALE / 'credits.json')
    credit_ref = {'path': '../../source/credits-contract.json', 'sha256': credits['sourceContractSha256']}
    contract = load_ref(credit_ref)
    assert report['creditSpanIds'] == [span['id'] for span in contract['editableSpans']]
    assert cases['FP-CREDITS']['sourceIds'] == [contract['sourceId']]
    assert validate_credits(source[330]['value'], decoded[330]['value'], contract)

    dynamic = cases['FP-DYNAMIC']
    for field, selector in (('dateMonthDependencyGroup', v.date_month_dependencies),
                            ('cityRenameDependencyGroup', v.city_rename_dependencies),
                            ('prototypeIntroDependencyGroup', v.prototype_intro_dependencies)):
        assert dynamic[field]['sourceIds'] == selector(inventory)
    assert all(revised[identity] == layer['frostpunk-new-london']['term']
               for identity in dynamic['cityRenameDependencyGroup']['sourceIds'])
    assert re.findall(r'<[^<>\n]+>', revised['english.lang:4820']) == re.findall(r'<[^<>\n]+>', source[4820]['value'])

    native_ids = list(corpus)[23475:]
    native_ledger = {row['id']: row for row in load_ref(baseline['nativeSourceLedger'])['rows']
                     if row['category'] == 'confirmed-display-with-authored-adaptation'}
    frozen_native = load_ref(baseline['outputs']['native-target.json'])
    assert native_ids == list(frozen_native) == report['authoredNativeIds']
    assert len(native_ids) == 4 and set(native_ids) == native_ledger.keys()
    for identity in native_ids:
        row = corpus[identity]
        ledger = native_ledger[identity]
        value = revised[identity]
        assert row['role'] == 'native-display' and row['key'] is None
        assert row['source'] == ledger['value'] and utf16(row['source']) == ledger['valueSha256']
        assert value == row['target'] == frozen_native[identity]
        assert value.strip() and row['source'] != value and not any(ord(c) < 32 for c in value)
        assert re.findall(r'\d+', row['source']) == re.findall(r'\d+', value)
    assert revised['native.__ustring:20364802'].endswith(': ')
    assert re.fullmatch(r'\([^()]+\)', revised['native.__ustring:20365682'])

    checks = {'rebuiltLangSha256': v.sha(rebuilt), 'orderedLangRecords': len(decoded),
              'exactWholeValueLocks': len(locks), 'protectedSpanRecords': len(spans),
              'nativeIds': native_ids, 'creditsContract': credit_ref,
              'creditSpanIds': report['creditSpanIds'], 'subtitleCues': report['cueCounts'],
              'subtitleTimingNegativeControl': 'passed',
              'caseTargetsSha256': {key: case_values_sha256(case, decoded) for key, case in cases.items()},
              'sourceEqualEditableIds': list(retained)}
    artifact = {'schemaVersion': 1, 'locale': 'bg', 'contentVersion': baseline['contentVersion'],
                'pins': baseline['pins'], 'additionalPins': baseline['additionalPins'],
                'records': [{'id': row['id'], 'key': row['key'], 'value': revised[row['id']]}
                            for row in inventory],
                'native': [{'id': identity, 'value': revised[identity]} for identity in native_ids],
                'sourceEqualDispositions': retained}
    return artifact, editable, cases, checks


def bg_words(value):
    return tuple(re.findall(r'[^\W_]+', unicodedata.normalize('NFC', value).casefold()))


def glossary_selectors(glossary, layer, before, current, changed):
    fields = {}
    index = defaultdict(set)
    for identity, row in current.items():
        fields[identity] = (words(row['source']), words(row['key'] or ''),
                            bg_words(before[identity]['target']), bg_words(row['target']))
        for word in set().union(*fields[identity]):
            index[word].add(identity)

    for term in glossary:
        name = term['id']
        # The title scope is established separately by Builders scene evidence.
        if name in {'frostpunk-boss', 'frostpunk-workers', 'frostpunk-engineers',
                    'frostpunk-children', 'frostpunk-scouts', 'frostpunk-purpose'}:
            continue
        english_forms = set().union(*(inflected(form, False) for form in spellings(term['term'])))
        bulgarian_forms = {bg_words(item) for item in layer[name]['term'].split(' / ')} - {()}
        if words(term['term']) == words('Technology Tree'):
            english_forms.add(words('Tech Tree'))
        for form in tuple(bulgarian_forms):
            if form[-1].endswith(('а', 'я', 'и', 'е')):
                bulgarian_forms.update({form[:-1] + (form[-1] + suffix,) for suffix in ('та', 'те', 'то')})
            else:
                bulgarian_forms.update({form[:-1] + (form[-1] + suffix,) for suffix in ('ът', 'ят', 'а', 'я')})
        candidates = set().union(*(index[form[0]] for form in english_forms | bulgarian_forms))
        if not candidates.intersection(changed):
            continue

        def source_use(identity):
            english, key, _, _ = fields[identity]
            if name == 'frostpunk-cold' and re.search(r'\bcold[- ]blooded\b', current[identity]['source'], re.I):
                return False
            return has_term(english, english_forms) or (len(english) <= 5 and has_term(key, english_forms))

        triggers = set()
        for identity in candidates.intersection(changed):
            english, _, old, new = fields[identity]
            if source_use(identity) and (english in english_forms or
                                         has_term(old, bulgarian_forms) != has_term(new, bulgarian_forms)):
                triggers.add(identity)
        if triggers:
            matches = {identity for identity in candidates if source_use(identity)}
            yield {'id': name, 'sourceIds': sorted(matches),
                   'reason': 'Changed glossary label or approved wording linked to the English concept.'}


def dependency_plan(baseline, before, current, changed, cases, graph, checks):
    cinemas = save.cinematic_scopes(graph)
    dedicated = set(checks['nativeIds']) | set(cases['FP-CREDITS']['sourceIds']) | set(checks['subtitleCues'])
    ordinary_groups = defaultdict(list)
    sequence_groups = defaultdict(list)
    for identity, row in before.items():
        if identity in cinemas:
            sequence_groups[cinemas[identity]].append(identity)
        elif identity not in dedicated:
            ordinary_groups[audit.parent(row['key'], identity)].append(identity)

    context_ids, bound = set(), set(checks['nativeIds'])
    standalone = {}
    for identity, edit in changed.items():
        row = before[identity]
        context_ids.update(edit['relatedIds'])
        if identity in dedicated:
            bound.add(identity)
            standalone[identity] = 'Dedicated full credit value, subtitle track, or native unit.'
        elif identity in cinemas:
            bound.update(sequence_groups[cinemas[identity]])
        else:
            prefix = audit.parent(row['key'], identity)
            context_ids.update(ordinary_groups[prefix])
            if '/Entries/' not in row['key']:
                standalone[identity] = f'Complete audited source family or leaf at {prefix}.'

    dynamic = cases['FP-DYNAMIC']
    for name in ('dateMonthDependencyGroup', 'cityRenameDependencyGroup', 'prototypeIntroDependencyGroup'):
        ids = dynamic[name]['sourceIds']
        if changed.keys() & set(ids):
            bound.update(ids)
    for case_id, case in cases.items():
        if case_id not in {'FP-CINEMATIC', 'FP-DYNAMIC', 'FP-COND', 'FP-SUBTITLE'}:
            if changed.keys() & set(case['sourceIds']):
                bound.update(case['sourceIds'])
    for identity in changed:
        if 'FP-COND' in before[identity]['cases']:
            if identity in cinemas:
                bound.update(sequence_groups[cinemas[identity]])
            else:
                bound.update(ordinary_groups[audit.parent(before[identity]['key'], identity)])

    # Count inputs and injected labels are shared by specific named formatters.
    # Broad one-letter control tags are outside this dependency selector.
    named_formatter = re.compile(r'\{([A-Za-z][A-Za-z0-9_]*)\}')
    formatter_groups = defaultdict(set)
    for identity in dynamic['sourceIds']:
        for token in named_formatter.findall(before[identity]['source']):
            formatter_groups[token].add(identity)
    for group in formatter_groups.values():
        if changed.keys() & group:
            bound.update(group)

    credit_ref = checks['creditsContract']
    inputs = [
        (baseline['nativeSourceLedger'], 'Confirmed native text source identities.'),
        (credit_ref, 'Protected credit names, styles, separators and legal blocks.'),
        (baseline['specialSceneDecisions'], 'Coordinator text decisions and shared special scene bindings.'),
        (baseline['workflow'], 'Auditing and correction closure procedure.'),
    ]
    code = ('build_es419_draft.py', 'frostpunk_assets.py', 'frostpunk_credits.py',
            'frostpunk_subtitles.py', 'localization_special_registry.py', 'prepare_source_handoff.py',
            'prepare_es419_editorial_closure.py', 'read_vi_editorial_packet.py',
            'ru_editorial_review_sets.py', 'validate_source.py')
    inputs.extend((audit.reference(save.ROOT / 'tools' / name),
                   'Shared text parsing, preservation or dependency selection used by the final verifier.')
                  for name in code)
    inputs.append((audit.reference(LOCALE / 'adjudicate_semantic.py'), 'Verifier for the sealed decision packets.'))
    return {'contextIds': sorted(context_ids), 'runtimeIds': sorted(bound),
            'cycleCorrectedIds': list(changed), 'standaloneReasons': standalone,
            'contextFiles': [dict(ref, reason=reason) for ref, reason in inputs]}


def build_payloads(checkpoint):
    baseline, report, reasons, bindings, glossary, layer = draft_inputs(checkpoint)
    corpus, proposals, packets = adjudication.review_state(checkpoint)
    expected_next = adjudication.next_packet(packets, len(packets))
    if checkpoint['phase'] == 'semantic-correction-application':
        assert checkpoint['nextPacket'] == expected_next
    sealed = dict(checkpoint, nextPacket=expected_next)
    receipts, counts = adjudication.prior_decisions(sealed, corpus, proposals, packets)
    assert len(receipts) == len(packets) and sum(counts.values()) == len(proposals)
    baseline_ref = checkpoint['semanticAudit']['baseline']
    revised, changed, overlay = corrections(checkpoint, corpus, proposals, receipts, baseline_ref)
    artifact, editable, cases, checks = rebuild(baseline, report, reasons, bindings, corpus, revised, layer)
    artifact['correctionOverlay'] = reference('applied-corrections.json', encode(overlay))
    semantic = list(corpus)
    assert len(semantic) == len(set(semantic)) == 23479
    assert len(editable) == len(set(editable)) == 22671
    assert semantic == [row['id'] for row in artifact['records'] + artifact['native']]
    assert audit.ids_hash(semantic) == baseline['canonicalIdsSha256']
    documents = {
        'editableCoverage': ('editable-coverage.json', editable),
        'semanticCoverage': ('semantic-coverage.json', semantic),
        'finalArtifact': ('final-text.json', artifact),
    }
    outputs = {}
    for field, (name, value) in documents.items():
        data = encode(value)
        assert v.load(data) == value, field
        outputs[field] = reference(name, data)
    payloads = {name: encode(value) for name, value in documents.values()}
    payloads['applied-corrections.json'] = encode(overlay)
    application = {
        'status': 'verified',
        'baseline': baseline_ref,
        'verification': checkpoint['verification'],
        'proposalDecisions': dict(counts),
        'correctionCount': len(changed),
        'changedIdsSha256': audit.ids_hash(list(changed)),
        'overlay': artifact['correctionOverlay'],
        'followups': overlay['followups'],
        'outputs': outputs,
        'checks': checks,
    }
    payloads['correction-application.json'] = encode(application)
    return baseline, bindings, glossary, layer, corpus, revised, changed, cases, application, payloads


def closure_payload(baseline, bindings, glossary, layer, corpus, revised, changed, cases, application):
    graph = v.load(bindings['../../source/cinematic-structure.json'])
    before = {identity: dict(row, sourceUtf16Sha256=utf16(row['source']),
                            targetUtf16Sha256=utf16(row['target']))
              for identity, row in corpus.items()}
    current = {identity: dict(row, target=revised[identity], targetUtf16Sha256=utf16(revised[identity]))
               for identity, row in before.items()}
    plan = dependency_plan(baseline, before, current, changed, cases, graph, application['checks'])
    plan['selectors'] = list(glossary_selectors(glossary, layer, before, current, changed))
    mandatory_ref = baseline['outputs']['mandatory-regressions.json']
    mandatory = load_ref(mandatory_ref)
    catalog = load_ref(mandatory['sourceCatalog'])
    assert len(catalog['sourceIds']) == catalog['count']
    assert audit.ids_hash(catalog['sourceIds']) == catalog['idsSha256']
    assert set(mandatory['ids']) == (set(catalog['sourceIds']) | set(mandatory['localeSourceEqualIds'])
                                    | set(application['checks']['nativeIds']))
    mandatory_set = set(mandatory['ids'])
    assert mandatory['ids'] == [identity for identity in corpus if identity in mandatory_set]
    closure = build_closure(list(before.values()), list(current.values()), plan, mandatory['ids'])
    assert closure['changedIds'] == list(changed)
    assert closure['changedIdsSha256'] == application['changedIdsSha256']
    assert closure['components']['mandatory-regressions']['ids'] == mandatory['ids']
    assert set(closure['closureIds']) <= current.keys()
    return dict(closure, locale='bg', scope='Logical text only',
                baseline=application['baseline'], pins=baseline['pins'], additionalPins=baseline['additionalPins'],
                reviewRows={'before': baseline['outputs']['paired-corpus.jsonl'],
                            'after': application['outputs']['finalArtifact']},
                correctionApplication=reference('correction-application.json', encode(application)),
                correctionOverlay=application['overlay'], mandatoryRegressions=mandatory_ref,
                verifier=audit.reference(Path(__file__).resolve()),
                reproduction='python3 -B finalize_text.py --verify',
                coordinatorAudit={'status': 'complete', 'units': baseline['units'],
                                  'readingPackets': baseline['packets'],
                                  'coverage': application['outputs']['semanticCoverage']},
                independentEditorialReview='pending authorization and review',
                presentationRuntimeAndPackaging='not run')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--apply', action='store_true')
    modes.add_argument('--close', action='store_true')
    modes.add_argument('--verify', action='store_true')
    args = parser.parse_args()

    checkpoint = save.read(CHECKPOINT)
    expected = ('semantic-correction-application' if args.apply else
                'semantic-correction-closure' if args.close else 'text-complete')
    assert checkpoint['phase'] == expected, checkpoint['phase']
    assert checkpoint['status'] == ('text-complete' if args.verify else 'continue')
    baseline, bindings, glossary, layer, corpus, revised, changed, cases, application, payloads = build_payloads(checkpoint)
    app_ref = reference('correction-application.json', payloads['correction-application.json'])
    if args.apply:
        persist(payloads, verify=False)
        checkpoint['semanticAudit']['correctionApplication'] = dict(app_ref, followups=application['followups'])
        checkpoint.update(phase='semantic-correction-closure', nextPacket={
            'phase': 'semantic-correction-closure', 'unit': 'Reproduce correction dependencies from the verified logical corpus.',
            'application': app_ref,
        })
        save.write_checkpoint(checkpoint, CHECKPOINT)
        print(f"Verified application of {len(changed)} stable-ID corrections.")
        return

    assert checkpoint['semanticAudit']['correctionApplication'] == dict(app_ref, followups=application['followups'])
    persist(payloads, verify=True)
    closure = closure_payload(baseline, bindings, glossary, layer, corpus, revised, changed, cases, application)
    closure_data = encode(closure)
    closure_ref = reference('correction-closure.json', closure_data)
    outputs = dict(application['outputs'], closureReceipt=closure_ref)
    paths = {field: ref['path'] for field, ref in outputs.items()}
    hashes = {field: ref['sha256'] for field, ref in outputs.items()}
    persist({closure_ref['path']: closure_data}, verify=args.verify)
    if args.verify:
        assert all(checkpoint[key] == value for key, value in paths.items())
        assert checkpoint['fileHashes'] == hashes and checkpoint['nextPacket'] is None
        assert checkpoint['semanticAudit']['correctionClosure'] == closure_ref
    else:
        checkpoint['semanticAudit'].update(status='coordinator-complete', correctionClosure=closure_ref)
        checkpoint.update(status='text-complete', phase='text-complete', nextPacket=None, fileHashes=hashes, **paths)
        save.write_checkpoint(checkpoint, CHECKPOINT)
    print(f"Verified {len(corpus)} semantic units, {len(changed)} corrections and "
          f"{len(closure['closureIds'])} correction-dependency units.")


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Verification requires assertions enabled')
    main()
