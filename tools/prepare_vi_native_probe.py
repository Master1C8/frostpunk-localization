#!/usr/bin/env python3
"""Prepare a detached synthetic native-label descriptor, without installing it."""
import json
from pathlib import Path

from build_es419_draft import ROOT, encode, sha
from build_es419_vn_candidate import RUNTIME_ORIGINAL, adapt_descriptor
from ru_vn_installer import sha as file_sha

OUT = ROOT / 'dist/vi-native-label-static-20261118'
APP = ROOT / 'dist/vi-synthetic-probe-20261118/Frostpunk.app'
CONFIG = ROOT / 'localization/locales/vi/probe-config.json'
TH_NATIVE = ROOT / 'localization/locales/th/native-text/authored.json'
DESCRIPTOR = 'Contents/Resources/VNLocalizations/locales.json'


def main():
    if not __debug__ or OUT.exists():
        raise ValueError('Use enabled assertions and a fresh output directory')
    config = json.loads(CONFIG.read_bytes())
    locale = config['runtimeIdentity']
    original = (APP / RUNTIME_ORIGINAL).read_bytes()
    original_hash = '0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca'
    assert sha(original) == original_hash
    descriptor = json.loads((APP / DESCRIPTOR).read_bytes())
    previous = ('RussianVN', 'LatinAmericanSpanishVN', 'TraditionalChineseTaiwanVN', 'ThaiVN')
    assert tuple(descriptor['languages']) == (*previous, locale['name'])
    existing = descriptor['languages'].pop(locale['name'])
    assert existing == {k: locale[k] for k in ('guidHex', 'referenceLanguage', 'isoCode')}
    native = json.loads(TH_NATIVE.read_bytes())
    assert native['sourceSha256'] == original_hash
    samples = {
        'native.__ustring:20364802': 'ẮẬỆ: ',
        'native.__ustring:20365028': 'ỚỢỰ',
        'native.__ustring:20365682': '(ẶỴ)',
    }
    assert {edit['id'] for edit in native['edits']} == samples.keys()
    for edit in native['edits']:
        edit['target'] = samples[edit['id']]
    native['locale'] = 'vi'
    raw, check = adapt_descriptor(original, descriptor, native, locale, previous_names=previous)
    result = json.loads(raw)
    custom = result['languages'][locale['name']]
    assert len(custom['nativeText']) == 3
    assert check['unchangedBytesOutsideTextSlots'] and check['instructionsAndMachOLayoutExact']
    assert set(check['changedSourceIds']) == samples.keys()
    for edit in custom['nativeText']:
        assert bytes.fromhex(edit['targetHex']).decode('utf-16le').rstrip('\0') == samples[edit['id']]
    assert all(result['languages'][name] == descriptor['languages'][name] for name in previous)
    OUT.mkdir()
    (OUT / 'locales.json').write_bytes(raw)
    receipt = {
        'status': 'detached fixed-slot read-back passed; not installed or rendered',
        'purpose': 'Synthetic glyph probes, not Vietnamese translation',
        'configSha256': file_sha(CONFIG),
        'originalExecutableSha256': original_hash,
        'baselineDescriptorSha256': file_sha(APP / DESCRIPTOR),
        'outputDescriptorSha256': sha(raw),
        'syntheticValues': samples,
        'unchangedSlot': 'native.__ustring:20365152',
        'nativePatchCheck': check,
        'limits': ['Native labels and glyph metrics have not been observed in the game.',
                   'The temporary patched byte array is not installed or saved.',
                   'Actual localized wording and the final corpus remain pending.'],
    }
    (OUT / 'receipt.json').write_bytes(encode(receipt))
    print(OUT / 'receipt.json')


if __name__ == '__main__':
    main()
