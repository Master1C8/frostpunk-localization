#!/usr/bin/env python3
"""Bind independently authored Hungarian review notes to exact packet bytes."""

import argparse
from pathlib import Path
import re
import subprocess
import sys

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_subtitles import TRACKS
from ru_editorial_review_sets import ids_hash
from verify_ar_independent_review import manifest_output
from verify_cs_independent_review import preflight
from verify_cs_semantic_adjudication import pinned


def reference(path):
    path = path.resolve()
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def receipt(dossier, manifest, packet, observation, findings, structured):
    assert observation.strip()
    rows = [load(line) for line in manifest_output(dossier, manifest, packet['path']).splitlines()]
    ids = [row['id'] for row in rows]
    assert ids == packet['ids']
    worksheet = None
    if len(rows) == 1:
        row = rows[0]
        if row.get('key') == 'CREDITS':
            worksheet = 'editable-credit-headings.jsonl'
        elif row['ordinal'] in TRACKS:
            worksheet = 'timed-subtitle-cues.json'
    assert structured == worksheet, 'Declare review of the structured worksheet when this packet owns it'
    target_hashes = {row['id']: row['targetUtf16Sha256'] for row in rows}
    assert len({item['id'] for item in findings}) == len(findings)
    for item in findings:
        assert item['id'] in target_hashes
        assert item['reason'].strip()
        assert isinstance(item['suggestedTarget'], str) and item['suggestedTarget'].strip()
        assert isinstance(item['dependencyIds'], list) and all(isinstance(i, str) for i in item['dependencyIds'])
        row, = (row for row in rows if row['id'] == item['id'])
        assert item['suggestedTarget'] != row['target']
    return {
        'packet': packet['id'], 'packetInputSha256': packet['sha256'],
        'reviewedIds': ids, 'mandatoryRegressionIds': packet['mandatoryIds'],
        'reviewedSourceHashes': {row['id']: row['sourceUtf16Sha256'] for row in rows},
        'reviewedTargetHashes': target_hashes, 'observation': observation, 'findings': findings,
        'reviewedWorksheet': ({'path': worksheet, 'sha256': manifest['outputs'][worksheet]['sha256']}
                              if worksheet else None),
    }


def read_notes(dossier, manifest, references):
    next_packet = 1
    notes = []
    for ref in references:
        path = Path(ref['path'])
        group = load(pinned(ref))
        assert group['closureManifest'] == dossier
        assert group['reviewedTarget'] == manifest['target']
        assert group['firstPacket'] == next_packet and path.stem == f'review-{next_packet:03d}'
        for prior in group['packets']:
            assert prior['packet'] == next_packet
            notes.append(prior)
            next_packet += 1
    return notes


def historical_reader(commit):
    assert re.fullmatch(r'[0-9a-f]{40}', commit)

    def read(ref):
        path = (ROOT / ref['path']).resolve()
        if not path.is_relative_to(ROOT) or path.is_relative_to(ROOT / 'dist'):
            return pinned(ref)
        if path.is_file():
            data = path.read_bytes()
            if sha(data) == ref['sha256']:
                return data
        relative = path.relative_to(ROOT)
        data = subprocess.check_output(['git', 'show', f'{commit}:{relative}'], cwd=ROOT)
        assert sha(data) == ref['sha256'], relative
        return data

    return read


def verify_review(dossier, references):
    manifest = load(pinned(dossier))
    _, packets, values = preflight(dossier, 'hu', historical_reader(manifest['headAtPreparation']))
    notes = read_notes(dossier, manifest, references)
    closure = load(manifest_output(dossier, manifest, 'closure.json'))
    for group in closure['components'].values():
        assert len(group['ids']) == len(set(group['ids'])) == group['count']
        assert ids_hash(group['ids']) == group['idsSha256']
    assert len(notes) == len(packets), 'Independent review is incomplete'
    for packet, note in zip(packets, notes):
        sheet = note['reviewedWorksheet']
        assert note == receipt(dossier, manifest, packet, note['observation'], note['findings'],
                               sheet['path'] if sheet else None)
        for item in note['findings']:
            assert set(item['dependencyIds']) <= values.keys()
    reviewed = {i for note in notes for i in note['reviewedIds']}
    regressions = {i for note in notes for i in note['mandatoryRegressionIds']}
    assert len(reviewed) == manifest['closureUnits'] and len(regressions) == manifest['mandatoryRegressionUnits']
    return {
        'closureManifest': dossier,
        'reviewedTarget': manifest['target'],
        'reviewedUnits': len(reviewed),
        'mandatoryRegressionsReviewed': len(regressions),
        'findings': [item for note in notes for item in note['findings']],
        'reviewReceipts': references,
    }


def main():
    if not __debug__:
        raise RuntimeError('Independent review binding requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    dossier = reference(args.manifest)
    assert dossier['sha256'] == args.manifest_sha256
    manifest = load(pinned(dossier))
    assert manifest['locale'] == 'hu'
    assert manifest['model'] == {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium'}
    packets = load(manifest_output(dossier, manifest, 'packet-index.json'))
    folder = args.directory.resolve()
    assert (ROOT / 'dist') in folder.parents and folder != args.manifest.resolve().parent
    references = [reference(path) for path in sorted(folder.glob('review-*.json'))]
    if args.verify:
        report = verify_review(dossier, references)
        with (folder / 'verification.json').open('xb') as stream:
            stream.write(encode(report))
        print(f"Verified {report['reviewedUnits']} reviewed units and {len(report['findings'])} findings.")
        return

    next_packet = len(read_notes(dossier, manifest, references)) + 1

    new = load(sys.stdin.buffer.read())
    assert new and [item['packet'] for item in new] == list(range(next_packet, next_packet + len(new)))
    assert next_packet + len(new) - 1 <= len(packets)
    bound = [
        receipt(dossier, manifest, packets[item['packet'] - 1], item['observation'], item['findings'],
                item.get('structured'))
        for item in new
    ]
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f'review-{next_packet:03d}.json').open('xb') as stream:
        stream.write(encode({
            'closureManifest': dossier, 'reviewedTarget': manifest['target'],
            'firstPacket': next_packet, 'packets': bound,
        }))
    print(f'Recorded through packet {next_packet + len(new) - 1} of {len(packets)}.')


if __name__ == '__main__':
    main()
