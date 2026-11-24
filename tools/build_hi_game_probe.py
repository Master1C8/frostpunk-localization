#!/usr/bin/env python3
"""Bind a synthetic Hindi atlas fixture to a fresh isolated Frostpunk copy."""
import argparse
import json
from pathlib import Path
import struct
import subprocess

from build_hi_cluster_probe import NATIVE_SAMPLES, SUBTITLE, translate_for_atlas
from build_hi_probe import LOCALE, ROOT, fixture
from build_vi_probe import common_updates
from build_vi_vn_package import register_fonts
from build_zh_tw_probe import adapt_archive
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import RECORD, archive_records, build_lang, digest, file_digest, names_from_str, read_payload
from frostpunk_custom_locales import project_font_rules
from frostpunk_vi_picker_font import ATLAS_NAME, GLYPH, WIDTH
from ru_vn_installer import require_closed, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target


FACE = 'hi-probe.ttf'
ATLAS = f'fonts/{FACE}.binfont'
PROJECT = 'localization/assets/common/project.configbin'
ORIGINAL = 'Contents/Resources/VNLocalizations/Frostpunk.original'
ENGINE = 'Contents/MacOS/Frostpunk.vn-engine'
BRIDGE = 'Contents/Frameworks/VNFrostpunkLanguages.dylib'
WRAP_ANCHORS = ('1761', '2762', '3763', '4764', '5765', '6766')


def extend_project(current, names, face=FACE):
    stock = (ROOT / PROJECT).read_bytes()
    stock_rules = project_font_rules(stock)
    prior_names = b''.join(b'\1' + name.encode() + b'\0' for name in names)
    font_count_pos = 159 + len(prior_names)
    name = b'\1' + LOCALE['name'].encode() + b'\0'
    assert current[:39] == stock[:35] + struct.pack('<I', 12 + len(names))
    assert current[39:font_count_pos] == stock[39:146] + prior_names + stock[146:159]
    count, = struct.unpack_from('<I', current, font_count_pos)
    start = font_count_pos + 4
    assert current[start:start + 3093 - 163] == stock[163:3093] and count >= 37
    end = start
    custom_rule_names = []
    for i in range(count):
        fields = []
        for _ in range(3):
            assert current[end] == 1
            field_end = current.index(0, end + 1)
            fields.append(current[end + 1:field_end].decode('ascii'))
            end = field_end + 1
        end += 32
        if i >= 37:
            custom_rule_names.append(fields[0])
    assert set(custom_rule_names) == set(names) and current[end:] == stock[3093:]
    russian = [(fields, suffix[-32:]) for fields, suffix in stock_rules if fields[0] == 'Russian']
    assert len(russian) == 4
    added = b''.join(name + b'\1' + fields[1].encode() + b'\0\1' + face.encode() + b'\0' + suffix
                     for fields, suffix in russian)
    result = (current[:35] + struct.pack('<I', 13 + len(names)) + current[39:146 + len(prior_names)] + name
              + current[146 + len(prior_names):font_count_pos] + struct.pack('<I', count + len(russian))
              + current[start:end] + added + current[end:])
    assert len(result) - len(current) == len(name) + len(added)
    return result, [fields[1] for fields, _ in russian]


def atlas_parts(raw):
    magic, version, count = struct.unpack_from('<3I', raw)
    assert version == 9 and 0 < count < 255
    heights = struct.unpack_from(f'<{count}I', raw, 12)
    start = 12 + 4 * count
    end = start + WIDTH * sum(heights) * 4
    records = list(GLYPH.iter_unpack(memoryview(raw)[end + 4:-12]))
    assert [r[7] for r in records] == sorted({r[7] for r in records})
    assert len(records) == struct.unpack_from('<I', raw, end)[0]
    return magic, heights, memoryview(raw)[start:end], {row[7]: row for row in records}, raw[-12:]


