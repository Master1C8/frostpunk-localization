"""Reconstruct proposed Swahili corrections from the complete coordinator audit."""
import argparse
import json
from pathlib import Path

from review_semantics import CONTINUATION, complete_groups
from verify_text import LOCALE, digest, load, require


def pinned(reference):
    path = LOCALE / reference['path']
    raw = path.read_bytes()
    require(digest(raw) == reference['sha256'], f'Evidence changed: {path}')
    return raw


def audit_evidence(state):
    audit = state['semanticAudit']
    proof = json.loads(pinned(state['verification']))
    baseline = pinned(audit['baselineProjection'])
    baseline_hash = digest(baseline)
    require(baseline_hash == audit['baselineProjectionSha256'] and
            proof['textProjectionSha256'] == audit['baselineTextProjectionSha256'],
            'Semantic and draft proof bindings differ')
    rows = list(map(json.loads, baseline.splitlines()))
    expected = [f'english.lang:{i}' for i in range(23475)] + proof['nativeDisplayIds']
    require([row['id'] for row in rows] == expected and len(set(expected)) == 23479 and
            not proof['untranslatedEditableLangIds'], 'Draft or review IDs differ')
    groups = complete_groups(rows)
    require((len(groups), len(rows)) == (audit['receiptCount'], audit['reviewedUnits']),
            'Semantic review is incomplete')
    previous = None
    findings = {}
    for number, (group, members) in enumerate(groups, 1):
        path = Path('semantic-review') / f'{number:04}.json'
        raw = (LOCALE / path).read_bytes()
        receipt = json.loads(raw)
        group_bytes = ''.join(json.dumps(row, ensure_ascii=True) + '\n' for row in members).encode('ascii')
        require(receipt['locale'] == 'sw' and receipt['packet'] == group and
                receipt['previousReceipt'] == previous and receipt['reviewNotes'].strip() and
                receipt['baselineProjectionSha256'] == baseline_hash and
                receipt['sourceAndTargetRowsSha256'] == digest(group_bytes) and
                receipt['stableIds'] == [row['id'] for row in members], f'Receipt mismatch: {path}')
        previous = {'path': path.as_posix(), 'sha256': digest(raw)}
        require(receipt['findings'].keys() <= {row['id'] for row in members},
                f'Finding outside reviewed members: {path}')
        for row in members:
            identity = row['id']
            if identity not in receipt['findings']:
                continue
            finding = receipt['findings'][identity]
            require(identity not in findings and not row.get('wholeValueLocked') and
                    digest(row['target'].encode('utf-8')) == finding['baselineTargetSha256'] and
                    finding['reason'].strip() and finding['replacement'] != row['target'],
                    f'Invalid finding at {identity}')
            findings[identity] = {**finding, 'receipt': previous}
    require(previous == audit['lastReceipt'] and
            {row['id'] for row in rows if row.get('wholeValueLocked')} == set(proof['protectedLangIds']),
            'Terminal receipt or whole-value locks differ')
    return rows, findings


def prepare(state, rows, findings, decisions):
    lookup = {row['id']: row for row in rows}
    corrections = dict(findings)
    for adjudication_ref in state['semanticAudit'].get('findingAdjudications', []):
        adjudication = json.loads(pinned(adjudication_ref))
        identity = adjudication['stableId']
        require(findings[identity]['receipt'] == {'path': adjudication['receipt'],
                                                'sha256': adjudication['receiptSha256']},
                f'Adjudication and original finding differ: {identity}')
        corrections[identity] = {**findings[identity], 'reason': adjudication['reason'],
                                 'replacement': adjudication['replacement']}
    for identity, decision in decisions.items():
        row = lookup[identity]
        require(not row.get('wholeValueLocked') and decision['reason'].strip(),
                f'Invalid correction decision at {identity}')
        if decision['replacement'] == row['target']:
            corrections.pop(identity, None)
        else:
            corrections[identity] = {**findings.get(identity, {}), **decision,
                                     'baselineTargetSha256': digest(row['target'].encode('utf-8'))}
    return {row['id']: corrections[row['id']] for row in rows if row['id'] in corrections}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('decisions', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    state = load(CONTINUATION)
    rows, findings = audit_evidence(state)
    decisions = load(args.decisions)
    corrections = prepare(state, rows, findings, decisions)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(corrections, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    pending = {r['stableId'] for r in state['semanticAuditFollowUps']} - decisions.keys()
    print(f'{len(rows)} reviewed units, {len(findings)} findings, {len(corrections)} proposed changes, '
          f'{len(pending)} follow-ups to reconcile')


if __name__ == '__main__':
    main()
