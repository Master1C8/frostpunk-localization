"""Replay the Filipino audit once and persist each reviewed parent in order."""

import argparse
import json
from pathlib import Path

from verify_continuation import atomic_json, binding, immutable_json, ordinary_group, pinned
from verify_text import (
    LOCALE, ROOT, SOURCE, apply_values, build_lang, fingerprint, load, ordinal,
    parse_lang, read, sha, validate_target,
)
from localization_review_scope import index_review_groups, resolve_review_groups
from frostpunk_credits import validate_credits
from verify_text_closure import CLOSURE_PACKET, finish

WORLD_MAP = 'Generated/Templates/GameEntities/WorldMap'
WORLD_MAP_CONFIG = 'Generated/WorldMapConfig'
PREVIOUS_BATCH = 'ec53e3a1901440901fd796fc6f248c2f26225e87c59ff9c8eebf363080d7af25'


def load_binding(pin):
    return load(pinned(ROOT / pin['path'], pin['sha256']))


def semantic_group(key):
    prefix = ordinary_group(key)
    if prefix == WORLD_MAP:
        # Keep all states and components of one expedition site together.
        depth = 7 if key.startswith(WORLD_MAP + '/ExpeditionSites/') else 5
        parts = key.split('/')
        assert len(parts) > depth, key
        return '/'.join(parts[:depth])
    return prefix


def verify_world_map_resume(saved, packet, groups, reviewed):
    members = [row['id'] for row in groups[WORLD_MAP]]
    assert saved == {'case': 'SEMANTIC-LANG', 'prefix': WORLD_MAP,
                     'ids': members, 'contextIds': members}
    assert reviewed.isdisjoint(members)
    prefixes = {semantic_group(row['key']) for row in groups[WORLD_MAP]}
    partition = [row['id'] for prefix in prefixes for row in groups[prefix]]
    assert len(partition) == len(members) and set(partition) == set(members)
    assert packet['ids'][0] == members[0] and packet['prefix'] in prefixes


def select_packet(ordered, groups, native_ids, reviewed):
    ids = [identity for identity in native_ids if identity not in reviewed]
    if ids:
        assert ids == native_ids
        return {'case': 'SEMANTIC-NATIVE', 'prefix': 'native-display',
                'ids': ids, 'contextIds': native_ids}
    for row in ordered:
        if row['id'] in reviewed:
            continue
        prefix = semantic_group(row['key'])
        rows = resolve_review_groups(ordered, [prefix], index=groups)
        if prefix == WORLD_MAP_CONFIG:
            # Review the direct captions together. Nested artifacts and settlement
            # families each keep their own complete authored parent.
            rows = [item for item in rows if semantic_group(item['key']) == prefix]
        members = [item['id'] for item in rows]
        ids = [identity for identity in members if identity not in reviewed]
        assert row['id'] in ids
        return {'case': 'SEMANTIC-LANG', 'prefix': prefix, 'ids': ids, 'contextIds': members}
    return None


def apply_review(review, packet, values, originals, locks, unchanged):
    assert review['prefix'] == packet['prefix'] and review['reviewedIds'] == packet['ids']
    assert isinstance(review['notes'], str) and review['notes'].strip()
    changes = review['corrections']
    assert changes.keys() <= set(packet['ids']) - locks.keys()
    for identity, change in changes.items():
        before = values[identity]
        after = change['value']
        assert change['from'] == before and isinstance(after, str) and after != before, identity
        assert change['reason'].strip() and after.strip(), identity
        reason = change.get('intentionalUnchanged')
        assert (after == originals[identity]) == bool(reason and reason.strip()), identity
        if reason:
            unchanged[identity] = reason
        else:
            unchanged.pop(identity, None)
        values[identity] = after


def apply_followups(review, accepted, values, originals, locks, unchanged):
    reviewed = set()
    corrected = set()
    hashes = []
    for followup in review.get('followups', []):
        receipt_pin, prior = accepted[followup['acceptedPacket']]
        assert followup['acceptedReceipt'] == receipt_pin
        ids = followup['reviewedIds']
        selected = set(ids)
        assert selected and selected.isdisjoint(reviewed)
        assert ids == [identity for identity in prior['ids'] if identity in selected]
        packet = {'prefix': prior['prefix'], 'ids': ids, 'contextIds': ids}
        apply_review(followup, packet, values, originals, locks, unchanged)
        hashes.append(values_hash(packet, values))
        reviewed.update(selected)
        corrected.update(followup['corrections'])
    return corrected, hashes


