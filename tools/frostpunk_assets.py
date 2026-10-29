#!/usr/bin/env python3
"""Read-only Frostpunk 00 02 01 archive and UTF-16LE language-table tooling.

Archive field layout was cross-checked against the MIT-licensed Mystik738/frostract
reference pinned under tools/vendor. Unlike its tree JSON conversion, this parser
retains order, duplicate key occurrences and non-UTF-8 key bytes. Never writes the installation.
"""
import argparse
import collections
import ctypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import struct
import sys
import zlib

DEFAULT_INSTALL = Path('/Applications/Frostpunk.app/Contents/Resources')
HEADER = b'\x00\x02\x01'
RECORD = struct.Struct('<IQQQB')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for part in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=True, indent=2) + '\n')


def names_from_str(data):
    if data[:3] != HEADER or len(data) < 11:
        raise ValueError('Unknown STR version/header')
    n, = struct.unpack_from('<Q', data, 3)
    pos, names = 11, {}
    for _ in range(n):
        h, size = struct.unpack_from('<II', data, pos)
        pos += 8
        end = pos + size
        if end > len(data):
            raise ValueError('Truncated STR name')
        name = data[pos:end].decode('utf-8')
        path = PurePosixPath(name)
        if not name or path.is_absolute() or '..' in path.parts or '\\' in name:
            raise ValueError('Unsafe resource path: ' + repr(name))
        if h in names or name in names.values():
            raise ValueError('Duplicate archive name/hash: ' + name)
        names[h] = name
        pos = end
    if pos != len(data):
        raise ValueError('Unconsumed STR bytes')
    return names


def archive_records(root, stem):
    root = Path(root)
    idx = (root / (stem + '.idx')).read_bytes()
    names = names_from_str((root / (stem + '.str')).read_bytes())
    if idx[:3] != HEADER or len(idx) < 11:
        raise ValueError('Unknown IDX header')
    n, = struct.unpack_from('<Q', idx, 3)
    if len(idx) != 11 + n * RECORD.size or len(names) != n:
        raise ValueError('IDX/STR count or exact size mismatch')
    size = (root / (stem + '.dat')).stat().st_size
    records, seen = [], set()
    for i in range(n):
        h, compressed, uncompressed, offset, flag = RECORD.unpack_from(idx, 11 + i * RECORD.size)
        if h in seen or h not in names or flag not in [0, 1] or offset + compressed > size:
            raise ValueError('Invalid/duplicate/out-of-bounds IDX record')
        seen.add(h)
        records.append(dict(archive=stem, ordinal=i, name=names[h], hashLE=struct.pack('<I', h).hex(),
                            compressedBytes=compressed, uncompressedBytes=uncompressed,
                            offset=offset, compressionFlag=flag))
    intervals = sorted((r['offset'], r['offset'] + r['compressedBytes']) for r in records if r['compressedBytes'])
    if any(a[1] > b[0] for a, b in zip(intervals, intervals[1:])):
        raise ValueError('Overlapping archive records')
    return records


def read_payload(handle, record):
    handle.seek(record['offset'])
    raw = handle.read(record['compressedBytes'])
    if len(raw) != record['compressedBytes']:
        raise ValueError('Short DAT read')
    if record['compressionFlag'] and raw.startswith(b'\x1f\x8b'):
        decoder = zlib.decompressobj(31)
        result = decoder.decompress(raw) + decoder.flush()
        # This engine stores gzip streams without the CRC/size trailer.
        if decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError('Unconsumed compressed payload')
    elif record['compressionFlag'] and len(raw) > 4:
        raise ValueError('Unexpected compressed payload header')
    else:
        result = raw
    if len(result) != record['uncompressedBytes']:
        raise ValueError('Decoded size mismatch for ' + record['name'])
    return result


def parse_lang(data):
    if len(data) < 8:
        raise ValueError('Short LANG header')
    size, count = struct.unpack_from('<II', data)
    if size != len(data) - 4:
        raise ValueError('LANG size field mismatch')
    pos, rows = 8, []
    for i in range(count):
        start = pos
        key_len, = struct.unpack_from('<H', data, pos)
        pos += 2
        key_start = pos
        key = data[pos:pos + key_len].decode('utf-8', errors='surrogateescape')
        pos += key_len
        text_len, = struct.unpack_from('<H', data, pos)
        pos += 2
        value_start, end = pos, pos + text_len * 2
        if end > len(data):
            raise ValueError('Truncated LANG value')
        value = data[pos:end].decode('utf-16-le', errors='surrogatepass')
        rows.append(dict(ordinal=i, key=key, value=value,
                         sourceSpan=[start, end], keySpan=[key_start, key_start + key_len],
                         valueSpan=[value_start, end], valueUtf16Units=text_len))
        pos = end
    if pos != len(data):
        raise ValueError('LANG count or trailing-data mismatch')
    return rows


