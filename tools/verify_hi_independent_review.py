#!/usr/bin/env python3
"""Verify Hindi review packets and, once authorized, independent receipts."""

import argparse
from pathlib import Path

from build_es419_draft import encode, load
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, validate_credits
from frostpunk_subtitles import TRACKS, cues, frame
from record_hi_semantic_adjudication import reference, utf16_hash
from ru_editorial_review_sets import ids_hash
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


MODEL = {'provider': 'openai', 'name': 'gpt-6.2-sol', 'reasoning': 'medium'}
CREDITS = 'english.lang:330'
SUBTITLES = {f'english.lang:{ordinal}': count for ordinal, (_, count) in TRACKS.items()}


def read_output(manifest_ref, manifest, name):
    return read_pinned({
        'path': Path(manifest_ref['path']).with_name(name), 'sha256': manifest['outputs'][name],
    })


def packet_binding(reference, expected_count=None):
    if expected_count is not None and 'packets' in reference:
        assert reference['packets'] == expected_count
    return {key: reference[key] for key in ('path', 'sha256')}


def preflight(state):
    annotated_ref = state['independent']['initialReviewPackets']
    packets_manifest = load(read_pinned(annotated_ref))
    packets_ref = packet_binding(annotated_ref, packets_manifest['packets'])
    closure_ref = state['dependencyClosure']['manifest']
    assert packets_manifest['closureManifest'] == closure_ref
    closure = load(read_pinned(closure_ref))
    target_ref = closure['correctedLANG']
    assert target_ref == packets_manifest['correctedLANG'] == state['correctionApplication']['correctedLANG']
    assert closure['auditBinding']['model'] == MODEL
    assert closure['auditBinding']['baseline'] == state['preflight']
    baseline = load(read_pinned(state['preflight']))
    assert baseline['model'] == MODEL and closure['nativeVerification'] == baseline['nativeVerification']
    target = parse_lang(read_pinned(target_ref))
    assert len(target) == baseline['LANGUnits'] == 23475
    native = load(read_pinned(closure['nativeVerification']))['values']
    old = read_output(state['preflight'], baseline, 'paired-corpus.jsonl')
    known = {row['id']: row for line in old.splitlines() if (row := load(line))}
    assert len(known) == baseline['sourceUnits'] and len(native) == 4

    scope = read_output(closure_ref, closure, 'closure-ids.txt').decode().splitlines()
    scope_set = set(scope)
    assert len(scope) == len(scope_set) == closure['closureUnits'] == packets_manifest['units']
    assert scope == [identity for identity in known if identity in scope_set]
    assert ids_hash(scope) == closure['closureIdsSha256'] == packets_manifest['closureIdsSha256']
    components = load(read_output(closure_ref, closure, 'closure.json'))
    assert components['closureIds'] == scope
    union = set()
    for component in components['components'].values():
        ids = component['ids']
        member_set = set(ids)
        assert len(ids) == len(member_set) == component['count']
        assert ids == [identity for identity in scope if identity in member_set]
        assert ids_hash(ids) == component['idsSha256']
        union.update(member_set)
    assert union == scope_set
    actual_changes = []
    for identity, row in known.items():
        ordinal = row['ordinal']
        value = native[identity]['value'] if ordinal is None else target[ordinal]['value']
        if value != row['target']:
            actual_changes.append(identity)
    changed = read_output(closure_ref, closure, 'changed-ids.txt').decode().splitlines()
    assert changed == actual_changes == components['changedIds']
    assert ids_hash(changed) == closure['changedIdsSha256']
    mandatory = load(read_output(closure_ref, closure, 'mandatory-regressions.json'))['ids']
    assert mandatory == components['components']['mandatory-regressions']['ids']
    assert len(mandatory) == closure['mandatoryRegressionUnits'] == packets_manifest['mandatoryRegressionUnits']
    mandatory = set(mandatory)

    raw = read_output(closure_ref, closure, 'review-rows.jsonl')
    all_rows = [load(line) for line in raw.splitlines()]
    rows = {row['id']: row for row in all_rows}
    assert len(all_rows) == len(rows) and list(rows) == scope
    for identity, row in rows.items():
        previous = known[identity]
        for key in ('id', 'ordinal', 'key', 'role', 'source', 'sourceUtf16Sha256', 'sourceSpan'):
            assert row[key] == previous[key], identity
        assert row['baselineTarget'] == previous['target']
        assert row['sourceUtf16Sha256'] == utf16_hash(row['source'])
        assert row['baselineTargetUtf16Sha256'] == utf16_hash(row['baselineTarget'])
        assert row['targetUtf16Sha256'] == utf16_hash(row['target'])
        if row['ordinal'] is None:
            assert row['target'] == native[identity]['value']
        else:
            actual = target[row['ordinal']]
            assert (actual['key'], actual['value']) == (row['key'], row['target']), identity

    credit = rows[CREDITS]
    contract = load(read_pinned({
        'path': DEFAULT_CONTRACT, 'sha256': closure['inputs'][str(DEFAULT_CONTRACT.relative_to(ROOT))],
    }))
    validate_credits(credit['source'], credit['target'], contract)
    for identity, count in SUBTITLES.items():
        row = rows[identity]
        assert frame(row['source']) == frame(row['target']) and len(cues(row['target'])) == count

    directory = Path(packets_ref['path']).parent
    index = load(read_pinned({
        'path': directory / 'packet-index.json', 'sha256': packets_manifest['packetIndexSha256'],
    }))
    assert len(index) == packets_manifest['packets']
    seen = set()
    for number, packet in enumerate(index, 1):
        name = f'packet-{number:03}.jsonl'
        assert (packet['number'], packet['path']) == (number, name)
        packet_rows = [
            load(line) for line in read_pinned({'path': directory / name, 'sha256': packet['sha256']}).splitlines()
        ]
        ids = packet['ids']
        assert len(ids) == len(set(ids)) and seen.isdisjoint(ids)
        assert packet_rows == [rows[identity] for identity in ids]
        assert packet['mandatoryIds'] == [identity for identity in ids if identity in mandatory]
        seen.update(ids)
    assert seen == set(scope)
    dedicated = {CREDITS, *SUBTITLES, *native}
    assert dedicated <= {packet['ids'][0] for packet in index if len(packet['ids']) == 1}
    return packets_ref, packets_manifest, index, rows, known, len(contract['editableSpans'])


