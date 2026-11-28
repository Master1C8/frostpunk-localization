#!/usr/bin/env python3
"""Read and record complete Greek semantic-audit packets against the pinned draft."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

import save_text_progress as save
from verify_text import apply_values, validate_target

sys.path.insert(0, str(save.ROOT / 'tools'))
from frostpunk_credits import apply_authored_headings
from localization_review_scope import index_review_groups, resolve_review_groups


def encode(value):
    return (json.dumps(value, ensure_ascii=True, indent=2) + '\n').encode('utf-8')


def read_pinned(binding):
    path = save.ROOT / binding['path']
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != binding['sha256']:
        raise ValueError(f'Changed pinned input: {path}')
    return raw


def members(scope, rows, index):
    return sorted(resolve_review_groups(rows, scope, index=index),
                  key=lambda row: int(row['id'].rsplit(':', 1)[1]))


def next_scope(number, groups, rows, index, covered):
    selected = [row['id'] for row in members(groups, rows, index)]
    if set(selected) & covered:
        raise ValueError('Complete group overlaps an already reviewed packet')
    first = next((row['id'] for row in rows if row['id'] not in covered), None)
    if first not in selected:
        raise ValueError(f'Next complete scope must include the first uncovered LANG ID: {first}')
    return {'auditPacket': number, 'completeGroups': groups, 'semanticIds': selected}


def cinematic_evidence(state, pairs):
    graph_path = 'localization/source/cinematic-structure.json'
    binding = {'path': graph_path, 'sha256': state['pinnedSourceInputs'][graph_path]}
    graph = json.loads(read_pinned(binding))
    reviewed = {row['id'] for row in pairs}
    entries = []
    accounted = set()
    for basket in graph['baskets']:
        for entry in basket['entries']:
            parts = [
                {'partIndex': part['index'], 'sourceOffset': part['sourceStart'],
                 'orderedIds': [line['sourceId'] for line in part['lines'] if 'sourceId' in line]}
                for part in entry['parts']
            ]
            ids = {identity for part in parts for identity in part['orderedIds']}
            if not reviewed.intersection(ids):
                continue
            if not ids <= reviewed:
                raise ValueError(f'Incomplete cinematic entry: {entry["name"]}')
            entries.append({'basketGuid': basket['guid'], 'entryGuid': entry['guid'],
                            'entry': entry['name'], 'serializedParts': parts})
            accounted.update(ids)
    if accounted != reviewed:
        raise ValueError('Cinematic basket packet differs from the pinned graph')
    return {'graph': binding, 'entries': entries, 'runtimeReachability': 'unverified'}


def credits_evidence(state, pair, edits):
    contract_path = 'localization/source/credits-contract.json'
    contract_binding = {'path': contract_path, 'sha256': state['pinnedSourceInputs'][contract_path]}
    contract = json.loads(read_pinned(contract_binding))
    wording_path = 'special-cases/credits-headings.tsv'
    wording_binding = {'path': str((save.LOCALE / wording_path).relative_to(save.ROOT)),
                       'sha256': state['authoredInputs'][wording_path]}
    headings = dict(line.split('\t') for line in read_pinned(wording_binding).decode().splitlines())
    spans = contract['editableSpans']
    if contract['sourceId'] != pair['id'] or headings.keys() != {span['source'] for span in spans}:
        raise ValueError('Credit wording does not match the complete contract')

    def assemble(wording):
        return apply_authored_headings(
            pair['source'], {span['id']: wording[span['source']] for span in spans}, contract)

    if assemble(headings) != pair['target']:
        raise ValueError('Pinned credit wording does not reproduce the audited draft')
    changed = set()
    for edit in edits:
        old, replacement = edit['sourceHeading'], edit['replacement']
        if old in changed or old not in headings or replacement == headings[old] or not edit['reason'].strip():
            raise ValueError(f'Invalid credit heading edit: {old}')
        headings[old] = replacement
        changed.add(old)
    return {
        'contract': contract_binding, 'headings': wording_binding,
        'reviewedSpanIds': [span['id'] for span in spans],
        'correctedSpanIds': [span['id'] for span in spans if span['source'] in changed],
        'correctedCreditSha256': hashlib.sha256(assemble(headings).encode('utf-8')).hexdigest(),
    }


def date_evidence(state, pairs, replacements):
    registry_path = 'localization/source/special-scenes.json'
    registry_binding = {'path': registry_path, 'sha256': state['pinnedSourceInputs'][registry_path]}
    registry = json.loads(read_pinned(registry_binding))
    dynamic = next(case for case in registry['cases'] if case['id'] == 'FP-DYNAMIC')
    dependency_ids = dynamic['dateMonthDependencyGroup']['sourceIds']
    reviewed = {row['id']: row for row in pairs}
    if len(dependency_ids) != 26 or not set(dependency_ids) <= reviewed.keys():
        raise ValueError('Date review must include both templates and all 24 month labels')
    january = {}
    examples = {}
    for identity in dependency_ids:
        row = reviewed[identity]
        value = replacements.get(identity, row['target'])
        if row['key'].endswith('/January'):
            january[row['key'].split('/')[1]] = value
    for kind in ('Long', 'Short'):
        template = next(row for row in pairs if row['key'] == f'General/{kind}Date')
        value = replacements.get(template['id'], template['target'])
        examples[kind] = value.format(Day=17, Year=1887,
                                      **{f'{kind}MonthName': january[f'{kind}MonthNames']})
    return {'registry': registry_binding, 'dependency': 'dateMonthDependencyGroup',
            'reviewedIds': dependency_ids, 'logicalExamples': examples,
            'formatterAndStandaloneUse': 'unverified'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decision', type=Path, help='Review decisions and complete replacement wording')
    parser.add_argument('--next-groups', help='JSON array of next complete source key groups')
    parser.add_argument('--attempt', type=Path, help='Assigned Greek diagnostic directory')
    args = parser.parse_args()
    checkpoint = save.LOCALE / 'continuation.json'
    state = save.read(checkpoint)
    if state['status'] != 'continue' or state['phase'] != 'coordinator-semantic-audit':
        raise ValueError('The Greek lane is not at the coordinator semantic audit')
    audit = state['semanticAudit']
    draft = json.loads(read_pinned(audit['baseline']))
    inventory_path = 'localization/source/english-occurrences.jsonl'
    inventory_binding = {'path': inventory_path, 'sha256': state['pinnedSourceInputs'][inventory_path]}
    rows = [json.loads(line) for line in read_pinned(inventory_binding).splitlines()]
    target = {row['id']: row for row in draft['lang']}
    index = index_review_groups(rows)
    covered = set()
    for packet in audit['packets']:
        earlier = json.loads(read_pinned(packet))
        earlier_ids = earlier['scope']['semanticIds']
        if earlier['baseline'] != audit['baseline'] or covered.intersection(earlier_ids):
            raise ValueError(f'Invalid historical audit receipt: {packet["path"]}')
        covered.update(earlier_ids)
    if len(covered) != audit['reviewedCount']:
        raise ValueError('Saved semantic tally differs from receipt coverage')

    scope = state['nextPacket']
    if scope != next_scope(len(audit['packets']) + 1, scope['completeGroups'], rows, index, covered):
        raise ValueError('Saved semantic packet does not match complete source scope')
    pairs = []
    for source in members(scope['completeGroups'], rows, index):
        localized = target[source['id']]
        if source['key'] != localized['key']:
            raise ValueError(f'Changed key at {source["id"]}')
        pairs.append({'id': source['id'], 'key': source['key'],
                      'source': source['value'], 'target': localized['value']})
    if not args.decision:
        for row in pairs:
            if row['key'] == 'CREDITS':
                proof = credits_evidence(state, row, [])
                print(read_pinned(proof['headings']).decode(), end='')
                continue
            print(f'{row["id"]} {row["key"]!r}\n EN {row["source"]!r}\n EL {row["target"]!r}')
        return
    if not args.next_groups or not args.attempt:
        parser.error('Committing a decision requires the next complete scope and attempt')
    attempt = args.attempt.resolve(strict=True)
    if attempt.parent != save.ROOT / 'dist/cli-continue-20261125/el' or not attempt.name.startswith('attempt-'):
        parser.error('Expected an assigned Greek continuation directory')
    decision = save.read(args.decision)
    if decision['reviewedIds'] != scope['semanticIds'] or not decision['reviewNote'].strip():
        raise ValueError('Manual review must record all and only the saved packet IDs')
    locks_path = 'localization/source/preserve-exactly.json'
    locks = json.loads(read_pinned({'path': locks_path, 'sha256': state['pinnedSourceInputs'][locks_path]}))
    locked = {row['id']: row['value'] for row in locks['wholeValueLocks']}
    protected = {row['id']: row['spans'] for row in locks['spans']}
    changes = decision['corrections']
    packet_ids = set(scope['semanticIds'])
    special = {}
    if scope['completeGroups'] == ['CREDITS']:
        if changes:
            raise ValueError('Correct credits using authored heading replacements')
        special['FP-CREDITS'] = credits_evidence(state, pairs[0], decision['creditHeadingEdits'])
    elif 'creditHeadingEdits' in decision:
        raise ValueError('Credit heading edits require the complete credits packet')
    if len({item['id'] for item in changes}) != len(changes):
        raise ValueError('Duplicate correction ID')
    for item in changes:
        identity, replacement = item['id'], item['replacement']
        if (identity not in packet_ids or identity in locked or not item['reason'].strip()
                or not replacement or not unicodedata.is_normalized('NFC', replacement)
                or replacement == target[identity]['value']):
            raise ValueError(f'Invalid correction: {identity}')
    replacements = {item['id']: item['replacement'] for item in changes}
    if {'General/LongDate', 'General/ShortDate'} & set(scope['completeGroups']):
        special['FP-DYNAMIC/dateMonths'] = date_evidence(state, pairs, replacements)
    if all(row['key'].startswith('Generated/CinematicsConfig/Baskets/') for row in pairs):
        special['FP-CINEMATIC'] = cinematic_evidence(state, pairs)
    if replacements:
        revised = {row['ordinal']: row.copy() for row in rows if row['id'] in replacements}
        unchanged = {item['id']: item['reason'] for item in changes
                     if rows[int(item['id'].rsplit(':', 1)[1])]['value'] == item['replacement']}
        apply_values(replacements, unchanged, rows, revised, protected, locked)
        validate_target([rows[index] for index in revised], list(revised.values()))
    covered.update(packet_ids)
    next_groups = json.loads(args.next_groups)
    if len(covered) == len(rows):
        if next_groups != []:
            raise ValueError('Complete LANG coverage requires an empty next LANG scope')
        following = {'kind': 'native-semantic-audit', 'semanticIds': list(draft['nativeText'])}
    else:
        following = next_scope(len(audit['packets']) + 2, next_groups, rows, index, covered)
    receipt = attempt / f'audit-{scope["auditPacket"]:04d}.json'
    evidence = encode({
        'siteLocale': 'el', 'scope': scope, 'baseline': audit['baseline'],
        'inventory': inventory_binding, 'glossary': state['glossary'], 'model': state['model'],
        'reviewRowsSha256': hashlib.sha256(encode(pairs)).hexdigest(),
        'decision': decision,
        **({'specialEvidence': special} if special else {}),
    })
    if receipt.exists():
        if receipt.read_bytes() != evidence:
            raise ValueError(f'Different audit receipt already exists: {receipt}')
    else:
        with receipt.open('xb') as stream:
            stream.write(evidence)
    audit['packets'].append(save.pin(receipt))
    audit['reviewedCount'] = len(covered)
    state['nextPacket'] = following
    if following.get('kind') == 'native-semantic-audit':
        state['phase'] = 'native-semantic-audit'
    save.write_checkpoint(checkpoint, state)
    print(f'Verified audit packet {scope["auditPacket"]}, {len(covered)} LANG IDs reviewed, '
          f'{len(changes) + len(decision.get("creditHeadingEdits", []))} proposed corrections in this packet')


if __name__ == '__main__':
    main()
