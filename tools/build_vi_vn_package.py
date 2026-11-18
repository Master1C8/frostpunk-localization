#!/usr/bin/env python3
"""Assemble a checked Vietnamese VN ZIP and test it on a clean, closed copy."""
import argparse
from copy import deepcopy
import io
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import ImageFont

from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_es419_vn_package import verified_payload
from build_th_bitmap_probe import build_bitmap
from build_vi_probe import CONFIG, DESC, RESOURCE, TH, adapt_archive, common_updates, pinned, verify_bitmap
from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_assets import RECORD, archive_records, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale, custom_project_config
from frostpunk_language_pack import parse_pack
from frostpunk_vi_picker_font import ATLAS_NAME, MISSING, STOCK_ATLAS_SHA256, extended_sections, stored_size, write_stored_atlas
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target


COMMON_DATA = RESOURCE + '/common.dat'
INSTALLER = ROOT / 'tools/ru_vn_installer.py'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
PICKER_HELPER = ROOT / 'tools/frostpunk_vi_picker_font.py'
PICKER_SUPPLEMENT = 'payload/vietnamese-picker.binfont'


def ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': file_sha(path)}


def register_fonts(archive, face_names, expected):
    records = records_from_bytes(archive, 'localizations')
    item, = (row for row in records if row['name'] == 'fonts.config')
    original = read_payload(io.BytesIO(archive['localizations.dat']), item)
    assert sha(original) == expected
    count, = struct.unpack_from('<I', original)
    names = original[4:-1].split(b'\0')
    assert original.endswith(b'\0') and len(names) == count and names == sorted(set(names))
    new = {b'\1' + face.lower().encode('ascii') for face in face_names}
    assert len(new) == len(face_names) and new.isdisjoint(names)
    registry = struct.pack('<I', count + len(new)) + b'\0'.join(sorted(set(names) | new)) + b'\0'
    return append_overrides(archive, 'localizations', {'fonts.config': registry}), registry


def resources_archive(resources):
    return {f'localizations.{ext}': (resources / f'localizations.{ext}').read_bytes()
            for ext in ('idx', 'str', 'dat')}


def verify_localizations(stock, archive, english, translated, locales, registry, preserved):
    original = archive_records(stock, 'localizations')
    rows = records_from_bytes(archive, 'localizations')
    identities = [row['identity'] for row in rows]
    assert identities == sorted(identities) == list(names_from_str(archive['localizations.str']))
    by_name = {row['name']: row for row in rows}
    assert len(original) == 20 and len(rows) == 25
    assert by_name.keys() == {row['name'] for row in original} | {row['filename'] for row in locales}
    with (stock / 'localizations.dat').open('rb') as vendor, io.BytesIO(archive['localizations.dat']) as installed:
        for row in original:
            name = row['name']
            actual = by_name[name]
            assert row['hashLE'] == actual['identity'].to_bytes(4, 'little').hex()
            assert row['compressionFlag'] == actual['compressionFlag']
            old, new = read_payload(vendor, row), read_payload(installed, actual)
            if name == 'english.lang':
                assert old == english and new == add_autonyms(english, locales)
            elif name == 'fonts.config':
                assert new == registry
            else:
                assert old == new and sha(new) == preserved[name]
        for locale in locales:
            data = read_payload(installed, by_name[locale['filename']])
            pack = parse_pack(data)
            assert (pack['name'], pack['guid'], pack['nativeName']) == (
                locale['name'], locale['guidHex'], locale['nativeName'])
            if locale is locales[-1]:
                assert pack['lang'] == add_autonyms(translated, locales)
            else:
                assert sha(data) == preserved[locale['filename']]


def picker_overlay(resources, stock_resources, stock_font, index, strings, tail):
    pinned(stock_font)
    face = ImageFont.truetype(str(ROOT / stock_font['path']), 31)
    face.set_variation_by_axes([500 if axis['name'] == b'Weight' else axis['default']
                               for axis in face.get_variation_axes()])
    supplement = build_bitmap(face, {'e', MISSING})
    verify_bitmap(supplement, {'e', MISSING})
    original, = (row for row in archive_records(stock_resources, 'common') if row['name'] == ATLAS_NAME)
    assert original['compressionFlag'] == 1
    source_offset, source_packed = original['offset'], original['compressedBytes']
    sections = extended_sections(stock_resources / 'common.dat', source_offset, source_packed, supplement)
    identities = list(names_from_str(strings).values())
    record = 11 + identities.index(ATLAS_NAME) * RECORD.size
    assert RECORD.unpack_from(index, record)[1:] == (
        source_packed, original['uncompressedBytes'], source_offset, 1)
    patched = bytearray(index)
    append_offset = (resources / 'common.dat').stat().st_size + len(tail)
    struct.pack_into('<QQQ', patched, record + 4, stored_size(sections), sum(map(len, sections)), append_offset)
    recipe = {'sourceOffset': source_offset, 'sourcePackedBytes': source_packed,
              'supplement': PICKER_SUPPLEMENT}
    return bytes(patched), recipe, sections, supplement