def main():
    if not __debug__:
        raise RuntimeError('Semantic replay requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review', type=Path, action='append',
                        help='Locale-local human-authored packet JSON, in audit order')
    parser.add_argument('--output', type=Path, help='Assigned diagnostics directory')
    parser.add_argument('--complete', action='store_true',
                        help='Write or reproduce final text closure from accepted reviews')
    args = parser.parse_args()
    assert bool(args.review) == bool(args.output)
    assert not (args.complete and args.review)

    state_path = LOCALE / 'continuation.json'
    state = read(state_path)
    status = state['status'], state['phase']
    if args.complete:
        assert status in (('continue', 'semantic-closure'), ('text-complete', 'text-complete'))
    else:
        assert status == ('continue', 'semantic-audit')
    pins = state['pinnedInputs']
    draft = load_binding(pins['completeDraft'])
    draft_proof = load_binding(state['checkpoint']['completeDraftVerification'])
    assert draft_proof['completeDraft'] == pins['completeDraft']
    assert not draft_proof['uncoveredEditableIds']
    proof = load_binding(state['checkpoint']['baselineProof'])
    ordered = list(map(load, pinned(ROOT / pins['sourceInventory']['path'],
                                    pins['sourceInventory']['sha256']).splitlines()))
    groups = index_review_groups(ordered)
    glossary_pin = pins['targetGlossary']
    glossary = read(ROOT / glossary_pin['path'])[glossary_pin['key']]
    compact = json.dumps(glossary, ensure_ascii=False, separators=(',', ':')).encode()
    assert len(glossary) == 328 and sha(compact) == glossary_pin['compactJsonSha256']
    registry = load_binding(pins['specialScenes'])
    load_binding(pins['specialSceneDecisions'])
    native_path = SOURCE / 'native-string-occurrences.jsonl'
    native_pin = binding(native_path, proof['nativeInventorySha256'])
    native_ids = proof['preparedNativeIds']
    native_source = {row['id']: row for row in map(load, pinned(native_path, native_pin['sha256']).splitlines())
                     if row['id'] in native_ids}
    role_path = SOURCE / 'review/native-source-dispositions-20261101/role-ledger.json'
    native_roles = binding(role_path, proof['nativeSourceRoleLedgerSha256'])
    role_rows = {row['id']: row for row in load_binding(native_roles)['rows']
                 if row['category'] == 'confirmed-display-with-authored-adaptation'}
    assert native_source.keys() == role_rows.keys() == draft['native'].keys() == set(native_ids)

    preservation = load_binding(pins['preservation'])
    locks = {row['id']: row['value'] for row in preservation['wholeValueLocks']}
    locks['native.__ustring:20365152'] = '24h'
    originals = {row['id']: row['value'] for row in ordered}
    originals.update((identity, row['value']) for identity, row in native_source.items())
    values = {row['id']: row['value'] for row in draft['lang']}
    assert [(row['id'], row['key']) for row in draft['lang']] == [
        (row['id'], row['key']) for row in ordered
    ]
    values.update(draft['native'])
    unchanged = {**draft['intentionalUnchangedLang'], **draft['intentionalUnchangedNative']}
    assert all(values[identity] == original for identity, original in locks.items())

    reviewed = set()
    corrections = set()
    accepted = {}
    audit = state.get('semanticAudit', {'packets': {}})
    for name, saved in audit['packets'].items():
        packet = select_packet(ordered, groups, native_ids, reviewed)
        receipt = load_binding(saved['receipt'])
        review = load_binding(saved['authoredReview'])
        assert (receipt['packet'], receipt['authoredReview'], receipt['draft']) == (
            packet, saved['authoredReview'], pins['completeDraft'])
        apply_review(review, packet, values, originals, locks, unchanged)
        assert receipt['targetValuesSha256'] == values_hash(packet, values)
        updated, hashes = apply_followups(review, accepted, values, originals, locks, unchanged)
        assert receipt.get('followupValuesSha256', []) == hashes
        corrections.update(updated)
        corrections.update(review['corrections'])
        reviewed.update(packet['ids'])
        accepted[name] = saved['receipt'], packet
    assert len(reviewed) == state['coverage']['semanticReviewed']

    packet = select_packet(ordered, groups, native_ids, reviewed)
    if args.complete:
        assert packet is None
        assert state['nextPacket'] == (None if state['status'] == 'text-complete' else CLOSURE_PACKET)
        versions = audit['adapterVersions']
        for digest, pin in versions.items():
            assert pin['sha256'] == digest
            pinned(ROOT / pin['path'], digest)
        current = Path(__file__).resolve()
        digest = fingerprint(current)
        snapshot = LOCALE / 'verification-versions' / digest / current.name
        pinned(snapshot, digest)
        adapter = binding(snapshot, digest)
        helper = LOCALE / 'verify_text_closure.py'
        helper_snapshot = (ROOT / adapter['path']).with_name(helper.name)
        helper_digest = fingerprint(helper)
        pinned(helper_snapshot, helper_digest)
        finish(state_path, state, ordered, draft, draft_proof, proof, registry, preservation,
               locks, values, originals, unchanged, reviewed, corrections,
               {'batch': adapter, 'closure': binding(helper_snapshot, helper_digest)})
        return
    if state['nextPacket']['prefix'] == WORLD_MAP:
        verify_world_map_resume(state['nextPacket'], packet, groups, reviewed)
    else:
        assert packet == state['nextPacket']
    if args.review is None:
        print(packet['case'], packet['prefix'], len(packet['ids']))
        for identity in packet['contextIds']:
            row = native_source[identity] if identity in native_source else ordered[ordinal(identity)]
            print(identity, row.get('key', role_rows.get(identity, {}).get('reason', '')),
                  '\n ', repr(originals[identity]), '\n ', repr(values[identity]))
        return

    output = args.output.resolve(strict=True)
    assert output.is_relative_to(ROOT / 'dist/cli-continue-20261125/fil')
    review_paths = [path.resolve(strict=True) for path in args.review]
    names = [path.stem for path in review_paths]
    assert len(names) == len(set(names)), 'Duplicate review inputs'
    assert not set(names) & audit['packets'].keys(), 'Previously accepted review'
    for review_path in review_paths:
        assert review_path.is_relative_to(LOCALE / 'text/semantic-reviews')
        assert not (output / f'{review_path.stem}-verification.json').exists(), review_path
    adapter_hash = fingerprint(Path(__file__).resolve())
    adapters = {}
    for digest in (PREVIOUS_BATCH, adapter_hash):
        path = LOCALE / 'verification-versions' / digest / Path(__file__).name
        pinned(path, digest)
        adapters[digest] = binding(path, digest)
    for review_path in review_paths:
        review_pin = binding(review_path, fingerprint(review_path))
        review = load_binding(review_pin)
        apply_review(review, packet, values, originals, locks, unchanged)
        updated, hashes = apply_followups(review, accepted, values, originals, locks, unchanged)
        updated.update(review['corrections'])
        corrections.update(updated)
        credits_id = 'english.lang:330'
        if credits_id in reviewed or credits_id in packet['ids']:
            contract = load(pinned(SOURCE / 'credits-contract.json',
                                   proof['sourcePins']['creditsContractSha256']))
            validate_credits(originals[credits_id], values[credits_id], contract)
        lang_corrections = {identity: values[identity] for identity in corrections
                            if identity not in native_source}
        lang_path = ROOT / pins['englishLang']['path']
        source = parse_lang(pinned(lang_path, pins['englishLang']['sha256']))
        target = [{**row, 'value': draft_row['value']} for row, draft_row in zip(source, draft['lang'])]
        assert len(source) == len(target) == len(ordered) == 23475
        spans = {row['id']: row['spans'] for row in preservation['spans']}
        apply_values(lang_corrections, {i: unchanged[i] for i in lang_corrections if i in unchanged},
                     source, target, spans, locks)
        validate_target(source, target)
        compiled = build_lang(target)
        assert [(r['ordinal'], r['key'], r['value']) for r in parse_lang(compiled)] == [
            (r['ordinal'], r['key'], r['value']) for r in target
        ]
        for identity in native_ids:
            value = values[identity]
            original = originals[identity]
            value.encode('utf-16le')
            assert '\0' not in value and value and value.endswith(' ') == original.endswith(' ')
            assert (value == original) == bool(unchanged.get(identity)), identity
        reviewed.update(packet['ids'])
        following = select_packet(ordered, groups, native_ids, reviewed)
        source_order = list(originals)
        receipt = {
            'packet': packet,
            'authoredReview': review_pin,
            'draft': pins['completeDraft'],
            'source': pins['sourceInventory'],
            'nativeSource': native_pin,
            'nativeRoles': native_roles,
            'specialScenes': pins['specialScenes'],
            'affectedSpecialCases': [case['id'] for case in registry['cases']
                                     if set(case['sourceIds']) & updated],
            'targetGlossary': glossary_pin,
            'adapter': adapters[adapter_hash],
            'targetValuesSha256': values_hash(packet, values),
            'correctedLangSha256': sha(compiled),
            'coveredSemanticIds': [identity for identity in source_order if identity in reviewed],
        }
        if hashes:
            receipt['followupValuesSha256'] = hashes
        assert read(state_path) == state, 'Continuation changed before writing the audit receipt'
        receipt_path = output / f'{review_path.stem}-verification.json'
        receipt_pin = binding(receipt_path, immutable_json(receipt_path, receipt))
        audit['packets'][review_path.stem] = {'receipt': receipt_pin, 'authoredReview': review_pin}
        audit.setdefault('adapterVersions', {}).update(adapters)
        state['semanticAudit'] = audit
        state['coverage']['semanticReviewed'] = len(reviewed)
        state['coverage']['semanticIdsAndReceipt'] = receipt_pin
        state['checkpoint']['latestVerifiedSemanticPacket'] = review_path.stem
        if following is None:
            state['phase'] = 'semantic-closure'
        state['nextPacket'] = following or CLOSURE_PACKET
        atomic_json(state_path, state)
        accepted[review_path.stem] = receipt_pin, packet
        print(f'Verified {len(packet["ids"])} semantic IDs. '
              f'{len(reviewed)}/{len(originals)} covered. Next: {state["nextPacket"]["prefix"]}', flush=True)
        packet = following


def values_hash(packet, values):
    return sha(json.dumps([[identity, values[identity]] for identity in packet['contextIds']],
                          ensure_ascii=True, separators=(',', ':')).encode())


if __name__ == '__main__':
    main()
