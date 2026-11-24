#!/usr/bin/env python3
"""Freeze the Hindi correction delta against the independently reviewed corpus."""

import argparse
from pathlib import Path

from build_es419_draft import encode, load, sha
from frostpunk_assets import parse_lang
from prepare_es419_review_bundle import json_lines
from record_hi_semantic_adjudication import reference, utf16_hash
from ru_editorial_review_sets import delta_review, ids_hash
from verify_hi_independent_review import MODEL, read_output
from verify_hi_special_preparation import ROOT, read_pinned


def scope(packet_ref):
    packets = load(read_pinned(packet_ref))
    closure_ref = packets['closureManifest']
    manifest = load(read_pinned(closure_ref))
    assert packets['locale'] == manifest['locale'] == 'hi'
    assert packets['cycle'] == manifest['cycle']
    assert packets['correctedLANG'] == manifest['correctedLANG']
    closure = load(read_output(closure_ref, manifest, 'closure.json'))
    assert closure['closureIdsSha256'] == packets['closureIdsSha256'] == manifest['closureIdsSha256']
    assert len(closure['closureIds']) == packets['units'] == manifest['closureUnits']
    assert closure['closureIds'] == read_output(closure_ref, manifest, 'closure-ids.txt').decode().splitlines()
    return packets, manifest, closure


def correction_scope(old, old_closure, new, new_closure, evidence):
    assert old['auditBinding'] == new['auditBinding']
    assert old['auditBinding']['model'] == MODEL
    assert old['cycle'] + 1 == new['cycle']
    assert old['glossaryLayerSha256'] == new['glossaryLayerSha256']
    baseline_ref = old['auditBinding']['baseline']
    baseline = load(read_pinned(baseline_ref))
    corpus = [load(line) for line in read_output(baseline_ref, baseline, 'paired-corpus.jsonl').splitlines()]
    order = [row['id'] for row in corpus]
    assert len(order) == len(set(order)) == 23479

    before, after = (parse_lang(read_pinned(manifest['correctedLANG'])) for manifest in (old, new))
    corrected = []
    for source, prior, current in zip(corpus[:23475], before, after, strict=True):
        assert (source['ordinal'], source['key']) == (prior['ordinal'], prior['key'])
        assert (source['ordinal'], source['key']) == (current['ordinal'], current['key'])
        if prior['value'] != current['value']:
            corrected.append(source['id'])
    previous_native, current_native = (
        load(read_pinned(manifest['nativeVerification']))['values'] for manifest in (old, new)
    )
    native_ids = order[23475:]
    assert previous_native.keys() == current_native.keys() == set(native_ids)
    for identity in native_ids:
        if previous_native[identity]['value'] != current_native[identity]['value']:
            corrected.append(identity)

    invalidations = evidence['invalidations']
    assert invalidations.keys() <= set(old_closure['closureIds'])
    for item in invalidations.values():
        assert item['reason'].strip()
        read_pinned(item['evidence'])
    decision = delta_review(order, old_closure, new_closure, corrected, invalidations, evidence['retirementReasons'])
    old_positions = {identity: index for index, identity in enumerate(order[:23475])}
    previous_targets = {}
    for identity in decision['reviewIds']:
        if identity in old_positions:
            previous_targets[identity] = before[old_positions[identity]]['value']
        else:
            previous_targets[identity] = previous_native[identity]['value']
    return decision, previous_targets


