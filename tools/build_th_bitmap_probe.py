#!/usr/bin/env python3
"""Generate a detached Thai version-9 bitmap candidate and font registry overlay."""
import argparse
import io
import struct
import string
from math import isfinite

import numpy as np
from PIL import ImageFont, __version__ as pillow_version, features

from build_th_probe import CONFIG, SAMPLES, pinned
from build_es419_draft import ROOT, encode, load, sha
from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_assets import read_payload
from prepare_source_handoff import TOKEN

WIDTH = 4096
EM = 64
RANGE = 4
GLYPH = struct.Struct('<7fHBB')
STOCK_REGISTRY_HASH = '2a7979fdd16c925be23f7a044bea252ba4825377dd0c438cf1f44b5434c3025e'
BASE_RECEIPT = ROOT / 'localization/locales/th/probe/static-20261117.json'


def signed_distance(ink):
    height, width = ink.shape
    padded = np.pad(ink, RANGE)
    nearest = np.full(ink.shape, RANGE ** 2, dtype=np.int16)
    for y in range(-RANGE, RANGE + 1):
        for x in range(-RANGE, RANGE + 1):
            distance = x*x + y*y
            if 0 < distance < RANGE ** 2:
                other = padded[RANGE+y:RANGE+y+height, RANGE+x:RANGE+x+width]
                np.minimum(nearest, distance, out=nearest, where=(ink != other))
    distance = np.where(ink, 1, -1) * (np.sqrt(nearest) - 0.5)
    return np.uint8(np.clip(128 + distance * (128 / (RANGE - 0.5)), 0, 255))


def build_bitmap(font, alphabet, supplementary_faces=None):
    ascender, descender = font.getmetrics()
    supplementary_faces = supplementary_faces or {}
    glyphs = []
    tiles = []
    x, y, row_height = 1, 1, 0
    for char in sorted(alphabet):
        face = supplementary_faces.get(char, font)
        advance = face.getlength(char)
        mask, (x_offset, y_offset) = face.getmask2(char, anchor='ls', mode='L')
        pixels = np.asarray(list(mask), dtype=np.uint8).reshape(mask.size[::-1])
        if char in (' ', '\N{NO-BREAK SPACE}'):
            assert not pixels.any() and advance > 0
            glyphs.append((0, 0, 0, 0, advance, 0, 0, ord(char), 255, 0))
            continue
        ink = pixels >= 128
        ys, xs = np.where(ink)
        assert xs.size, f'Missing candidate glyph U+{ord(char):04X}'
        left, right, top, bottom = xs.min(), xs.max()+1, ys.min(), ys.max()+1
        sdf = signed_distance(np.pad(ink[top:bottom, left:right], RANGE+1))
        height, width = sdf.shape
        if x + width + 1 > WIDTH:
            x, y, row_height = 1, y + row_height + 1, 0
        assert x + width < WIDTH
        tiles.append((x, y, sdf))
        glyphs.append((x, x+width, y, y+height, advance, x_offset+left-RANGE-1,
                       ascender+y_offset+top-RANGE-1, ord(char), 0, 0))
        x += width + 1
        row_height = max(row_height, height)
    height = y + row_height + 1
    atlas = np.zeros((height, WIDTH, 4), dtype=np.uint8)
    for x, y, sdf in tiles:
        h, w = sdf.shape
        atlas[y:y+h, x:x+w, :3] = sdf[:, :, None]
    header = struct.pack('<4I', 0x23f20ae4, 9, 1, height)
    trailer = struct.pack('<3f', ascender+descender, 0, font.getlength(' ')*2)
    return header + atlas.tobytes() + struct.pack('<I', len(glyphs)) + b''.join(
        GLYPH.pack(*glyph) for glyph in glyphs
    ) + trailer


def verify_bitmap(raw, alphabet):
    _, version, page_count, height = struct.unpack_from('<4I', raw)
    assert (version, page_count) == (9, 1)
    atlas_bytes = WIDTH * height * 4
    count, = struct.unpack_from('<I', raw, 16+atlas_bytes)
    glyphs = list(GLYPH.iter_unpack(raw[20+atlas_bytes:-12]))
    assert count == len(glyphs) == len(alphabet)
    assert [row[7] for row in glyphs] == sorted(map(ord, alphabet))
    pixels = np.frombuffer(raw, dtype=np.uint8, count=atlas_bytes, offset=16).reshape(height, WIDTH, 4)
    assert not pixels[:, :, 3].any()
    by_codepoint = {}
    for left, right, top, bottom, advance, dx, dy, code, page, channel in glyphs:
        assert all(map(isfinite, (advance, dx, dy))) and advance >= 0 and channel == 0
        by_codepoint[chr(code)] = advance
        if code in (0x20, 0xA0):
            assert page == 255 and advance > 0 and (left, right, top, bottom) == (0, 0, 0, 0)
            continue
        assert page == 0 and 0 <= left < right <= WIDTH and 0 <= top < bottom <= height
        tile = pixels[int(top):int(bottom), int(left):int(right), :3]
        assert np.all(tile == tile[:, :, :1]) and tile.max() >= 128
        assert not (tile[0].any() or tile[-1].any() or tile[:, 0].any() or tile[:, -1].any())
    assert all(by_codepoint[mark] == 0 for mark in 'ิู่้')
    return height


