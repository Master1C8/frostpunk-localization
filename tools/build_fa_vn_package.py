#!/usr/bin/env python3
"""Assemble and install-check a local Persian Frostpunk installer ZIP."""
import argparse
from copy import deepcopy
import io
import json
from pathlib import Path
import plistlib
import struct
import subprocess
from zipfile import ZipFile

from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_es419_vn_package import verified_payload
from build_fa_corpus_fonts import PICKER, PICKER_PREFIX, archive_values
from build_fa_cumulative_bridge import CHECKPOINT, ROOT, encode, pin, ref, sha
from build_id_vn_package import DESC, RESOURCE
from build_uk_vn_package import replace_tail, write_zip
from build_vi_probe import common_updates
from build_vi_vn_package import install_check, register_fonts
from build_zh_tw_probe import adapt_archive
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import HEADER, RECORD, archive_records, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale, custom_project_config
from frostpunk_language_pack import parse_pack
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from verify_fa_independent_receipts import verify_acceptance


BRIDGE = 'Contents/Frameworks/VNFrostpunkLanguages.dylib'
COMMON_DATA = RESOURCE + '/common.dat'


def locale_configs(states):
    directory = ROOT / 'localization/locales'
    thai = json.loads((directory / 'th/config.json').read_bytes())
    previous = [*thai['probe']['previousLocales'], thai['runtimeIdentity']]
    for path in ('vi/probe-config', 'id/probe-config', 'uk/probe-config', 'ar/translation'):
        previous.append(json.loads((directory / (path + '.json')).read_bytes())['runtimeIdentity'])
    previous.extend(states[code]['runtimeIdentity'] for code in ('cs', 'hu', 'nl', 'ro'))
    return previous


def compact_suffix(index, names, prefix_size, original_size, pending, source):
    """Keep the pristine DAT prefix and copy only live appended records."""
    assert index[:3] == HEADER
    count, = struct.unpack_from('<Q', index, 3)
    assert len(index) == 11 + count * RECORD.size and count == len(names)
    index = bytearray(index)
    appended = bytearray()
    for ordinal, identity in enumerate(names):
        pos = 11 + ordinal * RECORD.size
        actual, packed_size, _, offset, flag = RECORD.unpack_from(index, pos)
        assert actual == identity and flag in {0, 1}
        if offset < prefix_size:
            assert offset + packed_size <= prefix_size
            continue
        if offset < original_size:
            assert offset + packed_size <= original_size
            source.seek(offset)
            packed = source.read(packed_size)
        else:
            start = offset - original_size
            packed = pending[start:start + packed_size]
        assert len(packed) == packed_size
        struct.pack_into('<Q', index, pos + 20, prefix_size + len(appended))
        appended.extend(packed)
    return bytes(index), bytes(appended)


def verify_localizations(source, base, installed, expected, existing, identity, target, pack_sha):
    vendor = archive_records(source, 'localizations')
    before = archive_records(base, 'localizations')
    after = archive_records(installed, 'localizations')
    by_name = {row['name']: row for row in after}
    assert len(vendor) == 20 and len(before) == 20 + len(existing)
    assert by_name.keys() == {row['name'] for row in before} | {identity['filename']}
    names = names_from_str((installed / 'localizations.str').read_bytes())
    assert list(names.values()) == list(by_name) and list(names) == sorted(names)
    assert [int.from_bytes(bytes.fromhex(r['hashLE']), 'little') for r in after] == list(names)
    with (base / 'localizations.dat').open('rb') as a, (installed / 'localizations.dat').open('rb') as b, (
            source / 'localizations.dat').open('rb') as s:
        stock = {r['name']: r for r in vendor}
        protected = {}
        for row in before:
            name = row['name']
            old = read_payload(a, row)
            new = read_payload(b, by_name[name])
            assert row['hashLE'] == by_name[name]['hashLE']
            assert row['compressionFlag'] == by_name[name]['compressionFlag']
            if name in expected:
                assert new == expected[name]
                if name == 'english.lang':
                    assert new[8:len(old)] == old[8:]
                    original = read_payload(s, stock[name])
                    assert old[8:len(original)] == original[8:]
            else:
                assert old == new
                if name in stock:
                    assert read_payload(s, stock[name]) == old
                protected[name] = sha(new)
        raw = read_payload(b, by_name[identity['filename']])
        assert sha(raw) == pack_sha
        pack = parse_pack(raw)
        assert (pack['name'], pack['guid'], pack['nativeName']) == (
            identity['name'], identity['guidHex'], identity['nativeName'])
        assert pack['lang'] == add_autonyms(target, [*existing, identity])
        assert pack['lang'][8:len(target)] == target[8:]
    assert 'farsi.lang' in protected
    return protected


