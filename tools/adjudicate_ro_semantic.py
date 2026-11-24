#!/usr/bin/env python3
"""Compile the coordinator's Romanian editorial decisions into authored wording."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from record_ro_semantic_packet import LOCALE, read_packet
from ru_editorial_review_sets import ids_hash


def compile_corrections(state):
    reference = state['semanticAuditBaseline']
    manifest_path = ROOT / reference['path']
    manifest_raw = manifest_path.read_bytes()
    assert sha(manifest_raw) == reference['sha256']
    manifest = load(manifest_raw)
    folder = manifest_path.parent
    index_raw = (folder / 'packet-index.json').read_bytes()
    assert sha(index_raw) == manifest['outputs']['packet-index.json']['sha256']
    index = load(index_raw)
    assert len(index) == manifest['packets'] == 402
    progress = state['semanticAuditProgress']
    ledger_ref = progress['receipts']
    ledger_raw = (ROOT / ledger_ref['path']).read_bytes()
    assert sha(ledger_raw) == ledger_ref['sha256']
    ledger = ledger_raw.decode('ascii').splitlines()
    assert len(ledger) == progress['packetsCompleted'] == len(index)
    findings = {}
    rows = {}
    reviewed = {}
    mandatory = set()
    for entry, line in zip(index, ledger):
        number = entry['id']
        expected_path = str((LOCALE / 'audit' / f'semantic-{number:03}.json').relative_to(ROOT))
        checksum, path = line.split('  ', 1)
        assert path == expected_path
        raw = (ROOT / path).read_bytes()
        assert sha(raw) == checksum
        receipt = load(raw)
        assert (receipt['locale'], receipt['reviewerRole'], receipt['model'],
                receipt['baselineSha256'], receipt['packet'], receipt['packetSha256']) == (
                    'ro', 'coordinator', manifest['model'], reference['sha256'], number, entry['sha256'])
        assert receipt['reviewedIds'] == entry['ids'] and receipt['mandatoryIds'] == entry['mandatoryIds']
        assert set(receipt['reviewedIds']).isdisjoint(rows)
        reviewed.update(dict.fromkeys(receipt['reviewedIds'], (path, checksum)))
        _, pairs = read_packet(folder, number, manifest, index)
        rows.update((row['id'], row) for row in pairs)
        mandatory.update(receipt['mandatoryIds'])
        for finding in receipt['findings']:
            identity = finding['id']
            assert identity in entry['ids'] and identity not in findings
            assert finding['objectiveReason'].strip()
            findings[identity] = finding['correction']
    assert len(rows) == manifest['records'] == state['semanticAuditReviewedUnits'] == 23479
    assert len(mandatory) == manifest['regressionUnits'] == 4386
    assert len(findings) == progress['findings']

    notes = {}
    note_refs = []
    for path in sorted((LOCALE / 'audit').glob('adjudication-note-*.json')):
        raw = path.read_bytes()
        note = load(raw)
        identity = note['id']
        assert note['baselineSha256'] == reference['sha256']
        assert note['decision'].strip() and identity not in notes
        assert path.stem == 'adjudication-note-' + identity.removeprefix('english.lang:')
        assert reviewed[identity] == (note['receipt']['path'], note['receipt']['sha256'])
        notes[identity] = note['correction']
        note_refs.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw)})

    corpus_raw = (folder / 'paired-corpus.jsonl').read_bytes()
    assert sha(corpus_raw) == manifest['outputs']['paired-corpus.jsonl']['sha256']
    corpus = list(map(load, corpus_raw.splitlines()))
    order = [row['id'] for row in corpus]
    assert len(order) == len(rows) and ids_hash(order) == manifest['canonicalIdsSha256']
    assert all(rows[row['id']] == row for row in corpus)
    edits = {}
    retained = []
    for row in corpus:
        identity = row['id']
        if identity not in findings and identity not in notes:
            continue
        wording = notes.get(identity, findings.get(identity))
        if wording == row['target']:
            retained.append(identity)
            continue
        assert row['ordinal'] is not None and row['role'] != 'preserve-exactly'
        edits[identity] = {'beforeUtf16Sha256': row['targetUtf16Sha256'], 'wording': wording}
    assert len(edits) + len(retained) == len(findings.keys() | notes.keys())
    return {
        'schemaVersion': 1, 'siteLocale': 'ro', 'model': manifest['model'],
        'baseline': reference, 'baseLangSha256': manifest['target']['sha256'],
        'auditLedger': ledger_ref, 'notes': note_refs, 'findings': len(findings),
        'nativeUnitsChanged': 0, 'retainedIds': retained, 'edits': edits,
    }


def main():
    if not __debug__:
        raise RuntimeError('Adjudication requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    state = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']['ro']
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'dist')
    corrections = compile_corrections(state)
    with output.open('xb') as stream:
        stream.write(encode(corrections))
    print(f"{corrections['findings']} findings, {len(corrections['notes'])} adjudication notes, "
          f"{len(corrections['edits'])} LANG edits and {len(corrections['retainedIds'])} retained values.")


if __name__ == '__main__':
    main()
