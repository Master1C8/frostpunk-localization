#!/usr/bin/env python3
"""Bind a coordinator's Romanian semantic findings to unchanged packet bytes."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from build_es419_draft import ROOT, encode, load, sha
from read_vi_editorial_packet import parent

LOCALE = ROOT / 'localization/locales/ro'
CINEMATIC_ORDER = ROOT / 'localization/locales/ru/special-cases/contracts-20261101/cinematic-review-order.json'
CINEMATIC_ORDER_SHA = 'b568fec2a7601ee8adf0a04e6199601f5d5159cd0384d21e09f9c17efc0e4bf9'
CINEMATIC_GRAPH = ROOT / 'localization/source/cinematic-structure.json'
FINDING_FIELDS = {'id', 'objectiveReason', 'correction'}


def read_packet(baseline, number, manifest, index):
    entry = index[number - 1]
    name = f'packet-{number:03d}.jsonl'
    assert (entry['id'], entry['path']) == (number, name)
    raw = (baseline / name).read_bytes()
    assert len(raw) == manifest['outputs'][name]['bytes']
    assert sha(raw) == entry['sha256'] == manifest['outputs'][name]['sha256']
    rows = [load(line) for line in raw.splitlines()]
    assert [row['id'] for row in rows] == entry['ids']
    return entry, rows


def show_pair(row, detail):
    print(row['id'], detail.encode('utf-8', 'backslashreplace').decode())
    print(row['source'].replace('\n', r'\n'))
    print('→', row['target'].replace('\n', r'\n'))


def cinematic_entries(baseline, manifest, selected):
    raw = CINEMATIC_ORDER.read_bytes()
    assert sha(raw) == CINEMATIC_ORDER_SHA
    order = load(raw)
    assert order['graphSha256'] == sha(CINEMATIC_GRAPH.read_bytes())
    corpus = (baseline / 'paired-corpus.jsonl').read_bytes()
    assert sha(corpus) == manifest['outputs']['paired-corpus.jsonl']['sha256']
    by_id = {row['id']: row for row in map(load, corpus.splitlines())}
    entries = defaultdict(list)
    for item in order['parts']:
        entries[item['basket'], item['entry']].append(item)

    displayed = set()
    for (basket, entry), parts in entries.items():
        ids = {line['id'] for part in parts for line in part['lines'] if line['id']}
        if selected.isdisjoint(ids):
            continue
        print(f'{basket} / {entry}')
        for part in parts:
            print(f"Part {part['partIndex']} at offset {part['sourceStart']}"
                  + (' (conditionally selected)' if part['conditions'] else ''))
            for line in part['lines']:
                identity = line['id']
                if identity is None:
                    print(f"Unbound line {line['index']}")
                    continue
                scope = 'review' if identity in selected else 'context only'
                if line['conditions']:
                    scope += ' / conditional'
                show_pair(by_id[identity], scope)
                displayed.add(identity)
    return displayed


def checkpoint_progress(baseline, manifest_raw, manifest, index):
    checkpoint = ROOT / 'localization/CHECKPOINT.json'
    original = checkpoint.read_bytes()
    before = load(original)
    previous = before['locales']['ro']
    manifest_sha = sha(manifest_raw)
    assert previous['semanticAuditBaseline'] == {
        'path': str((baseline / 'manifest.json').relative_to(ROOT)), 'sha256': manifest_sha}
    paths = sorted((LOCALE / 'audit').glob('semantic-*.json'))
    assert previous['semanticAuditProgress']['packetsCompleted'] <= len(paths) <= len(index)
    reviewed, regressions, ledger = set(), set(), []
    findings = 0
    for entry, path in zip(index, paths):
        number = entry['id']
        assert path.name == f'semantic-{number:03d}.json'
        read_packet(baseline, number, manifest, index)
        raw = path.read_bytes()
        record = load(raw)
        assert record['reviewerRole'] == 'coordinator' and record['model'] == manifest['model']
        assert record['baselineSha256'] == manifest_sha
        assert (record['packet'], record['packetSha256'], record['reviewedIds'], record['mandatoryIds']) == (
            number, entry['sha256'], entry['ids'], entry['mandatoryIds'])
        assert reviewed.isdisjoint(record['reviewedIds'])
        reviewed.update(record['reviewedIds'])
        regressions.update(record['mandatoryIds'])
        findings += len(record['findings'])
        ledger.append(f'{sha(raw)}  {path.relative_to(ROOT)}\n')
    if len(paths) == len(index):
        assert len(reviewed) == manifest['records'] and len(regressions) == manifest['regressionUnits']
    evidence = ''.join(ledger).encode('ascii')
    ledger_path = ROOT / 'dist' / f'ro-audit-checkpoint-{len(paths):03d}.sha256'
    if ledger_path.exists():
        assert ledger_path.read_bytes() == evidence
    else:
        with ledger_path.open('xb') as out:
            out.write(evidence)
    updates = {**previous['semanticAuditProgress'], 'packetsCompleted': len(paths),
               'nextPacket': len(paths) + 1 if len(paths) < len(index) else None,
               'findings': findings, 'mandatoryRegressionUnitsReviewed': len(regressions),
               'receipts': {'path': str(ledger_path.relative_to(ROOT)), 'sha256': sha(evidence)}}
    current = {**previous, 'semanticAuditReviewedUnits': len(reviewed), 'semanticAuditProgress': updates}

    def locale_bytes(entry):
        return ('    "ro": ' + json.dumps(entry, ensure_ascii=False, indent=2).replace('\n', '\n    ')).encode()

    old, new = locale_bytes(previous), locale_bytes(current)
    assert original.count(old) == 1
    updated = original.replace(old, new, 1)
    assert updated.replace(new, old, 1) == original
    before['locales']['ro'] = current
    assert load(updated) == before
    temporary = checkpoint.with_name('.CHECKPOINT.ro.audit.pending')
    with temporary.open('xb') as out:
        out.write(updated)
    if checkpoint.read_bytes() != original:
        temporary.unlink()
        raise RuntimeError('Concurrent checkpoint change. Recheck the existing receipts and retry.')
    temporary.replace(checkpoint)
    print(f'{len(paths)}/{len(index)} packets, {len(reviewed)} units, {findings} findings.')


def main():
    if not __debug__:
        raise RuntimeError('Packet verification requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('packets', type=int, nargs='*')
    parser.add_argument('--read', action='store_true')
    parser.add_argument('--checkpoint', action='store_true', help='Verify contiguous coordinator receipts and update Romanian progress')
    parser.add_argument('--cinematic', action='store_true', help='Show serialized basket entries with complete part context')
    args = parser.parse_args()
    baseline = args.baseline.resolve(strict=True)
    assert baseline.is_relative_to(ROOT / 'dist')
    manifest_raw = (baseline / 'manifest.json').read_bytes()
    manifest = load(manifest_raw)
    assert manifest['locale'] == 'ro' and manifest['semanticCoverageCredited'] == 0
    index_raw = (baseline / 'packet-index.json').read_bytes()
    assert sha(index_raw) == manifest['outputs']['packet-index.json']['sha256']
    index = load(index_raw)
    assert len(index) == manifest['packets']
    if args.checkpoint:
        if args.packets or args.read or args.cinematic:
            parser.error('--checkpoint operates on the saved receipts')
        checkpoint_progress(baseline, manifest_raw, manifest, index)
        return
    if not args.packets:
        parser.error('Select one or more packet numbers')
    assert len(set(args.packets)) == len(args.packets)
    assert all(1 <= number <= len(index) for number in args.packets)
    selected = [read_packet(baseline, number, manifest, index) for number in args.packets]
    if args.read:
        for entry, rows in selected:
            print(f"Packet {entry['id']:03}")
            displayed = cinematic_entries(baseline, manifest, set(entry['ids'])) if args.cinematic else set()
            active_group = None
            for row in rows:
                if row['id'] in displayed:
                    continue
                key = row.get('key')
                if key is None:
                    detail = row.get('consumerContext', '')
                else:
                    group = parent(key, row['id'])
                    if active_group != group:
                        print(group.encode('utf-8', 'backslashreplace').decode())
                        active_group = group
                    detail = key.removeprefix(group).lstrip('/')
                show_pair(row, detail)
        return

    findings = load(sys.stdin.buffer.read())
    reviewed = {row['id'] for _, rows in selected for row in rows}
    assert all(set(finding) == FINDING_FIELDS and finding['id'] in reviewed
               and finding['objectiveReason'].strip() and finding['correction']
               for finding in findings)
    assert len({item['id'] for item in findings}) == len(findings)
    directory = LOCALE / 'audit'
    outputs = {}
    for entry, rows in selected:
        ids = set(entry['ids'])
        result = {
            'schemaVersion': 1,
            'locale': 'ro',
            'reviewerRole': 'coordinator',
            'model': manifest['model'],
            'baselineSha256': sha(manifest_raw),
            'packet': entry['id'],
            'packetSha256': entry['sha256'],
            'reviewedIds': entry['ids'],
            'mandatoryIds': entry['mandatoryIds'],
            'findings': [item for item in findings if item['id'] in ids],
        }
        if any(row['ordinal'] in range(22046, 22050) for row in rows):
            from frostpunk_subtitles import cues
            result['timedCueCountRead'] = sum(len(cues(row['target'])) for row in rows)
        path = directory / f"semantic-{entry['id']:03d}.json"
        assert not path.exists(), path
        outputs[path] = encode(result)
    directory.mkdir(exist_ok=True)
    for path, raw in outputs.items():
        with path.open('xb') as stream:
            stream.write(raw)
    print(f'Recorded {len(selected)} packet receipts, {len(reviewed)} units and {len(findings)} findings.')


if __name__ == '__main__':
    main()
