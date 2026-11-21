"""Replace the two observed Czech placeholder tiles in the pinned picker atlas."""
import hashlib
import struct

from PIL import ImageFont

from build_th_bitmap_probe import build_bitmap
from verify_id_corpus_fonts import GLYPH, bitmap

WIDTH = 4096
STOCK_SHA256 = '24f072fa067f312cb382c8324f73b6b6b433e21e6e2fa7aa0e7bf682a8a55cd0'
PLACEHOLDER = '7a9851713ed7'
ANCHORS = {'Č': 'C', 'š': 's'}


def tile(raw, heights, row):
    left, right, top, bottom = map(int, row[:4])
    page = row[8]
    start = 12 + len(heights) * 4 + sum(heights[:page]) * WIDTH * 4
    return b''.join(raw[start + (y * WIDTH + left) * 4:start + (y * WIDTH + right) * 4]
                    for y in range(top, bottom))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def replace_placeholder_tiles(stock, font_path):
    if digest(stock) != STOCK_SHA256:
        raise ValueError('Czech picker base atlas fingerprint differs')
    heights, original, metrics = bitmap(stock)
    placeholder = {digest(tile(stock, heights, original[ord(c)])) for c in ANCHORS}
    if len(placeholder) != 1 or not next(iter(placeholder)).startswith(PLACEHOLDER):
        raise ValueError('Czech picker entries no longer point at the observed placeholder ink')

    face = ImageFont.truetype(str(font_path), 40, layout_engine=ImageFont.Layout.BASIC)
    face.set_variation_by_axes([400, 100])
    supplement = build_bitmap(face, set(ANCHORS) | set(ANCHORS.values()))
    extra_heights, new, _ = bitmap(supplement)
    extra_height, = extra_heights
    extra_end = 16 + extra_height * WIDTH * 4
    start = 12 + 4 * len(heights)
    end = start + sum(heights) * WIDTH * 4
    records = dict(original)
    for accent, plain in ANCHORS.items():
        c, p = ord(accent), ord(plain)
        glyph, anchor, previous = new[c], new[p], original[p]
        dx = previous[5] + glyph[5] - anchor[5]
        dy = previous[6] + glyph[6] - anchor[6]
        records[c] = (*glyph[:4], previous[4], dx, dy, c, len(heights), glyph[9])
    result = b''.join((
        stock[:8], struct.pack(f'<{len(heights) + 2}I', len(heights) + 1, *heights, extra_height),
        memoryview(stock)[start:end], memoryview(supplement)[16:extra_end],
        struct.pack('<I', len(records)), b''.join(GLYPH.pack(*records[c]) for c in sorted(records)),
        stock[-12:],
    ))
    after_heights, after, after_metrics = bitmap(result)
    assert after_heights == (*heights, extra_height) and after_metrics == metrics
    assert {c for c in original if original[c] != after[c]} == set(map(ord, ANCHORS))
    assert after == records
    old_tiles_after = memoryview(result)[start + 4:end + 4]
    assert old_tiles_after == memoryview(stock)[start:end]
    new_tiles = {digest(tile(result, after_heights, after[ord(c)])) for c in ANCHORS}
    assert len(new_tiles) == 2 and not new_tiles & placeholder
    return result
