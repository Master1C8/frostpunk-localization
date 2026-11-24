#!/usr/bin/env python3
"""Build the Hindi bitmap atlases from a full, pinned logical LANG."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import string
import subprocess
import unicodedata

from fontTools.ttLib import TTFont
from PIL import ImageFont

from build_es419_draft import sha
from build_hi_cluster_probe import (
    DEVANAGARI, LATIN_FONT, LATIN_SHA256, build_alias_font, segments, signature,
)
from build_hi_probe import LOCALE
from build_th_bitmap_probe import EM, build_bitmap
from frostpunk_assets import build_lang, parse_lang
from verify_hi_special_preparation import ROOT, read_pinned
from verify_id_corpus_fonts import bitmap, measure


NATIVE_AUTONYMS = {
    'Arabic': 'عربی',
    'Chinese': '中文',
    'Farsi': 'فارسی',
    'Japanese': '日本語',
    'Korean': '한국어',
}
AUTONYM_PREFIX = 'UI/Menu/Settings/LanguageNames/'
VARIANT = 'hindi-vn.ttf'
PUA_START = 0xE000
PUA_LIMIT = 0xF900


def shape_corpus(font, words):
    pieces = {word: segments(word) for word in sorted(words)}
    graphemes = sorted({piece for word in pieces.values() for piece in word})
    texts = sorted(set(words) | set(graphemes))
    command = [
        'hb-shape', '--direction=ltr', '--language=hi', '--script=deva', '--cluster-level=0',
        '--no-glyph-names', '--output-format=json', str(font),
    ]
    encoded = ('\n'.join(texts) + '\n').encode()
    results = [json.loads(line) for line in subprocess.check_output(command, input=encoded).splitlines()]
    runs = dict(zip(texts, results, strict=True))
    for text, glyphs in runs.items():
        if not glyphs or any(not glyph['g'] or glyph['ay'] for glyph in glyphs):
            raise ValueError(f'Unexpected shaped glyphs for {text!r}')
    for word, parts in pieces.items():
        if signature(runs[word]) != [part for g in parts for part in signature(runs[g])]:
            raise ValueError(f'Grapheme composition differs for {word!r}: {sorted(words[word])}')
    return {g: runs[g] for g in graphemes}, pieces


def build_assets(lang, native, output):
    target = read_pinned(lang)
    rows = parse_lang(target)
    assert len(rows) == 23475 and build_lang(rows) == target
    author = json.loads(read_pinned(native))
    assert author['locale'] == 'hi' and len(author['values']) == 4
    source_font = read_pinned(author['font'])
    font_path = ROOT / author['font']['path']
    latin_ref = {'path': LATIN_FONT, 'sha256': LATIN_SHA256}
    read_pinned(latin_ref)
    license_path = font_path.with_name('OFL.txt')
    license_text = license_path.read_bytes()
    assert b'SIL Open Font License, Version 1.1' in license_text

    words = defaultdict(set)
    # Physical keys, dynamic player-generated Latin text, and common punctuation
    # can reach this face without appearing literally in a Hindi authored value.
    alphabet = set(string.printable) - set(string.whitespace) | {' ', '\u00a0', '−', '°'}
    separate = {}
    values = [(f'english.lang:{r["ordinal"]}', r['key'], r['value']) for r in rows]
    values.extend((identity, None, item['value']) for identity, item in author['values'].items())
    values.append(('HindiVN-autonym', None, LOCALE['nativeName']))
    for identity, key, value in values:
        name = key.removeprefix(AUTONYM_PREFIX) if key and key.startswith(AUTONYM_PREFIX) else None
        if name in NATIVE_AUTONYMS:
            assert value == NATIVE_AUTONYMS[name]
            separate[identity] = value
            continue
        for match in DEVANAGARI.finditer(value):
            words[match[0]].add(identity)
        other = DEVANAGARI.sub('', value)
        assert not any(PUA_START <= ord(char) < PUA_LIMIT for char in other), identity
        alphabet.update(c for c in other if not unicodedata.category(c).startswith('C'))
    assert set(separate.values()) == set(NATIVE_AUTONYMS.values())
    shaped, pieces = shape_corpus(font_path, words)
    if not 0 < len(shaped) <= PUA_LIMIT - PUA_START:
        raise ValueError('Corpus exceeds the private-use alias allocation.')
    aliases = {g: chr(PUA_START + i) for i, g in enumerate(shaped)}
    inverse = {alias: g for g, alias in aliases.items()}

    def display(value):
        return DEVANAGARI.sub(lambda m: ''.join(aliases[g] for g in pieces[m[0]]), value)

    for identity, _, value in values:
        shaped_value = display(value)
        assert ''.join(inverse.get(c, c) for c in shaped_value) == value, identity
        if identity in author['values']:
            slot = author['values'][identity]
            units = len(shaped_value.encode('utf-16le')) // 2
            assert units == slot['displayUtf16Units'] <= slot['nativeSlotUtf16Units'], identity

    aliased_font = build_alias_font(source_font, shaped, aliases)
    body_face = ImageFont.truetype(aliased_font, EM, layout_engine=ImageFont.Layout.BASIC)
    latin_path = ROOT / latin_ref['path']
    with TTFont(latin_path, lazy=True) as latin_font:
        latin_cmap = latin_font.getBestCmap()
        missing = sorted(set(map(ord, alphabet)) - latin_cmap.keys())
        if missing:
            raise ValueError(f'Shared font cmap lacks required characters: {missing!r}')
    latin_face = ImageFont.truetype(latin_path, EM, layout_engine=ImageFont.Layout.BASIC)
    body = build_bitmap(body_face, alphabet | inverse.keys(), dict.fromkeys(alphabet, latin_face))
    body_check = measure(body, {'hindiAliases': set(inverse), 'sharedGlyphs': alphabet})
    assert not any(item['missing'] for item in body_check['coverage'].values())
    _, records, _ = bitmap(body)
    assert len(records) == len(alphabet) + len(aliases)
    assert all(records[ord(alias)][4] == body_face.getlength(alias) for alias in inverse)
    aliased_font.seek(0)
    picker_face = ImageFont.truetype(aliased_font, 40, layout_engine=ImageFont.Layout.BASIC)
    picker_latin = ImageFont.truetype(latin_path, 40, layout_engine=ImageFont.Layout.BASIC)
    picker_aliases = set(display(LOCALE['nativeName'])) & inverse.keys()
    picker = build_bitmap(picker_face, picker_aliases | {'N'}, {'N': picker_latin})
    _, picker_records, _ = bitmap(picker)
    assert set(picker_records) == set(map(ord, picker_aliases | {'N'}))

    artifacts = {'hindi-vn.binfont': body, 'picker-supplement.binfont': picker, 'OFL.txt': license_text}
    receipt = {
        'status': 'Full logical corpus shaping and atlas read-back passed',
        'lang': lang, 'native': native, 'font': author['font'], 'latinFont': latin_ref,
        'face': VARIANT, 'hindiAutonymDisplay': display(LOCALE['nativeName']),
        'wordCount': len(words), 'graphemeCount': len(aliases), 'aliases': aliases,
        'stockPickerAutonyms': separate, 'atlas': body_check,
        'harfBuzz': subprocess.check_output(['hb-shape', '--version'], text=True).splitlines()[0],
        'artifacts': {name: sha(data) for name, data in artifacts.items()},
        'boundary': 'Atlas allocation and lossless alias round-trip verified. Archive integration and live bitmap, stock picker and runtime checks remain separate.',
    }
    output.mkdir()
    for name, data in artifacts.items():
        path = output / name
        with path.open('xb') as file:
            file.write(data)
        assert sha(path.read_bytes()) == receipt['artifacts'][name]
    with (output / 'receipt.json').open('x', encoding='utf-8') as file:
        json.dump(receipt, file, ensure_ascii=False, indent=2)
        file.write('\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lang', required=True, type=Path)
    parser.add_argument('--lang-sha256', required=True)
    parser.add_argument('--native', required=True, type=Path)
    parser.add_argument('--native-sha256', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if not __debug__ or ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Use enabled assertions and a new directory under dist.')
    lang = {'path': str(args.lang), 'sha256': args.lang_sha256}
    native = {'path': str(args.native), 'sha256': args.native_sha256}
    result = build_assets(lang, native, output)
    print(json.dumps({k: v for k, v in result.items() if k != 'aliases'}, ensure_ascii=False, indent=2))
