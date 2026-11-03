"""Narrow native LNGP codec: Header + exact existing LANG + no embedded fonts.

Source 1.6.1 x86_64: discovery100e29820, header properties100a9a490,
header read100a99160, full pack read100a99d70, LANG read100b29df0.
No runtime acceptance follows from a successful local decode.
"""
import struct
import uuid
import io
import bisect

from frostpunk_assets import parse_lang, build_lang, HEADER, RECORD, read_payload, names_from_str
from frostpunk_archive_overlay import engine_gzip, records_from_bytes

VN_GUID = uuid.uuid5(uuid.NAMESPACE_URL, 'https://github.com/Master1C8/frostpunk-localization#RussianVN').bytes_le
VN_NAME = 'RussianVN'
VN_NATIVE_NAME = '\u0420\u0443\u0441\u0441\u043a\u0438\u0439 (VN)'


def filename_hash(name):
    data=name.encode('utf-8','surrogateescape');h=len(data);m=0x5bd1e995
    for pos in range(0,len(data)//4*4,4):
        k=struct.unpack_from('<I',data,pos)[0];k=k*m&0xffffffff
        k^=k>>24;k=k*m&0xffffffff;h=(h*m^k)&0xffffffff
    tail=data[len(data)//4*4:]
    for i,value in enumerate(tail):h^=value<<(8*i)
    if tail:h=h*m&0xffffffff
    h^=h>>13;h=h*m&0xffffffff;h^=h>>15
    return h


def add_pack_to_localizations(files, pack, filename='russian-vn.lngp'):
    """Append one independently named pack without replacing any original entry.

    The Mac custom_localizations mount has no iterator. The localizations archive
    does have one. Keep its original payloads, record order and opaque DAT gaps.
    Insert the new record in hash order; retain all old records in their existing
    relative order. The native reader uses the sorted archive index.
    """
    parse_pack(pack)
    stem='localizations'
    if set(files)!={stem+ext for ext in ('.dat','.idx','.str')}:
        raise ValueError('Explicit localization archive triplet required')
    rows=records_from_bytes(files,stem)
    identities=[r['identity'] for r in rows]
    if identities!=sorted(identities):
        raise ValueError('Source archive index must be sorted by identity')
    if list(names_from_str(files[stem+'.str']))!=identities:
        raise ValueError('Source archive name order differs from index order')
    name=filename
    if not name.endswith('.lngp') or not name.isascii() or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-._' for c in name):
        raise ValueError('Explicit safe lowercase LNGP filename required')
    identity=filename_hash(name)
    if any(r['name']==name or r['identity']==identity for r in rows):
        raise ValueError('Independent pack already present or identity collision')
    compressed=engine_gzip(pack)
    prefix=HEADER+struct.pack('<Q',len(rows)+1)
    ordinal=bisect.bisect_left(identities,identity)
    index_pos=11+ordinal*RECORD.size
    str_pos=11
    for _ in range(ordinal):
        length=struct.unpack_from('<I',files[stem+'.str'],str_pos+4)[0]
        str_pos+=8+length
    output={
        stem+'.dat':files[stem+'.dat']+compressed,
        stem+'.idx':prefix+files[stem+'.idx'][11:index_pos]+RECORD.pack(
            identity,len(compressed),len(pack),len(files[stem+'.dat']),1)+files[stem+'.idx'][index_pos:],
        stem+'.str':prefix+files[stem+'.str'][11:str_pos]+struct.pack('<II',identity,len(name))+name.encode()+files[stem+'.str'][str_pos:],
    }
    rebuilt=records_from_bytes(output,stem)
    old=[{k:v for k,v in r.items() if k!='ordinal'} for r in rows]
    retained=[{k:v for k,v in r.items() if k!='ordinal'} for r in rebuilt if r['identity']!=identity]
    if retained!=old:
        raise ValueError('An existing archive record changed')
    if read_payload(io.BytesIO(output[stem+'.dat']),rebuilt[ordinal])!=pack:
        raise ValueError('Independent pack archive readback differs')
    return output


def build_pack(lang, guid=VN_GUID, name=VN_NAME, native_name=VN_NATIVE_NAME):
    if len(guid)!=16 or guid==bytes(16):
        raise ValueError('Nonzero sixteen-byte independent language GUID required')
    if not name or not name.isascii() or '\0' in name or '\0' in native_name:
        raise ValueError('Invalid language name')
    rows=parse_lang(lang)
    if build_lang(rows)!=lang:
        raise ValueError('Embedded LANG must round trip byte exactly')
    header=guid+struct.pack('<3I',1,6,1)+bytes(16)+name.encode('ascii')+b'\0'
    for value in (native_name,'VN Revival',''):
        header+=value.encode('utf-16le')+b'\0\0'
    return header+lang+struct.pack('<H',0)


def parse_pack(raw):
    if len(raw)<49:raise ValueError('Truncated pack header')
    guid=raw[:16]
    if guid==bytes(16):raise ValueError('Empty language GUID')
    version=struct.unpack_from('<3I',raw,16)
    if version!=(1,6,1):raise ValueError('Unsupported game version')
    pos=44
    end=raw.find(b'\0',pos)
    if end<0 or end-pos>127:raise ValueError('Unterminated/oversized language name')
    name=raw[pos:end].decode('ascii');pos=end+1
    strings=[]
    for _ in range(3):
        start=pos
        while pos+2<=len(raw) and raw[pos:pos+2]!=b'\0\0':
            pos+=2
            if pos-start>4096:raise ValueError('Oversized header string')
        if pos+2>len(raw):raise ValueError('Unterminated UTF16 header string')
        strings.append(raw[start:pos].decode('utf-16le'));pos+=2
    header_end=pos
    if pos+4>len(raw):raise ValueError('Missing embedded LANG')
    size=struct.unpack_from('<I',raw,pos)[0]+4
    if pos+size+2!=len(raw):raise ValueError('Embedded LANG bounds/trailing bytes differ')
    lang=raw[pos:pos+size];pos+=size
    if struct.unpack_from('<H',raw,pos)[0]!=0:raise ValueError('Embedded fonts unsupported by this codec')
    rows=parse_lang(lang)
    if build_lang(rows)!=lang:raise ValueError('Embedded LANG reconstruction differs')
    return {'guid':guid.hex(),'gameVersion':list(version),'name':name,'nativeName':strings[0],
            'author':strings[1],'email':strings[2],'timestamps':raw[28:44].hex(),
            'headerBytes':header_end,'lang':lang,'records':len(rows),'fonts':0}
