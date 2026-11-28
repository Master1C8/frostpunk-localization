#!/usr/bin/env python3
"""Prepare a Windows GOG catalog from a pinned cumulative localization build."""

import argparse
import io
from itertools import chain
import json
import re
import struct
import zlib
from pathlib import Path
from zipfile import ZipFile

from build_windows_locale_probe import MAC_ENGLISH, WINDOWS_BASE, LANGUAGE_LABEL_PREFIX, english, rebind
from frostpunk_archive_overlay import append_overrides, engine_gzip, records_from_bytes
from frostpunk_assets import HEADER, RECORD, digest, file_digest, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import SOURCE_NAMES, add_autonyms, check_locale, project_font_rules
from frostpunk_language_pack import add_pack_to_localizations, build_pack, filename_hash, parse_pack
from frostpunk_vi_picker_font import ATLAS_NAME, GLYPH, WIDTH

RESOURCE = 'Contents/Resources/'
COMMON_SOURCE_BYTES = 600338633
COMMON_INDEX_SHA256 = '314abe97e07e2063dbb4f72f86c7bdc57365248be0e848aa7f1aec022dbe75d8'
WINDOWS_PROJECT_SHA256 = 'b3d67e2466573aa58bc18efd6b25ba9e525e71460d3edb0968748e0f23112348'


def checked(path, expected):
    if file_digest(path) != expected:
        raise ValueError(f'Input fingerprint differs: {path}')
    return path


def archive(resources, stem):
    return {f'{stem}.{ext}': (resources / f'{stem}.{ext}').read_bytes()
            for ext in ('dat', 'idx', 'str')}


def read_index(raw):
    if raw[:3] != HEADER or len(raw) < 11:
        raise ValueError('Unknown common archive index header')
    count, = struct.unpack_from('<Q', raw, 3)
    if len(raw) != 11 + count * RECORD.size:
        raise ValueError('Common archive index size differs')
    records = list(RECORD.iter_unpack(raw[11:]))
    identities = [row[0] for row in records]
    if identities != sorted(set(identities)):
        raise ValueError('Common archive index identities are not unique and ordered')
    return {row[0]: row for row in records}


def packed_data(stream, record):
    _, size, _, offset, _ = record
    stream.seek(offset)
    data = stream.read(size)
    if len(data) != size:
        raise ValueError('Truncated common archive payload')
    return data


def decoded_data(stream, record):
    identity, packed, raw, offset, flag = record
    return read_payload(stream, dict(compressedBytes=packed, uncompressedBytes=raw,
                                     offset=offset, compressionFlag=flag, name=f'0x{identity:08x}'))


def locale_catalog(mac_files, definitions, windows_source, mac_source):
    records = records_from_bytes(mac_files, 'localizations')
    data = io.BytesIO(mac_files['localizations.dat'])
    fallback = {r['key'][len(LANGUAGE_LABEL_PREFIX):]: r['value']
                for r in parse_lang(english(mac_files)) if r['key'].startswith(LANGUAGE_LABEL_PREFIX)}
    locales = {}
    payloads = {}
    for record in records:
        filename = record['name']
        if not filename.endswith('.lngp'):
            continue
        pack = parse_pack(read_payload(data, record))
        name = pack['name']
        props = definitions[name]
        locale = dict(name=name, guidHex=props['guidHex'], nativeName=pack['nativeName'],
                      isoCode=props['isoCode'], referenceLanguage=props['referenceLanguage'],
                      fallback=fallback[name], filename=filename)
        guid = check_locale(locale)
        if pack['guid'] != guid.hex() or name in locales or not fallback[name]:
            raise ValueError(f'Locale definition and packed data disagree: {name}')
        if not re.fullmatch(r'[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*', locale['isoCode']):
            raise ValueError(f'Invalid locale code: {name}')
        if props['referenceLanguage'] not in SOURCE_NAMES:
            raise ValueError(f'Unknown stock locale reference: {name}')
        picker_rows = {r['key'][len(LANGUAGE_LABEL_PREFIX):]: r['value']
                       for r in parse_lang(pack['lang']) if r['key'].startswith(LANGUAGE_LABEL_PREFIX)}
        target, binding = rebind(
            mac_source, windows_source, pack['lang'], dict(locale, nativeName=picker_rows[name])
        )
        target = add_autonyms(target, [
            dict(name=other, guidHex=definition['guidHex'], nativeName=picker_rows.get(other, fallback[other]))
            for other, definition in definitions.items() if other != name
        ])
        locale['englishRows'] = len(binding['windowsOnlyRows']) + len(binding['changedWindowsRows'])
        payloads[name] = build_pack(target, guid=guid, name=name, native_name=pack['nativeName'])
        locales[name] = locale
    if locales.keys() != definitions.keys():
        raise ValueError('Every configured locale must have exactly one independent pack')
    for field in ('guidHex', 'isoCode'):
        if len({item[field] for item in locales.values()}) != len(locales):
            raise ValueError(f'Duplicate locale {field}')
    return locales, payloads


