#!/usr/bin/env python3
"""Verify the Hindi coordinator receipts against the frozen semantic corpus."""
import argparse
import json
from pathlib import Path

from build_es419_draft import sha
from frostpunk_credits import DEFAULT_CONTRACT, validate_credits
from frostpunk_subtitles import TRACKS, cues, frame
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target
from verify_hi_special_preparation import CHECKPOINT, LOCALE, ROOT, read_pinned


AUDIT = LOCALE / 'audit' / 'semantic-v1'


def verification():
    editorial = json.loads(CHECKPOINT.read_bytes())['locales']['hi']['editorial']
    progress = editorial['semantic']
    preflight = editorial['preflight']
    manifest = json.loads(read_pinned(preflight))
    assert manifest['locale'] == 'hi'
    assert manifest['model'] == {'provider': 'openai', 'name': 'gpt-6.2-sol', 'reasoning': 'medium'}
    read_pinned(manifest['compiledLANG'])
    native = json.loads(read_pinned(manifest['nativeVerification']))['values']
    directory = Path(preflight['path']).parent

    def payload(name):
        return read_pinned({'path': directory / name, 'sha256': manifest['outputs'][name]})

    rows = [json.loads(line) for line in payload('paired-corpus.jsonl').splitlines()]
    by_id = {row['id']: row for row in rows}
    assert len(rows) == len(by_id) == manifest['sourceUnits'] == preflight['units'] == 23479
    lang = rows[:manifest['LANGUnits']]
    assert [row['ordinal'] for row in lang] == list(range(23475))
    assert [row['id'] for row in lang] == [f'english.lang:{i}' for i in range(23475)]
    native_rows = rows[len(lang):]
    assert len(native_rows) == len(native) == manifest['nativeDisplayUnits'] == 4
    assert {row['id'] for row in native_rows} == native.keys()
    for row in native_rows:
        assert row['ordinal'] is None and row['target'] == native[row['id']]['value']

    regressions = json.loads(payload('mandatory-regressions.json'))
    mandatory = set().union(*map(set, regressions['components'].values()))
    assert mandatory <= by_id.keys()
    assert regressions['ids'] == [identity for identity in by_id if identity in mandatory]
    assert len(mandatory) == manifest['mandatoryRegressionUnits'] == progress['mandatoryRegressionsReviewed']
    index = json.loads(payload('packet-index.json'))
    assert len(index) == manifest['packets'] == preflight['packets'] == progress['reviewedPackets']
    paths = sorted(AUDIT.glob('packet-*.json'))
    assert paths == [AUDIT / f'packet-{number:03}.json' for number in range(1, len(index) + 1)]

    covered, proposals = set(), set()
    receipts = []
    credit_spans = None
    credit = by_id['english.lang:330']
    contract = json.loads(DEFAULT_CONTRACT.read_bytes())
    validate_credits(credit['source'], credit['target'], contract)
    for number, (entry, path) in enumerate(zip(index, paths, strict=True), 1):
        packet = payload(entry['path'])
        ids = entry['ids']
        assert sha(packet) == entry['sha256']
        assert [json.loads(line) for line in packet.splitlines()] == [by_id[i] for i in ids]
        assert len(set(ids)) == len(ids) and covered.isdisjoint(ids)
        covered.update(ids)
        raw = path.read_bytes()
        receipt = json.loads(raw)
        receipts.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw)})
        assert receipt['locale'] == 'hi' and receipt['reviewerRole'] == 'coordinator'
        assert receipt['packet'] == number and receipt['model'] == manifest['model']
        assert receipt['baselineSha256'] == preflight['sha256']
        assert receipt['packetSha256'] == entry['sha256'] and receipt['reviewedIds'] == ids
        assert receipt['mandatoryIds'] == [identity for identity in ids if identity in mandatory]
        assert receipt['notes'] and all(note.strip() for note in receipt['notes'])
        if credit['id'] in ids:
            credit_spans = receipt['creditEditableSpansRead']
        for finding in receipt['findings']:
            identity = finding['id']
            assert identity in ids and identity not in proposals
            row = by_id[identity]
            target = finding['correction']
            assert finding['objectiveReason'].strip() and target.strip() and target != row['target']
            assert target.count('\n') == row['target'].count('\n')
            if row['ordinal'] is not None:
                source = {'ordinal': row['ordinal'], 'key': row['key'], 'value': row['source']}
                validate_target([source], [dict(source, value=target)])
            if row['ordinal'] in TRACKS:
                assert frame(target) == frame(row['source'])
            if identity == credit['id']:
                validate_credits(credit['source'], target, contract)
            proposals.add(identity)

    assert covered == by_id.keys() and len(covered) == progress['reviewedUnits']
    assert len(proposals) == progress['findings'] and receipts[-1] == progress['latestReceipt']
    assert credit_spans == len(contract['editableSpans']) == manifest['creditEditableSpans'] == 201
    tracks = []
    for ordinal, (scene, count) in TRACKS.items():
        row = lang[ordinal]
        assert frame(row['source']) == frame(row['target'])
        assert len(cues(row['target'])) == count
        tracks.append({'id': row['id'], 'scene': scene, 'cues': count})
    assert sum(track['cues'] for track in tracks) == manifest['timedSubtitleCues'] == 59
    return {
        'schemaVersion': 1,
        'status': 'complete coordinator semantic coverage verified',
        'model': manifest['model'],
        'baseline': preflight,
        'compiledLANG': manifest['compiledLANG'],
        'nativeVerification': manifest['nativeVerification'],
        'reviewedLANG': len(lang),
        'reviewedNative': [row['id'] for row in native_rows],
        'orderedReviewedIdsSha256': ids_hash(by_id),
        'mandatoryRegressionUnits': len(mandatory),
        'orderedMandatoryIdsSha256': ids_hash(regressions['ids']),
        'subtitleTracks': tracks,
        'creditEditableSpans': credit_spans,
        'proposedCorrections': len(proposals),
        'orderedProposedIdsSha256': ids_hash([identity for identity in by_id if identity in proposals]),
        'receipts': receipts,
    }


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the Hindi coverage verifier with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert args.output.resolve().parent == AUDIT.resolve()
    report = verification()
    with args.output.open('x', encoding='utf-8') as file:
        file.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'receipts'}, indent=2))
