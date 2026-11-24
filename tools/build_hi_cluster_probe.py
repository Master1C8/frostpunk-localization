#!/usr/bin/env python3
"""Check grapheme composition with HarfBuzz and the Frostpunk v9 atlas codec."""
import argparse
import io
import json
from pathlib import Path
import re
import string
import subprocess
import zipfile

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from PIL import ImageFont

from build_hi_probe import FEATURES, LOCALE, ROOT, SAMPLES, break_offsets
from build_th_bitmap_probe import EM, build_bitmap
from frostpunk_assets import digest, file_digest
from verify_id_corpus_fonts import bitmap, measure


UPSTREAM = 'https://github.com/notofonts/devanagari/releases/tag/NotoSansDevanagari-v2.007'
ARCHIVE_SHA256 = '820c7da45b1e63562cb41c0a8cac5d9a4202312043a3a040ed1325857ef469b1'
FONT_MEMBER = 'NotoSansDevanagari/unhinted/ttf/NotoSansDevanagari-Regular.ttf'
LATIN_FONT = 'dist/vi-font-research-20261118/NotoSans-variable.ttf'
LATIN_SHA256 = 'bfb7bb691513f12e734dc346c03a03f784912432d7e3fa8e56efcf906fe86b3d'
CONTEXT_WORDS = ('पृथ्वी', 'स्मृति', 'नुक़्ता', 'प्रशिक्षण', 'दृष्टि', 'किङ्कर्तव्यविमूढ़', 'क्\u200cष', 'क्\u200dष')
DEVANAGARI = re.compile(r'[\u0900-\u097f\u200c\u200d]+')
SUBTITLE = 'कि क्ष र्क क्र क़ पँ कु FP-161 24 घं.'
NATIVE_SAMPLES = {
    'native.__ustring:20364802': 'कि क्ष: ',
    'native.__ustring:20365028': 'हिन्दी',
    'native.__ustring:20365152': '24घं',
    'native.__ustring:20365682': '(क्ष)',
}


def shape(font, text):
    rows = json.loads(subprocess.check_output([
        'hb-shape', '--direction=ltr', '--language=hi', '--script=deva', '--cluster-level=0',
        '--no-glyph-names', '--output-format=json', str(font), text,
    ]))
    assert rows and all(row['g'] and not row['ay'] for row in rows), text
    return rows


def segments(text):
    raw = text.encode('utf-16-le')
    boundaries = break_offsets(text, 0)
    return [raw[a * 2:b * 2].decode('utf-16-le') for a, b in zip(boundaries, boundaries[1:])]


def signature(rows):
    return [(r['g'], r['dx'], r['dy'], r['ax']) for r in rows]


def verify_composition(font, words):
    graphemes = sorted({g for word in words for g in segments(word)})
    shaped = {g: shape(font, g) for g in graphemes}
    for word in words:
        full = signature(shape(font, word))
        composed = [entry for g in segments(word) for entry in signature(shaped[g])]
        if composed != full:
            raise ValueError(f'Isolated grapheme composition changes shaping for {word!r}')
    # Regression: HarfBuzz cluster indices are not sufficient to recover the
    # shape of the unjoined half-letter when sampling it in isolation.
    word = 'हिन्दी'
    runs = shape(font, word)
    boundaries = sorted({r['cl'] for r in runs}) + [len(word)]
    broken = [entry for a, b in zip(boundaries, boundaries[1:]) for entry in signature(shape(font, word[a:b]))]
    assert broken != signature(runs) and segments(word) == ['हि', 'न्दी']
    return shaped


def build_alias_font(raw, shaped, aliases):
    input_font = TTFont(io.BytesIO(raw))
    font = TTFont(io.BytesIO(raw), recalcTimestamp=False)
    outlines = input_font.getGlyphSet()
    source_order = input_font.getGlyphOrder()
    glyf = font['glyf']
    order = list(source_order)
    cmaps = [table.cmap for table in font['cmap'].tables if table.isUnicode()]
    for cluster, alias in aliases.items():
        assert all(ord(alias) not in cmap for cmap in cmaps)
        pen = TTGlyphPen(None)
        advance = 0
        for row in shaped[cluster]:
            glyph_name = source_order[row['g']]
            recording = DecomposingRecordingPen(outlines)
            outlines[glyph_name].draw(recording)
            recording.replay(TransformPen(pen, (1, 0, 0, 1, advance + row['dx'], row['dy'])))
            advance += row['ax']
        name = f'vnProbe{ord(alias):04X}'
        outline = pen.glyph()
        outline.recalcBounds(glyf)
        assert outline.numberOfContours > 0 and advance > 0, cluster
        glyf[name] = outline
        font['hmtx'][name] = (advance, outline.xMin)
        order.append(name)
        for cmap in cmaps:
            cmap[ord(alias)] = name
    font.setGlyphOrder(order)
    stream = io.BytesIO()
    font.save(stream)
    stream.seek(0)
    return stream