def configured_project(windows, original_mac, compiled_mac, locales):
    project_font_rules(windows, platform='windows-gog')
    project_font_rules(original_mac)
    if compiled_mac[:35] != original_mac[:35]:
        raise ValueError('Changed Mac project prefix')
    count, = struct.unpack_from('<I', compiled_mac, 35)
    if count != len(SOURCE_NAMES) + len(locales) or compiled_mac[39:146] != original_mac[39:146]:
        raise ValueError('Changed stock project languages')
    additions = b''.join(b'\x01' + name.encode('ascii') + b'\0' for name in locales)
    ordered_names = compiled_mac[146:146+len(additions)]
    if sorted(ordered_names[:-1].split(b'\0')) != sorted(additions[:-1].split(b'\0')):
        raise ValueError('Project languages and registry disagree')
    pos = 146 + len(additions)
    if compiled_mac[pos:pos+13] != original_mac[146:159]:
        raise ValueError('Changed bytes between the project tables')
    num_fonts, = struct.unpack_from('<I', compiled_mac, pos + 13)
    first_font = pos + 17
    if compiled_mac[first_font:first_font+2930] != original_mac[163:3093]:
        raise ValueError('Changed Mac stock project font rules')
    font_end = len(compiled_mac) - len(original_mac[3093:])
    if compiled_mac[font_end:] != original_mac[3093:] or num_fonts <= 37:
        raise ValueError('Changed Mac project suffix')
    custom_rules = compiled_mac[first_font+2930:font_end]
    pos = 0
    for _ in range(num_fonts - 37):
        fields = []
        for _ in range(3):
            if custom_rules[pos] != 1:
                raise ValueError('Invalid project font NameString')
            end = custom_rules.index(0, pos+1)
            fields.append(custom_rules[pos+1:end].decode('ascii'))
            pos = end+1
        if fields[0] not in locales:
            raise ValueError(f'Unbound project font: {fields[0]}')
        pos += 32
    if pos != len(custom_rules):
        raise ValueError('Unparsed custom project font fields')
    return (windows[:35] + struct.pack('<I', count) + windows[39:146] + ordered_names
            + windows[146:159] + struct.pack('<I', num_fonts) + windows[163:3093]
            + custom_rules + windows[3093:])


def merged_font_registry(windows, mac_base, mac_mod):
    def font_names(data):
        names = data[4:-1].split(b'\0')
        if not data.endswith(b'\0') or names != sorted(set(names)) or len(names) != struct.unpack_from('<I', data)[0]:
            raise ValueError('Malformed font registry')
        return set(names)

    original = font_names(mac_base)
    mod = font_names(mac_mod)
    win = font_names(windows)
    if not original <= mod or not original <= win or (mod - original) & win:
        raise ValueError('Windows and macOS font registries cannot be merged additively')
    merged = sorted(win | (mod - original))
    return struct.pack('<I', len(merged)) + b'\0'.join(merged) + b'\0'


