#!/usr/bin/env python3
"""Build and read back a detached Thai diagnostic fixture. Never runs Frostpunk."""
import argparse
import ctypes as ct
import io
import re
import subprocess
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import adapt_archive, font_coverage, pinned
from frostpunk_assets import archive_records, build_lang, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config, project_font_rules
from prepare_source_handoff import TOKEN
from ru_vn_installer import require_closed, state, verify_signature
from validate_source import validate_target

CONFIG = ROOT / 'localization/locales/th/config.json'
DESCRIPTOR = 'Contents/Resources/VNLocalizations/locales.json'
NO_SPACES = 'วันนี้ท้องฟ้าแจ่มใสคุณยายกำลังต้มน้ำอยู่ข้างหน้าต่างแล้วเด็กๆก็วิ่งออกไปเล่นด้วยกัน'
SAMPLES = {
    7080: ('Generated/DilemmasConfig/Dilemmas/Main Scenario + GAME ENDING EVENTS/Entries/Intro/Description',
           NO_SPACES + '\n\nปิ้ง กุ้ง น้ำ ก่ำ ผู้รู้ เก้า\n\nDLC 2 / −40°C / 50% (VN) จบการทดสอบ'),
    22133: ('UI/Menu/MainPanel/Credits', 'ดูป้ายทดสอบ'),
    22254: ('UI/Menu/Settings/Resolution', 'ตั้งค่าหน้าจอ'),
    22539: ('UI/OtherPanels/Population/SpecialistCountTooltip', 'ผู้รู้ {Count}/{TotalCount} คน'),
    22546: ('UI/OtherPanels/Population/WorkerCountTooltip', 'ผู้ช่วย {Count}/{TotalCount} คน'),
    22640: ('UI/OtherPanels/Time/DayNumber', 'วันที่ {Value}'),
}


def synthetic_lang(english):
    rows = parse_lang(english)
    assert len(rows) == 23475 and build_lang(rows) == english
    target = [dict(row) for row in rows]
    for index, (key, value) in SAMPLES.items():
        assert rows[index]['key'] == key
        assert rows[index]['value'].count('\n') == value.count('\n')
        target[index]['value'] = value
    compiled = build_lang(target)
    checked = parse_lang(compiled)
    validate_target(rows, checked)
    assert [row['value'] for row in checked] == [row['value'] for row in target]
    assert build_lang(checked) == compiled
    assert {a['ordinal'] for a, b in zip(rows, checked) if a['value'] != b['value']} == SAMPLES.keys()
    return compiled


def shape(font, value, fallback=False):
    command = ['hb-shape', '--output-format=json', '--no-glyph-names']
    if fallback:
        command.append('--shapers=fallback')
    return load(subprocess.check_output([*command, str(font), value]))


def font_reference(font, locale, matrix):
    text = matrix['sample'] + locale['nativeName'] + ''.join(
        TOKEN.sub('', value) for _, value in SAMPLES.values()
    ) + '0123456789'
    chars = sorted(set(text) - {'\n'})
    missing = [f'U+{ord(char):04X}' for char in chars if not shape(font, char, True)[0]['g']]
    assert not missing, missing
    probes = {}
    for value in ('ปิ้ง', 'กุ้ง', 'น้ำ', 'ก่ำ', 'ผู้รู้', 'เก้า', 'DLC 2 / −40°C / 50% (VN)'):
        ot, fallback = shape(font, value), shape(font, value, True)
        assert all(g['g'] for g in ot + fallback)
        probes[value] = {'shaped': ot, 'unpositioned': fallback}
    assert any(g['dx'] or g['dy'] for g in probes['ปิ้ง']['shaped'])
    assert probes['น้ำ']['shaped'] != probes['น้ำ']['unpositioned']
    return {'version': subprocess.check_output(['hb-shape', '--version'], text=True).splitlines()[0],
            'coveredCodepoints': len(chars), 'missing': missing, 'runs': probes}


