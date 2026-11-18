#!/usr/bin/env python3
"""Build both Vietnamese bitmap faces against a pinned LANG and native corpus."""
import argparse
from pathlib import Path
import string
import subprocess
import unicodedata

from PIL import ImageFont, __version__ as pillow_version, features

from build_es419_draft import ROOT, encode, load, sha
from build_th_bitmap_probe import EM, WIDTH, build_bitmap
from build_vi_probe import CONFIG, FONT_NAMES, TH, glyphs, pinned, verify_bitmap
from frostpunk_assets import parse_lang
from frostpunk_custom_locales import project_font_rules


def ref(path, raw):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(raw)}


def face(path):
    return ImageFont.truetype(str(path), EM, layout_engine=ImageFont.Layout.BASIC)


def normalized_characters(alphabet, form):
    return set(unicodedata.normalize(form, ''.join(sorted(alphabet))))


def main():
    if not __debug__:
        raise RuntimeError('Vietnamese font build requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corrections', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if output.exists() or not output.is_relative_to(ROOT / 'dist') or output == ROOT / 'dist':
        raise ValueError('Use a fresh output directory under dist/')

    corrections_path = (ROOT / args.corrections).resolve()
    corrections_raw = corrections_path.read_bytes()
    corrections = load(corrections_raw)
    assert corrections['locale'] == 'vi' and corrections['stage'] == 'editorial'
    target = parse_lang(pinned(corrections['newLang']))
    native = load(pinned(corrections['nativeAuthored']))
    assert len(target) == 23475 and native['locale'] == 'vi'
    native_values = [row['target'] for row in native['edits']]
    native_values.extend(row['value'] for row in native['intentionalUnchanged'].values())
    assert len(native_values) == 4
    corpus = set(''.join(row['value'] for row in target) + ''.join(native_values)) - {'\n'}
    assert all(32 <= ord(c) <= 0xFFFF and not unicodedata.category(c).startswith('C') for c in corpus)

    config_raw = CONFIG.read_bytes()
    config = load(config_raw)
    thai = load(TH.read_bytes())
    locale = config['runtimeIdentity']
    previous = thai['probe']['previousLocales'] + [thai['runtimeIdentity']]
    stock = [row['value'] for row in target if row['key'].startswith('UI/Menu/Settings/LanguageNames/')]
    assert len(stock) == 16
    autonyms = set(''.join(stock) + ''.join(row['nativeName'] for row in [*previous, locale]))
    vowels = 'aăâeêioôơuưyAĂÂEÊIOÔƠUƯY'
    tones = ('', '\u0300', '\u0301', '\u0303', '\u0309', '\u0323')
    vietnamese = {unicodedata.normalize('NFC', vowel + tone) for vowel in vowels for tone in tones}
    vietnamese.update('Đđ')
    decomposed = normalized_characters(vietnamese, 'NFD')
    alphabet = corpus | autonyms | vietnamese | decomposed | set(string.ascii_letters + string.digits + string.punctuation)
    alphabet.update((' ', '\N{NO-BREAK SPACE}'))

    primary_path = ROOT / config['font']['path']
    pinned(config['font'])
    primary_license = {'path': config['font']['license'], 'sha256': config['font']['licenseSha256']}
    pinned(primary_license)
    assert config['font']['spdx'] == 'OFL-1.1'
    missing = alphabet - glyphs(primary_path, alphabet)
    supplement_path = ROOT / 'localization/locales/th/fonts/supplementary-sources.json'
    supplement_raw = supplement_path.read_bytes()
    licenses = [primary_license]
    supplements = {}
    for resource in load(supplement_raw)['sources']:
        pinned(resource['subset'])
        assert resource['licenseSpdx'] == 'OFL-1.1'
        pinned(resource['license'])
        licenses.append(resource['license'])
        path = ROOT / resource['subset']['path']
        for char in glyphs(path, missing - supplements.keys()):
            supplements[char] = (face(path), resource['subset']['path'])
    thai_font = thai['probe']['referenceFont']
    pinned(thai_font)
    pinned(thai['probe']['license'])
    licenses.append(thai['probe']['license'])
    thai_path = ROOT / thai_font['path']
    thai_chars = glyphs(thai_path, missing - supplements.keys())
    if thai_chars:
        thai_face = face(thai_path)
        supplements.update({char: (thai_face, thai_font['path']) for char in thai_chars})
    assert missing == supplements.keys(), sorted(missing - supplements.keys())

    stock_project, = (row for row in thai['source']['inputs'] if row['path'].endswith('/project.configbin'))
    roles = locale['fontFaceOverrides']
    metrics = {role: suffix[-32:].hex() for (language, role, _), suffix in project_font_rules(pinned(stock_project))
               if language == locale['fontReferenceLanguage']}
    assert metrics.keys() == roles.keys() and set(roles.values()) == set(FONT_NAMES)
    outputs = {}
    stats = {}
    for filename, weight in zip(FONT_NAMES, (400, 700)):
        font = face(primary_path)
        font.set_variation_by_axes([weight, 100])
        raw = build_bitmap(font, alphabet, {char: source[0] for char, source in supplements.items()})
        height = verify_bitmap(raw, alphabet)
        ascender, descender = font.getmetrics()
        boxes = [font.getbbox(char, anchor='ls') for char in vietnamese]
        top = min(box[1] for box in boxes)
        bottom = max(box[3] for box in boxes)
        assert -top <= ascender and bottom <= descender
        name = filename.lower() + '.binfont'
        path = output / name
        outputs[path] = raw
        stats[filename] = {
            'asset': ref(path, raw), 'archivePath': 'fonts/' + name,
            'weight': weight, 'width': WIDTH, 'height': height, 'emPixels': EM,
            'fontAscender': ascender, 'fontDescender': descender,
            'vietnameseInkTopFromBaseline': top, 'vietnameseInkBottomFromBaseline': bottom,
            'atlasPaddingPassed': True,
        }

    output.mkdir()
    for path, raw in outputs.items():
        path.write_bytes(raw)
        assert path.read_bytes() == raw
    receipt = {
        'schemaVersion': 1, 'locale': 'vi', 'stage': 'fonts',
        'corrections': ref(corrections_path, corrections_raw),
        'target': corrections['newLang'], 'native': corrections['nativeAuthored'],
        'probeConfiguration': ref(CONFIG, config_raw),
        'sourceProjectConfig': stock_project,
        'roles': [{'role': role, 'face': filename, 'metricsSuffixHex': metrics[role]} for role, filename in roles.items()],
        'primaryFont': config['font'], 'supplementaryFonts': ref(supplement_path, supplement_raw),
        'thaiSupplement': thai_font, 'licenses': licenses,
        'langRecords': len(target), 'nativeUnits': len(native_values), 'stockAutonyms': len(stock),
        'literalCorpusCodepoints': len(corpus), 'atlasCodepoints': [f'U+{ord(c):04X}' for c in sorted(alphabet)],
        'vietnameseNfcCodepoints': len(vietnamese),
        'vietnameseNfdMarks': [f'U+{ord(c):04X}' for c in sorted(decomposed) if unicodedata.combining(c)],
        'fallbackByCodepoint': {f'U+{ord(c):04X}': supplements[c][1] for c in sorted(supplements)},
        'faces': stats, 'pillow': pillow_version, 'freetype': features.version_module('freetype2'),
        'harfBuzz': subprocess.check_output(['hb-shape', '--version'], text=True).splitlines()[0],
        'preservation': 'Full literal corpus scanned without normalizing or rewriting LANG or native text.',
        'runtime': 'not run for these faces and corpus',
        'limits': 'NFD marks have individual glyphs. Combining placement, line spacing, narrow fields, picker shaping, and native rendering require game observation.',
    }
    (output / 'receipt.json').write_bytes(encode(receipt))
    print(f'{len(alphabet)} codepoints in each face across four mapped roles')


if __name__ == '__main__':
    main()