def verify_common(resources, previous, project, bitmaps, picker_sections):
    rows = archive_records(resources, 'common')
    names = names_from_str((resources / 'common.str').read_bytes())
    by_name = {row['name']: row for row in rows}
    assert [row['name'] for row in rows] == list(names.values()) and list(names) == sorted(names)
    assert by_name.keys() == {row['name'] for row in previous} | bitmaps.keys()
    for row in previous:
        if row['name'] not in {'project.configbin', ATLAS_NAME}:
            current = by_name[row['name']]
            assert all(current[key] == value for key, value in row.items() if key != 'ordinal')
    with (resources / 'common.dat').open('rb') as stream:
        assert read_payload(stream, by_name['project.configbin']) == project
        for name, data in bitmaps.items():
            assert read_payload(stream, by_name[name]) == data
        expected = by_name[ATLAS_NAME]
        assert expected['compressedBytes'] == stored_size(picker_sections)
        assert expected['uncompressedBytes'] == sum(map(len, picker_sections))
        raw = memoryview(read_payload(stream, expected))
        offset = 0
        for section in picker_sections:
            assert raw[offset:offset + len(section)] == section
            offset += len(section)
        assert offset == len(raw)


def accepted_editorial_evidence(editorial, target, native, fonts, closure_ref, closure):
    acceptance_ref = editorial.get('independentEditorialAcceptance')
    if acceptance_ref is None:
        raise ValueError('Final ZIP requires verified independent Vietnamese editorial acceptance')
    acceptance = load(pinned(acceptance_ref))
    if (acceptance.get('locale'), acceptance.get('status')) != ('vi', 'accepted'):
        raise ValueError('Independent Vietnamese editorial acceptance is still pending')
    if any(acceptance.get(key) != expected for key, expected in {
        'target': target, 'native': native, 'fontCoverage': fonts, 'closure': closure_ref,
        'glossaryLayerSha256': closure['glossaryLayerSha256'],
    }.items()):
        raise ValueError('Editorial acceptance is bound to different Vietnamese inputs')

    verification_ref = acceptance['finalVerification']
    verified = load(pinned(verification_ref))
    if not (
        verified.get('locale') == 'vi'
        and verified.get('target') == target
        and verified.get('native') == native
        and verified.get('closure') == closure_ref
        and verified.get('currentClosureIdsSha256') == closure['closureIdsSha256']
        and verified.get('mandatoryRegressionsInCurrentClosure') == closure['units']['mandatoryRegressions']
        and verified.get('findings') == 0
        and verified.get('clean') is True
    ):
        raise ValueError('No clean independent review for the current Vietnamese closure')
    return {'acceptance': acceptance_ref, 'verification': verification_ref,
            'closureIdsSha256': closure['closureIdsSha256']}


