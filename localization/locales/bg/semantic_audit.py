"""Freeze the Bulgarian text audit, expose complete review packets, and record decisions."""

import argparse
from collections import defaultdict
import os
from pathlib import Path

import replay_ordinary as replay
import save_continuation as save
import validate_text as validate
from frostpunk_subtitles import TRACKS
from prepare_cs_semantic_baseline import pack
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import ids_hash

LOCALE = save.LOCALE
CHECKPOINT = replay.CHECKPOINT
REGRESSIONS = save.ROOT / 'localization/locales/ru/audit/regressions-20261101-v3/catalog.json'
MANUAL = Path.home() / '.codex/instructions/game-localization-audit-workflow.md'


def reference(path):
    return {'path': os.path.relpath(path, LOCALE), 'sha256': save.sha(path)}


def pinned(ref):
    return validate.pin(LOCALE / ref['path'], ref['sha256'])


def next_packet(audit, packets):
    offset = len(audit['receipts'])
    if offset == len(packets):
        return None
    return {'phase': 'semantic-audit', 'unit': 'complete semantic review packet',
            **packets[offset]}


def freeze(output, checkpoint):
    assert checkpoint['verification']['editableLangPending'] == 0
    assert checkpoint['verification']['editableLangVerified'] == 22671
    output.mkdir()
    verification = checkpoint['verification']
    for name in ('validate_text.py', 'replay_ordinary.py'):
        key = 'verifierSha256' if name == 'validate_text.py' else 'incrementalVerifierSha256'
        validate.pin(LOCALE / name, verification[key])
    source_binary, target_binary, rebuilt = replay.full_replay(
        output / 'draft-replay', checkpoint['authoredInputs'])
    assert rebuilt == pinned(verification)
    report = validate.load(rebuilt)
    assert report['authoredInputs'] == checkpoint['authoredInputs']
    assert report['wholeValueLocksVerified'] == 804
    assert sum(report['cueCounts'].values()) == 59
    assert report['partialLangRoundTripSha256'] == validate.sha(target_binary)
    assert report['sourceLangSha256'] == validate.sha(source_binary)
    inventory = [validate.load(line) for line in validate.pin(
        validate.SOURCE / 'english-occurrences.jsonl',
        report['sourceInventorySha256']).splitlines()]
    registry = validate.load(validate.pin(
        validate.SOURCE / 'special-scenes.json', report['specialRegistrySha256']))
    case_membership = defaultdict(list)
    for case in registry['cases']:
        for identity in case['sourceIds']:
            case_membership[identity].append(case['id'])

    source = validate.parse_lang(source_binary)
    target = validate.parse_lang(target_binary)
    locks = {r['id'] for r in inventory if r['role'] == 'preserve-exactly'}
    assert len(inventory) == len(source) == len(target) == 23475
    assert report['editableLangIds'] == [r['id'] for r in inventory if r['id'] not in locks]
    rows = []
    for original, translated, row in zip(source, target, inventory):
        assert original['ordinal'] == translated['ordinal'] == row['ordinal']
        assert original['key'] == translated['key'] == row['key']
        assert original['value'] == row['value']
        identity = row['id']
        rows.append(dict(id=identity, key=row['key'], role=row['role'],
                         source=row['value'], target=translated['value'],
                         cases=case_membership[identity]))

    native_decision = validate.SOURCE / 'review/native-source-dispositions-20261101/current-decision.json'
    record = save.read(native_decision)
    ledger_ref = {'path': os.path.relpath(save.ROOT / record['ledger'], LOCALE),
                  'sha256': record['ledgerSha256']}
    native_source = {row['id']: row for row in validate.load(pinned(ledger_ref))['rows']
                     if row['category'] == 'confirmed-display-with-authored-adaptation'}
    wording = validate.load(validate.pin(LOCALE / 'special-text.json',
                                         report['authoredInputs']['special-text.json']))['native']
    assert len(wording) == 4 and list(wording) == report['authoredNativeIds']
    assert wording.keys() == native_source.keys()
    for identity, value in wording.items():
        rows.append(dict(id=identity, key=None, role='native-display',
                         source=native_source[identity]['value'], target=value, cases=[]))
    ordered = [row['id'] for row in rows]
    assert len(ordered) == len(set(ordered)) == 23479

    catalog = save.read(REGRESSIONS)
    assert len(catalog['sourceIds']) == catalog['count']
    assert ids_hash(catalog['sourceIds']) == catalog['idsSha256']
    baseline_mandatory = set().union(*(set(row['sourceIds']) for row in catalog['components']))
    assert baseline_mandatory == set(catalog['sourceIds'])
    source_equal = set(report['editableLangIds']) - set(report['changedLangIds'])
    mandatory = baseline_mandatory | source_equal | wording.keys()
    assert mandatory <= set(ordered)

    graph_path = validate.SOURCE / 'cinematic-structure.json'
    graph = validate.load(validate.pin(
        graph_path, checkpoint['additionalPins']['../../source/cinematic-structure.json']))
    cinemas = save.cinematic_scopes(graph)
    dedicated = {f'english.lang:{index}' for index in TRACKS} | {'english.lang:330'} | wording.keys()
    groups = defaultdict(list)
    for row in rows:
        identity = row['id']
        if identity in dedicated:
            group = identity
        elif identity in cinemas:
            group = cinemas[identity]
        else:
            group = parent(row['key'], identity)
        groups[group].append(row)

    packets, seen = [], []
    for number, batch in enumerate(pack(groups, dedicated), 1):
        path = output / f'packet-{number:03d}.jsonl'
        replay.retain_bytes(path, json_lines(batch))
        ids = [row['id'] for row in batch]
        seen.extend(ids)
        packets.append(dict(number=number, **reference(path), stableIds=ids,
                            mandatoryIds=[identity for identity in ids if identity in mandatory]))
    assert len(seen) == len(ordered) and set(seen) == set(ordered)
    payloads = {
        'packet-index.json': validate.encode(packets),
        'paired-corpus.jsonl': json_lines(rows),
        'target.lang': target_binary,
        'native-target.json': validate.encode(wording),
        'editable-coverage.json': validate.encode(report['editableLangIds']),
        'mandatory-regressions.json': validate.encode(
            {'sourceCatalog': reference(REGRESSIONS),
             'localeSourceEqualIds': [i for i in ordered if i in source_equal],
             'ids': [i for i in ordered if i in mandatory]}),
    }
    for name, data in payloads.items():
        replay.retain_bytes(output / name, data)
    manifest = {'schemaVersion': 1, 'locale': 'bg', 'sourceLocale': 'en',
                'contentVersion': '1.6.1', 'platform': 'GOG macOS x86_64',
                'model': checkpoint['model'], 'units': len(ordered),
                'canonicalIdsSha256': ids_hash(ordered), 'packets': len(packets),
                'pins': checkpoint['pins'], 'additionalPins': checkpoint['additionalPins'],
                'authoredInputs': checkpoint['authoredInputs'],
                'verification': verification, 'workflow': reference(MANUAL),
                'nativeSourceLedger': ledger_ref, 'adapter': reference(Path(__file__).resolve()),
                'specialSceneDecisions': checkpoint['specialSceneDecisions'],
                'priorAcceptedRelease': None, 'scope': 'Logical text only',
                'outputs': {name: reference(output / name) for name in payloads}}
    path = output / 'manifest.json'
    replay.retain_bytes(path, validate.encode(manifest))
    audit = {'status': 'in-progress', 'baseline': reference(path),
             'completedPackets': 0, 'reviewedIds': 0, 'receipts': []}
    checkpoint.update(semanticAudit=audit, nextPacket=next_packet(audit, packets))
    save.write_checkpoint(checkpoint, CHECKPOINT)
    print(f'Frozen {len(ordered)} units in {len(packets)} complete audit packets.')


