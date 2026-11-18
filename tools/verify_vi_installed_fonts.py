#!/usr/bin/env python3
"""Measure Vietnamese bitmap ink and test source-font normalization equivalence."""
import argparse
from pathlib import Path
import struct
import subprocess
import unicodedata

import numpy as np

from build_es419_draft import ROOT, encode, load, sha
from build_th_bitmap_probe import GLYPH, WIDTH
from build_vi_probe import CONFIG, RESOURCE, TH, pinned, verify_bitmap
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config
from ru_vn_installer import sha as file_sha


def main():
    if not __debug__:
        raise RuntimeError('Installed font validation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build_path, output = ((ROOT / path).resolve() for path in (args.build, args.output))
    if output.exists() or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a new receipt under dist/')
    build_ref = {'path': str(build_path.relative_to(ROOT)), 'sha256': file_sha(build_path)}
    build = load(pinned(build_ref))
    install = load(pinned(build['installationReadBack']))
    assert install['package'] == build['package'] and install['readBack'] == 'passed'
    assert file_sha(ROOT / build['package']['path']) == build['package']['sha256']
    font = load(pinned(build['fonts']))
    assert (font['target'], font['native']) == (build['target'], build['native'])
    native = load(pinned(font['native']))
    rows = parse_lang(pinned(font['target']))
    values = {f"english.lang:{r['ordinal']}": r['value'] for r in rows}
    values.update((r['id'], r['target']) for r in native['edits'])
    values.update((i, r['value']) for i, r in native['intentionalUnchanged'].items())
    assert len(rows) == 23475 and len(values) == 23479
    non_nfc = [i for i, value in values.items() if not unicodedata.is_normalized('NFC', value)]

    config = load(pinned(font['probeConfiguration']))
    assert ROOT / font['probeConfiguration']['path'] == CONFIG
    thai = load(TH.read_bytes())
    previous = thai['probe']['previousLocales'] + [thai['runtimeIdentity']]
    project = custom_project_config(pinned(font['sourceProjectConfig']), [*previous, config['runtimeIdentity']])
    assert sha(project) == build['projectConfigSha256']
    role_mapping = {row['role']: row['face'] for row in font['roles']}
    assert role_mapping == config['runtimeIdentity']['fontFaceOverrides']
    resources = ROOT / install['app'] / RESOURCE
    records = {r['name']: r for r in archive_records(resources, 'common')}

    alphabet = {chr(int(value[2:], 16)) for value in font['atlasCodepoints']}
    vowels = 'aăâeêioôơuưyAĂÂEÊIOÔƠUƯY'
    tones = ('', '\u0300', '\u0301', '\u0303', '\u0309', '\u0323')
    nfc = sorted({unicodedata.normalize('NFC', vowel + tone) for vowel in vowels for tone in tones})
    assert len(nfc) == 144 and all(len(c) == 1 for c in nfc)
    nfd = [unicodedata.normalize('NFD', c) for c in nfc]
    primary = ROOT / font['primaryFont']['path']
    pinned(font['primaryFont'])
    shaper_input = ('\n'.join(nfc + nfd) + '\n').encode()
    reference = {}
    with (resources / 'common.dat').open('rb') as stream:
        assert read_payload(stream, records['project.configbin']) == project
        for name, record in font['faces'].items():
            raw = read_payload(stream, records[record['archivePath']])
            assert raw == pinned(record['asset'])
            height = verify_bitmap(raw, alphabet)
            offset = 16 + WIDTH * height * 4
            glyphs = {chr(row[7]): row for row in GLYPH.iter_unpack(raw[offset+4:-12])}
            pixels = np.frombuffer(raw, dtype=np.uint8, count=offset-16, offset=16).reshape(height, WIDTH, 4)
            line_height, _, _ = struct.unpack_from('<3f', raw, len(raw)-12)
            bounds = {}
            for char in nfc + ['Đ', 'đ']:
                left, right, top, bottom, advance, dx, dy, code, page, channel = glyphs[char]
                ink = np.where(pixels[int(top):int(bottom), int(left):int(right), 0] >= 128)[0]
                assert advance > 0 and page == 0
                bounds[char] = (dy + int(ink.min()), dy + int(ink.max()) + 1)
            top = min(y[0] for y in bounds.values())
            bottom = max(y[1] for y in bounds.values())
            assert 0 <= top < bottom <= line_height
            marks = {code: glyphs[chr(int(code[2:], 16))][4] for code in font['vietnameseNfdMarks']}
            assert marks and all(advance == 0 for advance in marks.values())
            shaped = subprocess.check_output([
                'hb-shape', str(primary), '--output-format=json', '--no-glyph-names',
                '--language=vi', '--direction=ltr', '--text-file=/dev/stdin',
                f"--variations=wght={record['weight']},wdth=100",
            ], input=shaper_input)
            shapes = [load(line) for line in shaped.splitlines()]
            assert len(shapes) == len(nfc) * 2
            assert all(a == b and a and all(row['g'] for row in a)
                       for a, b in zip(shapes[:len(nfc)], shapes[len(nfc):]))
            reference[name] = {
                'atlas': record['asset'], 'lineHeightPixelsAtEm64': line_height,
                'nfcInkRangePixelsAtEm64': [top, bottom],
                'nfcInkPerCharacter': bounds, 'nfdMarkAdvance': marks,
                'sourceFontNfcNfdPairsMatched': len(nfc), 'sourceFontHarfBuzzSha256': sha(shaped),
            }
    receipt = {
        'schemaVersion': 1, 'locale': 'vi', 'packageBuild': build_ref,
        'target': font['target'], 'native': font['native'], 'installedApp': install['app'],
        'installedProjectConfigSha256': sha(project), 'fontRoleMappings': role_mapping,
        'normalizedCorpusInspection': {'lang': len(rows), 'native': 4, 'nonNfcOwners': non_nfc,
                                       'textRewritten': False},
        'faces': reference, 'runtime': 'not run on this installed candidate',
        'limits': 'The bitmap line box is a static measurement. Source-font HarfBuzz equivalence does not establish engine NFD placement, line spacing or narrow-field fit.',
    }
    with output.open('xb') as stream:
        stream.write(encode(receipt))
    print(f'{len(values)} corpus units; {len(reference)} installed faces; {len(nfc)} paired forms per weight')


if __name__ == '__main__':
    main()