def write_zip(path, payload, manifest, licenses):
    names = ', '.join(row['displayName'] for row in manifest['customLocales'])
    status = {
        'editorial-review-candidate': 'Local Vietnamese candidate. Independent editorial review is pending.',
        'editorial-accepted': 'Independent Vietnamese editorial review passed.',
    }[manifest['packageStatus']]
    readme = f"""Frostpunk GOG macOS x86_64, content 1.6.1
Separate languages included: {names}
{status}
In-game checks for this exact ZIP are recorded separately.

Extract the ZIP and close Frostpunk. Select a clean copy of the exact GOG build.
Check:   python3 install.py "/path/to/Frostpunk.app"
Install: python3 install.py --apply "/path/to/Frostpunk.app"

Select Tiếng Việt (VN) in Settings and click Apply.
The installer keeps a checksummed sibling backup and the original executable.
The mod uses a local ad-hoc signature. Font notices are in licenses/.

To restore stock files with Frostpunk closed, copy the backup's original/Contents
over the game Contents. Remove only files whose source is null in manifest.json.
Keep the backup until the restored bundle verifies as original.
"""
    files = {**payload, **licenses, 'README.txt': readme.encode(), 'manifest.json': encode(manifest),
             'install.py': INSTALLER.read_bytes()}
    with ZipFile(path, 'x', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(files.items()):
            item = ZipInfo(name, date_time=(2026, 11, 18, 0, 0, 0))
            item.external_attr = (0o755 if name == 'install.py' else 0o644) << 16
            archive.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as archive:
        assert archive.namelist() == sorted(files) and archive.testzip() is None
        assert all(archive.read(name) == data for name, data in files.items())
    return sha(files['manifest.json'])


def install_check(package, source, output, manifest, verify_installed):
    proof = output / 'installation-test'
    proof.mkdir()
    extracted = proof / 'extracted'
    with ZipFile(package) as archive:
        assert load(archive.read('manifest.json')) == manifest
        archive.extractall(extracted)
    assert all(file_sha(extracted / name) == digest for name, digest in manifest['fontLicenses'].items())
    clone = proof / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(source), str(clone)], check=True)
    require_closed(clone)

    def command(*args):
        return [sys.executable, '-B', str(extracted / 'install.py'), *args, str(clone)]

    assert load(subprocess.check_output(command()))['state'] == 'original'
    damaged = extracted / 'payload/common.str'
    intact = damaged.read_bytes()
    damaged.write_bytes(intact[:-1])
    failure = subprocess.run(command('--apply'), capture_output=True, text=True)
    try:
        assert failure.returncode == 1 and 'Package payload differs: payload/common.str' in failure.stderr
        assert state(clone, manifest) == 'original'
    finally:
        damaged.write_bytes(intact)

    result = load(subprocess.check_output(command('--apply')))
    assert result['status'] == 'installed'
    assert load(subprocess.check_output(command()))['state'] == 'installed'
    verify_installed(clone)
    assert load(subprocess.check_output(command('--apply')))['status'] == 'already installed'
    backup, = list(proof.glob('Frostpunk.app.VN-backup-*'))
    assert str(backup) == result['backup']
    for relative, rule in manifest['files'].items():
        if rule['source'] is not None:
            assert file_sha(backup / 'original' / relative) == rule['source']
    receipt = {
        'package': ref(package), 'app': str(clone.relative_to(ROOT)),
        'installation': 'passed', 'readBack': 'passed', 'originalBackup': 'byte-exact',
        'corruptPayloadNegativeControl': 'rejected with original bundle still intact',
        'secondApply': 'already installed', 'runtime': 'not run',
    }
    path = proof / 'receipt.json'
    path.write_bytes(encode(receipt))
    return ref(path)


