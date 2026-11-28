"""Seal coordinator semantic review receipts against the verified Swahili draft."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from verify_text import LOCALE, digest, load, require

CONTINUATION = LOCALE / 'continuation.json'


def parent(row):
    key = row.get('key')
    if key is None:
        return 'native.__ustring'
    parts = key.split('/')
    if parts[0] == 'Oneliners':
        return '/'.join(parts[:3]) + '/'
    if 'Entries' in parts:
        end = parts.index('Entries') + 2
        return '/'.join(parts[:end]) + '/' if end < len(parts) else key
    if parts[0] == 'Generated':
        if parts[1:3] == ['AbilitiesConfig', 'Abilities'] and len(parts) > 4:
            return '/'.join(parts[:4]) + '/'
        if parts[1:3] == ['CitizenNeedsConfig', 'Citizen needs'] and len(parts) > 4:
            return '/'.join(parts[:4]) + '/'
        if 'Components' in parts:
            return '/'.join(parts[:parts.index('Components')]) + '/'
        return '/'.join(parts[:-1]) + '/' if len(parts) > 1 else key
    return '/'.join(parts[:2]) + '/' if len(parts) > 2 else parts[0] + '/' if len(parts) > 1 else key


def complete_groups(rows):
    groups = {}
    for row in rows:
        groups.setdefault(parent(row), []).append(row)
    return list(groups.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('projection', type=Path)
    parser.add_argument('observations', type=Path)
    args = parser.parse_args()
    state = load(CONTINUATION)
    require(state['phase'] == 'semantic-audit', 'Complete ordinary authoring before sealing review')
    baseline = args.projection.read_bytes()
    baseline_pin = digest(baseline)
    verification = LOCALE / state['verification']['path']
    require(digest(verification.read_bytes()) == state['verification']['sha256'], 'Draft proof changed')
    proof = load(verification)
    rows = list(map(json.loads, baseline.splitlines()))
    require([row['id'] for row in rows] == [f'english.lang:{i}' for i in range(23475)] +
            proof['nativeDisplayIds'] and not proof['untranslatedEditableLangIds'],
            'Audit projection coverage differs')
    audit = state.get('semanticAudit', {
        'baselineProjectionSha256': baseline_pin,
        'baselineTextProjectionSha256': proof['textProjectionSha256'],
        'reviewedUnits': 0,
        'receiptCount': 0,
    })
    projection = {'path': os.path.relpath(args.projection.resolve(), LOCALE), 'sha256': baseline_pin}
    require(audit.setdefault('baselineProjection', projection) == projection,
            'Semantic audit projection path changed')
    require(audit['baselineProjectionSha256'] == baseline_pin and
            audit['baselineTextProjectionSha256'] == proof['textProjectionSha256'],
            'Semantic audit baseline changed')
    groups = complete_groups(rows)
    index = audit['receiptCount']
    require(index < len(groups), 'No semantic packets remain')
    resume_name, resume_rows = groups[index]
    require(state['nextPacket'] == {'keyPrefix': resume_name,
                                    'stableIds': [row['id'] for row in resume_rows]},
            'Next complete group differs from the saved audit packet')
    if not audit['receiptCount']:
        replay = groups[0][1]
        require(state['nextPacket']['stableIds'] == [row['id'] for row in replay],
                'First review group differs from the ordinary authoring handoff')

    observations = load(args.observations)
    review_dir = LOCALE / 'semantic-review'
    review_dir.mkdir(exist_ok=True)
    for observation in observations:
        index = audit['receiptCount']
        group_name, group_rows = groups[index]
        ids = [row['id'] for row in group_rows]
        require(observation['packet'] == group_name and observation['firstId'] == ids[0] and
                observation['lastId'] == ids[-1] and observation['reviewNotes'].strip(),
                'Observation does not identify the entire next source parent')
        ordinals = [int(identity.split(':')[1]) for identity in ids if identity.startswith('english.lang:')]
        if ordinals and ordinals[-1] - ordinals[0] + 1 != len(ordinals):
            require(observation.get('stableIds') == ids, 'Noncontiguous group needs exact reviewed IDs')
        findings = observation['findings']
        require(findings.keys() <= set(ids), 'Finding falls outside the reviewed packet')
        for row in group_rows:
            if row['id'] in findings:
                finding = findings[row['id']]
                require(finding['reason'].strip() and finding['replacement'].strip() and
                        row['target'] != finding['replacement'] and not row.get('wholeValueLocked'),
                        f'Invalid proposed correction at {row["id"]}')
                finding['baselineTargetSha256'] = digest(row['target'].encode('utf-8'))

        receipt = {
            'locale': 'sw',
            'packet': group_name,
            'stableIds': ids,
            'sourceAndTargetRowsSha256': digest(
                (''.join(json.dumps(row, ensure_ascii=True) + '\n' for row in group_rows)).encode('ascii')
            ),
            'baselineProjectionSha256': baseline_pin,
            'previousReceipt': audit.get('lastReceipt'),
            'reviewNotes': observation['reviewNotes'],
            'findings': findings,
        }
        receipt_path = review_dir / f'{index + 1:04}.json'
        receipt_raw = (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        if receipt_path.exists():
            require(receipt_path.read_bytes() == receipt_raw, 'Existing review receipt differs')
        else:
            with receipt_path.open('xb') as stream:
                stream.write(receipt_raw)
                stream.flush()
                os.fsync(stream.fileno())
        audit['lastReceipt'] = {
            'path': str(receipt_path.relative_to(LOCALE)), 'sha256': digest(receipt_raw)
        }
        audit['receiptCount'] += 1
        audit['reviewedUnits'] += len(group_rows)
        state['semanticAudit'] = audit
        if index + 1 < len(groups):
            next_name, next_rows = groups[index + 1]
            state['nextPacket'] = {'keyPrefix': next_name, 'stableIds': [row['id'] for row in next_rows]}
        else:
            require(audit['reviewedUnits'] == len(rows), 'Semantic coverage count differs')
            state['phase'] = 'semantic-correction-closure'
            state['nextPacket'] = {'kind': 'adjudicate-findings-and-rebuild'}

        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=LOCALE,
                                         prefix='.continuation-', delete=False) as temporary:
            json.dump(state, temporary, ensure_ascii=False, indent=2)
            temporary.write('\n')
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary.name, CONTINUATION)
        print(f'{group_name} {len(ids)} reviewed, {len(findings)} findings')


if __name__ == '__main__':
    main()