def line_break_reference(text):
    library = ct.CDLL('/usr/lib/libicucore.A.dylib')
    library.ubrk_open.argtypes = [ct.c_int32, ct.c_char_p, ct.c_void_p, ct.c_int32,
                                  ct.POINTER(ct.c_int32)]
    library.ubrk_open.restype = ct.c_void_p
    for function in (library.ubrk_first, library.ubrk_next, library.ubrk_close):
        function.argtypes = [ct.c_void_p]
    library.ubrk_close.restype = None
    version = (ct.c_uint8 * 4)()
    library.u_getVersion(version)
    utf16 = text.encode('utf-16-le')
    status = ct.c_int32()
    iterator = library.ubrk_open(2, b'th', utf16, len(utf16) // 2, ct.byref(status))
    if not iterator or status.value > 0:
        raise ValueError(f'ICU line break iterator unavailable: {status.value}')
    try:
        offsets = [library.ubrk_first(iterator)]
        for offset in iter(lambda: library.ubrk_next(iterator), -1):
            offsets.append(offset)
    finally:
        library.ubrk_close(iterator)
    assert offsets[0] == 0 and offsets[-1] * 2 == len(utf16) and len(offsets) > 2
    return {'icuVersion': '.'.join(map(str, version)), 'utf16Offsets': offsets,
            'segments': [utf16[a*2:b*2].decode('utf-16-le') for a,b in zip(offsets, offsets[1:])]}


def main():
    if not __debug__:
        raise RuntimeError('Probe requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    out = (ROOT / args.output).resolve()
    if not out.is_relative_to(ROOT / 'dist') or out == ROOT / 'dist' or out.exists():
        raise ValueError('Use a fresh project dist directory')

    config = load(CONFIG.read_bytes())
    assert config['siteLocale'] == 'th'
    probe, locale = config['probe'], config['runtimeIdentity']
    previous = probe['previousLocales']
    matrix, = [row for row in load(pinned(probe['matrix']))['locales'] if row['locale'] == 'th']
    fonts = {row['font']: row for row in load(pinned(probe['fontInventory']))['fonts']}
    assert len(fonts) == 20 and matrix['fontRoles'].keys() <= fonts.keys()
    assert matrix['staticFontStatus'] == 'missing sample glyphs in all fonts'
    for item in config['source']['inputs']:
        pinned(item)
    source = {r['path'].rsplit('/', 1)[1]: r for r in config['source']['inputs']}
    english, original_config = (pinned(source[name]) for name in ('english.lang', 'project.configbin'))
    font = ROOT / probe['referenceFont']['path']
    pinned(probe['referenceFont'])
    pinned(probe['license'])
    reference = font_reference(font, locale, matrix)
    breaks = line_break_reference(NO_SPACES)

    with ZipFile(io.BytesIO(pinned(probe['basePackage']))) as package:
        manifest = load(package.read('manifest.json'))
        assert manifest['runtimeName'] == previous[-1]['name']
        assert manifest['builtInSlotsReplaced'] == 0
        descriptor = load(package.read('payload/locales.json'))
    base = ROOT / probe['baseApp']
    require_closed(base)
    assert state(base, manifest) == 'installed'
    verify_signature(base)
    assert descriptor == load((base / DESCRIPTOR).read_bytes())
    resources = base / 'Contents/Resources'
    compiled = synthetic_lang(english)
    archive, pack_hash, preserved = adapt_archive(resources, english, compiled, previous, locale)
    assert len(preserved) == 22
    assert list(descriptor['languages']) == [item['name'] for item in previous]
    old_descriptors = dict(descriptor['languages'])
    descriptor['languages'][locale['name']] = {
        field: locale[field] for field in ('guidHex', 'referenceLanguage', 'isoCode')
    }
    assert all(descriptor['languages'][name] == item for name, item in old_descriptors.items())

    common = archive_records(resources, 'common')
    stock = font_coverage(resources, common, fonts, {'thaiMatrix': sorted(set(matrix['sample']))}, set())
    assert all(len(row['groups']['thaiMatrix']['missing']) == len(set(matrix['sample']))
               for row in stock.values())
    record, = [row for row in common if row['name'] == 'project.configbin']
    with (resources / 'common.dat').open('rb') as stream:
        assert read_payload(stream, record) == custom_project_config(original_config, previous)
    candidate_config = custom_project_config(original_config, previous + [locale])
    existing_resources = {row['name'] for row in common}
    mapped = []
    for (language, role, _), _ in project_font_rules(original_config):
        if language == locale['fontReferenceLanguage']:
            face = locale['fontFaceOverrides'][role]
            assert b'\x01' + locale['name'].encode() + b'\0\x01' + role.encode() + b'\0\x01' + face.encode() + b'\0' in candidate_config
            mapped.append({'role': role, 'candidateFace': face})
    assert len(mapped) == 4
    expected_resource = 'fonts/' + font.name.lower() + '.binfont'
    assert expected_resource not in existing_resources

    files = {**archive, 'project.configbin': candidate_config, 'locales.json': encode(descriptor)}
    out.mkdir()
    for name, binary in files.items():
        (out / name).write_bytes(binary)
        assert (out / name).read_bytes() == binary
    receipt = {
        'status': 'detached static fixture passed; game rendering unverified',
        'runtime': 'not-run',
        'configurationSha256': sha(CONFIG.read_bytes()),
        'basePackage': probe['basePackage'],
        'languagePackSha256': pack_hash,
        'storedLangRecords': 23475,
        'changedRecords': {f'english.lang:{i}': {'key': k, 'syntheticValue': v}
                           for i, (k, v) in SAMPLES.items()},
        'substitutionExamples': [
            {'values': dict(Count=count, TotalCount=250, Value=count),
             'expectedDisplays': [SAMPLES[i][1].format(Count=count, TotalCount=250, Value=count)
                                  for i in (22539, 22546, 22640)]}
            for count in (1, 21, 123)
        ],
        'unspacedTextContainsWhitespace': bool(re.search(r'\s', NO_SPACES)),
        'preservedPayloads': preserved,
        'preservedLocaleDescriptors': list(old_descriptors),
        'candidateMappings': mapped,
        'candidateBitmapResource': {'path': expected_resource, 'status': 'absent'},
        'hostFontReference': reference,
        'hostLineBreakReference': breaks,
        'stockBitmapCoverage': {'verifiedFaces': len(stock), 'thaiGlyphs': 0,
                                'matrixCodepoints': len(set(matrix['sample']))},
        'files': {name: sha(raw) for name, raw in files.items()},
    }
    (out / 'receipt.json').write_bytes(encode(receipt))
    print(out / 'receipt.json')


if __name__ == '__main__':
    main()
