#!/usr/bin/env python3
"""Verify the shared English inventory for Vietnamese without authoring text."""
import hashlib
import json
from pathlib import Path

from frostpunk_assets import build_lang, parse_lang
from frostpunk_native_strings import decode_macho, extract_strings

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'localization/locales/th/config.json'
EXECUTABLE = ROOT / 'dist/vi-synthetic-probe-20261118/Frostpunk.app/Contents/Resources/VNLocalizations/Frostpunk.original'
EXPECTED_EXECUTABLE = '0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca'
NATIVE = {
    'native.__ustring:20364802': 'Revealed sites: ',
    'native.__ustring:20365028': 'FEEDBACK',
    'native.__ustring:20365682': '(Invalid)',
    'native.__ustring:20365152': '24h',
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    if not __debug__:
        raise RuntimeError('Source verification requires enabled assertions')
    config = json.loads(CONFIG.read_bytes())
    inputs = config['source']['inputs']
    assert len({item['path'] for item in inputs}) == len(inputs)
    for item in inputs:
        assert digest((ROOT / item['path']).read_bytes()) == item['sha256'], item['path']
    lang = (ROOT / 'localization/assets/localizations/english.lang').read_bytes()
    rows = parse_lang(lang)
    inventory = [json.loads(line) for line in
                 (ROOT / 'localization/source/english-occurrences.jsonl').read_bytes().splitlines()]
    assert len(rows) == len(inventory) == 23475 and build_lang(rows) == lang
    for ordinal, (row, item) in enumerate(zip(rows, inventory)):
        assert row['ordinal'] == item['ordinal'] == ordinal
        assert item['id'] == f'english.lang:{ordinal}'
        assert (row['key'], row['value']) == (item['key'], item['value'])
    original = EXECUTABLE.read_bytes()
    assert digest(original) == EXPECTED_EXECUTABLE
    strings = extract_strings(original, decode_macho(original))
    by_id = {item['id']: item for item in strings}
    assert len(by_id) == len(strings)
    for identity, value in NATIVE.items():
        assert by_id[identity]['value'] == value and by_id[identity]['encoding'] == 'utf-16le'
    print(json.dumps({
        'sourceBindings': inputs,
        'orderedLangRecords': len(rows),
        'nativeDisplayIds': list(NATIVE),
        'originalExecutableSha256': EXPECTED_EXECUTABLE,
        'checks': ['All pinned input hashes match', 'All ordered IDs, keys and values match parsed LANG',
                   'LANG byte-exact reconstruction', 'Four native IDs and values match original executable'],
        'boundary': 'Native display classification is reused from the pinned source decision; runtime reachability is not proved.',
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
