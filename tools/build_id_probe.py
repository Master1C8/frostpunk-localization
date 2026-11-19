#!/usr/bin/env python3
"""Assemble and verify a synthetic Indonesian fixture without launching the game."""
import argparse
import io
from pathlib import Path
import string
import struct
import subprocess
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, load, sha
from build_zh_tw_probe import adapt_archive, font_coverage, pinned
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import RECORD, archive_records, build_lang, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config, project_font_rules
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target

CONFIG = ROOT / 'localization/locales/id/probe-config.json'
RESOURCES = 'Contents/Resources'
DESCRIPTOR = RESOURCES + '/VNLocalizations/locales.json'
SAMPLES = {
    7080: 'FP-ID — “A–Z”, 1.234,50; −40°C; 10 × 2.\n\n'
          'ABCDEFGHIJKLM abcdefghijklm 0123456789\n\n'
          'NOPQRSTUVWXYZ nopqrstuvwxyz … (VN)',
    22133: 'FP-ID — ABC abc',
    22254: 'FP-ID 1.234,50',
    22539: 'FP-ID {Count}/{TotalCount}',
    22546: 'FP-ID {Count}/{TotalCount}',
    22640: 'FP-ID {Value}',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    out = parser.parse_args().output.resolve()
    if not __debug__ or out == ROOT / 'dist' or not out.is_relative_to(ROOT / 'dist') or out.exists():
        raise ValueError('Use enabled assertions and a fresh project dist directory')

    config = load(CONFIG.read_bytes())
    thai = load((ROOT / 'localization/locales/th/config.json').read_bytes())
    vietnamese = load((ROOT / 'localization/locales/vi/probe-config.json').read_bytes())
    earlier = thai['probe']['previousLocales'] + [thai['runtimeIdentity'], vietnamese['runtimeIdentity']]
    locale = config['runtimeIdentity']
    assert locale['isoCode'] == config['siteLocale'] == 'id'
    sources = {Path(ref['path']).name: ref for ref in thai['source']['inputs']}
    english, original_project = (pinned(sources[name]) for name in ('english.lang', 'project.configbin'))
    fonts = {row['font']: row for row in load(pinned(thai['probe']['fontInventory']))['fonts']}
    base = (ROOT / config['baseApp']).resolve(strict=True)
    require_closed(base)
    with ZipFile(io.BytesIO(pinned(config['basePackage']))) as package:
        manifest = load(package.read('manifest.json'))
        descriptor = load(package.read('payload/locales.json'))
    assert manifest['runtimeName'] == 'VietnameseVN' and manifest['builtInSlotsReplaced'] == 0
    assert state(base, manifest) == 'installed'
    verify_signature(base)
    assert descriptor == load((base / DESCRIPTOR).read_bytes())
    assert list(descriptor['languages']) == [item['name'] for item in earlier]
    descriptor['languages'][locale['name']] = {
        key: locale[key] for key in ('guidHex', 'referenceLanguage', 'isoCode')
    }

    rows = parse_lang(english)
    assert len(rows) == 23475 and build_lang(rows) == english
    synthetic = build_lang([dict(row, value=SAMPLES.get(row['ordinal'], row['value'])) for row in rows])
    decoded = parse_lang(synthetic)
    validate_target(rows, decoded)
    assert build_lang(decoded) == synthetic
    assert {a['ordinal'] for a, b in zip(rows, decoded) if a['value'] != b['value']} == SAMPLES.keys()
    assert all(rows[i]['value'].count('\n') == value.count('\n') for i, value in SAMPLES.items())

    resources = base / RESOURCES
    archive, pack_hash, preserved = adapt_archive(resources, english, synthetic, earlier, locale)
    common = archive_records(resources, 'common')
    project, = [row for row in common if row['name'] == 'project.configbin']
    picker = 'fonts/notosanscjksc-medium.otf.binfont'
    with (resources / 'common.dat').open('rb') as stream:
        assert read_payload(stream, project) == custom_project_config(original_project, earlier)
        picker_row, = [row for row in common if row['name'] == picker]
        picker_payload = read_payload(stream, picker_row)
    role_faces = locale['fontFaceOverrides']
    assert role_faces.keys() == {role for (language, role, _), _ in project_font_rules(original_project)
                                 if language == locale['fontReferenceLanguage']}
    selected = {'fonts/' + face + '.binfont' for face in role_faces.values()}
    # The stock picker asset has an existing Vietnamese extension. Inspect the installed payload separately.
    stock_fonts = {name: row for name, row in fonts.items() if name != picker}
    sample = string.ascii_letters + string.digits + ' !"\'(),-./:;?%+&–—…‘’“”°×−'
    coverage = font_coverage(resources, common, stock_fonts,
                             {'syntheticText': sorted(set(sample) - {' '})}, selected)
    _, version, pages = struct.unpack_from('<III', picker_payload)
    heights = struct.unpack_from('<' + 'I' * pages, picker_payload, 12)
    offset = 12 + 4 * pages + sum(4096 * height * 4 for height in heights)
    glyph_count, = struct.unpack_from('<I', picker_payload, offset)
    glyphs = {row[7]: row for row in struct.iter_unpack('<7fHBB', picker_payload[offset+4:-12])}
    assert version == 9 and len(glyphs) == glyph_count and glyphs[32][4] > 0
    for char in set(locale['nativeName']) - {' '}:
        left, right, top, bottom, _, _, _, _, page, _ = glyphs[ord(char)]
        assert page < min(pages, 255) and left < right and top < bottom

    project_bytes = custom_project_config(original_project, earlier + [locale])
    assert project['compressionFlag'] == 1
    tail = engine_gzip(project_bytes)
    index = bytearray((resources / 'common.idx').read_bytes())
    common_size = (resources / 'common.dat').stat().st_size
    struct.pack_into('<QQQ', index, 11 + project['ordinal'] * RECORD.size + 4,
                     len(tail), len(project_bytes), common_size)
    updates = {RESOURCES + '/' + name: value for name, value in archive.items()}
    updates.update({RESOURCES + '/common.idx': bytes(index), DESCRIPTOR: encode(descriptor)})

    out.mkdir()
    app = out / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    for name, raw in updates.items():
        (app / name).write_bytes(raw)
    with (app / RESOURCES / 'common.dat').open('ab') as stream:
        stream.write(tail)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    verify_signature(app)

    checked = archive_records(app / RESOURCES, 'common')
    position = project['ordinal']
    assert checked[:position] == common[:position] and checked[position+1:] == common[position+1:]
    with (app / RESOURCES / 'common.dat').open('rb') as stream:
        assert read_payload(stream, checked[position]) == project_bytes
        assert read_payload(stream, picker_row) == picker_payload
    with (resources / 'common.dat').open('rb') as before, (app / RESOURCES / 'common.dat').open('rb') as after:
        for block in iter(lambda: before.read(4 * 1024 * 1024), b''):
            assert after.read(len(block)) == block
        assert after.read() == tail
    assert all(file_sha(app / name) == sha(raw) for name, raw in updates.items())
    original = (app / RESOURCES / 'VNLocalizations/Frostpunk.original').read_bytes()
    engine = (app / 'Contents/MacOS/Frostpunk.vn-engine').read_bytes()
    signer_proof = verify_signer_changes(original, engine)
    changes = list(updates) + [RESOURCES + '/common.dat', 'Contents/MacOS/Frostpunk',
                               'Contents/_CodeSignature/CodeResources']
    changed_hashes = {name: file_sha(app / name) for name in changes}
    for name, hashed in changed_hashes.items():
        manifest['files'][name]['target'] = hashed
    assert state(app, manifest) == 'installed'
    receipt = {
        'status': 'passed static fixture checks', 'runtime': 'not-run',
        'configurationSha256': file_sha(CONFIG), 'basePackage': config['basePackage'],
        'app': str(app.relative_to(ROOT)), 'identity': locale, 'sampleOrdinals': list(SAMPLES),
        'authoredGameTextUnits': 0, 'preservedPayloads': preserved, 'packSha256': pack_hash,
        'fontRoles': {name: coverage[name] for name in sorted(selected)},
        'pickerAssetSha256': sha(picker_payload), 'changedBundleHashes': changed_hashes,
        'signerProof': signer_proof,
        'limits': 'Synthetic LANG only. Native labels, actual font selection, text layout and final corpus coverage remain unverified.',
    }
    (out / 'receipt.json').write_bytes(encode(receipt))
    print(out / 'receipt.json')


if __name__ == '__main__':
    main()
