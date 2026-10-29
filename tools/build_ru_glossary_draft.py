#!/usr/bin/env python3
"""Assemble directly authored Russian glossary batches; never generate wording."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'localization/glossary/locales/ru'
SOURCE_SHA = '137dc08638889288c5a0ae22dd557b15034113ea394bf3ddd73dcd68b2541171'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def main():
    raw = (ROOT / 'localization/glossary/glossary.json').read_bytes()
    if digest(raw) != SOURCE_SHA:
        raise ValueError('Source glossary version changed')
    source = json.loads(raw, object_pairs_hook=unique)
    universe = [x['id'] for x in source]
    if len(set(universe)) != len(universe):
        raise ValueError('Duplicate source ID')
    authored = {}
    batches = []
    for path in sorted((OUT / 'draft-batches').glob('*.json')):
        data = path.read_bytes()
        batch = json.loads(data, object_pairs_hook=unique)
        if batch['locale'] != 'ru' or batch['sourceRawSha256'] != SOURCE_SHA:
            raise ValueError('Batch locale/source mismatch: ' + str(path))
        for entry in batch['entries']:
            if set(entry) != {'id', 'term', 'meaning'}:
                raise ValueError('Unexpected translated fields')
            identity = entry['id']
            if identity not in universe or identity in authored:
                raise ValueError('Unknown or duplicate ID: ' + identity)
            if any(not isinstance(entry[k], str) or not entry[k].strip()
                   for k in ('term', 'meaning')):
                raise ValueError('Empty translated field: ' + identity)
            authored[identity] = entry
        batches.append({'path': str(path.relative_to(ROOT)),
                        'sha256': digest(data), 'entries': len(batch['entries'])})
    ordered = [dict(entry, **authored[entry['id']]) for entry in source
               if entry['id'] in authored]
    # This is a Russian measurement/review projection, not a source-locale change.
    draft = {'sourceLocale': 'ru', 'entries': ordered}
    data = (json.dumps(draft, ensure_ascii=False, indent=2) + '\n').encode()
    (OUT / 'draft.json').write_bytes(data)
    state = {'schemaVersion': 1, 'locale': 'ru', 'status': 'draft; not accepted',
             'sourceRawSha256': SOURCE_SHA, 'sourceEntries': len(source),
             'draftedEntries': len(ordered), 'draftSha256': digest(data),
             'batches': batches, 'editorialLayersAccepted': 0,
             'sourceRosterReadiness': 'needs-review', 'publication': 'not performed'}
    # Rebuilding unchanged authored text must retain actual pinned review
    # evidence. Changed text never inherits a clean editorial count.
    previous = OUT / 'draft-state.json'
    coverage = OUT / 'review/coverage-index.json'
    if previous.exists() and coverage.exists():
        old = json.loads(previous.read_bytes(), object_pairs_hook=unique)
        coverage_raw = coverage.read_bytes()
        if (old.get('sourceRawSha256') == SOURCE_SHA
                and old.get('draftSha256') == digest(data)
                and old.get('reviewCoverageIndexSha256') == digest(coverage_raw)):
            index = json.loads(coverage_raw, object_pairs_hook=unique)
            if (index['sourceRawSha256'] != SOURCE_SHA
                    or index['targetDraftRawSha256'] != digest(data)):
                raise ValueError('Pinned review inputs differ')
            for key in ('editorialLayersAccepted', 'editorialScope',
                        'reviewCoverageIndex', 'reviewCoverageIndexSha256'):
                if key in old:
                    state[key] = old[key]
    (OUT / 'draft-state.json').write_text(json.dumps(state, indent=2) + '\n')
    print(f"Russian glossary draft: {len(ordered)}/{len(source)} entries")


if __name__ == '__main__':
    main()
