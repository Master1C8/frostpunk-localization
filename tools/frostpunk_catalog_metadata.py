"""Read-only codec for this build's complete localization catalog.

Metadata has two opaque fixed blocks, three C strings, and an optional
date-shaped string. The blocks and string-slot meanings are not interpreted.
Metadata index is the numeric identity, not the name-table row ordinal.
Nothing here establishes runtime reachability or a localization fallback.
"""
import re
import struct

from audit_text_catalog import parse_catalog_names


def decode_catalog(data):
    names, offset = parse_catalog_names(data)
    count = len(names)
    if {r['numericId'] for r in names} != set(range(count)):
        raise ValueError('unsupported noncontiguous catalog metadata identities')
    pos = offset + 4

    def take(size):
        nonlocal pos
        if size < 0 or pos + size > len(data):
            raise ValueError('catalog metadata bounds')
        result = data[pos:pos+size]
        pos += size
        return result

    def string():
        end = data.find(b'\0', pos)
        if end < 0 or end - pos > 65535:
            raise ValueError('catalog metadata string termination')
        result = take(end-pos).decode('utf-8', 'surrogateescape')
        take(1)
        return result

    metadata = []
    for numeric_id in range(count):
        begin = pos
        prefix = take(20).hex()
        slots = [string() for _ in range(3)]
        flag = take(1)[0]
        if flag not in (0, 1):
            raise ValueError('catalog metadata date flag')
        stamp = string() if flag else None
        if stamp is not None and not re.fullmatch(
                r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d', stamp, flags=re.ASCII):
            raise ValueError('catalog metadata date shape')
        suffix = take(34).hex()
        metadata.append({'numericId': numeric_id, 'sourceStart': begin,
                         'sourceEnd': pos, 'opaquePrefixHex': prefix,
                         'stringSlots': slots, 'dateStampText': stamp,
                         'opaqueSuffixHex': suffix})
    if pos != len(data):
        raise ValueError('catalog metadata trailing bytes')
    return {'names': names, 'metadata': metadata, 'metadataOffset': offset,
            'fileBytes': len(data)}


def encode_catalog(graph):
    """Reconstruct every byte without copying the original catalog prefix/tail."""
    def cstring(value):
        if '\0' in value:
            raise ValueError('embedded catalog string terminator')
        return value.encode('utf-8', 'surrogateescape') + b'\0'

    names = graph['names']
    pool = bytearray()
    for row in sorted(names, key=lambda r: r['poolOffset']):
        if row['poolOffset'] != len(pool):
            raise ValueError('catalog pool offset differs')
        pool.extend(cstring(row['key']))
    count = len(names)
    prefix = struct.pack('<I', len(pool)) + pool + struct.pack('<I', count)
    prefix += b''.join(struct.pack('<II', r['numericId'], r['poolOffset']) for r in names)
    metadata = graph['metadata']
    if len(metadata) != count or [r['numericId'] for r in metadata] != list(range(count)):
        raise ValueError('catalog metadata membership or order differs')
    tail = bytearray(struct.pack('<I', count))
    for row in metadata:
        a = bytes.fromhex(row['opaquePrefixHex'])
        b = bytes.fromhex(row['opaqueSuffixHex'])
        if len(a) != 20 or len(b) != 34 or len(row['stringSlots']) != 3:
            raise ValueError('catalog metadata fixed layout differs')
        tail.extend(a)
        for value in row['stringSlots']:
            tail.extend(cstring(value))
        stamp = row['dateStampText']
        tail.extend(b'\0' if stamp is None else b'\x01' + cstring(stamp))
        tail.extend(b)
    return bytes(prefix + tail)


def bind_metadata(graph, source_rows):
    by_key = {}
    for row in source_rows:
        if row['key'] in by_key:
            raise ValueError('ambiguous catalog source key')
        by_key[row['key']] = row
    by_id = {row['numericId']: row for row in graph['names']}
    if len(by_id) != len(graph['names']):
        raise ValueError('duplicate catalog numeric identity')
    bindings = []
    for row in graph['metadata']:
        identity = row['numericId']
        if identity not in by_id:
            raise ValueError('unbound catalog metadata identity')
        name = by_id[identity]
        source = by_key.get(name['key'])
        bindings.append({'numericId': identity, 'nameTableOrdinal': name['ordinal'],
                         'key': name['key'], 'sourceId': source['id'] if source else None,
                         'sourceStart': row['sourceStart'], 'sourceEnd': row['sourceEnd']})
    if len(bindings) != len(by_id) or len({r['numericId'] for r in bindings}) != len(by_id):
        raise ValueError('incomplete catalog metadata membership')
    return bindings
