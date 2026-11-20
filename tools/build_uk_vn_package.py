#!/usr/bin/env python3
"""Build a Ukrainian Frostpunk ZIP and install-check it in a clean copy."""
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
from build_id_vn_package import DESC, PICKER, RESOURCE, archive_proof
from build_uk_probe import CONFIG
from build_vi_probe import common_updates
from build_vi_vn_package import INSTALLER, install_check, register_fonts, resources_archive
from build_zh_tw_probe import adapt_archive, pinned
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import RECORD, archive_records, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import check_locale, custom_project_config
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from verify_uk_independent_review import verify as verify_initial_review

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
COMMON_DATA = RESOURCE + '/common.dat'


def ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': file_sha(path)}


def common_overlay(resources, project, faces, picker, previous_picker_hash):
    old, index, strings, tail = common_updates(resources, project, faces)
    by_name = {r['name']: r for r in old}
    old_picker = by_name[PICKER]
    start = old_picker['offset']
    previous_size = (resources / 'common.dat').stat().st_size
    assert old_picker['compressionFlag'] == 1
    assert start + old_picker['compressedBytes'] == previous_size
    assert all(r['offset'] + r['compressedBytes'] <= start for r in old if r['name'] != PICKER)
    with (resources / 'common.dat').open('rb') as stream:
        original_picker = read_payload(stream, old_picker)
        assert sha(original_picker) == previous_picker_hash
    index = bytearray(index)
    names = list(names_from_str(strings).values())
    for name in ('project.configbin', *faces):
        pos = 11 + names.index(name) * RECORD.size + 20
        offset, = struct.unpack_from('<Q', index, pos)
        assert previous_size <= offset < previous_size + len(tail)
        struct.pack_into('<Q', index, pos, offset - previous_size + start)
    picker_packed = engine_gzip(picker)
    pos = 11 + names.index(PICKER) * RECORD.size + 4
    struct.pack_into('<QQQ', index, pos, len(picker_packed), len(picker), start + len(tail))
    return old, bytes(index), strings, start, tail + picker_packed


def replace_tail(path, start, appended):
    with path.open('r+b') as stream:
        stream.seek(start)
        stream.write(appended)
        stream.truncate()


def verify_common(base, installed, old, start, tail, project, faces, picker_sha):
    rows = archive_records(installed, 'common')
    names = names_from_str((installed / 'common.str').read_bytes())
    by_name = {r['name']: r for r in rows}
    assert [r['name'] for r in rows] == list(names.values()) and list(names) == sorted(names)
    assert by_name.keys() == {r['name'] for r in old} | faces.keys()
    for row in old:
        if row['name'] not in {'project.configbin', PICKER}:
            current = by_name[row['name']]
            assert all(current[k] == v for k, v in row.items() if k != 'ordinal')
    with (base / 'common.dat').open('rb') as before, (installed / 'common.dat').open('rb') as after:
        remaining = start
        while remaining:
            size = min(4 * 1024 * 1024, remaining)
            assert before.read(size) == after.read(size)
            remaining -= size
        assert after.read(len(tail)) == tail and not after.read(1)
        for name, data in {'project.configbin': project, **faces}.items():
            assert read_payload(after, by_name[name]) == data
        assert sha(read_payload(after, by_name[PICKER])) == picker_sha


def accepted_evidence(draft, target, native, fonts, closure_ref, closure):
    acceptance_ref = draft['semanticAudit'].get('independentEditorialAcceptance')
    if acceptance_ref is None:
        raise ValueError('Final Ukrainian ZIP requires independent editorial acceptance')
    accepted = load(pinned(acceptance_ref))
    expected = {'locale': 'uk', 'status': 'accepted', 'target': target, 'native': native,
                'fontCoverage': fonts, 'closure': closure_ref,
                'glossaryLayerSha256': closure['glossaryLayerSha256']}
    if any(accepted.get(k) != value for k, value in expected.items()):
        raise ValueError('Ukrainian editorial acceptance differs from package inputs')
    verified_ref = accepted['finalVerification']
    verified = load(pinned(verified_ref))
    expected = {'locale': 'uk', 'target': target, 'native': native, 'fontCoverage': fonts, 'closure': closure_ref,
                'glossaryLayerSha256': closure['glossaryLayerSha256'],
                'currentClosureIdsSha256': closure['closureIdsSha256'],
                'mandatoryRegressionsInCurrentClosure': closure['units']['mandatoryRegressions'],
                'cycle': closure['cycle'], 'findings': 0, 'contextFindings': 0, 'clean': True}
    if any(verified.get(k) != value for k, value in expected.items()):
        raise ValueError('Ukrainian independent review is not clean for the current closure')
    if closure['cycle'] != 1:
        raise ValueError('Ukrainian correction-delta verification is unavailable for this review cycle')
    packet_ref = draft['semanticAudit']['dependencyClosure']['reviewPackets']['manifest']
    if verified.get('packetManifest') != packet_ref or not all(k in verified for k in ('authorization', 'reviewIndex')):
        raise ValueError('Ukrainian editorial acceptance lacks the pinned independent review receipts')
    authorization, review_index = (load(pinned(verified[k])) for k in ('authorization', 'reviewIndex'))
    replay = verify_initial_review(packet_ref, authorization, review_index)
    bindings = {k: verified[k] for k in ('packetManifest', 'authorization', 'reviewIndex')}
    if verified != {**replay, **bindings}:
        raise ValueError('Replayed Ukrainian review differs from the acceptance report')
    return {'acceptance': acceptance_ref, 'verification': verified_ref,
            'closureIdsSha256': closure['closureIdsSha256']}


