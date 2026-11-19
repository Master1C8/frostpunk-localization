#!/usr/bin/env python3
"""Verify Temple coverage modifier references in the stock Frostpunk assets."""

import argparse
from pathlib import Path
import struct

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import archive_records, read_payload


INVENTORY = ROOT / 'localization/source/english-occurrences.jsonl'
MODIFIER_GUID = bytes.fromhex('9623be2b1c0d6da2924f3fef4835c6e2')
MODIFIER_RESOURCE = 'configs/frostpunkmodifiersconfig.bin'
TEMPLE_RESOURCE = 'gameentities/buildings/sociotech/temple.binarytemplate'
TEMPLATE_ID = 'english.lang:15861'
LEVEL_IDS = [f'english.lang:{i}' for i in (12911, 12913, 12910, 12912, 12915, 12914)]
LEVEL_THRESHOLDS = (0.0, 0.001, 0.25, 0.5, 0.75, 1.0)
ASSETS = {
    'common': (MODIFIER_RESOURCE, 'e31d65111d67841e1e752080ad1d91b7e603338eaa7380a5a8302b27472b3351'),
    'templates': (TEMPLE_RESOURCE, '82b5d10b5e984d098dc9f6dea2a8b6cf1694608dfcfbc5c01a01dc124658f935'),
}


def inspect(resources):
    inventory = INVENTORY.read_bytes()
    rows = {row['id']: row for row in map(load, inventory.splitlines())}
    keys = {i: rows[i]['key'].encode() + b'\0' for i in [*LEVEL_IDS, TEMPLATE_ID]}
    covered = {}
    scans = {}
    for archive, (resource, expected_sha) in ASSETS.items():
        records = archive_records(resources, archive)
        primary, = [row for row in records if row['name'] == resource]
        scope = [row for row in records if archive == 'templates' or row['name'].startswith('configs/')]
        locations = []
        with (resources / f'{archive}.dat').open('rb') as stream:
            data = read_payload(stream, primary)
            assert sha(data) == expected_sha
            for row in scope:
                payload = data if row == primary else read_payload(stream, row)
                keys_found = {identity: payload.count(key) for identity, key in keys.items() if key in payload}
                guid_count = payload.count(MODIFIER_GUID)
                if keys_found or guid_count:
                    locations.append({'resource': row['name'], 'guidInstances': guid_count,
                                      'catalogKeyInstances': keys_found})
        expected_ids = LEVEL_IDS if archive == 'common' else [TEMPLATE_ID]
        assert locations == [{'resource': resource, 'guidInstances': 1,
                              'catalogKeyInstances': dict.fromkeys(expected_ids, 1)}]
        covered[archive] = data
        scans[archive] = {'entriesScanned': len(scope), 'matchingEntries': locations,
                          'record': primary, 'decodedSha256': expected_sha}
    modifier, temple = covered['common'], covered['templates']
    name = b'SOCIOTECH: Building_temple\0'
    type_name = b'FrostpunkPlaceModifier\0'
    identity_offset = modifier.index(MODIFIER_GUID)
    assert modifier[identity_offset-len(type_name):identity_offset] == type_name
    at_name = identity_offset + len(MODIFIER_GUID) + 1
    assert modifier[at_name:at_name+len(name)] == name
    template_offset = temple.index(MODIFIER_GUID)
    text_offset = temple.index(keys[TEMPLATE_ID])
    assert rows[TEMPLATE_ID]['value'].startswith('|#color=4ac5e8|{Level}|#defaultcolor| people')
    owner = b'FrostpunkPassiveEffectsComponentTemplate\0'
    assert temple.rindex(owner, 0, template_offset) < template_offset < text_offset
    levels = []
    for identity, expected in zip(LEVEL_IDS, LEVEL_THRESHOLDS):
        offset = modifier.index(keys[identity])
        assert modifier[offset-6:offset] == struct.pack('<f', expected) + b'\x01@'
        levels.append({'id': identity, 'keyOffset': offset, 'thresholdLittleEndianHex': modifier[offset-6:offset-2].hex(),
                       'threshold': expected, 'source': rows[identity]['value']})
    assert [entry['keyOffset'] for entry in levels] == sorted(entry['keyOffset'] for entry in levels)
    return {
        'schemaVersion': 1, 'contentVersion': '1.6.1', 'sharedCase': 'FP-DYNAMIC',
        'sourceInventory': {'path': str(INVENTORY.relative_to(ROOT)), 'sha256': sha(inventory)},
        'assets': scans, 'templateText': {'id': TEMPLATE_ID, 'keyOffset': text_offset,
                                         'componentType': owner[:-1].decode()},
        'modifier': {'guidHex': MODIFIER_GUID.hex(), 'name': name[:-1].decode(),
                     'modifierIdentityOffset': identity_offset, 'templeReferenceOffset': template_offset,
                     'storedLevels': levels},
        'boundary': 'Typed archive member, modifier identity, threshold data and catalog ownership are verified for the scanned assets. Runtime formatter dispatch, threshold selection and rendered output are unrun.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resources', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError('Source verification requires validation assertions')
    evidence = inspect(args.resources)
    with args.output.open('xb') as stream:
        stream.write(encode(evidence))


if __name__ == '__main__':
    main()