def main():
    if not __debug__:
        raise RuntimeError('Package validation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-app', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--final', action='store_true',
                        help='Build the final ZIP for the independently accepted corpus')
    args = parser.parse_args()
    source, output = ((ROOT / path).resolve() for path in (args.source_app, args.output))
    if output.exists() or output == ROOT / 'dist' or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a fresh output directory under dist/')
    current = load(CHECKPOINT.read_bytes())['vi']
    editorial = current['editorial']
    correction = load(pinned(editorial['correctionCycle']))
    closure_ref = editorial['dependencyClosure']['manifest']
    closure = load(pinned(closure_ref))
    font_ref = editorial['corpusFonts']['candidate']
    font = load(pinned(font_ref))
    target_ref, native_ref = correction['newLang'], correction['nativeAuthored']
    assert closure['target'] == font['target'] == target_ref and closure['native'] == font['native'] == native_ref
    assert closure['fonts'] == font_ref and closure['corrections'] == editorial['correctionCycle']
    status = 'editorial-review-candidate'
    editorial_evidence = None
    if args.final:
        editorial_evidence = accepted_editorial_evidence(
            editorial, target_ref, native_ref, font_ref, closure_ref, closure)
        status = 'editorial-accepted'
    build = load(pinned(correction['buildVerification']))
    assert build['compiledLangSha256'] == target_ref['sha256'] and build['wholeValueLocksChecked'] == 804
    assert not build.get('protectedFormatAuthorization') and not build.get('approvedProtectedFormats')
    native = load(pinned(native_ref))
    assert len(native['edits']) + len(native['intentionalUnchanged']) == 4
    native_proof = load(pinned(correction['nativeVerification']))
    assert native_proof['authored'] == native_ref
    config = load(CONFIG.read_bytes())
    assert font['probeConfiguration'] == ref(CONFIG)
    thai = load(TH.read_bytes())
    previous = thai['probe']['previousLocales'] + [thai['runtimeIdentity']]
    locale = config['runtimeIdentity']
    locales = [*previous, locale]
    assert len({check_locale(row) for row in locales}) == 5
    assert {row['role']: row['face'] for row in font['roles']} == locale['fontFaceOverrides']
    base = (ROOT / config['baseApp']).resolve()
    if source == base or any(not path.is_dir() or path.name != 'Frostpunk.app' or path in output.parents
                             for path in (source, base)):
        raise ValueError('Select distinct stock and pinned combined app bundles')

    with ZipFile(io.BytesIO(pinned(config['basePackage']))) as archive:
        assert archive.testzip() is None
        manifest = load(archive.read('manifest.json'))
        licenses = {name: archive.read(name) for name in manifest['fontLicenses']}
    assert all(sha(data) == manifest['fontLicenses'][name] for name, data in licenses.items())
    for notice in font['licenses']:
        name, data = 'licenses/' + Path(notice['path']).name, pinned(notice)
        assert name not in licenses or licenses[name] == data
        licenses[name] = data
    assert manifest['runtimeName'] == previous[-1]['name'] and manifest['builtInSlotsReplaced'] == 0
    require_closed(source)
    require_closed(base)
    assert state(source, manifest) == 'original' and state(base, manifest) == 'installed'
    verify_signature(source)
    verify_signature(base)
    original = (base / RUNTIME_ORIGINAL).read_bytes()
    engine = (base / RUNTIME_ENGINE).read_bytes()
    assert sha(original) == manifest['originalExecutableSha256'] == native['sourceSha256']
    assert sha(engine) == manifest['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    entitlements = subprocess.run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(base / RUNTIME_ENGINE)],
                                  check=True, capture_output=True).stdout
    assert plistlib.loads(entitlements) == {}

    source_refs = {Path(item['path']).name: item for item in thai['source']['inputs']}
    english, translated = pinned(source_refs['english.lang']), pinned(target_ref)
    source_rows, target_rows = parse_lang(english), parse_lang(translated)
    assert len(source_rows) == len(target_rows) == 23475
    validate_target(source_rows, target_rows)
    assert target_rows[23005]['value'] == source_rows[23005]['value'] == '{CitizensCount} {SocialClass}'
    resources = base / RESOURCE
    source_resources = source / RESOURCE
    base_descriptor = load((base / DESC).read_bytes())
    descriptor, native_check = adapt_descriptor(original, deepcopy(base_descriptor), native, locale,
                                                 previous_names=[row['name'] for row in previous])
    assert sha(descriptor) == native_proof['updatedDescriptorSha256']
    assert {name: item for name, item in load(descriptor)['languages'].items()
            if name != locale['name']} == base_descriptor['languages']
    archive, pack_hash, preserved = adapt_archive(resources, english, translated, previous, locale)
    archive, registry = register_fonts(archive, font['faces'], preserved['fonts.config'])
    verify_localizations(source_resources, archive, english, translated, locales, registry, preserved)
    alphabet = {chr(int(value[2:], 16)) for value in font['atlasCodepoints']}
    bitmaps = {}
    for item in font['faces'].values():
        bitmap = pinned(item['asset'])
        assert verify_bitmap(bitmap, alphabet) == item['height']
        bitmaps[item['archivePath']] = bitmap
    stock_project = pinned(source_refs['project.configbin'])
    project = custom_project_config(stock_project, locales)
    common, index, strings, tail = common_updates(resources, project, bitmaps)
    with (resources / 'common.dat').open('rb') as stream:
        row, = (item for item in common if item['name'] == 'project.configbin')
        assert read_payload(stream, row) == custom_project_config(stock_project, previous)
    index, picker, picker_sections, supplement = picker_overlay(
        resources, source_resources, config['font'], index, strings, tail)

    replacements = {RESOURCE + '/' + name: data for name, data in archive.items()}
    replacements.update({DESC: descriptor, RESOURCE + '/common.idx': index, RESOURCE + '/common.str': strings})
    predecessor = {key: manifest.pop(key) for key in
                   ('editorialAcceptance', 'protectedFormatAuthorization', 'approvedProtectedFormats')}
    manifest['predecessorThaiVN'] = predecessor
    manifest.update(displayName=locale['nativeName'], runtimeName=locale['name'],
                    packageStatus=status, editorialCandidate=target_ref,
                    nativeDraft=native_ref, fontCoverage=font_ref, independentReviewInput=closure_ref,
                    fontLicenses={name: sha(data) for name, data in licenses.items()})
    if editorial_evidence is not None:
        manifest['editorialAcceptance'] = editorial_evidence
    manifest['customLocales'].append({'runtimeName': locale['name'], 'displayName': locale['nativeName'],
                                      'guidHex': locale['guidHex']})
    plan = {
        'sourceApp': str(source.relative_to(ROOT)) if source.is_relative_to(ROOT) else str(source),
        'basePackage': config['basePackage'], 'target': target_ref, 'native': native_ref,
        'fonts': font_ref, 'closure': closure_ref, 'replacements': {key: sha(data) for key, data in replacements.items()},
        'commonTailSha256': sha(tail), 'signerProof': signer,
        'languagePickerAtlas': {
            'resource': ATLAS_NAME, 'stockAtlasSha256': STOCK_ATLAS_SHA256,
            'supplementSha256': sha(supplement), 'glyph': 'U+1EBF',
            'generatedArchiveBytes': stored_size(picker_sections),
        },
    }
    output.mkdir()
    plan_path = output / 'binding-plan.json'
    plan_path.write_bytes(encode(plan))
    app = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    for path, data in replacements.items():
        (app / path).write_bytes(data)
    with (app / COMMON_DATA).open('ab') as stream:
        stream.write(tail)
        write_stored_atlas(stream, picker_sections)
    verify_common(app / RESOURCE, common, project, bitmaps, picker_sections)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    for name in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][name]['target'] = file_sha(app / name)
    assert state(source, manifest) == 'original' and state(app, manifest) == 'installed'
    verify_signature(app)
    packaged_tail = (resources / 'common.dat').stat().st_size - (source_resources / 'common.dat').stat().st_size + len(tail)
    manifest['files'][COMMON_DATA]['appendPickerFont'] = {**picker, 'packagedTailBytes': packaged_tail}
    payload = verified_payload(source, app, manifest)
    payload.update({PICKER_SUPPLEMENT: supplement, PICKER_HELPER.name: PICKER_HELPER.read_bytes()})
    manifest['payloadHashes'] = {name: sha(data) for name, data in payload.items()}
    suffix = '' if args.final else '-review-candidate'
    package = output / f'frostpunk-vi-vn-1.6.1{suffix}.zip'
    manifest_hash = write_zip(package, payload, manifest, licenses)
    checksum = package.with_suffix('.zip.sha256')
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')

    def verify_installed(clone):
        assert state(clone, manifest) == 'installed'
        verify_signature(clone)
        assert file_sha(clone / RUNTIME_ORIGINAL) == sha(original)
        assert file_sha(clone / RUNTIME_ENGINE) == sha(engine)
        assert (clone / DESC).read_bytes() == descriptor
        verify_common(clone / RESOURCE, common, project, bitmaps, picker_sections)
        verify_localizations(source_resources, resources_archive(clone / RESOURCE), english,
                             translated, locales, registry, preserved)

    readback = install_check(package, source, output, manifest, verify_installed)
    assert state(source, manifest) == 'original'
    receipt = {
        **plan, 'schemaVersion': 1, 'status': manifest['packageStatus'], 'recipe': ref(Path(__file__)),
        'bindingPlan': ref(plan_path), 'package': ref(package), 'packageSize': package.stat().st_size,
        'checksum': ref(checksum), 'packageManifestSha256': manifest_hash, 'installationReadBack': readback,
        'stockLanguagePayloadsByteExact': sum(name.endswith('.lang') for name in preserved),
        'englishOriginalOrderedBodiesExact': len(source_rows), 'appendedEnglishAutonyms': len(locales),
        'previousCustomPacksByteExact': sum(name.endswith('.lngp') for name in preserved),
        'preservedPayloads': {name: digest for name, digest in preserved.items() if name != 'fonts.config'},
        'nativeReadBack': native_check, 'projectConfigSha256': sha(project), 'fontRegistrySha256': sha(registry),
        'languagePackSha256': pack_hash, 'runtime': 'not run on this installed ZIP',
    }
    if editorial_evidence is not None:
        receipt['editorialAcceptance'] = editorial_evidence
    (output / 'build.json').write_bytes(encode(receipt))
    print(package)


if __name__ == '__main__':
    main()