def picker_atlas(stock, approved, required, supplements=()):
    def decode(raw):
        magic, version, pages = struct.unpack_from('<3I', raw)
        if magic not in (0x23865209, 0x23f20ae4) or version != 9 or not 0 < pages < 255:
            raise ValueError('Unsupported Windows or Mac picker atlas')
        heights = struct.unpack_from(f'<{pages}I', raw, 12)
        start = 12 + pages * 4
        cuts = [start]
        for height in heights:
            cuts.append(cuts[-1] + WIDTH * height * 4)
        count, = struct.unpack_from('<I', raw, cuts[-1])
        rows = {row[7]: row for row in GLYPH.iter_unpack(raw[cuts[-1]+4:-12])}
        if len(rows) != count:
            raise ValueError('Duplicate or truncated picker glyph records')
        return heights, cuts, rows

    heights, cuts, rows = decode(stock)
    missing = sorted(required - rows.keys())
    if not missing:
        return None
    sources = {}
    unmatched = set(missing)
    for source in chain((approved,), supplements):
        src_heights, src_cuts, src_rows = decode(source)
        covered = unmatched & src_rows.keys()
        for code in covered:
            row = src_rows[code]
            left, right, top, bottom = map(int, row[:4])
            page = row[8]
            if 0 <= left < right <= WIDTH and 0 <= top < bottom <= src_heights[page]:
                sources[code] = (source, src_cuts[page], row, left, right, top, bottom)
        unmatched -= sources.keys()
        if not unmatched:
            break
    if unmatched:
        raise ValueError('Missing approved picker glyphs: ' + ', '.join(f'U+{c:04X}' for c in sorted(unmatched)))
    tiles = []
    x = y = shelf = 0
    for code in missing:
        source, start, row, left, right, top, bottom = sources[code]
        width, height = right-left, bottom-top
        if x + width > WIDTH:
            x, y, shelf = 0, y + shelf + 1, 0
        tiles.append((source, start, left, top, width, height, x, y))
        rows[code] = (x, x + width, y, y + height, *row[4:8], len(heights), row[9])
        x += width + 1
        shelf = max(shelf, height)
    page_height = y + shelf
    if page_height > 4096:
        raise ValueError('Picker additions exceed one atlas page')
    pixels = bytearray(WIDTH * page_height * 4)
    for source, start, left, top, width, height, x, y in tiles:
        for line in range(height):
            src = start + ((top + line) * WIDTH + left) * 4
            dest = ((y + line) * WIDTH + x) * 4
            pixels[dest:dest+width*4] = source[src:src+width*4]
    sections = (stock[:8], struct.pack(f'<{len(heights)+2}I', len(heights)+1, *heights, page_height),
                memoryview(stock)[cuts[0]:cuts[-1]], pixels, struct.pack('<I', len(rows)),
                b''.join(GLYPH.pack(*rows[code]) for code in sorted(rows)), stock[-12:])
    compressor = zlib.compressobj(6, zlib.DEFLATED, -15)
    packed = b'\x1f\x8b\x08\0\0\0\0\0\0\xff'
    packed += b''.join(compressor.compress(section) for section in sections) + compressor.flush()
    return packed, sum(map(len, sections)), 1


def common_overlay(win_index, mac_base, mac_mod, windows_project, windows_picker, locales):
    original_index = read_index((mac_base / 'common.idx').read_bytes())
    source_index = read_index((mac_mod / 'common.idx').read_bytes())
    names = names_from_str((mac_mod / 'common.str').read_bytes())
    windows_records = read_index(win_index)
    original_checks = {}
    project_id = filename_hash('project.configbin')
    with (mac_base / 'common.dat').open('rb') as stock, (mac_mod / 'common.dat').open('rb') as source:
        project = configured_project(windows_project, decoded_data(stock, original_index[project_id]),
                                     decoded_data(source, source_index[project_id]), locales)
        updates = {project_id: (engine_gzip(project), len(project), 1)}
        for identity, name in names.items():
            if not name.endswith('.binfont'):
                continue
            target = source_index[identity]
            raw = packed_data(source, target)
            if identity in original_index:
                prior = original_index[identity]
                before = packed_data(stock, prior)
                if raw == before and target[2] == prior[2]:
                    continue
                win = windows_records[identity]
                if (win[1], win[2], win[4]) != (prior[1], prior[2], prior[4]):
                    if name != ATLAS_NAME or windows_picker is None:
                        raise ValueError(f'Stock Windows atlas layout differs for {name}')
                    packed_windows = windows_picker.read_bytes()
                    if len(packed_windows) != win[1] or win[4] != 1:
                        raise ValueError('Extracted Windows picker atlas length differs')
                    original_checks[name] = {'offset': win[3], 'size': win[1], 'sha256': digest(packed_windows)}
                    raw_windows = decoded_data(io.BytesIO(packed_windows), (*win[:3], 0, win[4]))
                    required = {ord(c) for item in locales.values() for c in item['fallback'] if not c.isspace()}
                    supplements = (decoded_data(source, source_index[key]) for key, asset in names.items()
                                   if asset.endswith('.binfont') and key not in original_index)
                    extension = picker_atlas(raw_windows, decoded_data(source, target), required, supplements)
                    if extension is not None:
                        updates[identity] = extension
                    continue
                original_checks[name] = {'offset': win[3], 'size': win[1], 'sha256': digest(before)}
            elif identity in windows_records:
                raise ValueError(f'Independent font collides with an original Windows record: {name}')
            updates[identity] = (raw, target[2], target[4])
        data = bytearray()
        for identity, (packed, size, flag) in updates.items():
            windows_records[identity] = (identity, len(packed), size, COMMON_SOURCE_BYTES + len(data), flag)
            data.extend(packed)
    output_index = HEADER + struct.pack('<Q', len(windows_records))
    output_index += b''.join(RECORD.pack(*windows_records[key]) for key in sorted(windows_records))
    return output_index, data, original_checks, [names[key] for key in updates]


