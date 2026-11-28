import struct
import unittest
import zlib

from build_windows_locale_catalog import picker_atlas, GLYPH, WIDTH


def atlas(glyphs, color):
    pixels = bytearray(WIDTH * 3 * 4)
    pixels[:8] = color * 2
    records = b''.join(GLYPH.pack(i, i + 1, 0, 1, 7, 0, 0, code, 0, 0)
                       for i, code in enumerate(glyphs))
    return struct.pack('<4I', 0x23865209, 9, 1, 3) + pixels + struct.pack('<I', len(glyphs)) + records + bytes(12)


class PickerPort(unittest.TestCase):
    def test_add_only_missing_tile_and_preserve_windows_pixels_and_metrics(self):
        stock = atlas([65], b'\x10\x20\x30\x40')
        approved = atlas([65, 200], b'\x50\x60\x70\x80')
        packed, size, flag = picker_atlas(stock, approved, {65, 200})
        reader = zlib.decompressobj(31)
        merged = reader.decompress(packed) + reader.flush()
        self.assertEqual(size, len(merged))
        self.assertEqual(flag, 1)
        self.assertEqual(struct.unpack_from('<5I', merged), (0x23865209, 9, 2, 3, 1))
        stock_end = 16 + WIDTH * 3 * 4
        self.assertEqual(merged[20:stock_end+4], stock[16:stock_end])
        self.assertEqual(merged[stock_end+4:stock_end+8], approved[20:24])
        tail = stock_end + 4 + WIDTH * 4
        self.assertEqual(struct.unpack_from('<I', merged, tail)[0], 2)
        first, second = GLYPH.iter_unpack(merged[tail+4:-12])
        self.assertEqual(GLYPH.pack(*first), stock[stock_end+4:-12])
        self.assertEqual(second[7:9], (200, 1))

    def test_existing_glyph_does_not_repack_stock_atlas(self):
        stock = atlas([65], b'\x10\x20\x30\x40')
        self.assertIsNone(picker_atlas(stock, stock, {65}))
