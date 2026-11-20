#!/usr/bin/env python3
"""Split the pinned Ukrainian independent closure into complete-parent packets."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import ids_hash
from verify_vi_independent_review import scope_output

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
ROWS_PER_PACKET = 64
CHARS_PER_PACKET = 14000


def group_packets(groups, members, review):
    accumulated = []
    size = characters = 0
    for group, ids in groups.items():
        rows = members[group]
        count = sum(len(row[3]) + len(row[4]) for row in rows)
        if accumulated and (size + len(rows) > ROWS_PER_PACKET or characters + count > CHARS_PER_PACKET):
            yield accumulated
            accumulated = []
            size = characters = 0
        accumulated.append((group, ids))
        assert all(row[0] in review for row in rows if row[0] in ids)
        size += len(rows)
        characters += count
    if accumulated:
        yield accumulated


def main():
    if not __debug__:
        raise RuntimeError('Review packet generation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and output != ROOT / 'dist' and not output.exists()
    draft = load(CHECKPOINT.read_bytes())['locales']['uk']['draft']
    scope_ref = draft['semanticAudit']['dependencyClosure']['manifest']
    scope = load(pinned(scope_ref))
    assert scope['cycle'] >= 1 and scope['locale'] == 'uk'
    mandatory_ids = load(scope_output(scope_ref, scope, 'mandatory-regressions.json'))['ids']
    rows = [load(line) for line in scope_output(scope_ref, scope, 'review-rows.jsonl').splitlines()]
    closure_rows = {r['id']: r for r in rows}
    assert len(closure_rows) == len(rows) == scope['units']['closure']
    assert ids_hash(list(closure_rows)) == scope['closureIdsSha256']
    assert len(set(mandatory_ids)) == len(mandatory_ids) == scope['units']['mandatoryRegressions']
    assert set(mandatory_ids) <= closure_rows.keys()
    if scope['cycle'] == 1:
        review = closure_rows
    else:
        ids = scope_output(scope_ref, scope, 'review-ids.txt').decode().splitlines()
        assert len(ids) == len(set(ids)) == scope['units']['reviewDelta']
        assert ids_hash(ids) == scope['reviewIdsSha256']
        review = {i: closure_rows[i] for i in ids}
    mandatory = set(mandatory_ids) & review.keys()
    baseline = load(pinned(scope['baseline']))
    source = parse_lang(pinned(baseline['source']))
    target = parse_lang(pinned(scope['target']))
    assert len(source) == len(target) == 23475
    groups = defaultdict(list)
    for row in review.values():
        groups[parent(row.get('key'), row['id'])].append(row['id'])
    members = defaultdict(list)
    for original, translated in zip(source, target):
        key, ordinal = original['key'], original['ordinal']
        assert (key, ordinal) == (translated['key'], translated['ordinal'])
        identity = f'english.lang:{ordinal}'
        group = parent(key, identity)
        if group in groups:
            label = key.removeprefix(group + '/') if key != group else key.rsplit('/', 1)[-1]
            members[group].append((identity, key, label, original['value'], translated['value']))
    for row in review.values():
        if row['ordinal'] is None:
            identity = row['id']
            members[identity] = [(identity, '', row['consumerContext'], row['source'], row['target'])]

    packet_index = []
    files = {}
    seen = set()
    for number, packet in enumerate(group_packets(groups, members, review), 1):
        ids = [identity for _, scoped in packet for identity in scoped]
        assert not seen.intersection(ids)
        seen.update(ids)
        lines = []
        for group, scoped in packet:
            lines += ['', json.dumps(group, ensure_ascii=False)]
            assert set(scoped) <= {item[0] for item in members[group]}
            for identity, key, label, english, ukrainian in members[group]:
                required = identity in scoped
                if required:
                    row = review[identity]
                    assert (row.get('key', ''), row['source'], row['target']) == (key, english, ukrainian)
                tag = 'M' if identity in mandatory and required else 'R' if required else 'C'
                lines.append('\t'.join((tag, identity, label, json.dumps(english, ensure_ascii=False),
                                        json.dumps(ukrainian, ensure_ascii=False))))
        content = ('\n'.join(lines).lstrip() + '\n').encode('utf-8', errors='backslashreplace')
        name = f'packet-{number:03d}.tsv'
        files[name] = content
        packet_index.append({'id': number, 'path': name, 'sha256': sha(content), 'reviewIds': ids,
                             'mandatoryIds': [i for i in ids if i in mandatory],
                             'reviewedTargetHashes': {i: review[i]['targetUtf16Sha256'] for i in ids}})
    assert seen == review.keys()
    assignments = []
    for packet in packet_index:
        if not assignments:
            assignments.append({'packets': [], 'units': 0, 'mandatory': 0})
        group = assignments[-1]
        group['packets'].append(packet['id'])
        group['units'] += len(packet['reviewIds'])
        group['mandatory'] += len(packet['mandatoryIds'])
    assert len(assignments) == 1 and assignments[0]['units'] == len(review)
    assert sum(r['mandatory'] for r in assignments) == len(mandatory)
    manifest = {'schemaVersion': 1, 'locale': 'uk', 'cycle': scope['cycle'],
                'closure': scope_ref, 'target': scope['target'],
                'native': scope['native'], 'fontCoverage': draft['corpusFonts'], 'packets': packet_index,
                'assignments': assignments, 'contextOnlyRowsCredited': False}
    output.mkdir()
    for name, data in files.items():
        with (output / name).open('xb') as stream:
            stream.write(data)
    with (output / 'manifest.json').open('xb') as stream:
        stream.write(encode(manifest))
    print(f'{len(packet_index)} packets over {len(review)} exact IDs', [
        (row['packets'][0], row['packets'][-1], row['units'], row['mandatory']) for row in assignments])


if __name__ == '__main__':
    main()