def append_picker_atlas(stock, supplement, picker_aliases):
    magic, heights, pixels, records, suffix = atlas_parts(stock)
    _, extra_heights, extra_pixels, extra, _ = atlas_parts(supplement)
    calibrator = ord('N')
    assert len(extra_heights) == 1 and len(heights) < 254
    assert set(extra) == picker_aliases | {calibrator} and picker_aliases.isdisjoint(records)
    y_offset = records[calibrator][6] - extra[calibrator][6]
    additions = {}
    for code in picker_aliases:
        left, right, top, bottom, advance, dx, dy, _, page, channel = extra[code]
        assert page == 0 and 0 <= left < right <= WIDTH and 0 <= top < bottom <= extra_heights[0]
        additions[code] = (left, right, top, bottom, advance, dx, dy + y_offset, code, len(heights), channel)
    combined = records | additions
    sections = (struct.pack(f'<{4 + len(heights)}I', magic, 9, len(heights) + 1, *heights, *extra_heights),
                pixels, extra_pixels, struct.pack('<I', len(combined)),
                b''.join(GLYPH.pack(*combined[code]) for code in sorted(combined)), suffix)
    result = b''.join(sections)
    _, final_heights, final_pixels, read_back, final_suffix = atlas_parts(result)
    assert final_heights == heights + extra_heights and final_suffix == suffix
    assert final_pixels[:len(pixels)] == pixels and final_pixels[len(pixels):] == extra_pixels
    assert all(read_back[code] == row for code, row in records.items())
    return result


