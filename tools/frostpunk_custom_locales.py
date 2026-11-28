"""Additional GUID-based languages; never reuse an existing locale identity."""
import io
import re
import struct

from frostpunk_assets import parse_lang, build_lang, read_payload
from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_language_pack import build_pack, add_pack_to_localizations, VN_GUID

SOURCE_NAMES=('English','Polish','German','French','Spanish','Russian','Japanese',
              'Korean','Italian','Chinese','Turkish','Brazilian')
BUILTIN_NAMES={n.lower() for n in SOURCE_NAMES}|{'ancient','arabic','farsi','portuguese','default'}
RU={'name':'RussianVN','nativeName':'\u0420\u0443\u0441\u0441\u043a\u0438\u0439 (VN)',
    'guidHex':VN_GUID.hex(),'referenceLanguage':'Russian','isoCode':'ru',
    'fontReferenceLanguage':'Russian','filename':'russian-vn.lngp'}


def check_locale(locale):
    name=locale['name']
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9]{2,63}',name) or name.lower() in BUILTIN_NAMES:
        raise ValueError('A new language identity is required; built-in slots are protected')
    guid=bytes.fromhex(locale['guidHex'])
    if len(guid)!=16 or guid==bytes(16) or any(guid==struct.pack('<I',0x07800000+i)+bytes(12) for i in range(16)):
        raise ValueError('A distinct sixteen-byte GUID is required')
    return guid


def add_autonyms(lang,locales):
    rows=parse_lang(lang);known={r['key'] for r in rows};extra=[]
    for locale in locales:
        check_locale(locale);key='UI/Menu/Settings/LanguageNames/'+locale['name']
        if key in known:raise ValueError('Custom autonym already exists')
        known.add(key);extra.append({'ordinal':len(rows)+len(extra),'key':key,'value':locale['nativeName']})
    result=build_lang(rows+extra)
    if result[8:len(lang)]!=lang[8:]:raise ValueError('Existing ordered LANG bytes changed')
    return result


def project_font_rules(source, *, platform='macos'):
    """Decode the pinned vendor font rules, retaining the exact suffix bytes."""
    layouts = {'macos': (10290, (1, 6, 1)), 'windows-gog': (10130, (1, 6, 3))}
    layout = layouts.get(platform)
    if layout is None or len(source) != layout[0] or struct.unpack_from('<3I', source) != layout[1]:
        raise ValueError('Unsupported project config')
    expected=struct.pack('<I',12)+b''.join(b'\1'+n.encode()+b'\0' for n in SOURCE_NAMES)
    if source[35:146]!=expected:raise ValueError('Source language list changed')
    if struct.unpack_from('<I',source,159)[0]!=37:raise ValueError('Source font count changed')
    pos=163;rules=[]
    for _ in range(37):
        values=[];language_end=None
        for field in range(3):
            if source[pos]!=1:raise ValueError('Unexpected font NameString encoding')
            end=source.index(0,pos+1);values.append(source[pos+1:end].decode('ascii'));pos=end+1
            if field==0:language_end=pos
        pos+=32
        rules.append((values,source[language_end:pos]))
    if pos!=3093:raise ValueError('Font rule boundary changed')
    return rules


def custom_project_config(source,locales,*,platform='macos'):
    rules=project_font_rules(source,platform=platform)
    names=[]
    for locale in locales:
        check_locale(locale)
        if locale['name'].lower() in {n.lower() for n in names}:raise ValueError('Duplicate custom locale name')
        names.append(locale['name'])
    if len({bytes.fromhex(x['guidHex']) for x in locales})!=len(locales):raise ValueError('Duplicate custom locale GUID')
    additions=[]
    for locale in locales:
        base=[r for r in rules if r[0][0]==locale['fontReferenceLanguage']]
        if not base:raise ValueError('Missing explicit font reference')
        overrides=locale.get('fontFaceOverrides',{})
        if not overrides.keys() <= {fields[1] for fields,_ in base}:
            raise ValueError('Unknown font role in locale override')
        for (_,role,face),suffix in base:
            if role in overrides:
                replacement=overrides[role]
                if not re.fullmatch(r'[A-Za-z0-9_-]+\.(ttf|otf)',replacement):
                    raise ValueError('Invalid locale font face')
                namestring=b'\1'+face.encode()+b'\0'
                position=len(role)+2
                suffix=suffix[:position]+b'\1'+replacement.encode()+b'\0'+suffix[position+len(namestring):]
            additions.append(b'\1'+locale['name'].encode()+b'\0'+suffix)
    return (source[:35]+struct.pack('<I',12+len(names))+source[39:146]+
            b''.join(b'\1'+name.encode()+b'\0' for name in names)+source[146:159]+
            struct.pack('<I',37+len(additions))+source[163:3093]+b''.join(additions)+source[3093:])


def build_russian_archive(files,accepted_lang):
    rows=records_from_bytes(files,'localizations')
    if len(rows)!=20 or any(r['name'].endswith('.lngp') for r in rows):raise ValueError('Original twenty-entry archive required')
    english=next(r for r in rows if r['name']=='english.lang')
    shared=read_payload(io.BytesIO(files['localizations.dat']),english)
    with_label=append_overrides(files,'localizations',{'english.lang':add_autonyms(shared,[RU])})
    pack=build_pack(add_autonyms(accepted_lang,[RU]),guid=check_locale(RU),name=RU['name'],native_name=RU['nativeName'])
    result=add_pack_to_localizations(with_label,pack,filename=RU['filename'])
    return result,pack
