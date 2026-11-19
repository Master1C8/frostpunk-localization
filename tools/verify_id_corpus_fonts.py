#!/usr/bin/env python3
"""Check Indonesian text coverage against the actual installed bitmap font assets."""
import argparse
import math
from pathlib import Path
import struct
import unicodedata

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import pinned
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import project_font_rules

LOCALE = Path('localization/locales/id')
CONFIG = LOCALE / 'probe-config.json'
PICKER_FONT = 'fonts/notosanscjksc-medium.otf.binfont'
PICKER_PREFIX = 'UI/Menu/Settings/LanguageNames/'
GLYPH = struct.Struct('<7fHBB')


def alphabet(values):
    return set(''.join(values)) - set('\n\r\t')


def codes(characters):
    return [f'U+{ord(char):04X}' for char in sorted(characters)]


def bitmap(raw):
    _, version, pages = struct.unpack_from('<III', raw)
    assert version == 9 and 0 < pages < 255
    heights = struct.unpack_from(f'<{pages}I', raw, 12)
    offset = 12 + 4 * pages + sum(4096 * h * 4 for h in heights)
    count, = struct.unpack_from('<I', raw, offset)
    assert offset + 4 + GLYPH.size * count + 12 == len(raw)
    glyphs = {r[7]: r for r in GLYPH.iter_unpack(raw[offset + 4:-12])}
    assert len(glyphs) == count
    return heights, glyphs, struct.unpack_from('<3f', raw, len(raw) - 12)


def measure(raw, groups):
    heights, glyphs, tail = bitmap(raw)
    assert math.isfinite(tail[0]) and tail[0] > 0

    def supported(char):
        g = glyphs.get(ord(char))
        if g is None or not all(map(math.isfinite, g[:7])):
            return False
        left, right, top, bottom, advance, _, _, _, page, _ = g
        if char in {' ', '\u00a0'} and page == 255:
            return (left, right, top, bottom) == (0, 0, 0, 0) and advance > 0
        return (page < len(heights) and 0 <= left < right <= 4096
                and 0 <= top < bottom <= heights[page] and advance >= 0)

    return {
        'sha256': sha(raw), 'pageHeights': heights, 'fontTail': tail,
        'spaceAdvance': glyphs[32][4], 'nbspAdvance': glyphs[160][4],
        'coverage': {group: {'codepoints': len(chars), 'missing': codes(c for c in chars if not supported(c))}
                     for group, chars in groups.items()},
    }


