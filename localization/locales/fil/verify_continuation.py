"""Replay authored Filipino text packets over the verified text baseline."""
import argparse
import json
import os
import sys
from bisect import bisect_left
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from verify_text import (
    LOCALE, ROOT, SOURCE, apply_values, build_lang, fingerprint, load, ordinal,
    parse_lang, read, sha, validate_target,
)

OUT = ROOT / 'dist/cli-continue-20261125/fil/attempt-0004'
CINEMATIC_GRAPH_SHA = 'ec5f8980678666f92e089d04803a870e9af94ab1bce50299d89d6c7db5d4c02b'
CINEMATIC_HISTORICAL_INVENTORY_SHA = '462108912a07339d271aed04b73c223bc42ece2af4c7163c0987e735639356eb'
CONDITIONAL_PREFIXES = (
    'Generated/DilemmasConfig/Dilemmas/Builders Scenario/Entries/[sB]E: [Cut-off] 4 - Last delivery (',
    'Generated/DilemmasConfig/Dilemmas/Builders Scenario/Entries/[sB]S: [Act III] ',
    'Generated/DilemmasConfig/Dilemmas/Builders Scenario/Entries/[sB]S: [Letters] ',
    'Generated/DilemmasConfig/Dilemmas/Builders Scenario/Entries/[sB]S: [Telegram] ',
)
CONDITIONAL_FAMILIES = (
    'Generated/MessagesConfig/Messages/Builders - SNOPS/Entries/',
    'Generated/MessagesConfig/Messages/Builders Scenario/Entries/[Builders] Pass ',
    'Messages/Tutorial/6Roads',
    'Technologies/GatheringUpgrade',
    'Technologies/HealthcareUpgrade',
)
SPECIAL_COMPLETION = {
    'FP-COND': (
        'All registered fields are covered. Keep the original predicate names, branch order '
        'and empty alternatives, including the nested and unclosed condition in 22371. '
        'The offline nogenerator branches retain the difference between Brasero '
        'and Henerador through their approved glossary forms.'
    ),
    'FP-DYNAMIC': (
        'All registered fields are covered. Keep the date formats and the 24 month labels; '
        'the offline joins are 15 Oktubre 1886 and 15 Okt 1886. The expected city name and '
        'the other 39 linked labels use Bagong London. Preserve the four prototype angle '
        'annotations and the original count, status, placeholder and icon interfaces.'
    ),
    'FP-CINEMATIC': (
        'All 840 registered fields are bound to basket entries in typed part order. '
        'Entries without a typed consumer retain separate evidence. DLC3 Basket 7 '
        'uses 1379, 1378, 1377 in that order. Preserve numeric years and whole formatter '
        'tokens, and review the finite plural clause in 1924 with both WE and ARKS endings. '
        'The source graph evidence establishes ordering and membership.'
    ),
}


def pinned(path, expected):
    raw = path.read_bytes()
    assert sha(raw) == expected, path
    return raw


