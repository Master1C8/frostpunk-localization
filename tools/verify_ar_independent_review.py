#!/usr/bin/env python3
"""Verify Arabic review scope and bind packet receipts to authorized model evidence."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from prepare_ar_editorial_closure import SUBTITLE_IDS, structured_text_evidence
from prepare_ar_independent_delta import prepare as derive_delta
from prepare_ar_semantic_baseline import fingerprint
from ru_editorial_review_sets import ids_hash

REVIEWER = {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium', 'forkTurns': 'none'}


def manifest_output(manifest_ref, manifest, name):
    expected = manifest['outputs'][name]
    raw = pinned({'path': str(Path(manifest_ref['path']).with_name(name)), 'sha256': expected['sha256']})
    assert len(raw) == expected['bytes'], name
    return raw


def preflight(manifest_ref):
    manifest = load(pinned(manifest_ref))
    assert manifest['locale'] == 'ar'
    baseline = load(pinned(manifest['baseline']))
    cycle = manifest['cycle']
    delta = None
    if cycle == 1:
        applied = load(pinned(manifest['application']))
        assert applied['afterLang'] == manifest['target'] and applied['baseline'] == manifest['baseline']
        assert applied['source'] == baseline['source']
        changed = applied['changedLang']
        native = load(pinned(applied['native']['authored']))
    else:
        applied = load(pinned(manifest['correction']))
        assert applied['target'] == manifest['target'] and applied['cycle'] == cycle
        delta = load(manifest_output(manifest_ref, manifest, 'delta.json'))
        replay, output, _ = derive_delta(manifest['correction'], delta['invalidationsInput'])
        assert replay == manifest
        assert all(manifest_output(manifest_ref, manifest, name) == raw for name, raw in output.items())
        changed = applied['changedLang'] + applied['changedNative']
        native = load(manifest_output(manifest_ref, manifest, 'native-authored.json'))
    source, target = [parse_lang(pinned(ref)) for ref in (baseline['source'], manifest['target'])]
    assert len(source) == len(target) == 23475
    assert [r['key'] for r in source] == [r['key'] for r in target]
    values = {f'english.lang:{i}': (old['value'], new['value'])
              for i, (old, new) in enumerate(zip(source, target))}
    values.update({r['id']: (r['source'], r['target']) for r in native['edits']})
    values.update({identity: (entry['value'], entry['value'])
                   for identity, entry in native['intentionalUnchanged'].items()})
    assert len(values) == 23479
    closure = load(manifest_output(manifest_ref, manifest, 'closure.json'))
    closure_ids = manifest_output(manifest_ref, manifest, 'closure-ids.txt').decode().splitlines()
    changed_ids = manifest_output(manifest_ref, manifest, 'changed-ids.txt').decode().splitlines()
    mandatory_doc = load(manifest_output(manifest_ref, manifest, 'mandatory-regressions.json'))
    mandatory = set(mandatory_doc['ids'])
    assert ids_hash(mandatory_doc['ids']) == mandatory_doc['idsSha256']
    assert len(mandatory) == manifest['mandatoryRegressionUnits']
    assert ids_hash(closure_ids) == closure['closureIdsSha256'] == manifest['closureIdsSha256']
    assert closure_ids == closure['closureIds'] and len(set(closure_ids)) == manifest['closureUnits']
    assert ids_hash(changed_ids) == closure['changedIdsSha256'] and changed_ids == changed
    assigned = set(closure_ids)
    assert closure_ids == [i for i in values if i in assigned]
    assert set(changed_ids) | mandatory <= assigned
    assert assigned == set().union(*(set(c['ids']) for c in closure['components'].values()))
    scope = [load(line) for line in manifest_output(manifest_ref, manifest, 'review-rows.jsonl').splitlines()]
    assert [row['id'] for row in scope] == closure_ids
    by_id = {row['id']: row for row in scope}
    for identity, row in by_id.items():
        assert (row['source'], row['target']) == values[identity]
        assert all(fingerprint(row[k]) == row[k + 'Utf16Sha256'] for k in ('source', 'target'))
    if cycle == 1:
        build = load(pinned(applied['buildVerification']))
        credit_owner, = [r['derived'] for r in build['batches'] if 'headingsPath' in r['derived']]
        contract = load(pinned({'path': str(DEFAULT_CONTRACT), 'sha256': credit_owner['contractSha256']}))
        headings = load(pinned({'path': credit_owner['headingsPath'], 'sha256': credit_owner['headingsSha256']}))
        old = {i: {'target': by_id[i]['baselineTarget']} for i in SUBTITLE_IDS}
        credit_rows, tracks = structured_text_evidence(by_id, old, contract, headings)
        assert credit_rows == [load(line) for line in manifest_output(
            manifest_ref, manifest, 'editable-credit-headings.jsonl').splitlines()]
        assert tracks == load(manifest_output(manifest_ref, manifest, 'timed-subtitle-cues.json'))
        assert manifest['structuredText'] == {
            'creditHeadingSpans': len(credit_rows), 'timedSubtitleCues': sum(len(t['cues']) for t in tracks),
        }
    if delta:
        review_ids = manifest_output(manifest_ref, manifest, 'review-ids.txt').decode().splitlines()
        assert review_ids == delta['reviewIds']
        assert ids_hash(review_ids) == manifest['reviewIdsSha256'] == delta['reviewIdsSha256']
        assert len(review_ids) == len(set(review_ids)) == manifest['reviewUnits']
        assigned = set(review_ids)
    packets = load(manifest_output(manifest_ref, manifest, 'packet-index.json'))
    assert [p['id'] for p in packets] == list(range(1, manifest['packets'] + 1))
    assert SUBTITLE_IDS & assigned <= {packet['ids'][0] for packet in packets if len(packet['ids']) == 1}
    change_set = set(changed_ids)
    seen = set()
    for packet in packets:
        name = f"packet-{packet['id']:03}.jsonl"
        assert packet['path'] == name and packet['sha256'] == manifest['outputs'][name]['sha256']
        rows = [load(line) for line in manifest_output(manifest_ref, manifest, name).splitlines()]
        ids = [r['id'] for r in rows]
        assert len(ids) == len(set(ids)) and not seen.intersection(ids) and ids == packet['ids']
        assert [i for i in ids if i in mandatory] == packet['mandatoryIds']
        for row in rows:
            identity = row['id']
            evidence = by_id[identity]
            if identity not in change_set:
                evidence = {k: v for k, v in evidence.items() if not k.startswith('baselineTarget')}
            assert row == evidence
        seen.update(ids)
    assert seen == assigned
    return manifest, packets, values


def verify_structured(manifest_ref, manifest, index, values, assigned):
    references = index.get('structuredEvidence', [])
    by_name = {Path(item['path']).name: item for item in references}
    assert len(by_name) == len(references)
    credits_id = load(DEFAULT_CONTRACT.read_bytes())['sourceId']
    expected_tracks = SUBTITLE_IDS & assigned
    checked = {'creditHeadingSpans': 0, 'timedSubtitleCues': 0}

    def evidence(receipt_name, input_name):
        review = load(pinned(by_name.pop(receipt_name)))
        assert review['closureManifest'] == manifest_ref and review['reviewer'] == index['reviewer']
        raw = manifest_output(manifest_ref, manifest, input_name)
        assert review['input'] == {'path': str(Path(manifest_ref['path']).with_name(input_name)),
                                   'sha256': sha(raw)}
        return review, raw

    if credits_id in assigned:
        review, raw = evidence('credit-spans-reviewed.json', 'editable-credit-headings.jsonl')
        spans = [load(line) for line in raw.splitlines()]
        assert review['parentId'] == credits_id
        assert review['reviewedSpans'] == [span['id'] for span in spans]
        assert set(review['findingLines']) <= {span['lineOrdinal'] for span in spans}
        assert tuple(review[k] for k in ('sourceUtf16Sha256', 'targetUtf16Sha256')) == tuple(
            fingerprint(value) for value in values[credits_id])
        checked['creditHeadingSpans'] = len(spans)
    if expected_tracks:
        review, raw = evidence('subtitle-cues-reviewed.json', 'timed-subtitle-cues.json')
        tracks = [track for track in load(raw) if track['id'] in expected_tracks]
        assert [track['id'] for track in review['tracks']] == [track['id'] for track in tracks]
        for receipt, track in zip(review['tracks'], tracks):
            assert receipt['targetUtf16Sha256'] == fingerprint(values[track['id']][1])
            assert receipt['reviewedCues'] == [{k: r[k] for k in ('index', 'timing')} for r in track['cues']]
            checked['timedSubtitleCues'] += len(track['cues'])
    assert not by_name
    return checked


def verify(manifest_ref, authorization, index):
    manifest, packets, values = preflight(manifest_ref)
    assert index['closureManifest'] == manifest_ref and index['locale'] == authorization['locale'] == 'ar'
    if manifest['cycle'] == 1:
        assert authorization['closureManifest'] == manifest_ref
    else:
        previous = load(pinned(manifest['previousVerification']))
        assert previous['cycle'] + 1 == manifest['cycle']
        assert previous['closureManifest'] == manifest['previousClosure']
        assert load(pinned(previous['authorization'])) == authorization
    assert authorization['ownerAuthorizationEvidence'].strip()
    reviewer = authorization['reviewer']
    assert all(reviewer[k] == value for k, value in REVIEWER.items())
    assert reviewer['agentId'].strip() and reviewer['sessionId'].strip()
    assert load(pinned(authorization['observedModel']))['reviewer'] == reviewer == index['reviewer']
    if manifest['cycle'] > 1:
        assert previous['reviewer'] == reviewer
    assert index['target'] == manifest['target'] and index['closureIdsSha256'] == manifest['closureIdsSha256']
    assert len(index['receipts']) == len(packets) and not index.get('descendants')
    known = values.keys()
    findings = {}
    context_findings = {}
    assigned = {i for packet in packets for i in packet['ids']}
    structured = verify_structured(manifest_ref, manifest, index, values, assigned)

    def add_findings(observations, recorded, allowed):
        for row in observations:
            identity = row['id']
            assert identity in allowed and identity not in recorded
            assert row['reviewedTargetUtf16Sha256'] == fingerprint(values[identity][1])
            assert isinstance(row['suggestedTarget'], str) and row['suggestedTarget'] != values[identity][1]
            assert row['reason'].strip() and set(row['dependencyIds']) <= known
            recorded[identity] = row

    for packet, receipt_ref in zip(packets, index['receipts']):
        receipt = load(pinned(receipt_ref))
        assert receipt['closureManifest'] == manifest_ref and receipt['reviewer'] == reviewer
        assert receipt['packet'] == packet['id'] and receipt['packetInputSha256'] == packet['sha256']
        assert receipt['reviewedIds'] == packet['ids'] and receipt['mandatoryRegressionIds'] == packet['mandatoryIds']
        assert receipt['reviewedTargetHashes'] == {i: fingerprint(values[i][1]) for i in packet['ids']}
        add_findings(receipt['findings'], findings, set(packet['ids']))
        add_findings(receipt.get('contextFindings', []), context_findings, known - assigned)
    for receipt_ref in index.get('findingAddenda', []):
        addendum = load(pinned(receipt_ref))
        assert addendum['closureManifest'] == manifest_ref and addendum['reviewer'] == reviewer
        number = addendum['packet']
        assert isinstance(number, int) and 1 <= number <= len(packets)
        sealed = index['receipts'][number - 1]
        assert addendum['sealedReceipt'] == sealed
        assert Path(receipt_ref['path']).parent == Path(sealed['path']).parent
        assert addendum['findings']
        add_findings(addendum['findings'], findings, set(packets[number - 1]['ids']))
    return {
        'schemaVersion': 1, 'locale': 'ar', 'cycle': manifest['cycle'], 'closureManifest': manifest_ref,
        'target': manifest['target'], 'closureIdsSha256': manifest['closureIdsSha256'],
        'glossaryFingerprint': manifest['currentGlossaryFingerprint'], 'reviewer': reviewer,
        'reviewedUnits': len(assigned), 'mandatoryRegressionsReviewed': sum(len(p['mandatoryIds']) for p in packets),
        'structuredReview': structured,
        'findings': list(findings.values()), 'contextFindings': list(context_findings.values()),
        'clean': not findings and not context_findings,
    }


def main():
    if not __debug__:
        raise RuntimeError('Independent review verification requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--authorization', type=Path)
    parser.add_argument('--index', type=Path)
    args = parser.parse_args()
    manifest_path = args.manifest.resolve()
    output = args.output.resolve()
    assert ROOT / 'dist' in output.parents and not output.exists()

    def reference(path):
        return {'path': str(path.resolve().relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    manifest_ref = reference(manifest_path)
    if args.authorization or args.index:
        assert args.authorization and args.index
        auth_ref, index_ref = map(reference, (args.authorization, args.index))
        report = verify(manifest_ref, load(pinned(auth_ref)), load(pinned(index_ref)))
        report.update(authorization=auth_ref, index=index_ref)
    else:
        manifest, packets, _ = preflight(manifest_ref)
        report = {'locale': 'ar', 'closureManifest': manifest_ref, 'target': manifest['target'],
                  'packets': len(packets), 'units': manifest['closureUnits'],
                  'mandatoryRegressions': manifest['mandatoryRegressionUnits'], 'semanticCoverageCredited': False}
    with output.open('xb') as stream:
        stream.write(encode(report))
    print(output)


if __name__ == '__main__':
    main()
