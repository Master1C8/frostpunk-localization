#!/usr/bin/env python3
"""Merge only the owner-approved twelve glossary IDs, without generating wording.

Each output is replaced atomically; the pair is not a filesystem transaction.
After interruption, either output may contain the accepted old or exact new bytes.
Rerunning reconciles those states; any other state is refused before writing.
Editorial receipts attest human/model readings, not this structural validator.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MASTER = Path('/Users/antonkrutov/Desktop/SiteForMods')
PROPOSAL = ROOT / 'localization/glossary/readiness/2026-10-29/ru-source-proposal'
SOURCE_SHA = '137dc08638889288c5a0ae22dd557b15034113ea394bf3ddd73dcd68b2541171'
BASELINE_SHA = '4d9cce9a0ef8d67acea343adfcbba8272ac1171c5ff9cef29333cf02f53e3bcf'
BASELINE_COMMIT = '7cfb9b3421d0bd1e780d52db6aee59af626ce669'
SOURCE_BASELINE_SHA = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'duplicate JSON key: {key}')
        result[key] = value
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique_object)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def baseline_file(name, expected_sha):
    data = subprocess.check_output(
        ['git', 'show', f'{BASELINE_COMMIT}:localization/glossary/{name}'], cwd=ROOT)
    require(sha(data) == expected_sha, f'committed baseline differs: {name}')
    return data


def prepare():
    source_path = MASTER / 'data/games/frostpunk/glossary.json'
    source_bytes = source_path.read_bytes()
    require(sha(source_bytes) == SOURCE_SHA, 'approved source raw SHA differs')
    require(source_bytes == (ROOT / 'localization/glossary/glossary.json').read_bytes(),
            'game source snapshot differs')
    source = decode(source_bytes)
    require(isinstance(source, list) and len(source) == 328, 'source must contain 328 entries')
    ids = [e['id'] for e in source]
    require(len(set(ids)) == len(ids), 'duplicate source ID')
    source_baseline = decode(baseline_file('glossary.json', SOURCE_BASELINE_SHA))
    require(source[:316] == source_baseline, 'existing source entries changed')
    additions = ids[316:]
    baseline_bytes = baseline_file('glossary-translations.json', BASELINE_SHA)
    require(sha(baseline_bytes) == BASELINE_SHA, 'accepted target baseline raw SHA differs')
    baseline = decode(baseline_bytes)
    completion = decode((ROOT / 'localization/glossary/translation-completion.json').read_bytes())
    require(completion['targetAggregateRawSha256'] == BASELINE_SHA,
            'baseline editorial completion does not match')
    require(len(baseline) == 19, 'exactly nineteen baseline locales required')
    extensions = PROPOSAL / 'locale-extensions'
    require({p.stem for p in extensions.glob('*.json')} == set(baseline),
            'missing or extra extension locale')
    reviews = {}
    merged = {}
    for locale, old in baseline.items():
        require(list(old) == ids[:316], f'{locale}: old ID order differs')
        extension_bytes = (extensions / f'{locale}.json').read_bytes()
        extension = decode(extension_bytes)
        require(list(extension) == additions, f'{locale}: extension ID order differs')
        for key, value in extension.items():
            require(isinstance(value, dict) and set(value) == {'term', 'meaning'},
                    f'{locale}/{key}: unexpected fields')
            require(all(isinstance(s, str) and s.strip() == s and s for s in value.values()),
                    f'{locale}/{key}: empty or edge-whitespace value')
            require(not any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF or
                            0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069
                            for s in value.values() for c in s),
                    f'{locale}/{key}: unintended control or surrogate')
        review_path = extensions / 'reviews' / f'{locale}.json'
        review_bytes = review_path.read_bytes()
        review = decode(review_bytes)
        require(review['locale'] == locale and review['sourceRawSha256'] == SOURCE_SHA and
                review['targetExtensionRawSha256'] == sha(extension_bytes) and
                review['baselineTargetAggregateRawSha256'] == BASELINE_SHA,
                f'{locale}: review input binding differs')
        require(review['readyForMerge'] is True and len(review['layers']) == 2 and
                all(l['status'] == 'clean' and l['ids'] == additions for l in review['layers']),
                f'{locale}: incomplete two-layer receipt')
        merged[locale] = {**old, **extension}
        require(list(merged[locale]) == ids and
                all(merged[locale][key] == value for key, value in old.items()),
                f'{locale}: baseline changed during merge')
        reviews[locale] = {'extensionRawSha256': sha(extension_bytes),
                           'reviewRawSha256': sha(review_bytes),
                           'retainedEntries': 316, 'appendedEntries': 12}
    return baseline_bytes, encoded(merged), reviews


def sync_outputs(paths, old, new, after_first=None):
    """Preflight both files; reconcile exact old/new states without rollback."""
    before = [p.read_bytes() for p in paths]
    for path, data in zip(paths, before):
        require(data in (old, new), f'unexpected output state; no writes: {path}')
    changed = []
    for index, (path, data) in enumerate(zip(paths, before)):
        require(path.read_bytes() == data, f'output changed since preflight: {path}')
        if data != new:
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent,
                        prefix='.frostpunk-glossary-extension-', delete=False) as f:
                    temporary = Path(f.name)
                    f.write(new)
                    f.flush()
                    os.fsync(f.fileno())
                os.chmod(temporary, path.stat().st_mode & 0o777)
                require(path.read_bytes() == data, f'output changed before replace: {path}')
                os.replace(temporary, path)
                changed.append(str(path))
            finally:
                if temporary is not None and temporary.exists():
                    temporary.unlink()
        require(path.read_bytes() == new, f'output read-back differs: {path}')
        if index == 0 and after_first:
            after_first()
    require(all(p.read_bytes() == new for p in paths), 'final output pair differs')
    return changed


def self_test():
    def interrupted():
        raise OSError('injected failure after first output')
    with tempfile.TemporaryDirectory(prefix='frostpunk-glossary-merge-') as d:
        paths = [Path(d) / 'canonical.json', Path(d) / 'snapshot.json']
        old, new = b'old\n', b'new\n'
        for p in paths:
            p.write_bytes(old)
        try:
            sync_outputs(paths, old, new, interrupted)
        except OSError as e:
            require(str(e) == 'injected failure after first output', 'wrong failure boundary')
        else:
            raise AssertionError('failure injection did not execute')
        require([p.read_bytes() for p in paths] == [new, old], 'partial state differs')
        require(sync_outputs(paths, old, new) == [str(paths[1])], 'retry did not resume partial state')
        require(all(p.read_bytes() == new for p in paths), 'first completed application differs')
        require(sync_outputs(paths, old, new) == [], 'unchanged repeat wrote files')
        paths[0].write_bytes(old)
        paths[1].write_bytes(b'unexpected\n')
        try:
            sync_outputs(paths, old, new)
        except ValueError as e:
            require(str(e).startswith('unexpected output state; no writes:'), 'wrong rejection')
        else:
            raise AssertionError('unknown state accepted')
        require(paths[0].read_bytes() == old, 'preflight failure mutated first output')
        try:
            decode('{"id":1,"id":2}')
        except ValueError as e:
            require(str(e) == 'duplicate JSON key: id', 'wrong duplicate-key rejection')
        else:
            raise AssertionError('duplicate JSON key accepted')
        require(decode('{"id":1}') == {'id': 1}, 'positive JSON control failed')
    print('PASS: interrupted pair reconciles; unknown state rejects before writes; repeat is unchanged; duplicate JSON keys reject')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    old, new, reviews = prepare()
    outputs = [MASTER / 'data/games/frostpunk/glossary-translations.json',
               ROOT / 'localization/glossary/glossary-translations.json']
    for p in outputs:
        require(p.read_bytes() in (old, new), f'unexpected output state: {p}')
    result = {'schemaVersion': 1, 'sourceRawSha256': SOURCE_SHA,
              'baselineCommit': BASELINE_COMMIT,
              'baselineTargetAggregateRawSha256': BASELINE_SHA,
              'targetAggregateRawSha256': sha(new), 'localeCount': 19,
              'entriesPerLocale': 328, 'appendedEntries': 228,
              'retainedEntriesExact': 19 * 316, 'locales': reviews,
              'scope': 'Local append-only integration; no publication or game-text translation',
              'editorialEvidence': 'Accepted unchanged baseline plus two coordinator self-audit layers per twelve-entry extension',
              'writeBoundary': 'Atomic per output, not a pair transaction; exact old/new states reconcile on retry; receipt written last',
              'mode': 'apply' if args.apply else 'dry-run'}
    if args.apply:
        result['changedOutputs'] = sync_outputs(outputs, old, new)
        (PROPOSAL / 'locale-extension-integration.json').write_bytes(encoded(result))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
