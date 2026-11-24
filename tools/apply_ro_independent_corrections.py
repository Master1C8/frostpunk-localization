#!/usr/bin/env python3
"""Prepare a reproducible overlay from coordinator rulings on Romanian review findings."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from build_ro_draft import LOCALE, bind, pin
from frostpunk_assets import parse_lang
from rebind_source_classification import write_rebind_outputs
from verify_ro_independent_review import utf16_sha, verify


def adjudicated_overlay(closure_ref, review, adjudications, follow_through=()):
    manifest = load(pin(closure_ref).read_bytes())
    target = manifest['target']
    assert review['closureManifest'] == closure_ref and review['target'] == target
    rows = parse_lang(pin(target).read_bytes())
    receipts = review['packetReceipts']
    expected = {}
    for number, reference in enumerate(receipts, 1):
        packet = load(pin(reference).read_bytes())
        assert packet['packet'] == number
        for finding in packet['findings']:
            identity = finding['id']
            assert (number, identity) not in expected
            expected[number, identity] = finding
    seen = []
    rulings = {}
    for ruling_set in adjudications:
        assert ruling_set['scope'] == target and ruling_set['closureManifestSha256'] == closure_ref['sha256']
        covered = ruling_set['receipts']
        start = len(seen)
        assert covered and covered == receipts[start:start + len(covered)]
        seen.extend(covered)
        for disposition in ('accepted', 'rejected'):
            for ruling in ruling_set[disposition]:
                identity, packet = ruling['id'], ruling['reviewPacket']
                assert start < packet <= len(seen) and ruling['objectiveReason'].strip()
                finding = expected.pop((packet, identity))
                assert ruling['dependencies'] == finding['dependencyIds']
                assert identity not in rulings
                assert ('wording' in ruling) == (disposition == 'accepted')
                prefix, ordinal = identity.split(':', 1)
                assert prefix == 'english.lang', 'Native revisions require their own authored overlay and runtime binding'
                assert utf16_sha(rows[int(ordinal)]['value']) == ruling['reviewedTargetUtf16Sha256']
                rulings[identity] = ruling
    assert seen == receipts and not expected, 'Every independent finding needs exactly one coordinator decision'
    linked = {}
    for ruling in follow_through:
        identity, origin = ruling['id'], ruling['originFindingId']
        anchor = rulings[origin]
        assert 'wording' in anchor and identity in anchor['dependencies'] and identity not in rulings and identity not in linked
        prefix, ordinal = identity.split(':', 1)
        assert prefix == 'english.lang' and ruling['objectiveReason'].strip()
        assert utf16_sha(rows[int(ordinal)]['value']) == ruling['reviewedTargetUtf16Sha256']
        assert ruling['wording'] and origin in ruling['dependencies']
        linked[identity] = dict(ruling, reviewPacket=anchor['reviewPacket'])
    rulings.update(linked)
    ordered = [rulings[f'english.lang:{ordinal}'] for ordinal in range(len(rows))
               if f'english.lang:{ordinal}' in rulings]
    assert len(ordered) == len(rulings)
    edits = {r['id']: {'beforeUtf16Sha256': r['reviewedTargetUtf16Sha256'], 'wording': r['wording']}
             for r in ordered if 'wording' in r}
    return {'schemaVersion': 1, 'siteLocale': 'ro', 'model': manifest['model'],
            'baseLangSha256': target['sha256'], 'reviewClosure': closure_ref,
            'retainedIds': [r['id'] for r in ordered if 'wording' not in r],
            'edits': edits, 'adjudication': ordered}


def main():
    if not __debug__:
        raise RuntimeError('Independent correction compilation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--adjudications', type=Path, nargs='+', required=True)
    parser.add_argument('--follow-through', type=Path, help='Authorized coordinator wording for exact linked dependencies')
    parser.add_argument('--cycle', type=int, default=2)
    args = parser.parse_args()
    checkpoint_path = ROOT / 'localization/CHECKPOINT.json'
    checkpoint = checkpoint_path.read_bytes()
    state = load(checkpoint)['locales']['ro']
    key = 'independentReviewScope' if args.cycle == 2 else 'independentDeltaScope'
    closure_ref = state[key]['manifest']
    review = verify(closure_ref, args.directory.resolve(), allow_partial=False)
    frozen = {checkpoint_path: checkpoint}
    adjudications = []
    for path in args.adjudications:
        path = path.resolve(strict=True)
        assert path.is_relative_to(ROOT / 'dist') and path not in frozen
        frozen[path] = path.read_bytes()
        adjudications.append(load(frozen[path]))
    linked = []
    if args.follow_through is not None:
        path = args.follow_through.resolve(strict=True)
        assert path.is_relative_to(ROOT / 'dist') and path not in frozen
        frozen[path] = path.read_bytes()
        document = load(frozen[path])
        assert document['closureManifest'] == closure_ref and document['target'] == review['target']
        linked = document['decisions']
    overlay = adjudicated_overlay(closure_ref, review, adjudications, linked)
    overlay['packetReceipts'] = review['packetReceipts']
    for reference in review['packetReceipts']:
        path = pin(reference)
        frozen[path] = path.read_bytes()
        assert sha(frozen[path]) == reference['sha256']
    manifest = load(pin(closure_ref).read_bytes())
    assert args.cycle == manifest['cycle'] + 1
    previous_config = pin(manifest['configuration'])
    frozen[previous_config] = previous_config.read_bytes()
    assert sha(frozen[previous_config]) == manifest['configuration']['sha256']
    config = load(frozen[previous_config])
    prior = config.get('independentCorrections', [])
    assert len(prior) == args.cycle - 2 and config['model'] == overlay['model']
    output = LOCALE / f'audit/independent-corrections-cycle{args.cycle}.json'
    revision = LOCALE / f'translation-cycle{args.cycle}.json'
    assert not output.exists() and not revision.exists()
    raw = encode(overlay)
    config['independentCorrections'] = [*prior, {'path': str(output.relative_to(ROOT)), 'sha256': sha(raw)}]

    def write_new(path, data):
        with path.open('xb') as stream:
            stream.write(data)

    write_rebind_outputs({output: raw}, frozen, revision, encode(config), write_file=write_new)
    assert bind(output) == config['independentCorrections'][-1]
    print(f'{len(overlay["edits"])} edits, {len(overlay["retainedIds"])} retentions. Build with {revision}.')


if __name__ == '__main__':
    main()