def verify_common(base, installed, expected, stock_size):
    prior = {r['name']: r for r in archive_records(base, 'common')}
    after = {r['name']: r for r in archive_records(installed, 'common')}
    names = names_from_str((installed / 'common.str').read_bytes())
    assert list(names) == sorted(names) and list(names.values()) == list(after)
    assert after.keys() == prior.keys() | expected.keys()
    with (base / 'common.dat').open('rb') as a, (installed / 'common.dat').open('rb') as b:
        for name, old in prior.items():
            row = after[name]
            assert (old['hashLE'], old['compressionFlag']) == (row['hashLE'], row['compressionFlag'])
            if name in expected:
                continue
            assert (old['compressedBytes'], old['uncompressedBytes']) == (row['compressedBytes'], row['uncompressedBytes'])
            if old['offset'] >= stock_size:
                a.seek(old['offset'])
                b.seek(row['offset'])
                assert a.read(old['compressedBytes']) == b.read(row['compressedBytes']), name
            else:
                assert row['offset'] == old['offset'], name
        for name, value in expected.items():
            assert read_payload(b, after[name]) == value, name
    return len(prior) - len(prior.keys() & expected.keys())


def run(output, use_predecessor_staging_copy=False, final=False):
    states = json.loads(CHECKPOINT.read_bytes())['locales']
    fa, ro = (states[code] for code in ('fa', 'ro'))
    packaging = fa['package']
    closure_ref = fa['editorial']['dependencyClosure']['manifest']
    closure = json.loads(pin(closure_ref))
    target_ref = fa['editorial']['correctionApplication']['correctedLang']
    assert target_ref == closure['correctedLang']
    native_ref = fa['editorial']['correctionApplication']['nativeText']
    assert native_ref == closure['nativeText']
    fonts_ref, bridge_ref = (packaging[key] for key in ('fontCoverage', 'bridgeVerification'))
    acceptance_ref = None
    if final:
        acceptance_ref = fa['editorial'].get('independentAcceptance')
        if acceptance_ref is None:
            raise ValueError('Final Persian ZIP requires independent editorial acceptance.')
        verify_acceptance(acceptance_ref, closure_ref, target_ref, native_ref)
    fonts, bridge = (json.loads(pin(bound)) for bound in (fonts_ref, bridge_ref))
    assert (fonts['target'], fonts['native']) == (target_ref, native_ref)
    assert all(not group['missing'] for asset in [*fonts['assets'].values(), fonts['picker']]
               for group in asset['coverage'].values())
    assert ro['finalPackage']['package'] == packaging['sourcePackage'] == bridge['deliveredRomanianPackage']
    assert ro['finalPackage']['installationReadBack'] == fonts['sourceInstall']
    identity = fonts['runtimeIdentity']
    assert all(identity[k] == value for k, value in fa['runtimeIdentity'].items())
    previous = locale_configs(states)
    assert len(previous) == 12 and len({check_locale(item) for item in [*previous, identity]}) == 13
    prior_names = [item['name'] for item in previous]
    assert identity['name'] not in prior_names

    predecessor_ref = ro['finalPackage']['package']
    predecessor_path = ROOT / predecessor_ref['path']
    assert file_sha(predecessor_path) == predecessor_ref['sha256']
    ro_build = json.loads(pin(ro['finalPackage']['build']))
    ro_install = json.loads(pin(ro['finalPackage']['installationReadBack']))
    assert ro_install['package'] == predecessor_ref and ro_install['readBack'] == 'passed'
    source = (ROOT / ro_build['sourceApp']).resolve(strict=True)
    base = (ROOT / ro_install['app']).resolve(strict=True)
    if use_predecessor_staging_copy:
        base = (predecessor_path.parent / 'Frostpunk.app').resolve(strict=True)
    assert source != base and all(app.is_relative_to(ROOT / 'dist') for app in (source, base))
    with ZipFile(predecessor_path) as zipfile:
        raw = zipfile.read('manifest.json')
        assert sha(raw) == ro['finalPackage']['packageManifestSha256'] and zipfile.testzip() is None
        predecessor = json.loads(raw)
        licenses = {name: zipfile.read(name) for name in predecessor['fontLicenses']}
    assert predecessor['runtimeName'] == 'RomanianVN' and predecessor['builtInSlotsReplaced'] == 0
    assert [r['runtimeName'] for r in predecessor['customLocales']] == prior_names
    assert {name: sha(raw) for name, raw in licenses.items()} == predecessor['fontLicenses']
    for app, expected in [(source, 'original'), (base, 'installed')]:
        require_closed(app)
        verify_signature(app)
        assert state(app, predecessor) == expected

    descriptor = json.loads((base / DESC).read_bytes())
    assert list(descriptor['languages']) == prior_names
    assert all(descriptor['languages'][item['name']]['guidHex'] == item['guidHex'] for item in previous)
    original, engine = ((base / name).read_bytes() for name in (RUNTIME_ORIGINAL, RUNTIME_ENGINE))
    assert sha(original) == predecessor['originalExecutableSha256']
    assert sha(engine) == predecessor['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    entitlement = subprocess.check_output(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(base / RUNTIME_ENGINE)])
    assert plistlib.loads(entitlement) == {}
    native_receipt = json.loads(pin(native_ref))
    native = json.loads(pin(native_receipt['authored']))
    new_descriptor, native_check = adapt_descriptor(original, deepcopy(descriptor), native, identity, prior_names)
    assert native_check == native_receipt['verification']
    updated = json.loads(new_descriptor)
    updated['languages'][identity['name']]['nativeRTLProbe'] = True
    assert all(updated['languages'][k] == v for k, v in descriptor['languages'].items())
    descriptor_bytes = encode(updated)

    stock_resources, base_resources = source / RESOURCE, base / RESOURCE
    stock_english, = archive_values(stock_resources, 'localizations', ['english.lang']).values()
    old_english, = archive_values(base_resources, 'localizations', ['english.lang']).values()
    fallback = parse_lang(old_english)[23475:]
    assert [r['key'] for r in fallback] == [PICKER_PREFIX + name for name in prior_names]
    prior_labels = [dict(item, nativeName=row['value']) for item, row in zip(previous, fallback)]
    target = pin(target_ref)
    assert validate_target(parse_lang(stock_english), parse_lang(target))
    fallback_label = fonts['picker']['fallbackAutonym']
    archive, pack_sha, expected_preserved = adapt_archive(
        base_resources, stock_english, target, prior_labels, identity, fallback_autonym=fallback_label)
    archive, registry = register_fonts(archive, list(dict.fromkeys(identity['fontFaceOverrides'].values())),
                                       expected_preserved.pop('fonts.config'))
    stock_local = (stock_resources / 'localizations.dat').stat().st_size
    local_names = names_from_str(archive['localizations.str'])
    archive['localizations.idx'], local_tail = compact_suffix(
        archive['localizations.idx'], local_names, stock_local, len(archive['localizations.dat']), b'',
        io.BytesIO(archive['localizations.dat']))
    expected_local = {'english.lang': add_autonyms(old_english, [dict(identity, nativeName=fallback_label)]),
                      'fonts.config': registry}

    project_source = pin(fonts['sourceProject'])
    before_project, = archive_values(base_resources, 'common', ['project.configbin']).values()
    assert before_project == custom_project_config(project_source, previous)
    project = custom_project_config(project_source, [*previous, identity])
    assets = {name: pin(item['asset']) for name, item in fonts['assets'].items()}
    picker = pin(fonts['picker']['asset'])
    _, idx, names, pending = common_updates(base_resources, project, assets)
    common_names = names_from_str(names)
    idx = bytearray(idx)
    picker_record = list(common_names.values()).index(PICKER)
    packed_picker = engine_gzip(picker)
    common_base_size = (base_resources / 'common.dat').stat().st_size
    stock_common = (stock_resources / 'common.dat').stat().st_size
    struct.pack_into('<QQQ', idx, 11 + picker_record * RECORD.size + 4,
                     len(packed_picker), len(picker), common_base_size + len(pending))
    with (base_resources / 'common.dat').open('rb') as handle:
        idx, common_tail = compact_suffix(
            idx, common_names, stock_common, common_base_size, pending + packed_picker, handle)
    expected_common = {'project.configbin': project, PICKER: picker, **assets}
    for item in [fonts['fontLicense'], *(r['license'] for r in fonts['supplementary'])]:
        path = 'licenses/' + Path(item['path']).name
        raw = pin(item)
        assert licenses.setdefault(path, raw) == raw

    manifest = deepcopy(predecessor)
    prior_editorial = {k: manifest.pop(k) for k in (
        'editorialAcceptance', 'editorialCandidate', 'nativeDraft', 'fontCoverage', 'independentReviewInput')}
    manifest.update(
        runtimeName=identity['name'], displayName=identity['nativeName'],
        packageStatus='editorial-accepted' if final else 'editorial-review-candidate',
        editorialCandidate=target_ref, nativeDraft=native_receipt['authored'],
        fontCoverage=fonts_ref, independentReviewInput=closure_ref, persianRendererEvidence=bridge_ref,
        predecessorRomanianVN={'package': predecessor_ref, **prior_editorial},
        fontLicenses={name: sha(data) for name, data in licenses.items()},
    )
    manifest['customLocales'].append({
        'runtimeName': identity['name'], 'displayName': identity['nativeName'], 'guidHex': identity['guidHex'],
    })
    if acceptance_ref is not None:
        manifest['editorialAcceptance'] = acceptance_ref
    merged_bridge = pin(bridge['bridge'])
    replacements = {RESOURCE + '/' + name: value for name, value in archive.items() if name.endswith(('.idx', '.str'))}
    replacements.update({RESOURCE + '/common.idx': idx, RESOURCE + '/common.str': names,
                         DESC: descriptor_bytes, BRIDGE: merged_bridge})
    assert replacements.keys() <= manifest['files'].keys()
    output.mkdir()
    app = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    for path, data in replacements.items():
        (app / path).write_bytes(data)
    replace_tail(app / COMMON_DATA, stock_common, common_tail)
    replace_tail(app / (RESOURCE + '/localizations.dat'), stock_local, local_tail)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    for name in (*replacements, COMMON_DATA, RESOURCE + '/localizations.dat',
                 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][name]['target'] = file_sha(app / name)
    def verify_installed(clone):
        verify_signature(clone)
        assert state(clone, manifest) == 'installed'
        assert all((clone / path).read_bytes() == data for path, data in replacements.items())
        assert file_sha(clone / RUNTIME_ORIGINAL) == sha(original)
        assert file_sha(clone / RUNTIME_ENGINE) == sha(engine)
        resources = clone / RESOURCE
        preserved = verify_localizations(stock_resources, base_resources, resources, expected_local,
                                         prior_labels, identity, target, pack_sha)
        assert preserved == expected_preserved
        verify_common(base_resources, resources, expected_common, stock_common)

    verify_installed(app)
    payload = verified_payload(source, app, manifest)
    manifest['payloadHashes'] = {name: sha(data) for name, data in payload.items()}
    name = 'frostpunk-fa-vn-1.6.1.zip' if final else 'frostpunk-fa-vn-1.6.1-review.zip'
    package = output / name
    checksum = package.with_suffix('.zip.sha256')
    manifest_sha = write_zip(package, payload, manifest, licenses)
    del payload
    assert package.stat().st_size <= 200_000_000, 'Package exceeds the VN installer size ceiling'
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')
    subprocess.run(['/usr/bin/shasum', '-a', '256', '--check', checksum.name], cwd=output, check=True)
    installation = install_check(package, source, output, manifest, verify_installed)
    assert state(source, predecessor) == 'original' and state(base, predecessor) == 'installed'
    report = {
        'siteLocale': 'fa', 'status': 'Exact ZIP installed and read back in an isolated clone.',
        'target': target_ref, 'nativeText': native_ref, 'closure': closure_ref,
        'bridge': bridge_ref, 'fonts': fonts_ref, 'sourcePackage': predecessor_ref,
        'sourceApp': str(source.relative_to(ROOT)), 'predecessorReferenceApp': str(base.relative_to(ROOT)),
        'installationReadBack': installation,
        'package': ref(package), 'checksum': ref(checksum), 'packageManifestSha256': manifest_sha,
        'packageBytes': package.stat().st_size, 'languagePackSha256': pack_sha,
        'priorCustomPacksPreserved': len(previous), 'builtInSlotsReplaced': 0,
        'preservedLocalizationPayloads': expected_preserved, 'nativeReadBack': native_check,
        'signingDerivative': signer, 'builder': ref(Path(__file__).resolve()),
        'sizeReduction': {
            'commonDeadOverlayBytesRemoved': common_base_size + len(pending) + len(packed_picker)
                                             - stock_common - len(common_tail),
            'localizationDeadOverlayBytesRemoved': len(archive['localizations.dat']) - stock_local - len(local_tail),
        },
        'runtime': 'not-run', 'independentEditorialReview': 'accepted' if final else 'pending acceptance',
    }
    if acceptance_ref is not None:
        report['editorialAcceptance'] = acceptance_ref
    (output / 'build.json').write_bytes(encode(report))
    print(package)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use the package builder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--final', action='store_true', help='Require verified clean independent acceptance.')
    parser.add_argument('--use-predecessor-staging-copy', action='store_true',
                        help='Use the sealed Romanian staging bundle when the installed reference is in use.')
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist/.')
    run(output, args.use_predecessor_staging_copy, args.final)
