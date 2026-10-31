"""Strict read-only codec for Frostpunk's ordered unlock catalog.

The internal symbol and GUID are separate from the nullable localized display
reference. Parsing and exact re-encoding do not establish runtime visibility.
"""
import struct


def decode_unlocks(data):
    pos=0
    def raw(size):
        nonlocal pos
        if size<0 or pos+size>len(data):raise ValueError('unlock bounds')
        value=data[pos:pos+size];pos+=size;return value
    def byte():return raw(1)[0]
    def string(nullable=False):
        flag=byte()
        if nullable and flag==0:return None
        if flag!=1:raise ValueError('unlock string flag')
        nonlocal pos
        end=data.find(b'\0',pos)
        if end<0 or end-pos>8192:raise ValueError('unlock string termination')
        value=raw(end-pos).decode('utf-8','surrogateescape');raw(1);return value
    count=struct.unpack('<I',raw(4))[0]
    if count>65535:raise ValueError('unlock count')
    entries=[]
    for index in range(count):
        start=pos
        if byte()!=1:raise ValueError('unlock entry flag')
        symbol=string();guid=raw(16).hex();reference=string(True)
        if reference is not None and not reference.startswith('@Generated/UnlocksConfig/Unlocks/'):
            raise ValueError('unlock catalog-reference prefix')
        entries.append({'index':index,'sourceStart':start,'symbol':symbol,'guid':guid,
                        'catalogReference':reference,'sourceEnd':pos})
    if pos!=len(data):raise ValueError('unlock trailing bytes')
    if len({e['guid'] for e in entries})!=len(entries):raise ValueError('duplicate unlock GUID')
    return {'entries':entries,'fileBytes':len(data)}


def encode_unlocks(graph):
    def string(value):
        return b'\0' if value is None else b'\x01'+value.encode('utf-8','surrogateescape')+b'\0'
    entries=graph['entries']
    return struct.pack('<I',len(entries))+b''.join(
        b'\x01'+string(e['symbol'])+bytes.fromhex(e['guid'])+string(e['catalogReference']) for e in entries)


def bind_unlocks(graph,rows):
    by_key={}
    for row in rows:
        if row['key'] in by_key:raise ValueError('ambiguous source key')
        by_key[row['key']]=row
    bindings=[]
    for entry in graph['entries']:
        reference=entry['catalogReference']
        if reference is None:continue
        key=reference[1:]
        if key not in by_key:raise ValueError('unresolved unlock display reference')
        expected='Generated/UnlocksConfig/Unlocks/'+entry['symbol']+'/Display name'
        if key!=expected:raise ValueError('unlock reference/symbol ownership differs')
        bindings.append({'symbol':entry['symbol'],'guid':entry['guid'],'sourceId':by_key[key]['id'],
                         'key':key,'sourceStart':entry['sourceStart'],'sourceEnd':entry['sourceEnd']})
    expected_ids={r['id'] for r in rows if r['key'].startswith('Generated/UnlocksConfig/Unlocks/')}
    if {b['sourceId'] for b in bindings}!=expected_ids:raise ValueError('incomplete unlock source membership')
    return bindings
