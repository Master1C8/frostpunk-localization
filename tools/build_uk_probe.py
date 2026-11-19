#!/usr/bin/env python3
"""Assemble an isolated Ukrainian renderer fixture and verify its archived bytes."""
import argparse
import io
from pathlib import Path
import string
import struct
import subprocess
import unicodedata
from zipfile import ZipFile

from PIL import ImageFont

from build_es419_draft import ROOT, encode, load, sha
from build_id_vn_package import DESC, PICKER, RESOURCE, RUNTIME_ENGINE, RUNTIME_ORIGINAL
from build_th_bitmap_probe import EM, WIDTH, build_bitmap
from build_vi_probe import common_updates, glyphs, verify_bitmap
from build_zh_tw_probe import adapt_archive, pinned
from frostpunk_archive_overlay import append_overrides, engine_gzip, records_from_bytes
from frostpunk_assets import RECORD, archive_records, build_lang, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config, project_font_rules
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from verify_id_corpus_fonts import GLYPH, bitmap, measure

CONFIG = ROOT / 'localization/locales/uk/probe-config.json'
LETTERS = 'АБВГҐДЕЄЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯ'
NFD = unicodedata.normalize('NFD', 'ЇїЙй')
SAMPLES = {
    7080: f'Ґ Є І Ї Й / ґ є і ї й / ’\n\n'
          f'{LETTERS}\n\n'
          f'{LETTERS.lower()} / NFC: ЇїЙй / NFD: {NFD} / −40°C',
    22133: 'ҐЄІЇ ґєії',
    22254: 'Ї Й / ї й',
    22539: 'ҐЇ {Count}/{TotalCount}',
    22546: 'ЄІ {Count}/{TotalCount}',
    22640: 'Ї {Value}',
}


