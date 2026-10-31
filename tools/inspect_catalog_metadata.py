#!/usr/bin/env python3
"""Preserve a source-bound, read-only catalog metadata inspection.

The output is an adjunct to the earlier catalog/reference audit. It never
adds translation IDs, imports foreign locale wording, or accepts source scope.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path

from frostpunk_catalog_metadata import decode_catalog, encode_catalog, bind_metadata

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SHA = 'bab8705a9e3b8f44b368420c2adf97c2ae5c6c48bc3d14315ccd253b33b8887f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
encode = lambda value: (json.dumps(value, ensure_ascii=True, indent=2)+'\n').encode()


def inspect():
    catalog_path = ROOT/'localization/assets/localizations/l10n.bin'
    raw = catalog_path.read_bytes()
    if sha(raw) != SOURCE_SHA:
        raise ValueError('unsupported catalog source fingerprint')
    inventory_path = ROOT/'localization/source/english-occurrences.jsonl'
    inventory_raw = inventory_path.read_bytes()
    rows = [json.loads(line) for line in inventory_raw.splitlines()]
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('ambiguous source occurrence identities')
    graph = decode_catalog(raw)
    if encode_catalog(graph) != raw:
        raise ValueError('catalog full reconstruction differs')
    bindings = bind_metadata(graph, rows)
    source = {r['id']: r for r in rows}
    annotations = []
    absent = []
    opaque_nonzero = []
    for record, binding in zip(graph['metadata'], bindings):
        if record['numericId'] != binding['numericId']:
            raise ValueError('catalog metadata binding alignment differs')
        for name, start in [('opaquePrefixHex', record['sourceStart']),
                            ('opaqueSuffixHex', record['sourceEnd']-34)]:
            for offset, value in enumerate(bytes.fromhex(record[name])):
                if value:
                    opaque_nonzero.append({'numericId': record['numericId'], 'key': binding['key'],
                                           'byteOffset': start+offset, 'byteValue': value,
                                           'meaning': 'uninterpreted opaque byte'})
        row = dict(binding, stringSlots=record['stringSlots'], dateStampText=record['dateStampText'])
        if any(text and text != '#AutoTranslated' for text in record['stringSlots']):
            original = source.get(binding['sourceId'])
            row['sourceValue'] = original['value'] if original else None
            annotations.append(row)
        if binding['sourceId'] is None:
            absent.append(row)
    files = {'annotations.json': encode(annotations), 'catalog-only-metadata.json': encode(absent)}
    report = {
        'schemaVersion': 1, 'status': 'complete static metadata decode; source/runtime acceptance pending',
        'sourceCatalog': {'path': str(catalog_path.relative_to(ROOT)), 'sha256': sha(raw)},
        'sourceInventory': {'path': str(inventory_path.relative_to(ROOT)), 'sha256': sha(inventory_raw)},
        'sourceLocale': 'en', 'game': 'Frostpunk', 'contentVersion': '1.6.1',
        'fileBytes': len(raw), 'nameEntries': len(graph['names']), 'metadataRecords': len(graph['metadata']),
        'metadataStart': graph['metadataOffset'], 'metadataBytes': len(raw)-graph['metadataOffset'],
        'completeEof': graph['metadata'][-1]['sourceEnd'] == len(raw), 'fullReconstruction': 'byte exact',
        'binding': 'Metadata index equals numeric catalog identity; name-table row ordinal is not the binding.',
        'nonemptyStringSlots': dict(collections.Counter(str(slot) for r in graph['metadata']
                                                      for slot, text in enumerate(r['stringSlots']) if text)),
        'dateShapedFields': sum(r['dateStampText'] is not None for r in graph['metadata']),
        'customAnnotationRecords': len(annotations), 'catalogOnlyEntries': len(absent),
        'catalogOnlyWithCustomAnnotations': sum(r['sourceId'] is None for r in annotations),
        'opaqueFixedBytes': 54*len(graph['metadata']), 'opaqueNonzeroBytes': opaque_nonzero,
        'metadataContentBoundary': 'Three string slots and optional date-shaped fields are fully enumerated. Fixed20/34-byte blocks remain opaque and unchanged. All nonzero fixed bytes are listed; they do not contain additional readable fallback prose.',
        'classificationLimit': 'Authoring notes and tags are contextual evidence, not substitute English player text. Slot labels, timestamps, flags and #AutoTranslated are not proof of visibility, obsolete content or valid runtime behavior. Catalog-only identities still have no stored English LANG value.',
        'inventoryEffect': 'No new asset discovered, no stored English text/ID/role changed, no target wording authored. The source archive inventory already includes this exact l10n.bin.',
        'foreignLocaleValuesRead': False,
        'outputFiles': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in files.items()},
        'dependencies': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in [
            Path(__file__).resolve(), ROOT/'tools/frostpunk_catalog_metadata.py',
            ROOT/'tools/audit_text_catalog.py']},
    }
    files['scan.json'] = encode(report)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT/'localization/source/review'):
        raise ValueError('metadata inspection output must stay in the canonical source review folder')
    files = inspect()
    if output.exists() and any((output/name).exists() for name in files):
        raise ValueError('existing immutable inspection outcome requires reconciliation')
    output.mkdir(parents=True, exist_ok=True)
    # Independent files, no rollback: scan.json is written last. On failure,
    # reconcile existing hashes instead of blindly repeating this invocation.
    for name, data in files.items():
        with (output/name).open('xb') as handle:
            handle.write(data)
    report = json.loads(files['scan.json'])
    print(json.dumps({key: report[key] for key in (
        'metadataRecords', 'completeEof', 'fullReconstruction', 'customAnnotationRecords',
        'catalogOnlyEntries', 'catalogOnlyWithCustomAnnotations', 'dateShapedFields')}))


if __name__ == '__main__':
    main()
