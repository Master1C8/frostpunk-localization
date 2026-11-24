#!/usr/bin/env python3
"""Partition the pinned Hindi closure into complete-context review packets."""

import argparse
from collections import defaultdict
from pathlib import Path

from build_es419_draft import encode, load, sha
from frostpunk_subtitles import TRACKS
from prepare_es419_review_bundle import json_lines
from prepare_hi_editorial_closure import parent
from record_hi_semantic_adjudication import reference
from ru_editorial_review_sets import ids_hash
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


def pack(rows, dedicated):
    groups = defaultdict(list)
    for row in rows:
        identity = row['id']
        groups[identity if identity in dedicated else parent(row)].append(row)

    current, characters = [], 0
    for group, members in groups.items():
        size = sum(len(row['source']) + len(row['target']) for row in members)
        if current and (group in dedicated or len(current) + len(members) > 64
                        or characters + size > 16000):
            yield current
            current, characters = [], 0
        if group in dedicated:
            assert len(members) == 1
            yield members
        else:
            current.extend(members)
            characters += size
    if current:
        yield current


def prepare(output, state=None):
    lane = state if state is not None else load(CHECKPOINT.read_bytes())['locales']['hi']['editorial']
    current = lane['dependencyClosure']
    closure_ref = current['manifest']
    manifest_raw = read_pinned(closure_ref)
    assert manifest_raw == read_pinned(current['rebuildManifest'])
    manifest = load(manifest_raw)
    assert manifest['locale'] == 'hi' and manifest['cycle'] == current['cycle']
    application = lane['correctionApplication']
    assert manifest['correctedLANG'] == application['correctedLANG']
    read_pinned(manifest['correctedLANG'])

    def payload(name):
        path = Path(closure_ref['path']).with_name(name)
        return read_pinned({'path': path, 'sha256': manifest['outputs'][name]})

    closure = load(payload('closure.json'))
    ids = payload('closure-ids.txt').decode().splitlines()
    changed = payload('changed-ids.txt').decode().splitlines()
    rows = [load(line) for line in payload('review-rows.jsonl').splitlines()]
    mandatory = set(load(payload('mandatory-regressions.json'))['ids'])
    assert ids == closure['closureIds'] == [row['id'] for row in rows]
    assert len(ids) == len(set(ids)) == manifest['closureUnits']
    assert ids_hash(ids) == closure['closureIdsSha256'] == manifest['closureIdsSha256']
    assert changed == closure['changedIds']
    assert ids_hash(changed) == manifest['changedIdsSha256']
    assert len(mandatory) == manifest['mandatoryRegressionUnits'] and mandatory <= set(ids)
    dedicated = {'english.lang:330', *(f'english.lang:{ordinal}' for ordinal in TRACKS)}
    dedicated.update(row['id'] for row in rows if row['ordinal'] is None)
    assert dedicated <= set(ids)
    files = {}
    index = []
    for number, members in enumerate(pack(rows, dedicated), 1):
        name = f'packet-{number:03}.jsonl'
        raw = json_lines(members)
        packet_ids = [row['id'] for row in members]
        files[name] = raw
        index.append({
            'number': number, 'path': name, 'sha256': sha(raw), 'ids': packet_ids,
            'mandatoryIds': [identity for identity in packet_ids if identity in mandatory],
        })
    seen = [identity for packet in index for identity in packet['ids']]
    assert len(seen) == len(set(seen)) == len(ids) and set(seen) == set(ids)
    assert dedicated <= {packet['ids'][0] for packet in index if len(packet['ids']) == 1}
    files['packet-index.json'] = encode(index)
    report = {
        'schemaVersion': 1, 'locale': 'hi', 'cycle': manifest['cycle'],
        'closureManifest': closure_ref, 'correctedLANG': manifest['correctedLANG'],
        'closureIdsSha256': manifest['closureIdsSha256'], 'units': len(ids),
        'mandatoryRegressionUnits': len(mandatory), 'packets': len(index),
        'packetizer': reference(Path(__file__).resolve()),
        'packetIndexSha256': sha(files['packet-index.json']),
        'status': 'Prepared for independent review. Reviewer authorization is separate.',
    }
    output.mkdir()
    for name, raw in files.items():
        with (output / name).open('xb') as file:
            file.write(raw)
    with (output / 'manifest.json').open('xb') as file:
        file.write(encode(report))
    return report


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi packetizer with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist.')
    report = prepare(output)
    print(f'{report["units"]} units in {report["packets"]} independent review packets')


if __name__ == '__main__':
    main()
