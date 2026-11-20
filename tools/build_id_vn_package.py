#!/usr/bin/env python3
"""Build and install-check the local Indonesian VN text and font ZIP."""

import argparse
from copy import deepcopy
import io
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_es419_vn_package import verified_payload
from build_vi_vn_package import INSTALLER, install_check, resources_archive
from build_zh_tw_probe import adapt_archive, pinned
from frostpunk_archive_overlay import engine_gzip, records_from_bytes
from frostpunk_assets import RECORD, archive_records, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale, custom_project_config
from frostpunk_language_pack import parse_pack
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target


CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
CONFIG = ROOT / 'localization/locales/id/probe-config.json'
RESOURCE = 'Contents/Resources'
DESC = RESOURCE + '/VNLocalizations/locales.json'
COMMON_DATA = RESOURCE + '/common.dat'
PICKER = 'fonts/notosanscjksc-medium.otf.binfont'
PICKER_FILES = {'payload/vietnamese-picker.binfont', 'frostpunk_vi_picker_font.py'}
REVIEWER_MODEL = {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoningEffort': 'medium'}


def ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': file_sha(path)}


def archive_proof(stock, archive, english, translated, locales, preserved, *, fallback_autonym=None):
    original = archive_records(stock, 'localizations')
    rows = records_from_bytes(archive, 'localizations')
    identities = [row['identity'] for row in rows]
    assert identities == sorted(identities) == list(names_from_str(archive['localizations.str']))
    by_name = {row['name']: row for row in rows}
    assert len(original) == 20 and len(rows) == len(original) + len(locales)
    assert by_name.keys() == {row['name'] for row in original} | {row['filename'] for row in locales}
    with (stock / 'localizations.dat').open('rb') as vendor, io.BytesIO(archive['localizations.dat']) as installed:
        for row in original:
            name = row['name']
            actual = by_name[name]
            assert row['hashLE'] == actual['identity'].to_bytes(4, 'little').hex()
            assert row['compressionFlag'] == actual['compressionFlag']
            old, new = read_payload(vendor, row), read_payload(installed, actual)
            if name == 'english.lang':
                fallback_locales = locales if fallback_autonym is None else [
                    *locales[:-1], dict(locales[-1], nativeName=fallback_autonym),
                ]
                assert old == english and new == add_autonyms(english, fallback_locales)
                assert new[8:len(english)] == english[8:]
            elif name == 'fonts.config':
                assert sha(new) == preserved[name]
            else:
                assert old == new and sha(new) == preserved[name]
        for locale in locales:
            data = read_payload(installed, by_name[locale['filename']])
            pack = parse_pack(data)
            assert (pack['name'], pack['guid'], pack['nativeName']) == (
                locale['name'], locale['guidHex'], locale['nativeName'])
            if locale == locales[-1]:
                assert pack['lang'] == add_autonyms(translated, locales)
                assert pack['lang'][8:len(translated)] == translated[8:]
            else:
                assert sha(data) == preserved[locale['filename']]


def add_project_config(base, stock, manifest, original_project, previous, locales):
    rows = archive_records(base, 'common')
    project, = [row for row in rows if row['name'] == 'project.configbin']
    picker, = [row for row in rows if row['name'] == PICKER]
    rule = manifest['files'][COMMON_DATA]
    picker_plan = rule['appendPickerFont']
    picker_offset = (stock / 'common.dat').stat().st_size + picker_plan['packagedTailBytes']
    assert picker['offset'] == picker_offset
    assert picker_offset + picker['compressedBytes'] == (base / 'common.dat').stat().st_size
    with (base / 'common.dat').open('rb') as stream:
        assert read_payload(stream, project) == custom_project_config(original_project, previous)
    target_project = custom_project_config(original_project, locales)
    assert project['compressionFlag'] == 1
    tail = engine_gzip(target_project)
    original_index = (base / 'common.idx').read_bytes()
    index = bytearray(original_index)
    struct.pack_into('<QQQ', index, 11 + project['ordinal'] * RECORD.size + 4,
                     len(tail), len(target_project), picker_offset)
    struct.pack_into('<Q', index, 11 + picker['ordinal'] * RECORD.size + 20, picker_offset + len(tail))
    picker_plan['packagedTailBytes'] += len(tail)
    return rows, project, picker, target_project, bytes(index), tail


def write_common(base_path, output_path, offset, tail):
    with base_path.open('rb') as src, output_path.open('wb') as out:
        remaining = offset
        while remaining:
            data = src.read(min(4 * 1024 * 1024, remaining))
            assert data
            out.write(data)
            remaining -= len(data)
        out.write(tail)
        shutil.copyfileobj(src, out, 4 * 1024 * 1024)


def verify_common(base, installed, rows, project, picker, target_project, tail, fonts):
    found = archive_records(installed, 'common')
    expected = list(rows)
    expected[project['ordinal']] = dict(project, compressedBytes=len(tail),
                                        uncompressedBytes=len(target_project), offset=picker['offset'])
    expected[picker['ordinal']] = dict(picker, offset=picker['offset'] + len(tail))
    assert found == expected
    assert (installed / 'common.str').read_bytes() == (base / 'common.str').read_bytes()
    with (base / 'common.dat').open('rb') as before, (installed / 'common.dat').open('rb') as after:
        pos = picker['offset']
        remaining = pos
        while remaining:
            size = min(4 * 1024 * 1024, remaining)
            assert before.read(size) == after.read(size)
            remaining -= size
        assert after.read(len(tail)) == tail
        for block in iter(lambda: before.read(4 * 1024 * 1024), b''):
            assert after.read(len(block)) == block
        assert not after.read(1)
        assert read_payload(after, found[project['ordinal']]) == target_project
        assert sha(read_payload(after, found[picker['ordinal']])) == fonts['picker']['sha256']
        by_name = {row['name']: row for row in found}
        for role in fonts['roles'].values():
            assert sha(read_payload(after, by_name[role['archivePath']])) == role['sha256']


def accepted_editorial_evidence(editorial, closure_ref, closure):
    acceptance_ref = editorial.get('independentEditorialAcceptance')
    if acceptance_ref is None:
        raise ValueError('Final Indonesian ZIP requires verified independent editorial acceptance')
    acceptance = load(pinned(acceptance_ref))
    expected = {
        'locale': 'id',
        'status': 'accepted',
        'target': closure['target'],
        'native': closure['native'],
        'fontCoverage': closure['fonts'],
        'closure': closure_ref,
        'glossaryLayerSha256': closure['glossaryLayerSha256'],
    }
    if any(acceptance.get(key) != value for key, value in expected.items()):
        raise ValueError('Editorial acceptance differs from the current Indonesian inputs')
    verification_ref = acceptance['finalVerification']
    verification = load(pinned(verification_ref))
    verified_bindings = {
        key: value for key, value in expected.items() if key != 'status'
    }
    verified_bindings.update(
        currentClosureIdsSha256=closure['closureIdsSha256'],
        mandatoryIdsSha256=closure['mandatoryIdsSha256'],
        mandatoryRegressionsInCurrentClosure=closure['units']['mandatoryRegressions'],
        cycle=closure['cycle'],
    )
    if (any(verification.get(key) != value for key, value in verified_bindings.items())
            or verification.get('clean') is not True or verification.get('findings') != 0):
        raise ValueError('The current Indonesian review verification is incomplete or has findings')
    reviewer = verification['reviewer']
    if (any(reviewer.get(key) != value for key, value in REVIEWER_MODEL.items())
            or reviewer.get('inheritedHistory') is not False or not reviewer.get('sessionId', '').strip()):
        raise ValueError('Independent Indonesian reviewer identity or approved model differs')
    if closure['cycle'] == 1 and (
            verification.get('reviewIdsSha256') != closure['closureIdsSha256']
            or verification.get('reviewedUnits') != closure['units']['closure']
            or verification.get('mandatoryRegressionsReviewedThisCycle') != closure['units']['mandatoryRegressions']):
        raise ValueError('The first Indonesian review must cover the full closure')
    if closure['cycle'] > 1:
        delta_record = closure['outputs']['delta.json']
        delta = load(pinned({'path': str(Path(closure_ref['path']).with_name('delta.json')),
                             'sha256': delta_record['sha256']}))
        if (verification.get('delta') != delta
                or verification.get('reviewedUnits') != len(delta['reviewIds'])
                or verification.get('reviewIdsSha256') != delta['reviewIdsSha256']):
            raise ValueError('A later Indonesian review must bind its exact correction delta')
    from verify_id_independent_review import verify

    index_ref, authorization_ref = verification['index'], verification['authorization']
    replay = verify(load(pinned(index_ref)), load(pinned(authorization_ref)), closure_ref)
    if verification != {**replay, 'index': index_ref, 'authorization': authorization_ref}:
        raise ValueError('Independent Indonesian review verification cannot be replayed')
    return {'acceptance': acceptance_ref, 'verification': verification_ref,
            'closureIdsSha256': closure['closureIdsSha256']}


def write_zip(path, payload, manifest, licenses):
    names = ', '.join(item['displayName'] for item in manifest['customLocales'])
    status = {
        'editorial-review-candidate': 'Local Indonesian review candidate. Independent editorial review is pending.',
        'editorial-accepted': 'Independent Indonesian editorial review passed.',
    }[manifest['packageStatus']]
    readme = f"""Frostpunk GOG macOS x86_64, content 1.6.1
Separate in-game languages included: {names}
{status}
Runtime evidence for this exact ZIP is recorded separately.

Extract the ZIP and close Frostpunk. Use a clean copy of the exact GOG build.
Check:   python3 install.py "/path/to/Frostpunk.app"
Install: python3 install.py --apply "/path/to/Frostpunk.app"

Select Bahasa Indonesia (VN) in Settings and click Apply.
The installer keeps a checksummed sibling backup and the original executable.
The mod uses a local ad-hoc signature. Font notices are in licenses/.

To restore with Frostpunk closed, copy original/Contents from the backup over
the game Contents. Remove only files whose source is null in manifest.json.
Keep the backup until the restored bundle verifies as original.
"""
    files = {**payload, **licenses, 'README.txt': readme.encode(),
             'manifest.json': encode(manifest), 'install.py': INSTALLER.read_bytes()}
    with ZipFile(path, 'x', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(files.items()):
            item = ZipInfo(name, date_time=(2026, 11, 19, 0, 0, 0))
            item.external_attr = (0o755 if name == 'install.py' else 0o644) << 16
            archive.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as archive:
        assert archive.namelist() == sorted(files) and archive.testzip() is None
        assert all(archive.read(name) == data for name, data in files.items())
    return sha(files['manifest.json'])


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--final', action='store_true', help='Require verified editorial acceptance')
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    assert output.is_relative_to(ROOT / 'dist') and output != ROOT / 'dist' and not output.exists()

    checkpoint = load(CHECKPOINT.read_bytes())
    language = checkpoint['locales']['id']
    editorial = language['editorial']
    cycle = load(pinned(editorial['correctionCycle']))
    closure_ref = editorial['dependencyClosure']['manifest']
    closure = load(pinned(closure_ref))
    editorial_evidence = accepted_editorial_evidence(editorial, closure_ref, closure) if args.final else None
    font_ref = editorial['corpusFonts']
    fonts = load(pinned(font_ref))
    native_ref = fonts['native']
    assert closure['fonts'] == font_ref and closure['corrections'] == editorial['correctionCycle']
    assert cycle['target'] == closure['target'] == fonts['target']
    assert closure['native'] == native_ref
    assert closure['units']['semanticCoverage'] == 23479 and closure['units']['mandatoryRegressions'] == 4461
    for name, expected in closure['outputs'].items():
        assert file_sha((ROOT / closure_ref['path']).with_name(name)) == expected['sha256']
    build = load(pinned(cycle['buildVerification']))
    assert build['compiledLangSha256'] == cycle['target']['sha256'] and build['wholeValueLocksChecked'] == 804
    source_config = load(pinned(cycle['configuration']))
    config = load(pinned(fonts['probeConfiguration']))
    assert fonts['probeConfiguration']['path'] == str(CONFIG.relative_to(ROOT))
    locale = config['runtimeIdentity']
    assert locale == source_config['runtimeIdentity']
    assert check_locale(locale).hex() == '12516374fcc945c399becd4cf6905fde'
    assert locale['name'] == 'IndonesianVN' and locale['nativeName'] == 'Bahasa Indonesia (VN)'
    assert {key: row['face'] for key, row in fonts['roles'].items()} == locale['fontFaceOverrides']
    thai = load((ROOT / 'localization/locales/th/config.json').read_bytes())
    vietnamese = load((ROOT / 'localization/locales/vi/probe-config.json').read_bytes())
    previous = thai['probe']['previousLocales'] + [thai['runtimeIdentity'], vietnamese['runtimeIdentity']]
    locales = [*previous, locale]
    assert len({check_locale(row) for row in locales}) == 6

    predecessor = checkpoint['vi']['finalPackage']
    assert predecessor['zip'] == config['basePackage']
    base_receipt = load(pinned(predecessor['build']))
    source = (ROOT / base_receipt['sourceApp']).resolve(strict=True)
    base = (ROOT / config['baseApp']).resolve(strict=True)
    assert source != base and all(path.name == 'Frostpunk.app' and path.is_dir() for path in (source, base))
    assert base_receipt['installationReadBack'] == predecessor['installationReadBack']
    installed_base = load(pinned(predecessor['installationReadBack']))
    assert (ROOT / installed_base['app']).resolve() == base
    with ZipFile(io.BytesIO(pinned(config['basePackage']))) as archive:
        manifest_raw = archive.read('manifest.json')
        assert sha(manifest_raw) == predecessor['manifestSha256'] and archive.testzip() is None
        manifest = load(manifest_raw)
        licenses = {name: archive.read(name) for name in manifest['fontLicenses']}
        assembly_helpers = {name: archive.read(name) for name in PICKER_FILES}
    assert manifest['runtimeName'] == previous[-1]['name'] and manifest['builtInSlotsReplaced'] == 0
    assert all(sha(data) == manifest['fontLicenses'][name] for name, data in licenses.items())
    assert all(sha(data) == manifest['payloadHashes'][name] for name, data in assembly_helpers.items())
    require_closed(source)
    require_closed(base)
    assert state(source, manifest) == 'original' and state(base, manifest) == 'installed'
    verify_signature(source)
    verify_signature(base)

    source_refs = {Path(item['path']).name: item for item in source_config['source']['inputs']}
    english, translated = pinned(source_refs['english.lang']), pinned(cycle['target'])
    source_rows, target_rows = map(parse_lang, (english, translated))
    assert len(source_rows) == len(target_rows) == 23475
    validate_target(source_rows, target_rows)
    assert target_rows[23005]['value'] == source_rows[23005]['value'] == '{CitizensCount} {SocialClass}'

    native = load(pinned(native_ref))
    native_static = cycle['native']
    native_proof = load(pinned({'path': native_static['receipt'], 'sha256': native_static['receiptSha256']}))
    assert len(native['edits']) == 3 and len(native['intentionalUnchanged']) == 1
    assert native_proof['authoredSha256'] == native_ref['sha256']
    original = (base / RUNTIME_ORIGINAL).read_bytes()
    engine = (base / RUNTIME_ENGINE).read_bytes()
    assert sha(original) == manifest['originalExecutableSha256'] == native['sourceSha256']
    assert sha(engine) == manifest['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    entitlements = subprocess.run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(base / RUNTIME_ENGINE)],
                                  check=True, capture_output=True).stdout
    assert plistlib.loads(entitlements) == {}
    base_descriptor = load((base / DESC).read_bytes())
    descriptor, native_check = adapt_descriptor(original, deepcopy(base_descriptor), native, locale,
                                                 previous_names=[row['name'] for row in previous])
    assert {key: value for key, value in load(descriptor)['languages'].items()
            if key != locale['name']} == base_descriptor['languages']
    assert native_check['targetSha256'] == native_proof['targetSha256']

    base_resources, vendor_resources = base / RESOURCE, source / RESOURCE
    archive, pack_hash, preserved = adapt_archive(base_resources, english, translated, previous, locale)
    archive_proof(vendor_resources, archive, english, translated, locales, preserved)
    rows, project, picker, project_bytes, index, tail = add_project_config(
        base_resources, vendor_resources, manifest, pinned(source_refs['project.configbin']), previous, locales)
    replacements = {RESOURCE + '/' + name: data for name, data in archive.items()}
    replacements.update({DESC: descriptor, RESOURCE + '/common.idx': index})
    previous_status = {key: manifest.pop(key) for key in
                       ('editorialAcceptance', 'editorialCandidate', 'fontCoverage',
                        'independentReviewInput', 'nativeDraft') if key in manifest}
    manifest['predecessorVietnameseVN'] = {'package': config['basePackage'], **previous_status}
    status = 'editorial-accepted' if editorial_evidence else 'editorial-review-candidate'
    manifest.update(runtimeName=locale['name'], displayName=locale['nativeName'],
                    packageStatus=status, editorialCandidate=cycle['target'],
                    nativeDraft=native_ref, fontCoverage=font_ref, independentReviewInput=closure_ref)
    if editorial_evidence:
        manifest['editorialAcceptance'] = editorial_evidence
    manifest['customLocales'].append({'runtimeName': locale['name'], 'displayName': locale['nativeName'],
                                      'guidHex': locale['guidHex']})
    plan = {'sourceApp': str(source.relative_to(ROOT)), 'basePackage': config['basePackage'],
            'target': cycle['target'], 'native': native_ref, 'fonts': font_ref, 'closure': closure_ref,
            'replacements': {key: sha(data) for key, data in replacements.items()},
            'projectTailSha256': sha(tail), 'signerProof': signer}

    output.mkdir()
    plan_path = output / 'binding-plan.json'
    plan_path.write_bytes(encode(plan))
    app = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    for relative, data in replacements.items():
        (app / relative).write_bytes(data)
    write_common(base / COMMON_DATA, app / COMMON_DATA, picker['offset'], tail)
    verify_common(base_resources, app / RESOURCE, rows, project, picker, project_bytes, tail, fonts)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    for name in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][name]['target'] = file_sha(app / name)
    assert state(source, manifest) == 'original' and state(app, manifest) == 'installed'
    verify_signature(app)
    manifest['payloadHashes'] = {name: value for name, value in manifest['payloadHashes'].items()
                                 if name not in assembly_helpers}
    payload = {**verified_payload(source, app, manifest), **assembly_helpers}
    manifest['payloadHashes'] = {name: sha(data) for name, data in payload.items()}
    filename = 'frostpunk-id-vn-1.6.1.zip' if editorial_evidence else 'frostpunk-id-vn-1.6.1-review-candidate.zip'
    package = output / filename
    checksum = package.with_suffix('.zip.sha256')
    manifest_hash = write_zip(package, payload, manifest, licenses)
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')

    def verify_installed(clone):
        assert state(clone, manifest) == 'installed'
        verify_signature(clone)
        assert file_sha(clone / RUNTIME_ORIGINAL) == sha(original)
        assert file_sha(clone / RUNTIME_ENGINE) == sha(engine)
        assert (clone / DESC).read_bytes() == descriptor
        verify_common(base_resources, clone / RESOURCE, rows, project, picker, project_bytes, tail, fonts)
        archive_proof(vendor_resources, resources_archive(clone / RESOURCE), english, translated, locales, preserved)

    readback = install_check(package, source, output, manifest, verify_installed)
    assert state(source, manifest) == 'original' and state(base, load(manifest_raw)) == 'installed'
    receipt = {
        **plan, 'schemaVersion': 1, 'locale': 'id', 'status': manifest['packageStatus'],
        'recipe': ref(Path(__file__)), 'bindingPlan': ref(plan_path), 'package': ref(package),
        'packageSize': package.stat().st_size, 'checksum': ref(checksum),
        'packageManifestSha256': manifest_hash, 'installationReadBack': readback,
        'stockLanguagePayloadsByteExact': sum(name.endswith('.lang') for name in preserved),
        'englishOriginalOrderedBodiesExact': len(source_rows), 'appendedEnglishAutonyms': len(locales),
        'previousCustomPacksByteExact': sum(name.endswith('.lngp') for name in preserved),
        'preservedPayloads': preserved, 'nativeReadBack': native_check, 'projectConfigSha256': sha(project_bytes),
        'languagePackSha256': pack_hash, 'runtime': 'not run on this installed ZIP',
    }
    if editorial_evidence:
        receipt['editorialAcceptance'] = editorial_evidence
    (output / 'build.json').write_bytes(encode(receipt))
    print(package)


if __name__ == '__main__':
    main()