def verify(state, directory, require_complete):
    packets_ref, manifest, index, rows, known, credit_spans = preflight(state)
    approval = state['independent'].get('authorization')
    if approval is None:
        raise ValueError('Owner authorization for independent Hindi text review is required.')
    authorization = load(read_pinned(approval))
    assert packet_binding(authorization['packetManifest'], manifest['packets']) == packets_ref
    assert authorization['ownerAuthorizationEvidence'].strip()
    reviewer = authorization['reviewer']
    assert reviewer['model'] == MODEL and reviewer['agentId'].strip() and reviewer['sessionId'].strip()
    observed = load(read_pinned(authorization['observedModel']))
    assert observed['reviewer'] == reviewer and observed['forkTurns'] == 'none'

    findings, unresolved, receipts, reviewed = [], [], [], set()
    expected_paths = {f'receipt-{entry["number"]:03}.json' for entry in index}
    actual_paths = {path.name for path in directory.glob('receipt-*.json')}
    assert actual_paths <= expected_paths
    for packet in index:
        path = directory / f'receipt-{packet["number"]:03}.json'
        if not path.exists():
            continue
        receipt_ref = reference(path)
        receipt = load(read_pinned(receipt_ref))
        assert receipt['schemaVersion'] == 1 and receipt['reviewer'] == reviewer
        assert receipt['packetManifest'] == packets_ref and receipt['correctedLANG'] == manifest['correctedLANG']
        assert (receipt['packet'], receipt['packetSha256']) == (packet['number'], packet['sha256'])
        ids = packet['ids']
        assert receipt['reviewedIds'] == ids and receipt['mandatoryIds'] == packet['mandatoryIds']
        for field in ('source', 'target'):
            hashes = {identity: rows[identity][field + 'Utf16Sha256'] for identity in ids}
            assert receipt[field + 'Utf16Sha256ById'] == hashes
        expected_structured = {}
        if CREDITS in ids:
            expected_structured[CREDITS] = credit_spans
        expected_structured.update({identity: SUBTITLES[identity] for identity in ids if identity in SUBTITLES})
        assert receipt['structuredUnitsReviewed'] == expected_structured
        receipts.append(receipt_ref)
        for field, collected in (('findings', findings), ('unresolved', unresolved)):
            used = set()
            for item in receipt[field]:
                identity = item['id']
                assert identity in ids and identity not in used and item['reason'].strip()
                assert len(item['dependencyIds']) == len(set(item['dependencyIds']))
                assert set(item['dependencyIds']) <= known.keys()
                if field == 'findings':
                    assert item['suggestedTarget'].strip() and item['suggestedTarget'] != rows[identity]['target']
                used.add(identity)
                collected.append({**item, 'receipt': receipt_ref})
        reviewed.update(ids)

    complete = len(receipts) == len(index) and reviewed == rows.keys()
    if require_complete and not complete:
        raise ValueError('Independent review does not yet cover the entire Hindi closure.')
    return {
        'schemaVersion': 1, 'locale': 'hi', 'packetManifest': packets_ref,
        'correctedLANG': manifest['correctedLANG'], 'reviewer': reviewer,
        'reviewedUnits': len(reviewed), 'reviewedIdsSha256': ids_hash([identity for identity in rows if identity in reviewed]),
        'reviewedPackets': len(receipts), 'complete': complete,
        'clean': complete and not findings and not unresolved,
        'findings': findings, 'unresolved': unresolved, 'receipts': receipts,
    }


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi review verifier with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    state = load(CHECKPOINT.read_bytes())['locales']['hi']['editorial']
    if args.receipts is None:
        _, manifest, _, _, _, _ = preflight(state)
        print(f'{manifest["units"]} units and {manifest["packets"]} Hindi packets verified for review.')
        return
    if args.output is None:
        parser.error('Provide a fresh --output for the verification receipt.')
    directory, output = args.receipts.resolve(strict=True), args.output.resolve()
    if ROOT / 'dist' not in directory.parents or not directory.is_dir() or ROOT / 'dist' not in output.parents:
        parser.error('Use paths under dist for the isolated review receipts and verification.')
    if output.exists():
        parser.error('Use a fresh verification output.')
    report = verify(state, directory, require_complete=True)
    with output.open('xb') as file:
        file.write(encode(report))


if __name__ == '__main__':
    main()
