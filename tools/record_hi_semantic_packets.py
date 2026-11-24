#!/usr/bin/env python3
"""Record coordinator-reviewed Hindi packets against the immutable preflight."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from build_es419_draft import sha
from validate_source import validate_target
from verify_hi_special_preparation import CHECKPOINT, LOCALE, ROOT, read_pinned


def checkpoint_block(lane):
    return ('    "hi": ' + json.dumps(lane, ensure_ascii=False, indent=2).replace('\n', '\n    ')).encode()


def record(reviews):
    raw = CHECKPOINT.read_bytes()
    doc = json.loads(raw)
    lane = doc['locales']['hi']
    before = checkpoint_block(lane)
    assert raw.count(before) == 1
    editorial = lane['editorial']
    semantic = editorial['semantic']
    preflight = editorial['preflight']
    manifest = json.loads(read_pinned(preflight))
    baseline_dir = (ROOT / preflight['path']).parent

    def output(name):
        return read_pinned({'path': baseline_dir / name, 'sha256': manifest['outputs'][name]})

    index = json.loads(output('packet-index.json'))
    required = set(json.loads(output('mandatory-regressions.json'))['ids'])
    audit_dir = LOCALE / 'audit' / 'semantic-v1'
    previous = sorted(audit_dir.glob('packet-*.json'))
    assert len(previous) == semantic['reviewedPackets']
    reviewed_ids = set()
    total_findings = 0
    for number, path in enumerate(previous, 1):
        receipt = json.loads(path.read_bytes())
        entry = index[number - 1]
        assert receipt['packet'] == number and receipt['baselineSha256'] == preflight['sha256']
        assert receipt['packetSha256'] == entry['sha256'] and receipt['reviewedIds'] == entry['ids']
        assert not reviewed_ids.intersection(entry['ids'])
        reviewed_ids.update(entry['ids'])
        total_findings += len(receipt['findings'])
    assert len(reviewed_ids) == semantic['reviewedUnits']
    assert total_findings == semantic['findings']
    if previous:
        assert read_pinned(semantic['latestReceipt']) == previous[-1].read_bytes()

    pending = []
    assert reviews and len(previous) + len(reviews) <= len(index)
    for number, review in enumerate(reviews, len(previous) + 1):
        entry = index[number - 1]
        assert review['packet'] == number and review['packetSha256'] == entry['sha256']
        rows = [json.loads(line) for line in output(entry['path']).splitlines()]
        ids = [row['id'] for row in rows]
        assert ids == entry['ids'] and set(review['reviewedIds']) == set(ids)
        assert len(review['reviewedIds']) == len(ids) and not reviewed_ids.intersection(ids)
        by_id = {row['id']: row for row in rows}
        findings = review['findings']
        assert len({finding['id'] for finding in findings}) == len(findings)
        for finding in findings:
            row = by_id[finding['id']]
            correction = finding['correction']
            assert finding['objectiveReason'].strip() and correction.strip() and correction != row['target']
            if row['ordinal'] is not None:
                source = {'ordinal': row['ordinal'], 'key': row['key'], 'value': row['source']}
                assert correction.count('\n') == row['target'].count('\n')
                validate_target([source], [dict(source, value=correction)])
        notes = review['notes']
        assert isinstance(notes, list) and notes and all(note.strip() for note in notes)
        receipt = {
            'schemaVersion': 1, 'locale': 'hi', 'reviewerRole': 'coordinator', 'model': manifest['model'],
            'baselineSha256': preflight['sha256'], 'packet': number, 'packetSha256': entry['sha256'],
            'reviewedIds': ids, 'mandatoryIds': [identity for identity in ids if identity in required],
            'findings': findings, 'notes': notes,
        }
        for field in ('timedCueCountRead', 'creditEditableSpansRead'):
            if field in review:
                receipt[field] = review[field]
        path = audit_dir / f'packet-{number:03d}.json'
        assert not path.exists()
        pending.append((path, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode()))
        reviewed_ids.update(ids)
        total_findings += len(findings)

    path, payload = pending[-1]
    semantic.update(
        reviewedUnits=len(reviewed_ids), reviewedPackets=len(previous) + len(pending),
        mandatoryRegressionsReviewed=len(reviewed_ids & required), findings=total_findings,
        latestReceipt={'path': str(path.relative_to(ROOT)), 'sha256': sha(payload)},
    )
    after = checkpoint_block(lane)
    updated = raw.replace(before, after, 1)
    assert json.loads(updated) == doc and updated.replace(after, before, 1) == raw
    assert CHECKPOINT.read_bytes() == raw
    audit_dir.mkdir(parents=True, exist_ok=True)
    for path, payload in pending:
        with path.open('xb') as file:
            file.write(payload)
    fd, temporary = tempfile.mkstemp(dir=CHECKPOINT.parent, prefix='.CHECKPOINT-hi-semantic-')
    with os.fdopen(fd, 'wb') as file:
        file.write(updated)
    os.chmod(temporary, CHECKPOINT.stat().st_mode & 0o777)
    assert CHECKPOINT.read_bytes() == raw
    os.replace(temporary, CHECKPOINT)
    assert CHECKPOINT.read_bytes() == updated
    return semantic


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the editorial recorder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review', type=Path)
    args = parser.parse_args()
    print(json.dumps(record(json.loads(args.review.read_bytes())), indent=2))
