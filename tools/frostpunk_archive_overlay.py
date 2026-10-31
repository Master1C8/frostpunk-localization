"""Append-only archive override preserving the entire original DAT prefix.

Only selected IDX length/offset fields change. Names, flags, record order, all
unselected IDX bytes, STR bytes, opaque DAT gaps and old payloads stay exact.
This produces bytes only; it does not install or validate the game loader.
"""
import io
import struct
import zlib

from frostpunk_assets import HEADER, RECORD, names_from_str, read_payload


def records_from_bytes(files, stem):
    idx, dat = files[stem+'.idx'], files[stem+'.dat']
    names = names_from_str(files[stem+'.str'])
    if len(idx) < 11 or idx[:3] != HEADER:
        raise ValueError('unknown overlay IDX header')
    count, = struct.unpack_from('<Q', idx, 3)
    if len(idx) != 11+count*RECORD.size or len(names) != count:
        raise ValueError('overlay index/name count differs')
    rows = []
    seen = set()
    for ordinal in range(count):
        identity, packed, size, offset, flag = RECORD.unpack_from(idx, 11+ordinal*RECORD.size)
        if identity in seen or identity not in names or flag not in (0, 1) or offset+packed > len(dat):
            raise ValueError('invalid overlay source record')
        seen.add(identity)
        rows.append({'ordinal': ordinal, 'name': names[identity], 'identity': identity,
                     'compressedBytes': packed, 'uncompressedBytes': size,
                     'offset': offset, 'compressionFlag': flag})
    spans = sorted((r['offset'], r['offset']+r['compressedBytes']) for r in rows if r['compressedBytes'])
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise ValueError('overlapping overlay source payloads')
    return rows


def engine_gzip(data):
    # The game's container stores a gzip header and raw deflate, without its
    # CRC/ISIZE trailer. Fixed header fields avoid wall-clock/platform variation.
    compressor = zlib.compressobj(6, zlib.DEFLATED, -15)
    return b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff'+compressor.compress(data)+compressor.flush()


def append_overrides(files, stem, overrides):
    expected = {stem+ext for ext in ('.dat', '.idx', '.str')}
    if set(files) != expected:
        raise ValueError('explicit archive triplet required')
    rows = records_from_bytes(files, stem)
    known = {r['name'] for r in rows}
    if not overrides.keys() <= known:
        raise ValueError('unknown archive override identity')
    if any(not isinstance(value, bytes) for value in overrides.values()):
        raise ValueError('archive override must be bytes')
    idx = bytearray(files[stem+'.idx'])
    dat = bytearray(files[stem+'.dat'])
    for row in rows:
        if row['name'] not in overrides:
            continue
        value = overrides[row['name']]
        packed = engine_gzip(value) if row['compressionFlag'] else value
        offset = len(dat)
        dat.extend(packed)
        # Hash identity and compression flag remain untouched.
        struct.pack_into('<QQQ', idx, 11+row['ordinal']*RECORD.size+4,
                         len(packed), len(value), offset)
    output = {stem+'.dat': bytes(dat), stem+'.idx': bytes(idx), stem+'.str': files[stem+'.str']}
    rebuilt = records_from_bytes(output, stem)
    assert output[stem+'.dat'].startswith(files[stem+'.dat'])
    with io.BytesIO(output[stem+'.dat']) as handle:
        for before, after in zip(rows, rebuilt):
            if before['name'] not in overrides:
                assert before == after
            else:
                assert before['identity'] == after['identity'] and before['compressionFlag'] == after['compressionFlag']
                assert read_payload(handle, after) == overrides[before['name']]
    return output