def write_zip(path, payload, manifest, licenses):
    status = {'editorial-review-candidate': 'Independent editorial review is pending.',
              'editorial-accepted': 'Independent editorial review passed.'}[manifest['packageStatus']]
    readme = f"""Frostpunk GOG macOS x86_64, content 1.6.1
Adds Українська (VN) as a separate language.
{status}
Runtime evidence for this precise ZIP is recorded separately.

Extract the ZIP and close Frostpunk. Use an unmodified copy of this exact GOG build.
Check:   python3 install.py "/path/to/Frostpunk.app"
Install: python3 install.py --apply "/path/to/Frostpunk.app"

Select Українська (VN) in Settings and click Apply.
The installer preserves the original executable and creates a verified sibling backup.
The mod uses a local ad-hoc signature. Font notices are in licenses/.

To restore with Frostpunk closed, copy original/Contents from the backup over
the game Contents. Remove only files whose source is null in manifest.json.
Keep the backup until the restored bundle verifies as original.
"""
    files = {**payload, **licenses, 'README.txt': readme.encode(),
             'manifest.json': encode(manifest), 'install.py': INSTALLER.read_bytes()}
    with ZipFile(path, 'x') as archive:
        for name, data in sorted(files.items()):
            member = ZipInfo(name, date_time=(2026, 11, 20, 0, 0, 0))
            member.external_attr = (0o755 if name == 'install.py' else 0o644) << 16
            archive.writestr(member, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(path) as archive:
        assert archive.namelist() == sorted(files) and archive.testzip() is None
        assert all(archive.read(name) == data for name, data in files.items())
    return sha(files['manifest.json'])


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--final', action='store_true', help='Require verified independent editorial acceptance')
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and output != ROOT / 'dist' and not output.exists()
    checkpoint = load(CHECKPOINT.read_bytes())
    draft = checkpoint['locales']['uk']['draft']
    target = draft['artifact']
    native_ref = draft['nativeDisplayDraft']['authored']
    fonts_ref = draft['corpusFonts']
    closure_ref = draft['semanticAudit']['dependencyClosure']['manifest']
    closure = load(pinned(closure_ref))
    assert closure['target'] == target and closure['native'] == native_ref
    for name, expected in closure['outputs'].items():
        path = (ROOT / closure_ref['path']).with_name(name)
        assert path.stat().st_size == expected['bytes'] and file_sha(path) == expected['sha256']
    editorial = accepted_evidence(draft, target, native_ref, fonts_ref, closure_ref, closure) if args.final else None
    fonts = load(pinned(fonts_ref))
    assert fonts['target'] == target and fonts['native'] == native_ref and fonts['locale'] == 'uk'
    assert closure['units']['semanticCoverage'] == 23479 and fonts['langUnits'] + fonts['nativeUnits'] == 23479
    config = load(pinned(fonts['probeConfiguration']))
    assert ROOT / fonts['probeConfiguration']['path'] == CONFIG
    translation = load(pinned(draft['configuration']))
    locale = config['runtimeIdentity']
    assert locale == translation['runtimeIdentity'] and locale['name'] == 'UkrainianVN'
    assert locale['nativeName'] == 'Українська (VN)' and check_locale(locale).hex() == 'd8d52ac920734fe38141a899c456e31d'
    assert {row['role']: row['face'] for row in fonts['roles']} == locale['fontFaceOverrides']
    thai, vietnamese, indonesian = [load((ROOT / f'localization/locales/{p}.json').read_bytes())
                                   for p in ('th/config', 'vi/probe-config', 'id/probe-config')]
    previous = thai['probe']['previousLocales'] + [r['runtimeIdentity'] for r in (thai, vietnamese, indonesian)]
    locales = [*previous, locale]
    assert len({check_locale(row) for row in locales}) == len(locales) == 7

    predecessor = checkpoint['locales']['id']['finalPackage']
    assert predecessor['zip'] == config['basePackage']
    predecessor_build = load(pinned(predecessor['build']))
    source = (ROOT / predecessor_build['sourceApp']).resolve(strict=True)
    base = (ROOT / config['baseApp']).resolve(strict=True)
    assert source != base and source.name == base.name == 'Frostpunk.app'
    assert base == (ROOT / load(pinned(predecessor['installationReadBack']))['app']).resolve()
    with ZipFile(io.BytesIO(pinned(config['basePackage']))) as package:
        manifest_raw = package.read('manifest.json')
        assert sha(manifest_raw) == predecessor['packageManifestSha256'] and package.testzip() is None
        old_manifest = load(manifest_raw)
        licenses = {name: package.read(name) for name in old_manifest['fontLicenses']}
    assert all(sha(data) == old_manifest['fontLicenses'][name] for name, data in licenses.items())
    assert old_manifest['runtimeName'] == previous[-1]['name'] and old_manifest['builtInSlotsReplaced'] == 0
    for path, expected in ((source, 'original'), (base, 'installed')):
        require_closed(path)
        verify_signature(path)
        assert state(path, old_manifest) == expected

    inputs = {Path(r['path']).name: r for r in translation['source']['inputs']}
    english, ukrainian = pinned(inputs['english.lang']), pinned(target)
    original_project = pinned(inputs['project.configbin'])
    source_rows, target_rows = map(parse_lang, (english, ukrainian))
    assert len(source_rows) == len(target_rows) == 23475
    validate_target(source_rows, target_rows)
    assert target_rows[23005]['value'] == source_rows[23005]['value'] == '{CitizensCount} {SocialClass}'
    build = load(pinned(draft['verification']))
    assert build['compiledLangSha256'] == target['sha256'] and build['wholeValueLocksChecked'] == 804

    native = load(pinned(native_ref))
    native_static = load(pinned(draft['nativeDisplayDraft']['staticVerification']))
    assert native_static['authored'] == native_ref
    assert len(native['edits']) == 3 and len(native['intentionalUnchanged']) == 1
    original = (base / RUNTIME_ORIGINAL).read_bytes()
    engine = (base / RUNTIME_ENGINE).read_bytes()
    assert sha(original) == old_manifest['originalExecutableSha256'] == native['sourceSha256']
    assert sha(engine) == old_manifest['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    entitlements = subprocess.run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(base / RUNTIME_ENGINE)],
                                  check=True, capture_output=True).stdout
    assert plistlib.loads(entitlements) == {}
    descriptor, native_check = adapt_descriptor(original, load((base / DESC).read_bytes()), native, locale,
                                                 previous_names=[r['name'] for r in previous])
    assert native_check['targetSha256'] == native_static['targetSha256']

    source_resources, base_resources = source / RESOURCE, base / RESOURCE
    archive, pack_sha, preserved = adapt_archive(base_resources, english, ukrainian, previous, locale)
    archive, registry = register_fonts(archive, fonts['faces'].keys(), preserved['fonts.config'])
    preserved['fonts.config'] = sha(registry)
    archive_proof(source_resources, archive, english, ukrainian, locales, preserved)
    project = custom_project_config(original_project, locales)
    faces = {face['archivePath']: pinned(face['asset']) for face in fonts['faces'].values()}
    picker = pinned(fonts['picker']['asset'])
    old, index, strings, start, tail = common_overlay(base_resources, project, faces, picker,
                                                        fonts['picker']['priorSha256'])
    del picker
    picker_sha = fonts['picker']['asset']['sha256']
    replacements = {RESOURCE + '/' + name: data for name, data in archive.items()}
    replacements.update({DESC: descriptor, RESOURCE + '/common.idx': index, RESOURCE + '/common.str': strings})
    manifest = deepcopy(old_manifest)
    previous_plan = manifest['files'][COMMON_DATA].pop('appendPickerFont')
    assert start == (source / COMMON_DATA).stat().st_size + previous_plan['packagedTailBytes']
    for name in (previous_plan['supplement'], 'frostpunk_vi_picker_font.py'):
        assert manifest['payloadHashes'].pop(name)
    for license_ref in fonts['licenses']:
        name = 'licenses/' + Path(license_ref['path']).name
        data = pinned(license_ref)
        assert name not in licenses or licenses[name] == data
        licenses[name] = data
    status = 'editorial-accepted' if editorial else 'editorial-review-candidate'
    previous_metadata = {k: manifest.pop(k) for k in ('editorialAcceptance', 'editorialCandidate', 'nativeDraft',
                           'fontCoverage', 'independentReviewInput') if k in manifest}
    manifest.update(runtimeName=locale['name'], displayName=locale['nativeName'], packageStatus=status,
                    editorialCandidate=target, nativeDraft=native_ref, fontCoverage=fonts_ref,
                    independentReviewInput=closure_ref,
                    predecessorIndonesianVN={'package': config['basePackage'], **previous_metadata},
                    fontLicenses={name: sha(data) for name, data in licenses.items()})
    if editorial:
        manifest['editorialAcceptance'] = editorial
    manifest['customLocales'].append({'runtimeName': locale['name'], 'displayName': locale['nativeName'],
                                      'guidHex': locale['guidHex']})
    plan = {'sourceApp': str(source.relative_to(ROOT)), 'basePackage': config['basePackage'],
            'target': target, 'native': native_ref, 'fonts': fonts_ref, 'closure': closure_ref,
            'replacements': {name: sha(data) for name, data in replacements.items()},
            'commonSuffixOffset': start, 'commonSuffixSha256': sha(tail), 'signerProof': signer}
    output.mkdir()
    plan_path = output / 'binding-plan.json'
    with plan_path.open('xb') as stream:
        stream.write(encode(plan))
    app = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    for name, data in replacements.items():
        (app / name).write_bytes(data)
    replace_tail(app / COMMON_DATA, start, tail)
    verify_common(base_resources, app / RESOURCE, old, start, tail, project, faces, picker_sha)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    for name in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][name]['target'] = file_sha(app / name)
    assert state(source, manifest) == 'original' and state(app, manifest) == 'installed'
    verify_signature(app)
    payload = verified_payload(source, app, manifest)
    manifest['payloadHashes'] = {name: sha(data) for name, data in payload.items()}
    filename = 'frostpunk-uk-vn-1.6.1' + ('' if editorial else '-review-candidate') + '.zip'
    package = output / filename
    checksum = package.with_suffix('.zip.sha256')
    manifest_sha = write_zip(package, payload, manifest, licenses)
    del payload
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')

    def verify_installed(clone):
        assert state(clone, manifest) == 'installed'
        verify_signature(clone)
        assert file_sha(clone / RUNTIME_ORIGINAL) == sha(original)
        assert file_sha(clone / RUNTIME_ENGINE) == sha(engine)
        assert (clone / DESC).read_bytes() == descriptor
        verify_common(base_resources, clone / RESOURCE, old, start, tail, project, faces, picker_sha)
        archive_proof(source_resources, resources_archive(clone / RESOURCE), english, ukrainian, locales, preserved)

    readback = install_check(package, source, output, manifest, verify_installed)
    assert state(source, manifest) == 'original' and state(base, old_manifest) == 'installed'
    receipt = {**plan, 'schemaVersion': 1, 'locale': 'uk', 'status': status, 'recipe': ref(Path(__file__)),
               'bindingPlan': ref(plan_path), 'package': ref(package), 'packageSize': package.stat().st_size,
               'checksum': ref(checksum), 'packageManifestSha256': manifest_sha, 'installationReadBack': readback,
               'originalEnglishBodiesExact': len(source_rows), 'appendedEnglishAutonyms': len(locales),
               'previousCustomPacksByteExact': sum(name.endswith('.lngp') for name in preserved),
               'preservedLocalizationPayloads': {name: digest for name, digest in preserved.items()
                                                  if name != 'fonts.config'},
               'fontRegistrySha256': sha(registry), 'nativeReadBack': native_check, 'languagePackSha256': pack_sha,
               'runtime': 'pending on installed exact ZIP'}
    if editorial:
        receipt['editorialAcceptance'] = editorial
    with (output / 'build.json').open('xb') as stream:
        stream.write(encode(receipt))
    print(package)


if __name__ == '__main__':
    main()