def build_lang(rows):
    body = bytearray()
    for i, row in enumerate(rows):
        if row['ordinal'] != i:
            raise ValueError('Changed LANG order')
        key = row['key'].encode('utf-8', errors='surrogateescape')
        value = row['value'].encode('utf-16-le', errors='surrogatepass')
        if len(key) > 65535 or len(value) // 2 > 65535:
            raise ValueError('LANG uint16 length overflow')
        body += struct.pack('<H', len(key)) + key + struct.pack('<H', len(value) // 2) + value
    return struct.pack('<II', len(body) + 4, len(rows)) + body


def inventory(root, output):
    root, output = Path(root), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    resources, sources, archives = [], [], []
    for source in sorted(root.iterdir()):
        if not source.is_file():
            continue
        st = source.stat()
        sources.append(dict(path=str(source), size=st.st_size, mtimeNs=st.st_mtime_ns, sha256=file_digest(source)))
    for path in sorted(root.glob('*.idx')):
        rows = archive_records(root, path.stem)
        resources.extend(rows)
        archives.append(dict(name=path.stem, count=len(rows),
                             compressedBytes=sum(r['compressedBytes'] for r in rows),
                             uncompressedBytes=sum(r['uncompressedBytes'] for r in rows),
                             extensions=dict(collections.Counter(PurePosixPath(r['name']).suffix for r in rows))))
    write_json(output / 'installation.json', dict(schemaVersion=1, installation=str(root), files=sources))
    write_json(output / 'archives.json', archives)
    with (output / 'resources.jsonl').open('w') as f:
        for row in resources:
            f.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
    print(json.dumps(dict(archiveCount=len(archives), resourceCount=len(resources),
                          decodedBytes=sum(r['uncompressedBytes'] for r in resources))))


class Zstd:
    """Bounded native zstd storage for large decoded textures/fonts, never lossy."""
    def __init__(self):
        self.lib = ctypes.CDLL('/opt/homebrew/lib/libzstd.dylib')
        self.lib.ZSTD_compressBound.argtypes = [ctypes.c_size_t]
        self.lib.ZSTD_compressBound.restype = ctypes.c_size_t
        self.lib.ZSTD_compress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
        self.lib.ZSTD_compress.restype = ctypes.c_size_t
        self.lib.ZSTD_decompress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
        self.lib.ZSTD_decompress.restype = ctypes.c_size_t
        self.lib.ZSTD_isError.argtypes = [ctypes.c_size_t]
        self.lib.ZSTD_isError.restype = ctypes.c_uint

    def compress(self, data):
        bound = self.lib.ZSTD_compressBound(len(data))
        output = ctypes.create_string_buffer(bound)
        size = self.lib.ZSTD_compress(output, bound, data, len(data), 3)
        if self.lib.ZSTD_isError(size):
            raise ValueError('zstd compression error')
        return output.raw[:size]

    def decompress(self, data, expected_size):
        output = ctypes.create_string_buffer(expected_size)
        size = self.lib.ZSTD_decompress(output, expected_size, data, len(data))
        if self.lib.ZSTD_isError(size) or size != expected_size:
            raise ValueError('zstd decoded-size mismatch')
        return output.raw[:size]


def extract(root, output, stems, prefixes, compact=False):
    root, output = Path(root), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    codec = Zstd() if compact else None
    receipts = []
    for stem in stems:
        rows = archive_records(root, stem)
        with (root / (stem + '.dat')).open('rb') as handle:
            for row in rows:
                if prefixes and not any(row['name'].startswith(p) for p in prefixes):
                    continue
                target = output / stem / row['name']
                data = read_payload(handle, row)
                use_compact = compact and target.suffix in ['.texture', '.texarray', '.binfont'] and not target.exists()
                if use_compact:
                    target = target.with_suffix(target.suffix + '.zst')
                    if target.exists():
                        stored = target.read_bytes()
                    else:
                        stored = codec.compress(data)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(stored)
                    if codec.decompress(stored, len(data)) != data:
                        raise ValueError('zstd exact readback mismatch')
                elif target.exists():
                    if target.read_bytes() != data:
                        raise ValueError('Existing output differs: ' + str(target))
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                receipt = dict(row, output=str(target), sha256=digest(data),
                               storage='zstd-lossless' if use_compact else 'raw', storedBytes=target.stat().st_size,
                               storedSha256=file_digest(target))
                if target.suffix == '.lang':
                    parsed = parse_lang(data)
                    if build_lang(parsed) != data:
                        raise ValueError('LANG no-op round trip failed')
                    converted = target.with_suffix('.rows.jsonl')
                    with converted.open('w') as f:
                        for r in parsed:
                            f.write(json.dumps(r, ensure_ascii=True, separators=(',', ':')) + '\n')
                    receipt.update(rowCount=len(parsed), uniqueKeys=len(set(r['key'] for r in parsed)),
                                   byteExactRoundTrip=True, rowsOutput=str(converted), rowsSha256=file_digest(converted))
                receipts.append(receipt)
        print(stem, 'extracted', sum(r['archive'] == stem for r in receipts), flush=True)
    tag = '-'.join(stems) + ('-selected' if prefixes else '')
    write_json(output / ('extraction-' + tag + '.json'), dict(schemaVersion=1, prefixes=prefixes, resources=receipts))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['inventory', 'extract'])
    p.add_argument('--install', type=Path, default=DEFAULT_INSTALL)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--archives', nargs='+', default=['localizations'])
    p.add_argument('--prefix', action='append', default=[])
    p.add_argument('--compact', action='store_true', help='Losslessly zstd-store decoded textures/fonts')
    args = p.parse_args()
    if args.install.resolve() == args.output.resolve() or args.install.resolve() in args.output.resolve().parents:
        p.error('Output must be outside the installed application')
    if args.action == 'inventory':
        inventory(args.install, args.output)
    else:
        extract(args.install, args.output, args.archives, args.prefix, args.compact)


if __name__ == '__main__':
    main()
