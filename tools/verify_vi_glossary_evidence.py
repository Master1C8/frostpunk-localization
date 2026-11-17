#!/usr/bin/env python3
"""Reconcile retained Vietnamese glossary evidence with current canonical content."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk')
LOCAL = ROOT / 'localization/glossary/locales/vi'
EXT = ROOT / 'localization/glossary/readiness/2026-10-29/ru-source-proposal/locale-extensions'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def semantic(value):
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode())


def load(path):
    return json.loads(path.read_bytes())


def main():
    if not __debug__:
        raise RuntimeError('Evidence verification requires enabled assertions')
    cover_path = LOCAL / 'review/final-coverage.json'
    cover = load(cover_path)
    source = load(MASTER / 'glossary.json')
    candidate = load(LOCAL / 'candidate.json')['entries']
    target = load(MASTER / 'glossary-translations.json')['vi']
    ids = [item['id'] for item in source]
    assert len(ids) == len(set(ids)) == 328 and list(target) == ids
    assert [item['id'] for item in candidate] == ids[:316]
    assert cover['status'] == 'complete-clean' and not cover['unreadIds']
    assert not cover['truncationGaps'] and not cover['outstandingIssues']
    for name in ('candidate', 'authorNotes'):
        item = cover[name]
        assert digest((LOCAL / item['path']).read_bytes()) == item['sha256']
    receipts = {}
    for path, index in cover['receiptIndex'].items():
        raw = (LOCAL / path).read_bytes()
        assert digest(raw) == index['sha256']
        receipt = json.loads(raw)
        assert (receipt['layer'], receipt['dimension'], receipt['candidateRawSha256']) == (
            index['layer'], index['dimension'], index['snapshotCandidateSha256'])
        receipts[path] = receipt
    dimensions = {}
    assert set(cover['layers']) == {'layer1', 'layer2'}
    for layer, item in cover['layers'].items():
        assert set(item['dimensions']) == {'fidelity', 'native'}
        for dimension, part in item['dimensions'].items():
            entries = part['entries']
            assert [row['id'] for row in entries] == ids[:316]
            assert not part['unreadIds'] and not part['truncationGaps']
            retained, reread = part['retainedUnchangedIds'], part['newOrRevalidatedIds']
            assert len(set(retained)) == len(retained) and len(set(reread)) == len(reread)
            assert not set(retained) & set(reread) and set(retained) | set(reread) == set(ids[:316])
            for ordinal, row in enumerate(entries):
                receipt = receipts[row['receipt']]
                assert (receipt['layer'], receipt['dimension']) == (layer, dimension)
                matching = [x for x in receipt['reviewedEntries'] if x['id'] == row['id']]
                assert len(matching) == 1
                assert row['sourceSemanticSha256'] == matching[0]['sourceSemanticSha256'] == semantic(source[ordinal])
                assert row['targetSemanticSha256'] == matching[0]['targetSemanticSha256'] == semantic(candidate[ordinal])
                assert {k: v for k, v in candidate[ordinal].items() if k != 'id'} == target[row['id']]
            dimensions[layer + '/' + dimension] = {'ids': len(entries), 'retained': len(retained), 'reread': len(reread)}
    extension = load(EXT / 'vi.json')
    review = load(EXT / 'reviews/vi.json')
    assert list(extension) == ids[316:] and all(extension[key] == target[key] for key in extension)
    assert len(review['layers']) == 2
    for number, layer in enumerate(review['layers'], 1):
        assert layer['layer'] == number and layer['status'] == 'clean' and layer['ids'] == ids[316:]
    assert digest((MASTER / 'glossary.json').read_bytes()) == review['sourceRawSha256']
    assert digest((EXT / 'vi.json').read_bytes()) == review['targetExtensionRawSha256']
    print(json.dumps({
        'sourceRawSha256': digest((MASTER / 'glossary.json').read_bytes()),
        'localeCanonicalJsonSha256': semantic(target),
        'baselineReviewSha256': digest(cover_path.read_bytes()),
        'extensionReviewSha256': digest((EXT / 'reviews/vi.json').read_bytes()),
        'extensionRawSha256': digest((EXT / 'vi.json').read_bytes()),
        'entries': len(ids), 'receiptFilesVerified': len(receipts),
        'baselineDimensions': dimensions, 'extensionIdsPerLayer': len(extension),
        'boundary': 'Checks evidence identity and recorded coverage; does not reread content or establish independent editorial review.',
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