def ref(path, expected=None):
    raw = (ROOT / path).read_bytes()
    digest = sha(raw)
    assert expected is None or expected == digest, path
    return {'path': str((ROOT / path).relative_to(ROOT)), 'sha256': digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if not __debug__ or not output.is_relative_to(ROOT / 'dist') or output.exists():
        raise ValueError('Use enabled assertions and a fresh receipt below dist/')

    build_ref = ref(args.build)
    build = load(pinned(build_ref))
    assert (build['authoredDispositions'], build['totalRecords']) == (23475, 23475)
    target = ref(build['artifact'], build['compiledLangSha256'])
    config_ref = ref(CONFIG)
    config = load(pinned(config_ref))
    translation = load((ROOT / LOCALE / 'translation.json').read_bytes())
    identity = config['runtimeIdentity']
    assert identity == translation['runtimeIdentity'] and identity['isoCode'] == 'id'
    state = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']['id']
    native = state['translation']['nativeStaticReadback']
    native_ref = ref(native['authored'], native['authoredSha256'])
    native_doc = load(pinned(native_ref))
    native_values = [r['target'] for r in native_doc['edits']]
    native_values += [r['value'] for r in native_doc['intentionalUnchanged'].values()]
    assert len(native_values) == 4
    project_ref, = [r for r in translation['source']['inputs'] if r['path'].endswith('/project.configbin')]
    roles = identity['fontFaceOverrides']
    assert set(roles) == {fields[1] for fields, _ in project_font_rules(pinned(project_ref))
                          if fields[0] == identity['fontReferenceLanguage']}
    stock_ref = ref('localization/discovery/fonts.json')
    stock = {r['font']: r['sha256'] for r in load(pinned(stock_ref))['fonts']}
    synthetic_ref = ref(state['fontProbe']['staticReceipt'], state['fontProbe']['staticReceiptSha256'])
    synthetic = load(pinned(synthetic_ref))

    resources = ROOT / config['baseApp'] / 'Contents/Resources'
    archive = {r['name']: r for r in archive_records(resources, 'common')}
    rows = parse_lang(pinned(target))
    assert len(rows) == 23475
    autonyms = [r for r in rows if r['key'].startswith(PICKER_PREFIX)]
    body = [r for r in rows if not r['key'].startswith((PICKER_PREFIX, 'CREDITS'))]
    credits = [r for r in rows if r['key'].startswith('CREDITS')]
    native_label = identity['nativeName']
    english_record, = [r for r in archive_records(resources, 'localizations') if r['name'] == 'english.lang']
    with (resources / 'localizations.dat').open('rb') as stream:
        english = parse_lang(read_payload(stream, english_record))
    prior_labels = [r['value'] for r in english[len(rows):]]
    assert all(r['key'].startswith(PICKER_PREFIX) for r in english[len(rows):])
    assert len(prior_labels) == 5
    groups = {
        'allLANG': alphabet(r['value'] for r in rows),
        'gameTextOutsideAutonymTableAndCredits': alphabet(r['value'] for r in body),
        'credits': alphabet(r['value'] for r in credits),
        'native': alphabet(native_values),
        'indonesianPickerLabel': alphabet([native_label]),
        'existingPickerLabels': alphabet([r['value'] for r in autonyms] + prior_labels),
    }

    faces = {}
    with (resources / 'common.dat').open('rb') as stream:
        for role, face in roles.items():
            name = f'fonts/{face}.binfont'
            coverage = measure(read_payload(stream, archive[name]), groups)
            assert coverage['sha256'] == stock[name] == synthetic['fontRoles'][name]['sha256']
            for group in ('gameTextOutsideAutonymTableAndCredits', 'credits', 'native', 'indonesianPickerLabel'):
                assert not coverage['coverage'][group]['missing'], (role, group, coverage)
            missing = {chr(int(code[2:], 16)) for code in coverage['coverage']['allLANG']['missing']}
            missing_owners = [r for r in rows if missing.intersection(r['value'])]
            assert all(r['key'].startswith(PICKER_PREFIX) for r in missing_owners)
            faces[role] = {'face': face, 'archivePath': name, **coverage,
                           'wholeLANGMissingOwners': [r['ordinal'] for r in missing_owners]}
        picker = measure(read_payload(stream, archive[PICKER_FONT]), {
            key: groups[key] for key in ('indonesianPickerLabel', 'existingPickerLabels')})
    assert picker['sha256'] == synthetic['pickerAssetSha256']
    assert not picker['coverage']['indonesianPickerLabel']['missing']

    receipt = {
        'schemaVersion': 1, 'locale': 'id', 'build': build_ref, 'target': target,
        'native': native_ref, 'probeConfiguration': config_ref, 'sourceProject': project_ref,
        'stockInventory': stock_ref, 'syntheticFontReceipt': synthetic_ref,
        'langUnits': len(rows), 'nativeUnits': len(native_values), 'roles': faces,
        'picker': {'archivePath': PICKER_FONT, **picker},
        'nonNFCOrdinals': [r['ordinal'] for r in rows if not unicodedata.is_normalized('NFC', r['value'])],
        'runtime': 'not-run on the complete target',
        'boundaries': [
            'Space and NBSP use a positive bitmap advance. Tab, CR and LF are layout controls.',
            'The four text faces cover every code point in the Indonesian content, credits and native strings.',
            'Per-face gaps in the complete LANG are limited to preserved built-in language names.',
            'The existing picker atlas covers the Indonesian label. Other picker names retain the base assets and routing; runtime fallback and shaping are unverified.',
            'Atlas coordinates, advances and stored line metrics do not establish actual clipping, wrapping or line spacing.',
        ],
    }
    with output.open('xb') as stream:
        stream.write(encode(receipt))
    print(f'{output}: {len(rows)} LANG, {len(native_values)} native, {len(faces)} game faces and existing picker')


if __name__ == '__main__':
    main()