def descriptor_for_probe(source, aliases):
    descriptor = json.loads(source)
    prior = descriptor['languages']
    native = []
    for row in prior['RussianVN']['nativeText']:
        logical = NATIVE_SAMPLES[row['id']]
        alias = translate_for_atlas(logical, aliases).encode('utf-16-le')
        size = len(bytes.fromhex(row['sourceHex']))
        assert len(alias) <= size and size % 2 == 0
        native.append(dict(row, targetHex=alias.ljust(size, b'\0').hex()))
    assert {row['id'] for row in native} == NATIVE_SAMPLES.keys()
    return (json.dumps(dict(descriptor, languages={**prior, LOCALE['name']: {
        'guidHex': LOCALE['guidHex'], 'referenceLanguage': 'Russian', 'isoCode': 'hi', 'nativeText': native,
    }}), ensure_ascii=False, indent=2) + '\n').encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font-fixture', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--wrap-control', action='store_true', help='Use one long synthetic Hindi opening paragraph')
    args = parser.parse_args()
    fonts, output = args.font_fixture.resolve(), args.output.resolve()
    dist = ROOT / 'dist'
    if not __debug__ or not output.is_relative_to(dist) or output == dist or output.exists():
        raise ValueError('Use enabled assertions and a fresh project dist directory')
    font_receipt = json.loads((fonts / 'receipt.json').read_bytes())
    assert all(file_digest(fonts / path) == sha for path, sha in font_receipt['artifacts'].items())
    aliases = font_receipt['checks']['graphemeAliases']
    source, rows, _, changes, resources, descriptor, previous = fixture()
    if args.wrap_control:
        paragraphs = changes[7080].split('\n\n')
        assert len(paragraphs) == 3
        paragraphs[0] = ' '.join(f'{marker} कि क्ष र्क क्र क़ पँ कु' for marker in WRAP_ANCHORS)
        changes[7080] = '\n\n'.join(paragraphs)
        assert changes[7080].count('\n') == rows[7080]['value'].count('\n')
    base = resources.parents[1]
    require_closed(base)
    fallback = translate_for_atlas(LOCALE['nativeName'], aliases)
    target = [dict(row) for row in rows]
    for i, value in changes.items():
        if i == 22048:
            assert value.count(SUBTITLE) == 1
            target[i]['value'] = value.replace(SUBTITLE, translate_for_atlas(SUBTITLE, aliases), 1)
        else:
            target[i]['value'] = translate_for_atlas(value, aliases)
    assert validate_target(rows, target)
    archive, pack_sha, preserved = adapt_archive(resources, source, build_lang(target), previous, LOCALE,
                                                  fallback_autonym=fallback)
    archive, registry = register_fonts(archive, [FACE], preserved['fonts.config'])
    stock = {row['name']: row for row in archive_records(resources, 'common')}
    with (resources / 'common.dat').open('rb') as stream:
        project, roles = extend_project(read_payload(stream, stock['project.configbin']),
                                        [locale['name'] for locale in previous])
        picker = append_picker_atlas(read_payload(stream, stock[ATLAS_NAME]),
                                    (fonts / 'picker-supplement.binfont').read_bytes(),
                                    set(map(ord, fallback)) & set(map(ord, aliases.values())))
    body = (fonts / 'hi-probe.binfont').read_bytes()
    old, index, names, tail = common_updates(resources, project, {ATLAS: body})
    packed_picker = engine_gzip(picker)
    picker_row = list(names_from_str(names).values()).index(ATLAS_NAME)
    index = bytearray(index)
    offset = (resources / 'common.dat').stat().st_size + len(tail)
    assert stock[ATLAS_NAME]['compressionFlag'] == 1
    struct.pack_into('<QQQ', index, 11 + picker_row * RECORD.size + 4, len(packed_picker), len(picker), offset)
    app = output / 'Frostpunk.app'
    output.mkdir()
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    changes_on_disk = {f'Contents/Resources/{path}': raw for path, raw in archive.items()}
    changes_on_disk.update({'Contents/Resources/common.idx': index, 'Contents/Resources/common.str': names,
                            'Contents/Resources/VNLocalizations/locales.json': descriptor_for_probe(descriptor.read_bytes(), aliases)})
    for path, data in changes_on_disk.items():
        (app / path).write_bytes(data)
    installed = app / 'Contents/Resources'
    with (installed / 'common.dat').open('ab') as stream:
        stream.write(tail)
        stream.write(packed_picker)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    verify_signature(app)
    for path in (BRIDGE, ORIGINAL, ENGINE):
        assert file_digest(base / path) == file_digest(app / path)
    verify_signer_changes((app / ORIGINAL).read_bytes(), (app / ENGINE).read_bytes())
    for path, data in changes_on_disk.items():
        assert file_digest(app / path) == digest(data)
    reread = {row['name']: row for row in archive_records(installed, 'common')}
    assert reread.keys() == stock.keys() | {ATLAS}
    for row in old:
        if row['name'] not in {'project.configbin', ATLAS_NAME}:
            assert {k: v for k, v in reread[row['name']].items() if k != 'ordinal'} == {
                k: v for k, v in row.items() if k != 'ordinal'}
    with (installed / 'common.dat').open('rb') as stream:
        for name, raw in {'project.configbin': project, ATLAS_NAME: picker, ATLAS: body}.items():
            assert read_payload(stream, reread[name]) == raw
    receipt = {'app': str(app.relative_to(ROOT)), 'status': 'Synthetic app read-back passed', 'identity': LOCALE,
               'fontReceiptSha256': file_digest(fonts / 'receipt.json'), 'fontRoles': roles, 'packSha256': pack_sha,
               'registrySha256': digest(registry), 'previousVnPacks': len(previous), 'nativeProbes': NATIVE_SAMPLES,
               'wrapControl': {'field': 'english.lang:7080', 'anchors': WRAP_ANCHORS} if args.wrap_control else None,
               'files': {path: file_digest(app / path) for path in (*changes_on_disk, 'Contents/Resources/common.dat', BRIDGE, ORIGINAL, ENGINE)},
               'boundary': 'The detached archive carries display aliases for a bounded synthetic probe. Prior packs and logical source remain exact. Runtime pending.'}
    result = output / 'receipt.json'
    result.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    print(result)


if __name__ == '__main__':
    main()
