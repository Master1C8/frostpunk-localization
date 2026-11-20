#!/usr/bin/env python3
"""Build the logical-order Arabic diagnostic in an isolated copy; never launch it."""
import argparse
import io
import json
from pathlib import Path
import struct
import subprocess
import unicodedata
from zipfile import ZipFile

from PIL import ImageFont

from build_es419_vn_candidate import adapt_descriptor
from build_id_vn_package import DESC, PICKER, RESOURCE, RUNTIME_ENGINE, RUNTIME_ORIGINAL
from build_th_bitmap_probe import EM, build_bitmap
from build_vi_probe import common_updates, glyphs, verify_bitmap
from build_vi_vn_package import register_fonts
from build_zh_tw_probe import adapt_archive, pinned
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import RECORD, archive_records, build_lang, file_digest, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config
from ru_vn_installer import require_closed, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from verify_id_corpus_fonts import GLYPH, bitmap, measure

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/ar-synthetic-logical-20261120'
REPAIRED = ROOT / 'dist/ar-synthetic-picker-ink-20261120'
VISUAL_CONTROL = ROOT / 'dist/ar-synthetic-picker-visual-order-20261120'
NATIVE_CONTROL = ROOT / 'dist/ar-synthetic-native-rtl-loaded-20261120'
NATIVE_FALLBACK_CONTROL = ROOT / 'dist/ar-synthetic-native-rtl-fallback-20261120'
OPENING_CONTROL = ROOT / 'dist/ar-synthetic-native-rtl-opening-20261120'
NATIVE_BRIDGE = 'Contents/Frameworks/VNFrostpunkLanguages.dylib'
# Fixed physical left-to-right glyph stream from the ICU reference control.
# This deliberately pre-shaped string belongs only to the diagnostic copy.
PICKER_CONTROL = '(VN) \ufe94\ufef4\ufe91\ufeae\ufecc\ufedf\ufe8d'
SAMPLES = {
    7080: 'بِسْمِ اللَّهِ، العربية (VN) ١٢٣؟\n\n'
          'اختبار النص: Frostpunk 123/45، −40°C. اتصال الحروف مع الأرقام والرموز. '
          'اختبار سطر يلتف عند نهاية المساحة.\n\n'
          'لا / لأ / شُدَّ / FP-161 (VN)',
    22133: 'العربية (VN)',
    22254: 'العربية 123×45',
    22539: 'العربية {Count}/{TotalCount}',
    22640: 'العربية {Value}',
    23031: 'العربية %1/%2',
}


def read_json(path):
    return json.loads(path.read_bytes())


