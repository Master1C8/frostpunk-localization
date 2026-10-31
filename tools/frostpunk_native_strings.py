"""Read-only x86_64 Mach-O literal inventory for the pinned macOS game.

Section strings and instruction-byte candidates do not prove runtime visibility.
No executable patching, string replacement, or original-file writes occur here.
"""
import bisect
import hashlib
import re
import struct


def decode_macho(data):
    if len(data) < 32:
        raise ValueError('short Mach-O header')
    header = struct.unpack_from('<8I', data)
    if header[:2] != (0xfeedfacf, 0x01000007):
        raise ValueError('unsupported Mach-O magic or CPU')
    count, command_bytes = header[4:6]
    end = 32+command_bytes
    if count > 10000 or end > len(data):
        raise ValueError('Mach-O load-command bounds')
    sections = []
    functions = None
    base = None
    pos = 32
    for _ in range(count):
        if pos+8 > end:
            raise ValueError('Mach-O load-command bounds')
        cmd, size = struct.unpack_from('<II', data, pos)
        if size < 8 or size % 4 or pos+size > end:
            raise ValueError('Mach-O command size')
        if cmd == 0x19:
            if size < 72:
                raise ValueError('short Mach-O segment')
            name = data[pos+8:pos+24].rstrip(b'\0').decode('ascii')
            nsections = struct.unpack_from('<I', data, pos+64)[0]
            if size != 72+80*nsections:
                raise ValueError('Mach-O section-table size')
            if name == '__TEXT':
                if base is not None:
                    raise ValueError('duplicate Mach-O text segment')
                base = struct.unpack_from('<Q', data, pos+24)[0]
            for n in range(nsections):
                row = struct.unpack_from('<16s16sQQ8I', data, pos+72+80*n)
                section, segment = [x.rstrip(b'\0').decode('ascii') for x in row[:2]]
                address, length, offset, flags = row[2], row[3], row[4], row[8]
                zero_fill = flags & 255 in (1, 0x12)
                if not zero_fill and offset+length > len(data):
                    raise ValueError('Mach-O section bounds')
                sections.append({'segment': segment, 'section': section, 'address': address,
                                 'offset': offset, 'bytes': length, 'flags': flags,
                                 'zeroFill': zero_fill})
        elif cmd == 0x26:
            if size != 16 or functions is not None:
                raise ValueError('Mach-O function-start command')
            functions = struct.unpack_from('<II', data, pos+8)
        pos += size
    if pos != end:
        raise ValueError('Mach-O command accounting')
    if len({(r['segment'], r['section']) for r in sections}) != len(sections):
        raise ValueError('duplicate Mach-O section identity')
    if functions is None or base is None:
        raise ValueError('missing Mach-O function-start inputs')
    offset, length = functions
    if offset+length > len(data):
        raise ValueError('Mach-O function-start bounds')
    table = data[offset:offset+length]
    pos = 0
    address = base
    starts = []
    terminated = False
    text = next(r for r in sections if (r['segment'], r['section']) == ('__TEXT', '__text'))
    while pos < len(table):
        value = shift = 0
        while True:
            if pos >= len(table) or shift >= 64:
                raise ValueError('invalid Mach-O ULEB128')
            byte = table[pos]
            pos += 1
            value |= (byte & 127) << shift
            shift += 7
            if not byte & 128:
                break
        if value == 0:
            terminated = True
            break
        address += value
        if not text['address'] <= address < text['address']+text['bytes']:
            raise ValueError('Mach-O function start outside text')
        starts.append(address)
    if not terminated or any(table[pos:]):
        raise ValueError('Mach-O function-start padding')
    return {'sections': sections, 'functionStarts': starts, 'fileBytes': len(data),
            'sha256': hashlib.sha256(data).hexdigest()}


def extract_strings(data, graph):
    rows = []
    for name, width, encoding in [('__cstring', 1, 'utf-8'), ('__ustring', 2, 'utf-16le')]:
        section = next(r for r in graph['sections']
                       if (r['segment'], r['section']) == ('__TEXT', name))
        body = data[section['offset']:section['offset']+section['bytes']]
        if len(body) % width:
            raise ValueError('unaligned native string section')
        begin = 0
        for pos in range(0, len(body), width):
            if body[pos:pos+width] != b'\0'*width:
                continue
            if pos > begin:
                raw = body[begin:pos]
                value = raw.decode(encoding, 'surrogateescape' if width == 1 else 'strict')
                if value.encode(encoding, 'surrogateescape' if width == 1 else 'strict') != raw:
                    raise ValueError('native literal byte reconstruction differs')
                start = section['offset']+begin
                rows.append({'id': f'native.{name}:{start}', 'section': name,
                             'sourceSpan': [start, section['offset']+pos],
                             'terminatorSpan': [section['offset']+pos, section['offset']+pos+width],
                             'address': section['address']+begin, 'encoding': encoding,
                             'value': value, 'valueSha256': hashlib.sha256(raw).hexdigest(),
                             'codeUnits': len(raw)//width,
                             'classification': 'native literal; consumer/visibility needs review'})
            begin = pos+width
        if begin != len(body):
            raise ValueError('unterminated native literal section')
    return rows


def candidate_references(data, graph, rows):
    """Enumerate RIP-relative LEA byte candidates, not decoded instructions."""
    by_address = {r['address']: r for r in rows}
    section = next(r for r in graph['sections']
                   if (r['segment'], r['section']) == ('__TEXT', '__text'))
    body = data[section['offset']:section['offset']+section['bytes']]
    starts = graph['functionStarts']
    refs = []
    for match in re.finditer(rb'[\x48-\x4f]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', body):
        pos = match.start()
        if pos+7 > len(body):
            continue
        pc = section['address']+pos
        target = pc+7+struct.unpack_from('<i', body, pos+3)[0]
        if target not in by_address:
            continue
        index = bisect.bisect_right(starts, pc)-1
        refs.append({'id': by_address[target]['id'], 'instructionAddress': pc,
                     'sourceSpan': [section['offset']+pos, section['offset']+pos+7],
                     'destinationAddress': target,
                     'functionStart': starts[index] if index >= 0 else None,
                     'functionEnd': starts[index+1] if 0 <= index < len(starts)-1 else None,
                     'status': 'byte candidate; disassembly/caller semantics not established'})
    return refs
