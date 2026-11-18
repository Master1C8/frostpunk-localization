"""Extend the stock language-picker atlas with the missing Vietnamese glyph."""

import hashlib
import struct
import zlib


ATLAS_NAME = 'fonts/notosanscjksc-medium.otf.binfont'
STOCK_ATLAS_SHA256 = 'bee03913045e8989b1a868826fc2694022cdd98c7f19471e820782e9d8e20746'
MISSING = 'ế'
GLYPH = struct.Struct('<7fHBB')
WIDTH = 4096
GZIP_HEADER = bytes.fromhex('1f8b08000000000000ff')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def extend_atlas(stock, supplement):
    """Return ordered atlas sections, with every original tile and metric intact."""
    magic, version, pages, new_height = struct.unpack_from('<4I', supplement)
    supplement_end = 16 + WIDTH * new_height * 4
    require((magic, version, pages) == (0x23f20ae4, 9, 1) and 0 < new_height <= 64,
            'Unsupported picker supplement geometry')
    require(len(supplement) == supplement_end + 4 + 2 * GLYPH.size + 12
            and struct.unpack_from('<I', supplement, supplement_end) == (2,),
            'Invalid picker supplement length')
    require(hashlib.sha256(stock).hexdigest() == STOCK_ATLAS_SHA256, 'Stock picker atlas differs')
    magic, version, pages = struct.unpack_from('<3I', stock)
    heights = struct.unpack_from(f'<{pages}I', stock, 12)
    require((magic, version, heights) == (0x23865209, 9, (4062, 4089, 4089, 4089, 4067, 1171)),
            'Unsupported stock picker atlas geometry')
    pixels_begin = 12 + pages * 4
    pixels_end = pixels_begin + WIDTH * sum(heights) * 4
    count, = struct.unpack_from('<I', stock, pixels_end)
    records_begin = pixels_end + 4
    records = memoryview(stock)[records_begin:-12]
    require(count == 41069 and len(records) == count * GLYPH.size, 'Stock picker glyph count differs')
    all_glyphs = list(GLYPH.iter_unpack(records))
    codes = [glyph[7] for glyph in all_glyphs]
    require(codes == sorted(set(codes)) and ord(MISSING) not in codes, 'Unexpected stock picker glyph order')
    insertion = next(index for index, code in enumerate(codes) if code > ord(MISSING))
    boundary = insertion * GLYPH.size
    original_e = all_glyphs[codes.index(ord('e'))]
    new_e, new_glyph = GLYPH.iter_unpack(supplement[supplement_end + 4:-12])
    require((new_e[7], new_glyph[7]) == (ord('e'), ord(MISSING)), 'Picker supplement glyph identities differ')
    advance = original_e[4]
    dx = original_e[5] + new_glyph[5] - new_e[5]
    dy = original_e[6] + new_glyph[6] - new_e[6]
    return (
        struct.pack(f'<{4 + pages}I', magic, version, pages + 1, *heights, new_height),
        memoryview(stock)[pixels_begin:pixels_end],
        memoryview(supplement)[16:supplement_end],
        struct.pack('<I', count + 1),
        records[:boundary],
        GLYPH.pack(*new_glyph[:4], advance, dx, dy, ord(MISSING), pages, new_glyph[9]),
        records[boundary:],
        stock[-12:],
    )


def extended_sections(dat, source_offset, packed_size, supplement):
    """Read the pinned source resource and return the augmented atlas sections."""
    with dat.open('rb') as stream:
        stream.seek(source_offset)
        packed = stream.read(packed_size)
    require(len(packed) == packed_size and packed.startswith(b'\x1f\x8b'), 'Invalid stock picker payload')
    decoder = zlib.decompressobj(31)
    stock = decoder.decompress(packed) + decoder.flush()
    require(not (decoder.unused_data or decoder.unconsumed_tail), 'Unexpected stock picker payload tail')
    return extend_atlas(stock, supplement)


def stored_size(sections):
    return len(GZIP_HEADER) + sum(length + 5 * ((length + 65534) // 65535)
                                  for length in map(len, sections))


def write_stored_atlas(stream, sections):
    """Encode fixed DEFLATE stored blocks for byte-stable installation on macOS."""
    stream.write(GZIP_HEADER)
    for index, section in enumerate(sections):
        for offset in range(0, len(section), 65535):
            block = memoryview(section)[offset:offset + 65535]
            length = len(block)
            final = index == len(sections) - 1 and offset + length == len(section)
            stream.write(struct.pack('<BHH', final, length, length ^ 0xFFFF))
            stream.write(block)