def receipt_file_identity(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


_verified_receipts = {}


def verify_prior_receipt(path, expected):
    identity = receipt_file_identity(path)
    if _verified_receipts.get(path) == (expected, identity):
        return
    pinned(path, expected)
    assert receipt_file_identity(path) == identity, path
    _verified_receipts[path] = (expected, identity)


def atomic_json(path, value):
    raw = (json.dumps(value, indent=2, ensure_ascii=True) + '\n').encode()
    with NamedTemporaryFile(dir=path.parent, prefix='.' + path.name + '.', delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    assert path.read_bytes() == raw, path
    return sha(raw)


def immutable_json(path, value):
    if path.exists():
        assert read(path) == value, path
        return fingerprint(path)
    return atomic_json(path, value)


def binding(path, digest):
    return {'path': str(path.relative_to(ROOT)), 'sha256': digest}


def index_key_prefixes(ordered):
    """Return an ordered occurrence selector for literal key prefixes."""
    positions_by_key = defaultdict(list)
    for position, row in enumerate(ordered):
        positions_by_key[row['key']].append(position)
    keys = sorted(positions_by_key)

    def select(prefix):
        positions = []
        for offset in range(bisect_left(keys, prefix), len(keys)):
            key = keys[offset]
            if not key.startswith(prefix):
                break
            positions.extend(positions_by_key[key])
        return [ordered[position]['id'] for position in sorted(positions)]

    return select


def ordinary_group(key):
    head, marker, tail = key.partition('/Entries/')
    if marker:
        return head + marker + tail.split('/', 1)[0]
    parts = key.split('/')
    depth = 1 if parts[0] == 'Blueprints' else 4 if parts[0] == 'Generated' else 2
    return '/'.join(parts[:max(1, min(depth, len(parts) - 1))])


def close_special_cases(handoff, source_pins, cases, registry, target, values,
                        locks, proof, proof_binding, glossary_sha):
    from build_es419_draft import case_values_sha256, verify_special_decisions

    glossary_source = ROOT / 'localization/glossary/glossary.json'
    pinned(glossary_source, proof['glossarySourceRawSha256'])
    fingerprints = {
        'sourceLangSha256': source_pins['englishLangSha256'],
        'sourceInventorySha256': source_pins['sourceInventorySha256'],
        'sourceGlossaryRawSha256': proof['glossarySourceRawSha256'],
        'targetGlossaryLayerSha256': glossary_sha,
    }
    decisions = {}
    for case_id, case in cases.items():
        prior = handoff['specialScenes']['cases'][case_id]
        decisions[case_id] = {
            'decision': SPECIAL_COMPLETION.get(case_id, prior['decision']),
            'targetValuesSha256': case_values_sha256(case, target),
        }
    closure = {
        'locale': 'fil', 'status': 'passed for ordinary translation', **fingerprints,
        'registrySha256': registry['sha256'],
        'sourceDependencyEvidence': proof_binding,
        'sourceDependencyField': 'specialCaseDependencies',
        'cases': decisions,
        'displayDependentChecks': 'deferred',
        'scope': 'Offline text decisions. Runtime, rendering and reachability remain unverified.',
    }
    path = LOCALE / 'special-cases/text-decisions.json'
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        assert read(path) == closure, path
    else:
        atomic_json(path, closure)
    decision_binding = binding(path, fingerprint(path))
    config = {'siteLocale': 'fil', 'pretranslation': {'specialSceneDecisions': decision_binding}}
    verify_special_decisions(config, cases, target, locks | values, fingerprints,
                             registry['sha256'], LOCALE)
    return decision_binding


def cinematic_packets(ordered, inventory, registered):
    sys.path.insert(0, str(ROOT / 'tools'))
    from frostpunk_cinematics import bind_inventory, iter_parts

    graph_path = SOURCE / 'cinematic-structure.json'
    graph = load(pinned(graph_path, CINEMATIC_GRAPH_SHA))
    assert graph['sourceInventorySha256'] == CINEMATIC_HISTORICAL_INVENTORY_SHA
    prior_parts = [(part['catalogPartLocator'], [line['sourceId'] for line in part['lines']])
                   for _, _, part in iter_parts(graph)]
    prior_bindings = graph['bindings']
    bind_inventory(graph, ordered)
    rebound_parts = [(part['catalogPartLocator'], [line['sourceId'] for line in part['lines']])
                     for _, _, part in iter_parts(graph)]
    assert rebound_parts == prior_parts and graph['bindings'] == prior_bindings
    source_groups = {}
    for row in ordered:
        prefix = row['key'].partition('/Entries/')
        if row['key'].startswith('Generated/CinematicsConfig/Baskets/') and prefix[1]:
            head, marker, tail = prefix
            key = head + marker + tail.split('/', 1)[0] + '/'
            source_groups.setdefault(key, set()).add(row['id'])
    entries = {}
    seen = set()
    for basket in graph['baskets']:
        for entry in basket['entries']:
            ids = [line['sourceId'] for part in entry['parts'] for line in part['lines']
                   if line['sourceId'] is not None]
            if not ids:
                continue
            pair = basket['name'], entry['name']
            prefix = f'Generated/CinematicsConfig/Baskets/{pair[0]}/Entries/{pair[1]}/'
            assert pair not in entries and len(ids) == len(set(ids))
            assert set(ids) == source_groups[prefix] and seen.isdisjoint(ids)
            seen.update(ids)
            entries[pair] = {'case': 'FP-CINEMATIC', 'prefix': prefix, 'contextIds': ids,
                             'entryGuid': entry['guid'], 'consumerSlots': []}
    assert seen == registered
    sequence = {}
    for slot in graph['bindings']['basketSlots']:
        pair = slot['target']['basket'], slot['target']['entry']
        if pair in entries:
            packet = sequence.setdefault(pair, entries[pair])
            packet['consumerSlots'].append([slot['cinematicGroup'], slot['cinematicEntry'],
                                            slot['elementIndex']])
    for pair, packet in entries.items():
        sequence.setdefault(pair, packet)
    graph_binding = binding(graph_path, CINEMATIC_GRAPH_SHA)
    graph_binding['historicalInventorySha256'] = CINEMATIC_HISTORICAL_INVENTORY_SHA
    graph_binding['reboundInventorySha256'] = inventory['sha256']
    return graph_binding, {
        packet['prefix']: packet for packet in sequence.values()
    }


def replay(proof_path, latest):
    from localization_review_scope import index_review_groups, resolve_review_groups

    handoff_path = LOCALE / 'handoff.json'
    handoff_sha = 'e08d238911f153c41cc16c666c181eff659fc8b5aa2b9a080c4227653cdbd564'
    handoff = load(pinned(handoff_path, handoff_sha))
    evidence = handoff['deterministicEvidence']
    proof_sha = evidence['validation']['sha256']
    proof = load(pinned(proof_path, proof_sha))
    pins = proof['sourcePins']
    for name, digest in handoff['authoredSha256'].items():
        assert fingerprint(LOCALE / name) == digest == proof['authoredFiles'][name], name
    for name, digest in pins['codeSha256'].items():
        assert fingerprint(ROOT / 'tools' / name) == digest, name
    validator = handoff['processBinding']['validator']
    assert fingerprint(ROOT / validator['path']) == validator['sha256'], validator['path']
    for name, field in (
        ('credits-contract.json', 'creditsContractSha256'),
        ('held-display-adjudication.json', 'sourceAdjudicationSha256'),
    ):
        assert fingerprint(SOURCE / name) == pins[field], name

    glossary_path = ROOT / 'localization/glossary/glossary-translations.json'
    terms = read(glossary_path)['fil']
    compact = json.dumps(terms, ensure_ascii=False, separators=(',', ':')).encode()
    glossary_sha = handoff['glossary']['filCompactJsonSha256']
    assert len(terms) == 328 and sha(compact) == glossary_sha == proof['glossaryFilCompactJsonSha256']

    inventory = evidence['sourceInventory']
    assert inventory['sha256'] == pins['sourceInventorySha256']
    ordered = [load(line) for line in pinned(ROOT / inventory['path'], inventory['sha256']).splitlines()]
    lock_path = SOURCE / 'preserve-exactly.json'
    contract = load(pinned(lock_path, pins['preserveExactlySha256']))
    locks = {row['id']: row['value'] for row in contract['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in contract['spans']}
    lang_path = ROOT / 'localization/assets/localizations/english.lang'
    raw = pinned(lang_path, pins['englishLangSha256'])
    source = parse_lang(raw)
    assert len(ordered) == len(source) == 23475 and len(locks) == 804
    assert all(
        row['id'] == f'english.lang:{parsed["ordinal"]}' and
        (row['key'], row['value']) == (parsed['key'], parsed['value'])
        for row, parsed in zip(ordered, source)
    )
    assert locks == {row['id']: row['value'] for row in ordered if row['role'] == 'preserve-exactly'}

    registry = evidence['registry']
    assert registry['sha256'] == proof['registrySha256']
    cases = {case['id']: case for case in load(pinned(ROOT / registry['path'], registry['sha256']))['cases']}
    registered_ids = {case_id: set(case['sourceIds']) for case_id, case in cases.items()}
    review_group_index = index_review_groups(ordered)
    select_prefix = index_key_prefixes(ordered)
    graph_binding, cinematic = cinematic_packets(ordered, inventory, registered_ids['FP-CINEMATIC'])
    prepared = evidence['preparedLangValues']
    values = load(pinned(ROOT / prepared['path'], prepared['sha256']))
    assert list(values) == proof['preparedLangIds']
    baseline_pending = evidence['pendingLangIds']
    assert pinned(ROOT / baseline_pending['path'], baseline_pending['sha256']).decode().splitlines() == [
        row['id'] for row in ordered if row['id'] not in values
    ]
    unchanged = proof['intentionalUnchangedLang'].copy()
    baseline_editorial = len(values.keys() - locks.keys())

    previous_path = LOCALE / 'continuation.json'
    previous = read(previous_path) if previous_path.exists() else {}
    accepted = previous.get('packets', {})
    for recorded in accepted.values():
        pinned(ROOT / recorded['input']['path'], recorded['input']['sha256'])
    packet_dir = LOCALE / 'text/packets'
    packets = [packet_dir / f'{name}.json' for name in (*accepted, latest)]
    assert latest not in accepted and set(packets) == set(packet_dir.glob('*.json')), latest
    authored = {}
    for path in packets:
        packet = read(path)
        prefix = packet['prefix']
        ordinary = packet['case'] == 'ORDINARY'
        cinematic_entry = cinematic[prefix] if packet['case'] == 'FP-CINEMATIC' else None
        if ordinary:
            members = [row['id'] for row in resolve_review_groups(
                ordered, [prefix], index=review_group_index)]
        elif cinematic_entry:
            members = cinematic_entry['contextIds']
        else:
            members = select_prefix(prefix)
        if path.stem not in accepted and previous:
            assert packet['case'] == previous['nextPacket']['case'], path
            assert prefix == previous['nextPacket']['prefix'], path
        selected = {identity for identity in members if identity not in values and identity not in locks}
        if not ordinary:
            selected &= registered_ids[packet['case']]
        additions = packet['values']
        assert packet['review'] and selected == additions.keys() and selected, path
        if ordinary and path.stem not in accepted:
            assert members == previous['nextPacket']['contextIds'], path
            assert selected == set(previous['nextPacket']['ids']), path
        values.update(additions)
        unchanged.update(packet['intentionalUnchanged'])
        authored[path.stem] = {
            'input': binding(path, fingerprint(path)),
            'reviewedContextIds': members,
            'authoredIds': sorted(selected, key=ordinal),
        }
        if cinematic_entry:
            authored[path.stem]['typedEvidence'] = {
                'graph': graph_binding,
                'entryGuid': cinematic_entry['entryGuid'],
                'consumerSlots': cinematic_entry['consumerSlots'],
            }
        if path != packets[-1]:
            assert {key: accepted[path.stem][key] for key in authored[path.stem]} == authored[path.stem], path
            authored[path.stem]['receipt'] = accepted[path.stem]['receipt']
            receipt = accepted[path.stem]['receipt']
            verify_prior_receipt(ROOT / receipt['path'], receipt['sha256'])

    target = [row.copy() for row in source]
    apply_values(values, unchanged, source, target, spans, locks)
    assert all(target[ordinal(identity)]['value'] == original for identity, original in locks.items())
    validate_target(source, target)
    compiled = build_lang(target)
    assert [(r['ordinal'], r['key'], r['value']) for r in parse_lang(compiled)] == [
        (r['ordinal'], r['key'], r['value']) for r in target
    ]
    editable = [row['id'] for row in ordered if row['id'] not in locks]
    covered = [identity for identity in editable if identity in values]
    uncovered = [identity for identity in editable if identity not in values]
    remaining_conditional = registered_ids['FP-COND'] - values.keys() - locks.keys()
    next_packet = None
    for prefix in CONDITIONAL_PREFIXES:
        members = select_prefix(prefix)
        ids = [identity for identity in members if identity in remaining_conditional]
        if ids:
            next_packet = {'case': 'FP-COND', 'prefix': prefix, 'ids': ids, 'contextIds': members}
            break
    if not next_packet and remaining_conditional:
        first = next(row for row in ordered if row['id'] in remaining_conditional)
        head, marker, leaf = first['key'].partition('/Entries/')
        if marker:
            parent = head + marker + leaf.split('/', 1)[0] + '/'
        elif first['key'].startswith('Generated/SocietyConfig/Sociotechs/'):
            parent = '/'.join(first['key'].split('/')[:4]) + '/'
        else:
            parent = first['key'].rpartition('/')[0] + '/'
        prefix = next((group for group in CONDITIONAL_FAMILIES if first['key'].startswith(group)), parent)
        members = select_prefix(prefix)
        assert first['id'] in members
        ids = [identity for identity in members if identity in remaining_conditional]
        next_packet = {'case': 'FP-COND', 'prefix': prefix, 'ids': ids, 'contextIds': members}
    dynamic_pending = registered_ids['FP-DYNAMIC'] - values.keys() - locks.keys()
    if not next_packet and dynamic_pending:
        first = next(row for row in ordered if row['id'] in dynamic_pending)
        head, entries, tail = first['key'].partition('/Entries/')
        if entries:
            prefix = head + entries + tail.split('/', 1)[0] + '/'
        else:
            segments = first['key'].split('/')
            depth = 4 if segments[0] == 'Generated' else 2
            prefix = '/'.join(segments[:-1][:depth]) + '/'
        members = select_prefix(prefix)
        assert first['id'] in members, first['id']
        ids = [identity for identity in members if identity in dynamic_pending]
        next_packet = {'case': 'FP-DYNAMIC', 'prefix': prefix, 'ids': ids, 'contextIds': members}
    if not next_packet:
        for entry in cinematic.values():
            ids = [identity for identity in entry['contextIds']
                   if identity not in values and identity not in locks]
            if ids:
                next_packet = {**entry, 'ids': ids}
                break
    decision_binding = None
    draft_binding = None
    if not next_packet:
        proof_binding = binding(proof_path, proof_sha)
        assert all(ids <= (values.keys() | locks.keys()) for ids in registered_ids.values())
        decision_binding = close_special_cases(
            handoff, pins, cases, registry, target, values, locks, proof, proof_binding, glossary_sha)
        if uncovered:
            prefix = ordinary_group(ordered[ordinal(uncovered[0])]['key'])
            members = [row['id'] for row in resolve_review_groups(
                ordered, [prefix], index=review_group_index)]
            ids = [identity for identity in members if identity not in values and identity not in locks]
            assert uncovered[0] in ids
            next_packet = {'case': 'ORDINARY', 'prefix': prefix, 'ids': ids, 'contextIds': members}
        else:
            native_path = LOCALE / 'text/native-display.json'
            native = load(pinned(native_path, handoff['authoredSha256']['text/native-display.json']))
            native_ids = proof['preparedNativeIds']
            assert set(native) == set(native_ids) and len(native_ids) == 4
            draft = {
                'locale': 'fil',
                'lang': [
                    {'id': row['id'], 'key': translated['key'], 'value': translated['value']}
                    for row, translated in zip(ordered, target)
                ],
                'native': {identity: native[identity] for identity in native_ids},
                'intentionalUnchangedLang': unchanged,
                'intentionalUnchangedNative': proof['intentionalUnchangedNative'],
            }
            draft_path = LOCALE / 'text/complete-draft.json'
            draft_binding = binding(draft_path, immutable_json(draft_path, draft))
            next_packet = {'case': 'SEMANTIC-NATIVE', 'prefix': 'native-display',
                           'ids': native_ids, 'contextIds': native_ids}

    current = authored[latest]
    receipt_path = OUT / f'{latest}-verification.json'
    receipt = {
        **current,
        'scope': 'Text only. In-memory parser and serializer round trip.',
        'model': {'provider': 'openai', 'id': 'gpt-6.2-sol', 'reasoning': 'medium'},
        'source': inventory, 'registry': registry,
        'adapter': binding(Path(__file__).resolve(), fingerprint(Path(__file__).resolve())),
        'compiledOverlaySha256': sha(compiled),
        'preparedLangCount': len(values), 'baselineEditableCount': baseline_editorial,
        'coveredEditableIds': covered, 'uncoveredEditableIds': uncovered,
        'wholeValueLocks': len(locks), 'nativeIds': proof['preparedNativeIds'],
        'subtitleCues': proof['subtitleCues'], 'creditSpans': proof['creditSpans'],
        'registeredCoverage': {
            case['id']: {
                'preparedOrLocked': len(set(case['sourceIds']) & (values.keys() | locks.keys())),
                'total': len(case['sourceIds']),
            }
            for case in cases.values()
        },
    }
    if decision_binding:
        receipt['specialSceneDecisions'] = decision_binding
    if draft_binding:
        receipt['completeDraft'] = draft_binding
    current['receipt'] = binding(receipt_path, atomic_json(receipt_path, receipt))
    state = {
        'status': 'continue', 'phase': 'ordinary-translation' if decision_binding else 'special-scenes',
        'locale': 'fil',
        'model': receipt['model'],
        'checkpoint': {
            'sharedPath': 'localization/CHECKPOINT.json',
            'sharedEntry': 'locales.fil',
            'handoff': binding(handoff_path, handoff_sha),
            'baselineProof': binding(proof_path, proof_sha),
            'latestVerifiedPacket': latest,
        },
        'pinnedInputs': {
            'sourceInventory': inventory,
            'englishLang': binding(lang_path, pins['englishLangSha256']),
            'preservation': binding(lock_path, pins['preserveExactlySha256']),
            'specialScenes': registry,
            'cinematicStructure': graph_binding,
            'preparedLangValues': prepared,
            'baselineAuthoredFiles': handoff['authoredSha256'],
            'targetGlossary': {'path': str(glossary_path.relative_to(ROOT)),
                               'key': 'fil', 'compactJsonSha256': glossary_sha},
        },
        'packets': authored,
        'coverage': {
            'editablePrepared': len(covered), 'editablePending': len(uncovered),
            'editableTotal': len(editable), 'nativePrepared': len(proof['preparedNativeIds']),
            'exactIdsAndReceipt': current['receipt'],
        },
        'nextPacket': next_packet,
        'acceptance': {
            'runtime': 'not run', 'rendering': 'not run', 'packaging': 'not started',
            'independentEditorialReview': 'pending separate authorization',
        },
    }
    if decision_binding:
        state['pinnedInputs']['specialSceneDecisions'] = decision_binding
    if 'deferredSemanticDependencies' in previous:
        state['deferredSemanticDependencies'] = previous['deferredSemanticDependencies'].copy()
    if draft_binding:
        state['phase'] = 'semantic-audit'
        state['checkpoint']['completeDraftVerification'] = current['receipt']
        state['pinnedInputs']['completeDraft'] = draft_binding
        state['coverage']['semanticReviewed'] = 0
        state['coverage']['semanticTotal'] = len(ordered) + len(proof['preparedNativeIds'])
        state.get('deferredSemanticDependencies', {}).pop('ordinaryToSemanticTransition', None)
    queue_pointer = LOCALE / 'queued-draft-inputs.json'
    if queue_pointer.exists():
        queue = read(queue_pointer)['manifest']
        pinned(ROOT / queue['path'], queue['sha256'])
        state['queuedDraftInputs'] = queue
    atomic_json(previous_path, state)
    print(f'Verified {latest}: {len(current["authoredIds"])} new LANG IDs. '
          f'{len(covered)}/{len(editable)} editable covered. Next: {next_packet["prefix"]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('latest')
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    replay(args.proof.resolve(), args.latest)