def extend_picker(raw, needed):
    heights, old_glyphs, line_metrics = bitmap(raw)
    assert list(old_glyphs) == sorted(old_glyphs)
    missing = needed - {chr(code) for code in old_glyphs}
    # These two Latin glyphs have the same printed forms as Ukrainian Ї/ї.
    # Keep their existing atlas coordinates, advances and bearings.
    counterparts = {'Ї': 'Ï', 'ї': 'ï'}
    assert missing == counterparts.keys()
    records = dict(old_glyphs)
    for char, counterpart in counterparts.items():
        row = old_glyphs[ord(counterpart)]
        assert row[4] > 0 and row[8] < len(heights)
        records[ord(char)] = (*row[:7], ord(char), *row[8:])
    old_end = 12 + 4 * len(heights) + WIDTH * sum(heights) * 4
    updated = b''.join((
        memoryview(raw)[:old_end],
        struct.pack('<I', len(records)),
        b''.join(GLYPH.pack(*records[code]) for code in sorted(records)),
        raw[-12:],
    ))
    _, checked, metrics = bitmap(updated)
    assert metrics == line_metrics and all(checked[k] == v for k, v in old_glyphs.items())
    assert set(checked) - set(old_glyphs) == set(map(ord, missing))
    return updated, sorted(missing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    out = parser.parse_args().output.resolve()
    if not __debug__ or out.exists() or not out.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use assertions and a fresh directory below the project dist')
    config = load(CONFIG.read_bytes())
    locale = config['runtimeIdentity']
    assert config['siteLocale'] == locale['isoCode'] == 'uk'
    thai, vi, id_config = [load((ROOT / f'localization/locales/{p}.json').read_bytes())
                           for p in ('th/config', 'vi/probe-config', 'id/probe-config')]
    previous = thai['probe']['previousLocales'] + [row['runtimeIdentity'] for row in (thai, vi, id_config)]
    pinned(config['font'])
    pinned({'path': config['font']['license'], 'sha256': config['font']['licenseSha256']})
    assert config['font']['spdx'] == 'OFL-1.1'
    refs = {Path(ref['path']).name: ref for ref in thai['source']['inputs']}
    english, project = [pinned(refs[p]) for p in ('english.lang', 'project.configbin')]
    base = (ROOT / config['baseApp']).resolve(strict=True)
    require_closed(base)
    verify_signature(base)
    with ZipFile(io.BytesIO(pinned(config['basePackage']))) as package:
        manifest = load(package.read('manifest.json'))
        descriptor = load(package.read('payload/locales.json'))
    assert manifest['runtimeName'] == 'IndonesianVN' and state(base, manifest) == 'installed'
    assert descriptor == load((base / DESC).read_bytes())
    assert list(descriptor['languages']) == [row['name'] for row in previous]
    assert locale['guidHex'] not in {row['guidHex'] for row in previous}
    descriptor['languages'][locale['name']] = {
        field: locale[field] for field in ('guidHex', 'referenceLanguage', 'isoCode')
    }

    rows = parse_lang(english)
    assert len(rows) == 23475 and build_lang(rows) == english
    overlay = build_lang([dict(row, value=SAMPLES.get(row['ordinal'], row['value'])) for row in rows])
    target = parse_lang(overlay)
    validate_target(rows, target)
    assert build_lang(target) == overlay
    assert {a['ordinal'] for a, b in zip(rows, target) if a['value'] != b['value']} == SAMPLES.keys()
    assert all(rows[i]['value'].count('\n') == value.count('\n') for i, value in SAMPLES.items())
    res = base / RESOURCE
    archive, pack_hash, preserved = adapt_archive(res, english, overlay, previous, locale)

    role_map = locale['fontFaceOverrides']
    assert role_map.keys() == {role for (lang, role, _), _ in project_font_rules(project)
                               if lang == locale['fontReferenceLanguage']}
    groups = {
        'ukrainianNFC': set(LETTERS + LETTERS.lower() + string.printable.strip()
                           + ' ’ʼ„“”«»–—…−×°\u00a0'),
        'decomposedDiagnostic': set(NFD),
        'picker': set(locale['nativeName']),
    }
    alphabet = set.union(*groups.values())
    font_path = str(ROOT / config['font']['path'])
    assert glyphs(font_path, alphabet) == alphabet
    fonts = {}
    coverage = {}
    face_names = list(dict.fromkeys(role_map.values()))
    assert len(face_names) == 2
    for name, weight in zip(face_names, (400, 700)):
        font = ImageFont.truetype(font_path, EM, layout_engine=ImageFont.Layout.BASIC)
        font.set_variation_by_axes([weight, 100])
        data = build_bitmap(font, alphabet)
        verify_bitmap(data, alphabet)
        info = measure(data, groups)
        assert all(not group['missing'] for group in info['coverage'].values())
        fonts[f'fonts/{name.lower()}.binfont'] = data
        coverage[name] = {'weight': weight, **info}

    names = sorted(b'\x01' + name.lower().encode('ascii') for name in set(role_map.values()))
    registry = next(r for r in records_from_bytes(archive, 'localizations') if r['name'] == 'fonts.config')
    old_registry = read_payload(io.BytesIO(archive['localizations.dat']), registry)
    count, = struct.unpack_from('<I', old_registry)
    original_names = old_registry[4:-1].split(b'\0')
    assert old_registry[-1:] == b'\0' and count == len(original_names)
    assert original_names == sorted(set(original_names)) and not set(names) & set(original_names)
    registry_bytes = struct.pack('<I', count + len(names)) + b'\0'.join(sorted(original_names + names)) + b'\0'
    archive = append_overrides(archive, 'localizations', {'fonts.config': registry_bytes})

    common = archive_records(res, 'common')
    by_name = {r['name']: r for r in common}
    with (res / 'common.dat').open('rb') as stream:
        assert read_payload(stream, by_name['project.configbin']) == custom_project_config(project, previous)
        old_picker = read_payload(stream, by_name[PICKER])
    old_picker_hash = sha(old_picker)
    picker, added = extend_picker(old_picker, groups['picker'] | {'Ї'})
    assert not measure(picker, {'picker': groups['picker']})['coverage']['picker']['missing']
    picker_hash = sha(picker)
    del old_picker
    combined = custom_project_config(project, previous + [locale])
    old, index, strings, tail = common_updates(res, combined, fonts)
    assert old == common
    index = bytearray(index)
    indices = [index[pos:pos + 4].hex() for pos in range(11, len(index), RECORD.size)]
    assert len(indices) == len(set(indices)) == len(common) + len(fonts)
    assert indices == sorted(indices, key=lambda value: int.from_bytes(bytes.fromhex(value), 'little'))
    picker_pos = indices.index(by_name[PICKER]['hashLE'])
    packed_picker = engine_gzip(picker)
    struct.pack_into('<QQQ', index, 11 + picker_pos * RECORD.size + 4,
                     len(packed_picker), len(picker), (res / 'common.dat').stat().st_size + len(tail))
    del picker

    out.mkdir()
    app = out / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    updates = {f'{RESOURCE}/{name}': data for name, data in archive.items()}
    updates.update({DESC: encode(descriptor), f'{RESOURCE}/common.idx': bytes(index), f'{RESOURCE}/common.str': strings})
    for name, data in updates.items():
        (app / name).write_bytes(data)
    with (app / RESOURCE / 'common.dat').open('ab') as stream:
        stream.write(tail)
        stream.write(packed_picker)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    verify_signature(app)
    original, runtime = [(app / p).read_bytes() for p in (RUNTIME_ORIGINAL, RUNTIME_ENGINE)]
    assert sha(original) == manifest['originalExecutableSha256'] and sha(runtime) == manifest['runtimeSha256']
    proof = verify_signer_changes(original, runtime)
    after = {r['name']: r for r in archive_records(app / RESOURCE, 'common')}
    assert set(after) == set(by_name) | set(fonts)
    for name in set(by_name) - {PICKER, 'project.configbin'}:
        assert all(after[name][k] == v for k, v in by_name[name].items() if k != 'ordinal')
    with (res / 'common.dat').open('rb') as before, (app / RESOURCE / 'common.dat').open('rb') as stream:
        for block in iter(lambda: before.read(4 * 1024 * 1024), b''):
            assert stream.read(len(block)) == block
        assert stream.read(len(tail)) == tail and stream.read() == packed_picker
        for name, data in {'project.configbin': combined, **fonts}.items():
            assert read_payload(stream, after[name]) == data
        assert sha(read_payload(stream, after[PICKER])) == picker_hash
    for name, data in updates.items():
        assert file_sha(app / name) == sha(data)
    changed = [*updates, f'{RESOURCE}/common.dat', 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources']
    hashes = {name: file_sha(app / name) for name in changed}
    for name, digest in hashes.items():
        if name in manifest['guards']:
            manifest['guards'][name] = digest
        else:
            manifest['files'][name]['target'] = digest
    assert state(app, manifest) == 'installed'
    receipt = {'status': 'passed static fixture', 'runtime': 'not-run', 'identity': locale,
               'app': str(app.relative_to(ROOT)), 'configSha256': file_sha(CONFIG),
               'sampleOrdinals': list(SAMPLES), 'syntheticLangSha256': sha(overlay), 'packSha256': pack_hash,
               'preservedLanguageArchivePayloads': {k: v for k, v in preserved.items() if k != 'fonts.config'},
               'fontCoverage': coverage, 'priorPickerSha256': old_picker_hash, 'pickerSha256': picker_hash,
               'pickerAddedGlyphs': added, 'changedFiles': hashes, 'signerProof': proof,
               'limits': ['No authored game text. Native slots carry their original values.',
                          'NFD mark placement and actual role routing, wrapping, clipping and line spacing require runtime observation.']}
    (out / 'receipt.json').write_bytes(encode(receipt))
    print(out / 'receipt.json')


if __name__ == '__main__':
    main()
