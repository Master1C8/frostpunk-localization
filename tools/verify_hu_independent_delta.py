#!/usr/bin/env python3
"""Replay Hungarian editorial delta inputs and exact independent review receipts."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load
from record_hu_editorial_packets import read_notes, receipt, reference
from ru_editorial_review_sets import ids_hash
from verify_ar_independent_review import manifest_output
from verify_cs_independent_delta import preflight


def verify(dossier, references):
    manifest, packets, values = preflight(dossier, 'hu')
    notes = read_notes(dossier, manifest, references)
    assert len(notes) == len(packets), 'Independent correction reread is incomplete'
    reviewed = []
    findings = []
    mandatory = set()
    worksheets = set()
    for packet, note in zip(packets, notes):
        worksheet = note['reviewedWorksheet']
        assert note == receipt(dossier, manifest, packet, note['observation'], note['findings'],
                               worksheet['path'] if worksheet else None)
        reviewed.extend(note['reviewedIds'])
        mandatory.update(note['mandatoryRegressionIds'])
        if worksheet:
            worksheets.add(worksheet['path'])
        for finding in note['findings']:
            assert set(finding['dependencyIds']) <= values.keys()
            findings.append(finding)
    expected = manifest_output(dossier, manifest, 'review-ids.txt').decode().splitlines()
    assigned = set(reviewed)
    assert len(assigned) == len(reviewed) == len(expected) == manifest['reviewUnits']
    assert assigned == set(expected) and ids_hash(expected) == manifest['reviewIdsSha256']
    assert len(mandatory) == manifest['mandatoryRegressionReviewUnits']
    assert ('editable-credit-headings.jsonl' in worksheets) == bool(manifest['structuredReview']['creditHeadingSpans'])
    assert ('timed-subtitle-cues.json' in worksheets) == bool(manifest['structuredReview']['timedSubtitleCues'])
    return {
        'closureManifest': dossier, 'reviewedTarget': manifest['target'], 'native': manifest['native'],
        'previousVerification': manifest['previousVerification'], 'reviewedUnits': len(reviewed),
        'mandatoryRegressionsReviewed': len(mandatory), 'structuredReview': manifest['structuredReview'],
        'reviewIdsSha256': manifest['reviewIdsSha256'], 'findings': findings, 'reviewReceipts': references,
        'status': 'findings' if findings else 'clean',
    }


def main():
    if not __debug__:
        raise RuntimeError('Independent delta replay requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    dossier = reference(args.manifest)
    assert dossier['sha256'] == args.manifest_sha256
    folder = args.directory.resolve()
    assert (ROOT / 'dist') in folder.parents and folder != args.manifest.resolve().parent
    output = folder / 'verification.json'
    assert not output.exists()
    references = [reference(path) for path in sorted(folder.glob('review-*.json'))]
    report = verify(dossier, references)
    with output.open('xb') as stream:
        stream.write(encode(report))
    print(f"{report['reviewedUnits']} Hungarian delta units verified; {len(report['findings'])} findings.")


if __name__ == '__main__':
    main()