def add_font_registry(archive, filename):
    rows = records_from_bytes(archive, 'localizations')
    registry, = [row for row in rows if row['name'] == 'fonts.config']
    original = read_payload(io.BytesIO(archive['localizations.dat']), registry)
    assert sha(original) == STOCK_REGISTRY_HASH
    count, = struct.unpack_from('<I', original)
    encoded_names = original[4:].split(b'\0')
    assert encoded_names.pop() == b'' and count == len(encoded_names) == 20
    token = b'\1' + filename.lower().encode('ascii')
    assert token not in encoded_names and all(name.startswith(b'\1') for name in encoded_names)
    names = sorted([*encoded_names, token])
    updated = struct.pack('<I', count+1) + b'\0'.join(names) + b'\0'
    output = append_overrides(archive, 'localizations', {'fonts.config': updated})
    new_rows = records_from_bytes(output, 'localizations')
    assert new_rows[:registry['ordinal']] == rows[:registry['ordinal']]
    assert new_rows[registry['ordinal']+1:] == rows[registry['ordinal']+1:]
    assert output['localizations.dat'].startswith(archive['localizations.dat'])
    reread = read_payload(io.BytesIO(output['localizations.dat']), new_rows[registry['ordinal']])
    assert reread == updated and [name for name in names if name != token] == encoded_names
    return output, sha(updated)


def main():
    if not __debug__:
        raise RuntimeError('Probe requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    fixture, out = ((ROOT / path).resolve() for path in (args.fixture, args.output))
    if not out.is_relative_to(ROOT / 'dist') or out == ROOT / 'dist' or out.exists():
        raise ValueError('Use a fresh project dist directory')
    base = load(BASE_RECEIPT.read_bytes())
    config = load(CONFIG.read_bytes())
    assert sha(CONFIG.read_bytes()) == base['configurationSha256']
    probe = config['probe']
    archive = {name: (fixture / name).read_bytes() for name in base['files'] if name.startswith('localizations.')}
    assert all(sha(raw) == base['files'][name] for name, raw in archive.items())
    matrix, = [row for row in load(pinned(probe['matrix']))['locales'] if row['locale'] == 'th']
    font_info = probe['referenceFont']
    pinned(font_info)
    pinned(probe['license'])
    font_path = ROOT / font_info['path']
    layout = ImageFont.Layout.BASIC
    font = ImageFont.truetype(font_path, EM, layout_engine=layout)
    locale = config['runtimeIdentity']
    alphabet = set(matrix['sample'] + locale['nativeName'] + ''.join(
        TOKEN.sub('', value) for _, value in SAMPLES.values()
    ) + string.ascii_letters + string.digits + string.punctuation) - {'\n'}
    bitmap = build_bitmap(font, alphabet)
    height = verify_bitmap(bitmap, alphabet)
    overlay, registry_hash = add_font_registry(archive, font_path.name)
    bitmap_name = base['candidateBitmapResource']['path']
    files = {**overlay, bitmap_name: bitmap}
    out.mkdir()
    for name, raw in files.items():
        path = out / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(raw)
        assert path.read_bytes() == raw
    receipt = {
        'status': 'bitmap structure and font registry read-back passed',
        'runtime': 'not-run',
        'baseReceiptSha256': sha(BASE_RECEIPT.read_bytes()),
        'atlas': {'width': WIDTH, 'height': height, 'emPixels': EM, 'codepoints': len(alphabet),
                  'representation': 'One-channel signed distance copied equally to RGB; zero alpha'},
        'dependencies': {'pillow': pillow_version, 'freetype': features.version_module('freetype2'),
                         'numpy': np.__version__},
        'bitmapResource': bitmap_name,
        'registrySha256': registry_hash,
        'files': {name: sha(raw) for name, raw in files.items()},
        'limitations': [
            'Version-9 structure and RGB median input are static checks. The new bitmap is detached from common.dat.',
            'Header and baseline calibration are candidate values. Loader behavior and the runtime shader branch are unverified.',
            'Font records are indexed by codepoint. Contextual Thai mark placement and word segmentation require a separate capability check.'
        ],
    }
    (out / 'receipt.json').write_bytes(encode(receipt))
    print(out / 'receipt.json')


if __name__ == '__main__':
    main()