def locale_header(locales):
    entries = []
    for locale in locales.values():
        guid = ','.join(f'0x{b:02x}' for b in bytes.fromhex(locale['guidHex']))
        label = json.dumps(locale['nativeName'], ensure_ascii=False)
        fields = [json.dumps(locale[k]) for k in ('name', 'referenceLanguage', 'isoCode')]
        entries.append('{{' + guid + '}, ' + ', '.join(fields) + ', L' + label + '},')
    return '\n'.join(entries) + '\n'


def build(args):
    if args.output.exists() or args.output.is_symlink():
        raise ValueError('Use a new catalog output directory')
    win = args.windows
    for name, expected in WINDOWS_BASE.items():
        checked(win / name, expected)
    with ZipFile(args.mac_package) as package:
        raw_manifest = package.read('manifest.json')
    if digest(raw_manifest) != args.mac_manifest_sha256:
        raise ValueError('Cumulative Mac manifest fingerprint differs')
    files = json.loads(raw_manifest)['files']
    for root, side in ((args.mac_stock, 'source'), (args.mac_compiled, 'target')):
        for name in ('common.dat', 'common.idx', 'common.str', 'localizations.dat', 'localizations.idx', 'localizations.str'):
            checked(root / name, files[RESOURCE + name][side])
    registry = RESOURCE + 'VNLocalizations/locales.json'
    definitions = json.loads(checked(args.mac_compiled / 'VNLocalizations/locales.json',
                                     files[registry]['target']).read_text())['languages']
    original_mac = archive(args.mac_stock, 'localizations')
    compiled_mac = archive(args.mac_compiled, 'localizations')
    windows = {name: (win / name).read_bytes() for name in WINDOWS_BASE if name.startswith('localizations.')}
    windows['localizations.str'] = original_mac['localizations.str']
    mac_source = english(original_mac)
    if digest(mac_source) != MAC_ENGLISH:
        raise ValueError('Mac source rows differ from the verified text binding')
    windows_source = english(windows)
    locales, packs = locale_catalog(compiled_mac, definitions, windows_source, mac_source)
    def font_registry(source):
        row, = (r for r in records_from_bytes(source, 'localizations') if r['name'] == 'fonts.config')
        return read_payload(io.BytesIO(source['localizations.dat']), row)

    fallbacks = [dict(item, nativeName=item['fallback']) for item in locales.values()]
    archive_out = append_overrides(windows, 'localizations', {
        'english.lang': add_autonyms(windows_source, fallbacks),
        'fonts.config': merged_font_registry(*(font_registry(a) for a in (windows, original_mac, compiled_mac))),
    })
    for name, pack in packs.items():
        archive_out = add_pack_to_localizations(archive_out, pack, filename=locales[name]['filename'])
    windows_project = checked(win / 'project.configbin', WINDOWS_PROJECT_SHA256).read_bytes()
    win_idx = checked(win / 'common.idx', COMMON_INDEX_SHA256).read_bytes()
    index, data, font_preflight, assets = common_overlay(win_idx, args.mac_stock, args.mac_compiled,
                                                         windows_project, args.windows_picker, locales)
    args.output.mkdir(parents=True)
    payload = args.output / 'payload'
    payload.mkdir()
    for name, value in archive_out.items():
        (payload / name).write_bytes(value)
    (payload / 'common.idx').write_bytes(index)
    (payload / 'common.dat.append').write_bytes(data)
    (args.output / 'locale-registry.inc').write_text(locale_header(locales), encoding='utf-8')
    (args.output / 'catalog.json').write_text(json.dumps({
        'macManifestSha256': args.mac_manifest_sha256,
        'locales': list(locales.values()), 'commonAssets': assets,
        'windowsOriginalFontChecks': font_preflight,
    }, indent=2) + '\n', encoding='utf-8')
    print(f'Prepared {len(locales)} VN locales and {len(assets)} common resources')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('windows', 'mac-stock', 'mac-compiled', 'mac-package', 'output'):
        parser.add_argument('--' + arg, required=True, type=Path)
    parser.add_argument('--mac-manifest-sha256', required=True)
    parser.add_argument('--windows-picker', type=Path)
    build(parser.parse_args())


if __name__ == '__main__':
    main()
