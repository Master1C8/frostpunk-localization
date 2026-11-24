#!/usr/bin/env python3
"""Verify and freeze the complete Persian semantic audit before adjudication."""
import argparse
import json
from pathlib import Path

from frostpunk_subtitles import TRACKS, cues, frame
from record_fa_semantic_packets import AUDIT, CHECKPOINT, digest, pinned
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target


def verify():
    editorial = json.loads(CHECKPOINT.read_bytes())['locales']['fa']['editorial']
    progress = editorial['semantic']
    baseline_ref = editorial['preflight']
    path = Path(baseline_ref['path'])
    baseline = json.loads(pinned(path, baseline_ref['sha256']))
    for field in ('compiledLang', 'nativeVerification'):
        ref = baseline[field]
        pinned(Path(ref['path']), ref['sha256'])

    def payload(name):
        return pinned(path.parent / name, baseline['outputs'][name])

    corpus = [json.loads(line) for line in payload('paired-corpus.jsonl').splitlines()]
    ids = [row['id'] for row in corpus]
    by_id = dict(zip(ids, corpus))
    assert len(corpus) == len(by_id) == progress['denominator'] == baseline['sourceUnits'] == 23479
    native = [row['id'] for row in corpus if row['ordinal'] is None]
    assert len(native) == baseline['nativeDisplayUnits'] == 4
    assert ids[:-4] == [f'english.lang:{i}' for i in range(23475)]
    assert ids[-4:] == native
    regressions = json.loads(payload('mandatory-regressions.json'))
    mandatory = set(regressions['ids'])
    assert mandatory == set().union(*map(set, regressions['components'].values()))
    assert regressions['ids'] == [identity for identity in ids if identity in mandatory]
    assert len(mandatory) == baseline['mandatoryRegressionUnits']
    assert mandatory <= by_id.keys()

    index = json.loads(payload('packet-index.json'))
    assert len(index) == progress['reviewedPackets'] == progress['totalPackets'] == baseline['packets']
    paths = sorted(AUDIT.glob('semantic-[0-9][0-9][0-9].json'))
    assert paths == [AUDIT / f'semantic-{n:03}.json' for n in range(1, len(index) + 1)]
    covered = set()
    proposals = set()
    receipts = []
    credit_headings = 0
    for number, (entry, receipt_path) in enumerate(zip(index, paths), 1):
        packet = payload(entry['path'])
        assert digest(packet) == entry['sha256']
        rows = [json.loads(line) for line in packet.splitlines()]
        packet_ids = [row['id'] for row in rows]
        assert packet_ids == entry['ids']
        assert rows == [by_id[identity] for identity in packet_ids]
        assert len(set(packet_ids)) == len(packet_ids) and covered.isdisjoint(packet_ids)
        covered.update(packet_ids)
        raw = receipt_path.read_bytes()
        receipt = json.loads(raw)
        receipts.append({'path': str(receipt_path), 'sha256': digest(raw)})
        assert receipt['locale'] == 'fa' and receipt['reviewerRole'] == 'coordinator'
        assert receipt['model'] == baseline['model'] and receipt['packet'] == number
        assert receipt['baselineSha256'] == baseline_ref['sha256']
        assert receipt['packetSha256'] == entry['sha256'] and receipt['reviewedIds'] == packet_ids
        assert receipt['mandatoryIds'] == [identity for identity in packet_ids if identity in mandatory]
        if 'english.lang:330' in packet_ids:
            credit_headings = receipt['creditHeadingsRead']
        for finding in receipt['findings']:
            identity = finding['id']
            assert identity in packet_ids and identity not in proposals
            assert finding['objectiveReason'].strip()
            row = by_id[identity]
            corrected = finding['correction']
            assert corrected.strip() and corrected != row['target']
            assert corrected.count('\n') == row['target'].count('\n')
            if row['ordinal'] is not None:
                original = {'ordinal': row['ordinal'], 'key': row['key'], 'value': row['source']}
                validate_target([original], [dict(original, value=corrected)])
            if row['ordinal'] in TRACKS:
                assert frame(corrected) == frame(row['source'])
            proposals.add(identity)

    assert covered == by_id.keys() and len(covered) == progress['reviewedUnits']
    assert len(proposals) == progress['findings'] and receipts[-1] == progress['latestReceipt']
    tracks = [{'id': ids[i], 'scene': scene, 'cues': len(cues(corpus[i]['target']))}
              for i, (scene, count) in TRACKS.items()]
    assert all(row['cues'] == TRACKS[int(row['id'].split(':')[1])][1] for row in tracks)
    assert sum(row['cues'] for row in tracks) == baseline['timedSubtitleCues'] == 59
    assert credit_headings == baseline['creditHeadings'] == 201
    return {
        'schemaVersion': 1,
        'status': 'complete coordinator semantic coverage verified',
        'model': baseline['model'],
        'baseline': baseline_ref,
        'reviewedLang': len(corpus) - len(native),
        'reviewedNative': native,
        'orderedReviewedIdsSha256': ids_hash(ids),
        'mandatoryRegressionUnits': len(mandatory),
        'orderedMandatoryIdsSha256': ids_hash(regressions['ids']),
        'subtitleTracks': tracks,
        'creditHeadings': credit_headings,
        'proposedCorrections': len(proposals),
        'orderedProposedIdsSha256': ids_hash([identity for identity in ids if identity in proposals]),
        'receipts': receipts,
    }


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the Persian coverage verifier with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert args.output.resolve().parent == AUDIT.resolve() and not args.output.exists()
    verification = verify()
    with args.output.open('x', encoding='utf-8') as file:
        file.write(json.dumps(verification, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: value for key, value in verification.items() if key != 'receipts'}, indent=2))