def replace_picker_ink(stock, font_path, letters):
    heights, original, metrics = bitmap(stock)
    assert len(heights) < 254 and letters <= original.keys()
    stock_begin = 12 + 4 * len(heights)
    stock_end = stock_begin + 4096 * sum(heights) * 4
    tiles = set()
    for code in letters:
        left, right, top, bottom = map(int, original[code][:4])
        page = original[code][8]
        start = stock_begin + 4096 * sum(heights[:page]) * 4
        tiles.add(b''.join(stock[start + (y * 4096 + left) * 4:start + (y * 4096 + right) * 4]
                           for y in range(top, bottom)))
    assert len(tiles) == 1, 'Only the observed duplicate placeholder tiles can be replaced'
    # Match the existing picker face scale, leaving all Latin and prior-locale artwork intact.
    face = ImageFont.truetype(font_path, 40, layout_engine=ImageFont.Layout.BASIC)
    face.set_variation_by_axes([400, 100])
    alphabet = {chr(code) for code in letters}
    supplement = build_bitmap(face, alphabet)
    verify_bitmap(supplement, alphabet)
    extra_heights, extra, _ = bitmap(supplement)
    extra_height, = extra_heights
    extra_end = 16 + 4096 * extra_height * 4
    records = dict(original)
    for code, row in extra.items():
        records[code] = (*row[:8], len(heights), row[9])
    result = b''.join((
        stock[:8], struct.pack(f'<{len(heights) + 2}I', len(heights) + 1, *heights, extra_height),
        memoryview(stock)[stock_begin:stock_end], memoryview(supplement)[16:extra_end],
        struct.pack('<I', len(records)), b''.join(GLYPH.pack(*records[code]) for code in sorted(records)),
        stock[-12:],
    ))
    result_heights, actual, actual_metrics = bitmap(result)
    assert result_heights == (*heights, extra_height) and actual_metrics == metrics
    assert actual == records and len(set(row[:4] for row in extra.values())) == len(letters)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument('--repair-picker-ink', action='store_true')
    variants.add_argument('--visual-order-control', action='store_true')
    variants.add_argument('--native-rtl-bridge', type=Path,
                          help='Verified experimental bridge build directory')
    parser.add_argument('--fallback-picker-control', action='store_true',
                        help='Pre-shape the appended English fallback label in the native RTL probe')
    parser.add_argument('--opening-field-control', action='store_true',
                        help='Also bind the Arabic sample to the first visible New Home message')
    options = parser.parse_args()
    if options.fallback_picker_control and not options.native_rtl_bridge:
        parser.error('--fallback-picker-control requires --native-rtl-bridge')
    if options.opening_field_control and not options.fallback_picker_control:
        parser.error('--opening-field-control requires --fallback-picker-control')
    repair_picker = bool(options.repair_picker_ink or options.visual_order_control or options.native_rtl_bridge)
    out = REPAIRED if repair_picker else OUT
    if options.visual_order_control:
        out = VISUAL_CONTROL
    if options.native_rtl_bridge:
        out = NATIVE_CONTROL
    if options.fallback_picker_control:
        out = NATIVE_FALLBACK_CONTROL
    if options.opening_field_control:
        out = OPENING_CONTROL
    assert __debug__ and not out.exists()
    config = read_json(ROOT / 'localization/CHECKPOINT.json')['locales']['ar']
    base = ROOT / json.loads(pinned(config['probe']['baseInstallationReadBack']))['app']
    base = base.resolve(strict=True)
    with ZipFile(io.BytesIO(pinned(config['probe']['baseZip']))) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        descriptor = json.loads(archive.read('payload/locales.json'))
    require_closed(base)
    verify_signature(base)
    assert state(base, manifest) == 'installed'
    assert descriptor == read_json(base / DESC)
    previous = read_json(ROOT / 'localization/locales/th/config.json')['probe']['previousLocales']
    previous += [read_json(ROOT / f'localization/locales/{code}.json')['runtimeIdentity']
                 for code in ('th/config', 'vi/probe-config', 'id/probe-config', 'uk/probe-config')]
    assert list(descriptor['languages']) == [row['name'] for row in previous]
    roles = {
        'josefin.ttf': 'NotoSansARRegular.ttf',
        'playfair.ttf': 'NotoSansARRegular.ttf',
        'robotoslab-regular.ttf': 'NotoSansARRegular.ttf',
        'robotoslab-bold.ttf': 'NotoSansARBold.ttf',
    }
    logical_label = config['autonym']
    picker_label = logical_label
    if options.visual_order_control or options.fallback_picker_control:
        assert logical_label.endswith(' (VN)')
        assert unicodedata.normalize('NFKC', PICKER_CONTROL[5:])[::-1] == logical_label[:-5]
    if options.visual_order_control:
        picker_label = PICKER_CONTROL
    locale = dict(name=config['runtimeLanguageId'], nativeName=picker_label,
                  guidHex=config['runtimeGuidHex'], filename='arabic-vn.lngp',
                  referenceLanguage='English', fontReferenceLanguage='Russian',
                  fontFaceOverrides=roles, isoCode='ar')
    inputs = {Path(ref['path']).name: ref for ref in config['sourceBinding']['inputs']}
    english, project = (pinned(inputs[name]) for name in ('english.lang', 'project.configbin'))
    rows = parse_lang(english)
    samples = dict(SAMPLES)
    if options.opening_field_control:
        assert rows[12461]['key'] == 'Generated/MessagesConfig/Messages/Main Narrative Line/Entries/001 START/Description'
        assert rows[12462]['key'] == 'Generated/MessagesConfig/Messages/Main Narrative Line/Entries/001 START/Title'
        samples.update({12461: SAMPLES[7080], 12462: logical_label})
    synthetic = build_lang([dict(row, value=samples.get(row['ordinal'], row['value'])) for row in rows])
    validate_target(rows, parse_lang(synthetic))
    assert all(rows[i]['value'].count('\n') == text.count('\n') for i, text in samples.items())
    resources = base / RESOURCE
    fallback_label = PICKER_CONTROL if options.fallback_picker_control else None
    archive, pack_hash, preserved = adapt_archive(resources, english, synthetic, previous, locale,
                                                   fallback_autonym=fallback_label)

    original = (base / RUNTIME_ORIGINAL).read_bytes()
    native = read_json(ROOT / 'localization/locales/uk/native-text/authored.json')
    native['locale'] = 'ar'
    for row in native['edits']:
        if row['source'] == 'FEEDBACK':
            row['target'] = 'العربية'
            continue
        native['intentionalUnchanged'][row['id']] = {'value': row['source'], 'reason': 'Outside this probe fixture'}
    native['edits'] = [row for row in native['edits'] if row['source'] == 'FEEDBACK']
    descriptor_bytes, _ = adapt_descriptor(original, descriptor, native, locale,
                                            previous_names=tuple(row['name'] for row in previous))
    bridge_bytes = None
    if options.native_rtl_bridge:
        assert file_digest(base / NATIVE_BRIDGE) == manifest['files'][NATIVE_BRIDGE]['target']
        bridge = options.native_rtl_bridge.resolve(strict=True)
        assert bridge.is_relative_to(ROOT / 'dist')
        compiled = read_json(bridge / 'build.json')
        bridge_path = bridge / Path(NATIVE_BRIDGE).name
        assert file_digest(bridge_path) == compiled['artifacts'][bridge_path.name]
        variant_source = bridge / 'source/locale_bridge.mm'
        assert file_digest(variant_source) == compiled['sourceSha256']['locale_bridge.mm']
        bridge_bytes = bridge_path.read_bytes()
        marker = b'Native RTL renderer activated for ArabicVN'
        assert marker in variant_source.read_bytes() and marker in bridge_bytes, 'Missing experimental RTL branch'
        parsed_descriptor = json.loads(descriptor_bytes)
        parsed_descriptor['languages'][locale['name']]['nativeRTLProbe'] = True
        descriptor_bytes = (json.dumps(parsed_descriptor, indent=2, ensure_ascii=False) + '\n').encode()

    pinned(config['probe']['fontCandidate'])
    pinned(config['probe']['fontLicense'])
    font_path = str(ROOT / config['probe']['fontCandidate']['path'])
    groups = {
        'samples': set(''.join(samples.values()).replace('\n', '')),
        'latin': {chr(cp) for cp in range(32, 127)},
    }
    alphabet = set.union(*groups.values())
    assert glyphs(font_path, alphabet) == alphabet
    if options.native_rtl_bridge:
        forms = {chr(code) for code in range(0xfe70, 0xfefd)}
        alphabet |= glyphs(font_path, forms)
    fonts = {}
    face_names = dict.fromkeys(roles.values())
    for name, weight in zip(face_names, (400, 700)):
        face = ImageFont.truetype(font_path, EM, layout_engine=ImageFont.Layout.BASIC)
        face.set_variation_by_axes([weight, 100])
        payload = build_bitmap(face, alphabet)
        verify_bitmap(payload, alphabet)
        fonts[f'fonts/{name.lower()}.binfont'] = payload
    archive, _ = register_fonts(archive, face_names, preserved['fonts.config'])
    old = {row['name']: row for row in archive_records(resources, 'common')}
    with (resources / 'common.dat').open('rb') as stream:
        assert read_payload(stream, old['project.configbin']) == custom_project_config(project, previous)
        stock_picker = read_payload(stream, old[PICKER])
        picker = measure(stock_picker, {'picker': set(locale['nativeName'])})
    assert not picker['coverage']['picker']['missing']
    target_project = custom_project_config(project, [*previous, locale])
    _, index, names, tail = common_updates(resources, target_project, fonts)
    if repair_picker:
        letters = {ord(char) for char in locale['nativeName'] if ord(char) >= 0x0600}
        if options.native_rtl_bridge:
            letters |= {ord(char) for char in PICKER_CONTROL[5:]}
        fixed_picker = replace_picker_ink(stock_picker, font_path, letters)
        del stock_picker
        packed = engine_gzip(fixed_picker)
        position = list(names_from_str(names).values()).index(PICKER)
        index = bytearray(index)
        struct.pack_into('<QQQ', index, 11 + position * RECORD.size + 4,
                         len(packed), len(fixed_picker), (resources / 'common.dat').stat().st_size + len(tail))
        tail += packed
    else:
        del stock_picker

    out.mkdir()
    app = out / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    changes = {f'{RESOURCE}/{name}': data for name, data in archive.items()}
    changes.update({DESC: descriptor_bytes, RESOURCE + '/common.idx': index, RESOURCE + '/common.str': names})
    if bridge_bytes is not None:
        changes[NATIVE_BRIDGE] = bridge_bytes
    for name, data in changes.items():
        (app / name).write_bytes(data)
    with (app / RESOURCE / 'common.dat').open('ab') as stream:
        stream.write(tail)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    verify_signature(app)
    engine = (app / RUNTIME_ENGINE).read_bytes()
    assert (app / RUNTIME_ORIGINAL).read_bytes() == original
    assert file_digest(app / RUNTIME_ENGINE) == manifest['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    for name, data in changes.items():
        assert (app / name).read_bytes() == data
    actual = {row['name']: row for row in archive_records(app / RESOURCE, 'common')}
    changed_common = {'project.configbin', PICKER} if repair_picker else {'project.configbin'}
    for name in old.keys() - changed_common:
        assert {k: v for k, v in actual[name].items() if k != 'ordinal'} == {
            k: v for k, v in old[name].items() if k != 'ordinal'}
    with (app / RESOURCE / 'common.dat').open('rb') as stream:
        for name, data in {'project.configbin': target_project, **fonts}.items():
            assert read_payload(stream, actual[name]) == data
        if repair_picker:
            assert read_payload(stream, actual[PICKER]) == fixed_picker
    transform = 'Logical Unicode. No shaping or bidi preprocessing.'
    if options.visual_order_control:
        transform = 'Only the picker receives fixed contextual forms in physical left-to-right order.'
    if fallback_label is not None:
        transform = 'Only the appended English fallback label is pre-shaped. ArabicVN text remains logical.'
    receipt = {
        'app': str(app.relative_to(ROOT)), 'identity': locale, 'model': config['modelGate']['observed'],
        'samples': samples, 'packSha256': pack_hash, 'preservedPayloads': {
            k: v for k, v in preserved.items() if k != 'fonts.config'},
        'changedFiles': {name: file_digest(app / name) for name in
                         (*changes, RESOURCE + '/common.dat', 'Contents/MacOS/Frostpunk',
                          'Contents/_CodeSignature/CodeResources')},
        'signerProof': signer, 'picker': picker['coverage'],
        'repairedPickerInk': repair_picker,
        'logicalAutonym': logical_label,
        'englishFallbackAutonym': fallback_label if fallback_label is not None else picker_label,
        'nativeRTLProbeBridge': file_digest(bridge_path) if bridge_bytes is not None else None,
        'transform': transform,
        'status': 'static fixture verified',
    }
    (out / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