def prepare(old_ref, new_ref, verification_ref, evidence_ref, destination):
    previous = load(read_pinned(verification_ref))
    if previous['locale'] != 'hi' or previous['complete'] is not True:
        raise ValueError('A complete independent Hindi review is required before preparing a correction delta.')
    old_packets, old, old_closure = scope(old_ref)
    new_packets, new, new_closure = scope(new_ref)
    assert previous['correctedLANG'] == old['correctedLANG']
    assert previous['reviewer']['model'] == MODEL
    assert previous['reviewedPackets'] == len(previous['receipts'])
    if 'deltaManifest' in previous:
        prior_delta = load(read_pinned(previous['deltaManifest']))
        assert prior_delta['currentPackets'] == old_ref
        assert prior_delta['correctedLANG'] == old['correctedLANG']
        assert previous['coverage'] == {
            'closureIdsSha256': old['closureIdsSha256'],
            'units': old_packets['units'],
            'mandatoryRegressionUnits': old_packets['mandatoryRegressionUnits'],
        }
        assert previous['reviewedIdsSha256'] == prior_delta['decision']['reviewIdsSha256']
        assert previous['reviewedUnits'] == len(prior_delta['decision']['reviewIds'])
        assert previous['reviewedPackets'] == prior_delta['packetCount']
    else:
        assert previous['packetManifest'] == old_ref
        assert previous['reviewedIdsSha256'] == old['closureIdsSha256']
        assert previous['reviewedUnits'] == old_packets['units']
        assert previous['reviewedPackets'] == old_packets['packets']
    for receipt in previous['receipts']:
        read_pinned(receipt)

    evidence = load(read_pinned(evidence_ref))
    assert evidence['previousClosure'] == old_packets['closureManifest']
    assert evidence['currentClosure'] == new_packets['closureManifest']
    decision, previous_targets = correction_scope(old, old_closure, new, new_closure, evidence)
    pending = set(decision['reviewIds'])
    if not pending:
        raise ValueError('Use final validation on unchanged review hashes when the delta is empty.')
    mandatory = new_closure['components']['mandatory-regressions']
    assert mandatory['count'] == new_packets['mandatoryRegressionUnits']
    assert mandatory == old_closure['components']['mandatory-regressions']

    index_ref = {'path': Path(new_ref['path']).with_name('packet-index.json'),
                 'sha256': new_packets['packetIndexSha256']}
    packets, output = [], {}
    seen = set()
    previously_reviewed = set(old_closure['closureIds'])
    for packet in load(read_pinned(index_ref)):
        ids = [identity for identity in packet['ids'] if identity in pending]
        if not ids:
            continue
        packet_ref = {'path': str(Path(new_ref['path']).with_name(packet['path'])), 'sha256': packet['sha256']}
        rows = [load(line) for line in read_pinned(packet_ref).splitlines()]
        assert [row['id'] for row in rows] == packet['ids']
        selected = [row for row in rows if row['id'] in pending]
        assert [row['id'] for row in selected] == ids and seen.isdisjoint(ids)
        seen.update(ids)
        payload = json_lines([
            dict(row, predecessorTarget=previous_targets[row['id']],
                 predecessorTargetUtf16Sha256=utf16_hash(previous_targets[row['id']]),
                 predecessorInReview=row['id'] in previously_reviewed)
            for row in selected
        ])
        output[packet['path']] = payload
        packets.append({
            'number': packet['number'], 'path': packet['path'], 'ids': ids, 'sha256': sha(payload),
            'mandatoryIds': [identity for identity in packet['mandatoryIds'] if identity in pending],
            'completeContext': packet_ref,
        })
    assert seen == pending
    output['packet-index.json'] = encode(packets)
    output['review-ids.txt'] = ('\n'.join(decision['reviewIds']) + '\n').encode()
    assert sha(output['review-ids.txt']) == decision['reviewIdsSha256']
    manifest = {
        'schemaVersion': 1, 'locale': 'hi', 'previousPackets': old_ref, 'currentPackets': new_ref,
        'previousVerification': verification_ref, 'invalidationEvidence': evidence_ref,
        'correctedLANG': new['correctedLANG'], 'nativeVerification': new['nativeVerification'],
        'decision': decision, 'packetCount': len(packets),
        'mandatoryToReview': len(set(mandatory['ids']) & pending),
        'outputs': {name: sha(raw) for name, raw in output.items()},
    }
    destination.mkdir()
    for name, raw in output.items():
        with (destination / name).open('xb') as file:
            file.write(raw)
    with (destination / 'manifest.json').open('xb') as file:
        file.write(encode(manifest))
    return manifest


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi delta preparation with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('previous-packets', 'current-packets', 'previous-verification', 'invalidations', 'output'):
        parser.add_argument('--' + flag, required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist.')
    refs = [reference(path.resolve(strict=True)) for path in (
        args.previous_packets, args.current_packets, args.previous_verification, args.invalidations,
    )]
    manifest = prepare(*refs, output)
    print(f'{len(manifest["decision"]["reviewIds"])} correction-delta units in {manifest["packetCount"]} packets')


if __name__ == '__main__':
    main()
