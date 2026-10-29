#!/usr/bin/env python3
"""Audit stored English against L10n identities; never infer runtime reachability.

Only the L10n name pool and its ID/offset table are decoded. The metadata tail
remains opaque. Other languages supply key identities, never source wording.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile

from frostpunk_assets import build_lang, parse_lang

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse_catalog_names(data):
    if len(data) < 12:
        raise ValueError('short catalog header')
    pool_size, = struct.unpack_from('<I', data)
    end = 4 + pool_size
    if end + 4 > len(data):
        raise ValueError('catalog pool out of bounds')
    pool = data[4:end]
    if not pool or not pool.endswith(b'\0'):
        raise ValueError('unterminated catalog pool')
    names = {}
    pos = 0
    while pos < len(pool):
        stop = pool.index(b'\0', pos)
        if stop == pos:
            raise ValueError('empty catalog identity')
        names[pos] = pool[pos:stop].decode('utf8', 'surrogateescape')
        pos = stop + 1
    if len(set(names.values())) != len(names):
        raise ValueError('duplicate catalog name')
    count, = struct.unpack_from('<I', data, end)
    table_end = end + 4 + count * 8
    if table_end + 4 > len(data):
        raise ValueError('catalog identity table out of bounds')
    if count != len(names):
        raise ValueError('catalog identity count mismatch')
    result, ids, offsets = [], set(), set()
    for ordinal in range(count):
        identity, offset = struct.unpack_from('<II', data, end + 4 + ordinal * 8)
        if identity in ids:
            raise ValueError('duplicate catalog numeric identity')
        if offset not in names or offset in offsets:
            raise ValueError('invalid catalog name offset')
        ids.add(identity)
        offsets.add(offset)
        result.append({'ordinal': ordinal, 'numericId': identity,
                       'poolOffset': offset, 'key': names[offset]})
    tail_count, = struct.unpack_from('<I', data, table_end)
    if tail_count != count:
        raise ValueError('catalog metadata count mismatch')
    return result, table_end


def read_verified(name, receipts):
    path = ROOT / 'localization/assets/localizations' / name
    data = path.read_bytes()
    if sha(data) != receipts[name]['sha256']:
        raise ValueError('extraction receipt mismatch: ' + name)
    return data


def audit():
    receipt_path = ROOT / 'localization/assets/extraction-localizations.json'
    receipt = json.loads(receipt_path.read_text())['resources']
    receipts = {r['name']: r for r in receipt}
    if len(receipts) != len(receipt):
        raise ValueError('duplicate extraction receipt identity')
    source = read_verified('english.lang', receipts)
    english = parse_lang(source)
    if build_lang(english) != source:
        raise ValueError('English byte round trip mismatch')
    enkeys = [r['key'] for r in english]
    if len(enkeys) != len(set(enkeys)):
        raise ValueError('English duplicate keys require occurrence-level reconciliation')
    data = read_verified('l10n.bin', receipts)
    catalog, tail = parse_catalog_names(data)
    catalog_keys = {r['key'] for r in catalog}
    enset = set(enkeys)
    catalog_only_keys = catalog_keys - enset
    russian = parse_lang(read_verified('russian.lang', receipts))
    rukeys = {r['key'] for r in russian}
    if len(rukeys) != len(russian):
        raise ValueError('Russian duplicate keys require occurrence-level reconciliation')
    coverage = json.loads((ROOT / 'localization/source/consumer-coverage.json').read_text())
    ref_path = ROOT / 'localization/source/consumer-references.jsonl'
    h = hashlib.sha256()
    unknown = collections.Counter()
    catalog_reference_archives = collections.Counter()
    catalog_common_keys = set()
    catalog_reference_resources = set()
    for line in ref_path.open('rb'):
        h.update(line)
        row = json.loads(line)
        if row['catalogId'] is None:
            unknown[row['key']] += 1
            if row['key'] in catalog_only_keys:
                archive = row['resource'].split('/')[2]
                catalog_reference_archives[archive] += 1
                catalog_reference_resources.add(row['resource'])
                if archive == 'common':
                    catalog_common_keys.add(row['key'])
    if h.hexdigest() != coverage['referenceLedgerSha256']:
        raise ValueError('consumer reference ledger fingerprint mismatch')
    if len(unknown) != coverage['unknownReferenceKeys']:
        raise ValueError('consumer missing-key count mismatch')
    gaps = {
        'catalogKeysAbsentFromEnglish': [r for r in catalog if r['key'] not in enset],
        'englishKeysAbsentFromCatalog': [r['key'] for r in english if r['key'] not in catalog_keys],
        'russianOnlyKeys': [r['key'] for r in russian if r['key'] not in enset],
        'unresolvedReferenceKeys': [{'key': k, 'occurrences': n} for k, n in sorted(unknown.items())],
    }
    summary = {
        'schemaVersion': 1,
        'sourceLocale': 'en',
        'contentVersion': '1.6.1',
        'sourceEnglishSha256': sha(source),
        'l10nSha256': sha(data),
        'consumerReferenceSha256': h.hexdigest(),
        'englishRows': len(english),
        'catalogIdentities': len(catalog),
        'decodedCatalogPrefixBytes': tail,
        'opaqueMetadataTailBytes': len(data) - tail,
        'gaps': {k: len(v) for k, v in gaps.items()},
        'catalogOnlyKeysWithSerializedReferences': len(catalog_only_keys & unknown.keys()),
        'catalogOnlySerializedReferenceOccurrences': sum(unknown[k] for k in catalog_only_keys),
        'catalogOnlyReferenceOccurrencesByArchive': dict(catalog_reference_archives),
        'catalogOnlyReferenceResourceCount': len(catalog_reference_resources),
        'catalogOnlyKeysReferencedInCommon': len(catalog_common_keys),
        'russianOnlyKeysWithSerializedReferences': len((rukeys - enset) & unknown.keys()),
        'officialRussianUse': 'Key identities only; target values are neither emitted nor used as source wording.',
        'runtimeReachability': 'not established by byte references or catalog membership',
        'sourceCompleteness': 'needs-review; no claim that absent English identities are live or safely unused',
        'boundary': 'Verified extracted files, English byte round trip, catalog name/ID/offset prefix, and recorded reference identities. No metadata semantics, live consumer graph, game loader, rendering, or editorial certification.',
    }
    return summary, gaps


def regressions():
    pool = b'A\x92\0B\0'
    raw = struct.pack('<I', len(pool)) + pool + struct.pack('<I4II', 2, 42, 0, 77, 3, 2)
    rows, end = parse_catalog_names(raw)
    assert [r['key'].encode('utf8', 'surrogateescape') for r in rows] == [b'A\x92', b'B']
    assert end == len(raw) - 4
    cases = [(raw[:4] + pool[:-1] + b'x' + raw[4+len(pool):], 'unterminated catalog pool')]
    for index, value, message in [(0, 42, 'duplicate catalog numeric identity'),
                                  (1, 1, 'invalid catalog name offset')]:
        bad = bytearray(raw)
        struct.pack_into('<I', bad, 4 + len(pool) + 4 + 8 + index * 4, value)
        cases.append((bad, message))
    bad = bytearray(raw)
    struct.pack_into('<I', bad, len(raw) - 4, 1)
    cases.append((bad, 'catalog metadata count mismatch'))
    for data, expected in cases:
        try:
            parse_catalog_names(data)
        except ValueError as error:
            assert str(error) == expected, (str(error), expected)
        else:
            raise AssertionError('missing rejection: ' + expected)


def write_report(output, summary, gaps):
    """Commit by replacing the summary after its immutable ledger is available.

    A failure before summary replacement can leave an unreferenced ledger;
    the previous summary and the ledger it references remain intact.
    """
    output.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(gaps, ensure_ascii=True, indent=2) + '\n').encode()
    ledger_hash = sha(payload)
    ledger_name = 'catalog-gaps.' + ledger_hash + '.json'
    ledger = output / ledger_name
    try:
        with ledger.open('xb') as handle:
            handle.write(payload)
    except FileExistsError:
        if ledger.read_bytes() != payload:
            raise ValueError('existing immutable gap ledger differs')
    report = dict(summary, gapLedger=ledger_name, gapLedgerSha256=ledger_hash)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=output, prefix='.catalog-audit-', delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(json.dumps(report, indent=2) + '\n')
        os.replace(tmp, output / 'catalog-audit.json')
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
    return report


def report_failure_regression():
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory)
        first = write_report(out, {'generation': 1}, {'keys': ['first']})
        before = (out / 'catalog-audit.json').read_bytes()
        assert json.loads(before) == first
        with patch('os.replace', side_effect=OSError('injected before summary commit')):
            try:
                write_report(out, {'generation': 2}, {'keys': ['second']})
            except OSError as error:
                assert str(error) == 'injected before summary commit'
            else:
                raise AssertionError('failure injection was not exercised')
        assert (out / 'catalog-audit.json').read_bytes() == before
        assert sha((out / first['gapLedger']).read_bytes()) == first['gapLedgerSha256']
        second = write_report(out, {'generation': 2}, {'keys': ['second']})
        assert json.loads((out / 'catalog-audit.json').read_text()) == second
        assert sha((out / second['gapLedger']).read_bytes()) == second['gapLedgerSha256']
        assert sha((out / first['gapLedger']).read_bytes()) == first['gapLedgerSha256']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Write the compact report and exact gap ledger here.')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        regressions()
        report_failure_regression()
        print('PASS: legacy-byte identity and intended malformed-input rejections; injected failure between ledger and summary preserves the prior report, and retry commits the new report.')
        return
    summary, gaps = audit()
    if args.output:
        summary = write_report(args.output, summary, gaps)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