def translate_for_atlas(text, aliases):
    if any(c in aliases.values() for c in text):
        raise ValueError('Display aliases in logical text')
    return DEVANAGARI.sub(lambda m: ''.join(aliases[g] for g in segments(m[0])), text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream-zip', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    dist = ROOT / 'dist'
    upstream, output = args.upstream_zip.resolve(), args.output.resolve()
    if not __debug__ or not output.is_relative_to(dist) or output == dist or output.exists():
        raise ValueError('Use enabled assertions and a new project dist directory')
    assert file_digest(upstream) == ARCHIVE_SHA256
    with zipfile.ZipFile(upstream) as archive:
        raw, license_data = archive.read(FONT_MEMBER), archive.read('OFL.txt')
    assert b'SIL Open Font License, Version 1.1' in license_data
    output.mkdir()
    source_font = output / 'NotoSansDevanagari-Regular.ttf'
    source_font.write_bytes(raw)
    samples = [*SAMPLES.values(), *FEATURES.values(), *CONTEXT_WORDS, *NATIVE_SAMPLES.values(),
               '24/120 कर्मी', '99999/99999 कर्मी', 'दिन 24', SUBTITLE]
    words = sorted({m[0] for text in samples for m in DEVANAGARI.finditer(text)})
    shaped = verify_composition(source_font, words)
    assert len(shaped) <= 6400
    aliases = {cluster: chr(0xE000 + index) for index, cluster in enumerate(shaped)}
    alias_font = build_alias_font(raw, shaped, aliases)
    face = ImageFont.truetype(alias_font, EM, layout_engine=ImageFont.Layout.BASIC)
    latin_path = ROOT / LATIN_FONT
    assert file_digest(latin_path) == LATIN_SHA256
    latin = ImageFont.truetype(latin_path, EM, layout_engine=ImageFont.Layout.BASIC)
    latin_chars = set(string.ascii_letters + string.digits + string.punctuation + ' \u00a0−×°‘’“”…é')
    alphabet = set(aliases.values()) | latin_chars
    atlas = build_bitmap(face, alphabet, dict.fromkeys(latin_chars, latin))
    heights, records, metrics = bitmap(atlas)
    coverage = measure(atlas, {'shapedGraphemes': alphabet})
    assert len(heights) == 1 and set(records) == set(map(ord, alphabet))
    assert not coverage['coverage']['shapedGraphemes']['missing']
    assert coverage['spaceAdvance'] > 0 and coverage['nbspAdvance'] > 0
    assert metrics[0] == sum(face.getmetrics())
    for cluster, alias in aliases.items():
        assert records[ord(alias)][4] == face.getlength(alias), cluster
    pairs = [{'logical': s, 'atlasOnly': translate_for_atlas(s, aliases)} for s in samples]
    inverse = {value: key for key, value in aliases.items()}
    assert all(''.join(inverse.get(c, c) for c in row['atlasOnly']) == row['logical'] for row in pairs)
    try:
        translate_for_atlas(next(iter(inverse)), aliases)
    except ValueError as e:
        assert str(e) == 'Display aliases in logical text'
    else:
        raise AssertionError('Accepted a display alias as authored text')
    alias_font.seek(0)
    picker = ImageFont.truetype(alias_font, 40, layout_engine=ImageFont.Layout.BASIC)
    picker_latin = ImageFont.truetype(latin_path, 40, layout_engine=ImageFont.Layout.BASIC)
    picker_aliases = set(translate_for_atlas(LOCALE['nativeName'], aliases)) & set(aliases.values())
    picker_atlas = build_bitmap(picker, picker_aliases | {'N'}, {'N': picker_latin})
    artifacts = {'hi-probe.binfont': atlas, 'picker-supplement.binfont': picker_atlas, 'OFL.txt': license_data}
    for path, data in artifacts.items():
        (output / path).write_bytes(data)
        assert file_digest(output / path) == digest(data)
    result = {
        'status': 'Detached grapheme composition and atlas read-back passed',
        'font': {'release': UPSTREAM, 'zipSha256': ARCHIVE_SHA256, 'member': FONT_MEMBER,
                 'sha256': digest(raw), 'license': 'OFL-1.1',
                 'latinReference': {'path': LATIN_FONT, 'sha256': LATIN_SHA256}},
        'checks': {'words': words, 'graphemeAliases': aliases, 'examples': pairs,
                   'contextControl': 'HarfBuzz cluster cuts alone fail whole-word equivalence for हिन्दी.',
                   'atlasReadBack': coverage},
        'artifacts': {path: digest(raw) for path, raw in artifacts.items()},
        'boundary': 'Aliases are detached display data. No game lexer, wrap, typewriter, fallback or runtime path was tested.',
    }
    receipt = output / 'receipt.json'
    receipt.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(receipt)


if __name__ == '__main__':
    main()
