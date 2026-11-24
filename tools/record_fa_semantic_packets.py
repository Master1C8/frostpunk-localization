#!/usr/bin/env python3
"""Record explicitly reviewed Persian audit packets against the frozen corpus."""
import argparse
import hashlib
import json
from pathlib import Path

from validate_source import validate_target

CHECKPOINT = Path('localization/CHECKPOINT.json')
AUDIT = Path('localization/locales/fa/audit')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned(path, expected):
    raw = path.read_bytes()
    assert digest(raw) == expected, path
    return raw


def record(reviews):
    raw = CHECKPOINT.read_text()
    start = raw.index('    "fa": {\n      "runtimeLanguageId": "PersianVN"')
    end = raw.index('\n    "ro": {', start)
    fa = json.loads('{' + raw[start:end].rstrip().removesuffix(',') + '}')['fa']
    editorial = fa['editorial']
    semantic = editorial['semantic']
    ref = editorial['preflight']
    manifest_path = Path(ref['path'])
    root = manifest_path.parent
    manifest = json.loads(pinned(manifest_path, ref['sha256']))
    index = json.loads(pinned(root / 'packet-index.json', manifest['outputs']['packet-index.json']))
    regressions = json.loads(pinned(root / 'mandatory-regressions.json', manifest['outputs']['mandatory-regressions.json']))
    required = set(regressions['ids'])
    previous = [json.loads(p.read_bytes()) for p in sorted(AUDIT.glob('semantic-*.json'))]
    assert len(previous) == semantic['reviewedPackets']
    previous_ids = []
    previous_findings = 0
    for number, receipt in enumerate(previous, 1):
        entry = index[number - 1]
        assert receipt['packet'] == number
        assert receipt['baselineSha256'] == ref['sha256']
        assert receipt['packetSha256'] == entry['sha256']
        assert receipt['reviewedIds'] == entry['ids']
        previous_ids.extend(receipt['reviewedIds'])
        previous_findings += len(receipt['findings'])
    assert len(previous_ids) == len(set(previous_ids)) == semantic['reviewedUnits']
    assert previous_findings == semantic['findings']
    latest = semantic['latestReceipt']
    assert json.loads(pinned(Path(latest['path']), latest['sha256'])) == previous[-1]

    pending = []
    assert len(previous) + len(reviews) <= len(index)
    for packet_number, review in enumerate(reviews, len(previous) + 1):
        assert review['packet'] == packet_number
        entry = index[packet_number - 1]
        rows = [json.loads(line) for line in pinned(root / entry['path'], entry['sha256']).splitlines()]
        reviewed = [r['id'] for r in rows]
        assert review['reviewedIds'] == reviewed == entry['ids']
        assert not set(reviewed).intersection(previous_ids)
        by_id = {r['id']: r for r in rows}
        findings = review['findings']
        assert len({f['id'] for f in findings}) == len(findings)
        for finding in findings:
            row = by_id[finding['id']]
            assert finding['objectiveReason'].strip()
            correction = finding['correction']
            assert row['target'] != correction and correction.strip()
            if row['ordinal'] is not None:
                original = {'ordinal': row['ordinal'], 'key': row['key'], 'value': row['source']}
                assert correction.count('\n') == row['target'].count('\n')
                validate_target([original], [dict(original, value=correction)])
        receipt = {
            'schemaVersion': 1, 'locale': 'fa', 'reviewerRole': 'coordinator', 'model': manifest['model'],
            'baselineSha256': ref['sha256'], 'packet': packet_number, 'packetSha256': entry['sha256'],
            'reviewedIds': reviewed, 'mandatoryIds': [r for r in reviewed if r in required], 'findings': findings,
        }
        for name in ('timedCueCountRead', 'creditHeadingsRead'):
            if name in review:
                receipt[name] = review[name]
        path = AUDIT / f'semantic-{packet_number:03d}.json'
        assert not path.exists(), path
        content = (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode()
        pending.append((path, content))
        previous_ids.extend(reviewed)
        previous_findings += len(findings)
    assert len(pending) == len(reviews) and pending
    path, content = pending[-1]
    semantic.update(
        reviewedUnits=len(previous_ids), reviewedPackets=len(previous) + len(pending),
        findings=previous_findings, latestReceipt={'path': str(path), 'sha256': digest(content)},
    )
    block = '\n'.join('  ' + line for line in json.dumps({'fa': fa}, ensure_ascii=False, indent=2).splitlines()[1:-1]) + ','
    current = CHECKPOINT.read_text()
    a = current.index('    "fa": {\n      "runtimeLanguageId": "PersianVN"')
    b = current.index('\n    "ro": {', a)
    assert current[a:b] == raw[start:end]
    updated = current[:a] + block + current[b:]
    assert json.loads(updated)['locales']['fa'] == fa
    for path, content in pending:
        with path.open('xb') as file:
            file.write(content)
    assert CHECKPOINT.read_text() == current
    CHECKPOINT.write_text(updated)
    return semantic


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the Persian audit recorder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review', type=Path)
    args = parser.parse_args()
    print(json.dumps(record(json.loads(args.review.read_bytes())), indent=2))