def record(checkpoint, packet, rows, findings_path):
    audit = checkpoint['semanticAudit']
    finding_doc = save.read(findings_path)
    note = finding_doc['editorialCheck']
    findings = finding_doc['findings']
    assert note.strip() and isinstance(findings, list)
    assert finding_doc['reviewedIds'] == packet['stableIds']
    by_id = {row['id']: row for row in rows}
    assert len({r['id'] for r in findings}) == len(findings)
    for finding in findings:
        row = by_id[finding['id']]
        assert finding['reason'].strip() and finding['replacement'] != row['target']
        assert finding['previous'] == row['target']
        assert row['role'] != 'preserve-exactly'

    receipt = {'baseline': audit['baseline'], 'packet': packet,
               'session': os.environ['CODEX_SESSION_ID'],
               'findings': findings, 'editorialCheck': note}
    evidence = validate.encode(receipt)
    folder = LOCALE / 'semantic-receipts'
    folder.mkdir(exist_ok=True)
    path = folder / f"packet-{packet['number']:03d}-{validate.sha(evidence)}.json"
    replay.retain_bytes(path, evidence)
    audit['receipts'].append(reference(path))
    audit['completedPackets'] += 1
    audit['reviewedIds'] += len(rows)


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--freeze', type=Path)
    actions.add_argument('--read', action='store_true')
    actions.add_argument('--record', type=Path)
    args = parser.parse_args()
    checkpoint = save.read(CHECKPOINT)
    assert checkpoint['phase'] == 'semantic-audit'
    audit = checkpoint['semanticAudit']
    if args.freeze:
        assert isinstance(audit, str)
        freeze(args.freeze.resolve(), checkpoint)
        return
    manifest = validate.load(pinned(audit['baseline']))
    pinned(manifest['adapter'])
    packets = validate.load(pinned(manifest['outputs']['packet-index.json']))
    packet = next_packet(audit, packets)
    assert packet == checkpoint['nextPacket'] and packet is not None
    rows = [validate.load(line) for line in pinned(packet).splitlines()]
    assert [row['id'] for row in rows] == packet['stableIds']
    if args.read:
        for row in rows:
            key = (row['key'] or '').encode('utf-8', 'backslashreplace').decode()
            print(row['id'], key, ','.join(row['cases']))
            print('EN', repr(row['source']))
            print('BG', repr(row['target']))
        return
    record(checkpoint, packet, rows, args.record)
    checkpoint['nextPacket'] = next_packet(audit, packets)
    if checkpoint['nextPacket'] is None:
        assert audit['reviewedIds'] == manifest['units']
        checkpoint['phase'] = 'semantic-correction-adjudication'
        audit['status'] = 'full-read-complete'
    save.write_checkpoint(checkpoint, CHECKPOINT)
    print(f"Recorded packet {packet['number']}. Reviewed {audit['reviewedIds']} units.")


if __name__ == '__main__':
    main()
