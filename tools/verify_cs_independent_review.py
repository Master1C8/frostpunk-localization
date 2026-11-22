#!/usr/bin/env python3
"""Bind Czech independent editorial receipts to the exact frozen review inputs."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from prepare_ar_editorial_closure import SUBTITLE_IDS, structured_text_evidence
from prepare_cs_semantic_baseline import fingerprint
from ru_editorial_review_sets import ids_hash
from verify_ar_independent_review import REVIEWER, manifest_output, verify_structured
from verify_cs_semantic_adjudication import pinned


def preflight(reference, locale='cs', read_ref=pinned):
    manifest = load(read_ref(reference))
    assert manifest['locale'] == locale and manifest['cycle'] == 1
    applied = load(read_ref(manifest['application']))
    baseline = load(read_ref(manifest['baseline']))
    assert applied['baseline'] == manifest['baseline'] and applied['afterLang'] == manifest['target']
    assert applied['source'] == baseline['source']
    for entry in manifest['inputs']:
        assert len(read_ref({k: entry[k] for k in ('path', 'sha256')})) == entry['bytes']

    def output(name):
        return manifest_output(reference, manifest, name)

    closure = load(output('closure.json'))
    scope = closure['closureIds']
    changed = applied['changedLang']
    mandatory_document = load(output('mandatory-regressions.json'))
    mandatory = set(mandatory_document['ids'])
    assert len(mandatory) == manifest['mandatoryRegressionUnits'] == len(mandatory_document['ids'])
    assert ids_hash(mandatory_document['ids']) == mandatory_document['idsSha256']
    assert len(set(scope)) == len(scope) == manifest['closureUnits']
    assert ids_hash(scope) == closure['closureIdsSha256'] == manifest['closureIdsSha256']
    assert scope == output('closure-ids.txt').decode().splitlines()
    assert changed == closure['changedIds'] == output('changed-ids.txt').decode().splitlines()
    assert len(set(changed)) == len(changed) == manifest['changedUnits']
    assert ids_hash(changed) == closure['changedIdsSha256']
    assert set(changed) | mandatory <= set(scope)
    assert set(scope) == set().union(*(set(item['ids']) for item in closure['components'].values()))
    source, target = (parse_lang(read_ref(ref)) for ref in (baseline['source'], manifest['target']))
    assert len(source) == len(target) == 23475
    assert [r['key'] for r in source] == [r['key'] for r in target]
    values = {f'english.lang:{i}': (a['value'], b['value'])
              for i, (a, b) in enumerate(zip(source, target))}
    native = load(read_ref(applied['native']['authored']))
    native_values = {e['id']: (e['source'], e['target']) for e in native['edits']}
    native_values.update({i: (e['value'], e['value']) for i, e in native['intentionalUnchanged'].items()})
    values.update(sorted(native_values.items(), key=lambda item: int(item[0].rsplit(':', 1)[1])))
    assert len(values) == 23479
    assigned = set(scope)
    review_rows = [load(line) for line in output('review-rows.jsonl').splitlines()]
    assert [r['id'] for r in review_rows] == scope == [i for i in values if i in assigned]
    by_id = {r['id']: r for r in review_rows}
    for identity, row in by_id.items():
        assert (row['source'], row['target']) == values[identity]
        for field in ('source', 'target'):
            assert fingerprint(row[field]) == row[field + 'Utf16Sha256']

    # Replay the structured worksheets from the exact compiled text.
    build = load(read_ref(applied['buildVerification']))
    assert build['compiledLangSha256'] == manifest['target']['sha256']
    glossary = output(f'glossary-{locale}.json')
    assert sha(glossary) == build['targetGlossaryLayerSha256'] and len(load(glossary)) == 328
    derived, = [r['derived'] for r in build['batches'] if 'headingsPath' in r['derived']]
    contract = load(read_ref({'path': str(DEFAULT_CONTRACT), 'sha256': derived['contractSha256']}))
    headings = load(read_ref({'path': derived['headingsPath'], 'sha256': derived['headingsSha256']}))
    original_target = parse_lang(read_ref(baseline['target']))
    assert [r['key'] for r in original_target] == [r['key'] for r in source]
    assert changed == [f'english.lang:{i}' for i, (a, b) in enumerate(zip(original_target, target))
                       if a['value'] != b['value']]
    for identity in changed:
        row = by_id[identity]
        old = original_target[row['ordinal']]['value']
        assert row['baselineTarget'] == old and row['baselineTargetUtf16Sha256'] == fingerprint(old)
    old_tracks = {i: {'target': original_target[int(i.rsplit(':', 1)[1])]['value']} for i in SUBTITLE_IDS}
    credits, tracks = structured_text_evidence(by_id, old_tracks, contract, headings)
    assert credits == [load(line) for line in output('editable-credit-headings.jsonl').splitlines()]
    assert tracks == load(output('timed-subtitle-cues.json'))
    assert manifest['structuredText'] == {
        'creditHeadingSpans': len(credits), 'timedSubtitleCues': sum(len(track['cues']) for track in tracks),
    }

    packets = load(output('packet-index.json'))
    assert [p['id'] for p in packets] == list(range(1, manifest['packets'] + 1))
    seen = set()
    for packet in packets:
        name = f"packet-{packet['id']:03}.jsonl"
        assert packet['path'] == name and packet['sha256'] == manifest['outputs'][name]['sha256']
        rows = [load(line) for line in output(name).splitlines()]
        ids = [r['id'] for r in rows]
        assert len(set(ids)) == len(ids) and seen.isdisjoint(ids) and ids == packet['ids']
        assert [i for i in ids if i in mandatory] == packet['mandatoryIds']
        assert rows == [by_id[i] for i in ids]
        seen.update(ids)
    assert seen == assigned
    structured_ids = SUBTITLE_IDS | {contract['sourceId']} | native_values.keys()
    assert structured_ids <= {p['ids'][0] for p in packets if len(p['ids']) == 1}
    return manifest, packets, values


def verify(reference, authorization, index):
    manifest, packets, values = preflight(reference)
    assert authorization['locale'] == index['locale'] == 'cs'
    assert authorization['closureManifest'] == index['closureManifest'] == reference
    for field in ('target', 'closureIdsSha256'):
        assert index[field] == manifest[field]
    assert authorization['ownerAuthorizationEvidence'].strip()
    reviewer = authorization['reviewer']
    assert all(reviewer[k] == value for k, value in REVIEWER.items())
    assert reviewer['agentId'].strip() and reviewer['sessionId'].strip()
    assert reviewer == index['reviewer'] == load(pinned(authorization['observedModel']))['reviewer']
    assert index['descendants'] == [] and len(index['receipts']) == len(packets)
    assigned = {i for packet in packets for i in packet['ids']}
    structured = verify_structured(reference, manifest, index, values, assigned)
    assert structured == manifest['structuredText']
    findings, context_findings = {}, {}

    def add(observations, recorded, allowed):
        for item in observations:
            identity = item['id']
            assert identity in allowed and identity not in recorded
            assert item['reviewedTargetUtf16Sha256'] == fingerprint(values[identity][1])
            assert isinstance(item['suggestedTarget'], str) and item['suggestedTarget'] != values[identity][1]
            assert item['reason'].strip() and set(item['dependencyIds']) <= values.keys()
            recorded[identity] = item

    for packet, receipt_ref in zip(packets, index['receipts']):
        receipt = load(pinned(receipt_ref))
        assert receipt['closureManifest'] == reference and receipt['reviewer'] == reviewer
        assert receipt['packet'] == packet['id'] and receipt['packetInputSha256'] == packet['sha256']
        assert receipt['reviewedIds'] == packet['ids'] and receipt['mandatoryRegressionIds'] == packet['mandatoryIds']
        assert receipt['reviewedSourceHashes'] == {i: fingerprint(values[i][0]) for i in packet['ids']}
        assert receipt['reviewedTargetHashes'] == {i: fingerprint(values[i][1]) for i in packet['ids']}
        add(receipt['findings'], findings, set(packet['ids']))
        add(receipt['contextFindings'], context_findings, values.keys() - assigned)
    return {
        'schemaVersion': 1, 'locale': 'cs', 'closureManifest': reference,
        'target': manifest['target'], 'closureIdsSha256': manifest['closureIdsSha256'],
        'glossaryFingerprint': manifest['currentGlossaryFingerprint'], 'reviewer': reviewer,
        'reviewedUnits': len(assigned), 'mandatoryRegressionsReviewed': manifest['mandatoryRegressionUnits'],
        'structuredReview': structured, 'findings': list(findings.values()),
        'contextFindings': list(context_findings.values()), 'clean': not findings and not context_findings,
    }


def main():
    if not __debug__:
        raise RuntimeError('Independent review verification requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--authorization', type=Path)
    parser.add_argument('--index', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()

    def reference(path):
        return {'path': str(path.resolve().relative_to(ROOT)), 'sha256': sha(path.read_bytes())}

    manifest = reference(args.manifest)
    if args.authorization is not None or args.index is not None:
        assert args.authorization and args.index and args.output
        bindings = {'authorization': reference(args.authorization), 'index': reference(args.index)}
        report = verify(manifest, *(load(pinned(ref)) for ref in bindings.values()))
        output = args.output.resolve()
        assert (ROOT / 'dist') in output.parents
        with output.open('xb') as stream:
            stream.write(encode({**report, **bindings}))
    else:
        meta, packets, _ = preflight(manifest)
        print(f"{meta['closureUnits']} frozen units, {len(packets)} packets, "
              f"{meta['mandatoryRegressionUnits']} mandatory regressions. Editorial review pending.")


if __name__ == '__main__':
    main()
