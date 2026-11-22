#!/usr/bin/env python3
"""Replay a Czech editorial delta and verify exact receipts from the authorized reviewer."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from prepare_cs_independent_delta import prepare
from prepare_cs_semantic_baseline import fingerprint
from verify_ar_independent_review import REVIEWER, manifest_output, verify_structured
from verify_cs_semantic_adjudication import pinned


def preflight(reference, locale='cs'):
    manifest = load(pinned(reference))
    assert manifest['locale'] == locale and manifest['cycle'] >= 2
    replay, outputs, _ = prepare(manifest['correction'], locale)
    assert replay == manifest, 'Editorial delta does not match the correction inputs'
    for name, raw in outputs.items():
        assert manifest_output(reference, manifest, name) == raw
    packets = load(outputs['packet-index.json'])
    baseline = load(pinned(manifest['baseline']))
    source, target = (parse_lang(pinned(item)) for item in (baseline['source'], manifest['target']))
    assert len(source) == len(target) == 23475
    values = {f'english.lang:{i}': (a['value'], b['value']) for i, (a, b) in enumerate(zip(source, target))}
    native = load(outputs['native-authored.json'])
    values.update({row['id']: (row['source'], row['target']) for row in native['edits']})
    values.update({key: (row['value'], row['value']) for key, row in native['intentionalUnchanged'].items()})
    assert len(values) == 23479
    return manifest, packets, values


def verify(reference, authorization, index):
    manifest, packets, values = preflight(reference)
    previous = load(pinned(manifest['previousVerification']))
    assert load(pinned(previous['authorization'])) == authorization
    assert index['closureManifest'] == reference and authorization['locale'] == index['locale'] == 'cs'
    assert previous['closureManifest'] == manifest['previousClosure'] and not previous['clean']
    reviewer = authorization['reviewer']
    assert all(reviewer[k] == value for k, value in REVIEWER.items())
    assert reviewer == index['reviewer'] == previous['reviewer'] == load(pinned(authorization['observedModel']))['reviewer']
    assert index['descendants'] == [] and len(index['receipts']) == len(packets)
    assert index['target'] == manifest['target']
    assert index['closureIdsSha256'] == manifest['closureIdsSha256']
    assert index['reviewIdsSha256'] == manifest['reviewIdsSha256']

    assigned = {i for packet in packets for i in packet['ids']}
    assert len(assigned) == manifest['reviewUnits']
    structured = verify_structured(reference, manifest, index, values, assigned)
    assert structured == manifest['structuredReview']
    findings, context = {}, {}

    def add(items, recorded, allowed):
        for item in items:
            i = item['id']
            assert i in allowed and i not in recorded
            assert item['reviewedTargetUtf16Sha256'] == fingerprint(values[i][1])
            assert isinstance(item['suggestedTarget'], str) and item['suggestedTarget'] != values[i][1]
            assert item['reason'].strip() and set(item['dependencyIds']) <= values.keys()
            recorded[i] = item

    for packet, receipt_ref in zip(packets, index['receipts']):
        receipt = load(pinned(receipt_ref))
        assert receipt['closureManifest'] == reference and receipt['reviewer'] == reviewer
        assert receipt['packet'] == packet['id'] and receipt['packetInputSha256'] == packet['sha256']
        assert receipt['reviewedIds'] == packet['ids'] and receipt['mandatoryRegressionIds'] == packet['mandatoryIds']
        ids = packet['ids']
        assert receipt['reviewedSourceHashes'] == {i: fingerprint(values[i][0]) for i in ids}
        assert receipt['reviewedTargetHashes'] == {i: fingerprint(values[i][1]) for i in ids}
        add(receipt['findings'], findings, set(ids))
        add(receipt['contextFindings'], context, values.keys() - assigned)
    mandatory = sum(len(p['mandatoryIds']) for p in packets)
    assert mandatory == manifest['mandatoryRegressionReviewUnits']
    return {
        'schemaVersion': 1, 'locale': 'cs', 'cycle': manifest['cycle'], 'closureManifest': reference,
        'target': manifest['target'], 'closureIdsSha256': manifest['closureIdsSha256'],
        'reviewIdsSha256': manifest['reviewIdsSha256'], 'glossaryFingerprint': manifest['currentGlossaryFingerprint'],
        'previousVerification': manifest['previousVerification'], 'reviewer': reviewer, 'reviewedUnits': len(assigned),
        'mandatoryRegressionsReviewed': mandatory, 'structuredReview': structured,
        'findings': list(findings.values()), 'contextFindings': list(context.values()), 'clean': not findings and not context,
    }


def main():
    if not __debug__:
        raise RuntimeError('Delta verification requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--authorization', type=Path)
    parser.add_argument('--index', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()

    def ref(path):
        return {'path': str(path.resolve().relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    manifest_ref = ref(args.manifest)
    if args.authorization or args.index:
        assert args.authorization and args.index and args.output
        auth, index = (ref(path) for path in (args.authorization, args.index))
        result = verify(manifest_ref, load(pinned(auth)), load(pinned(index)))
        output = args.output.resolve()
        assert (ROOT / 'dist') in output.parents
        with output.open('xb') as stream:
            stream.write(encode(dict(result, authorization=auth, index=index)))
    else:
        info, _, _ = preflight(manifest_ref)
        print(f"{info['reviewUnits']} Czech delta review units across {info['packets']} packets")


if __name__ == '__main__':
    main()
