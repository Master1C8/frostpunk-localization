#!/usr/bin/env python3
"""Preflight Romanian bindings against the last delivered cumulative package."""
import argparse
import io
from pathlib import Path
import plistlib
import struct
import subprocess
from zipfile import ZipFile

from build_ar_probe import NATIVE_BRIDGE
from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import DESCRIPTOR, RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_vi_probe import common_updates
from build_zh_tw_probe import adapt_archive, pinned
from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_assets import RECORD, archive_records, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from verify_id_corpus_fonts import PICKER_FONT, PICKER_PREFIX, measure


def extend_registry(raw, faces):
    assert raw.endswith(b'\0')
    count, = struct.unpack_from('<I', raw)
    names = raw[4:-1].split(b'\0')
    assert len(names) == count and names == sorted(set(names))
    added = {b'\1' + face.lower().encode('ascii') for face in faces}
    assert added and not added.intersection(names)
    target = sorted(set(names) | added)
    return struct.pack('<I', len(target)) + b'\0'.join(target) + b'\0'


def verify_common_overlay(resources, source_project, prior_project, project, fonts, autonym, overlay):
    old, index, strings, tail = overlay
    prior = {row['name']: row for row in old}
    expected = {'project.configbin': project, **fonts}
    names = names_from_str(strings)
    entries = list(RECORD.iter_unpack(index[11:]))
    assert [entry[0] for entry in entries] == list(names) == sorted(names)
    assert set(names.values()) == prior.keys() | fonts.keys()
    source_size = (resources / 'common.dat').stat().st_size
    with io.BytesIO(tail) as stream:
        for identity, compressed, uncompressed, offset, flag in entries:
            name = names[identity]
            if name in expected:
                assert offset >= source_size and flag == 1
                row = {'offset': offset - source_size, 'compressedBytes': compressed,
                       'uncompressedBytes': uncompressed, 'compressionFlag': flag}
                assert read_payload(stream, row) == expected[name]
            else:
                assert (compressed, uncompressed, offset, flag) == tuple(
                    prior[name][key] for key in ('compressedBytes', 'uncompressedBytes', 'offset', 'compressionFlag'))
    with (resources / 'common.dat').open('rb') as stream:
        assert read_payload(stream, prior['project.configbin']) == prior_project
        picker = measure(read_payload(stream, prior[PICKER_FONT]), {'autonym': set(autonym)})
    assert not picker['coverage']['autonym']['missing']
    return {'sourceProjectSha256': sha(source_project), 'priorProjectSha256': sha(prior_project),
            'targetProjectSha256': sha(project), 'idxSha256': sha(index), 'strSha256': sha(strings),
            'oldDataSize': source_size, 'dataSuffixSha256': sha(tail), 'picker': picker,
            'priorResourceEntriesPreserved': len(prior) - 1}


def prepare(baseline, predecessor, *, corrected=None):
    checkpoint = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']
    state_ro = checkpoint['ro']
    preflight_ref = state_ro['semanticAuditBaseline']
    assert ROOT / preflight_ref['path'] == baseline / 'manifest.json'
    audit = load(pinned(preflight_ref))
    if corrected is None:
        configuration = state_ro['translationConfig']
        target_ref = audit['target']
    else:
        assert corrected['baseline'] == preflight_ref and corrected['native'] == audit['native']
        configuration = corrected['configuration']
        target_ref = corrected['target']
    config = load(pinned(configuration))
    assets = {Path(item['path']).name: item for item in config['source']['inputs']}
    identity = config['runtimeIdentity']
    assert state_ro['runtimeIdentity'] == identity
    assert (identity['name'], identity['isoCode'], identity['nativeName']) == ('RomanianVN', 'ro', 'Română (VN)')

    prior_locale = checkpoint[predecessor]
    prior_package = prior_locale['finalPackage']
    zip_ref = prior_package['package'] if predecessor == 'nl' else prior_package['zip']
    install_ref = prior_package['installationReadBack']
    install = load(pinned(install_ref))
    assert install['package'] == zip_ref and install['readBack'] == 'passed'
    app = ROOT / install['app']
    assert app.resolve(strict=True).is_relative_to(ROOT / 'dist')
    require_closed(app)
    verify_signature(app)
    zip_path = ROOT / zip_ref['path']
    assert file_sha(zip_path) == zip_ref['sha256']
    with ZipFile(zip_path) as archive:
        manifest_raw = archive.read('manifest.json')
        assert sha(manifest_raw) == prior_package['packageManifestSha256']
        assert archive.testzip() is None
        descriptor_raw = archive.read('payload/locales.json')
    manifest = load(manifest_raw)
    assert manifest['builtInSlotsReplaced'] == 0 and manifest['runtimeName'] == prior_locale['runtimeIdentity']['name']
    assert (app / DESCRIPTOR).read_bytes() == descriptor_raw and state(app, manifest) == 'installed'
    original, engine = ((app / path).read_bytes() for path in (RUNTIME_ORIGINAL, RUNTIME_ENGINE))
    assert sha(original) == manifest['originalExecutableSha256'] and sha(engine) == manifest['runtimeSha256']
    signatures = verify_signer_changes(original, engine)
    entitlements = subprocess.run(
        ['/usr/bin/codesign', '-d', '--entitlements', ':-', str(app / RUNTIME_ENGINE)],
        check=True, capture_output=True).stdout
    assert plistlib.loads(entitlements) == {}
    bridge_hash = file_sha(app / NATIVE_BRIDGE)
    assert bridge_hash == manifest['files'][NATIVE_BRIDGE]['target']

    directory = ROOT / 'localization/locales'
    thai = load((directory / 'th/config.json').read_bytes())
    previous = [*thai['probe']['previousLocales'], thai['runtimeIdentity']]
    for name in ('vi/probe-config', 'id/probe-config', 'uk/probe-config', 'ar/translation'):
        previous.append(load((directory / (name + '.json')).read_bytes())['runtimeIdentity'])
    previous.extend(checkpoint[locale]['runtimeIdentity'] for locale in ('cs', 'hu'))
    if predecessor == 'nl':
        previous.append(prior_locale['runtimeIdentity'])
    prior_names = [entry['name'] for entry in previous]
    old_descriptor = load(descriptor_raw)['languages']
    assert list(old_descriptor) == prior_names
    assert prior_names == [entry['runtimeName'] for entry in manifest['customLocales']]
    native = load(pinned(audit['native']['authored']))
    new_descriptor, native_check = adapt_descriptor(original, load(descriptor_raw), native, identity, prior_names)
    assert native_check == load(pinned(audit['native']['staticVerification']))['fixedSlotCheck']
    assert all(load(new_descriptor)['languages'][name] == entry for name, entry in old_descriptor.items())

    english = pinned(audit['source'])
    target = pinned(target_ref)
    resources = app / 'Contents/Resources'
    records = {row['name']: row for row in archive_records(resources, 'localizations')}
    with (resources / 'localizations.dat').open('rb') as stream:
        fallback = parse_lang(read_payload(stream, records['english.lang']))[23475:]
    assert [entry['key'] for entry in fallback] == [PICKER_PREFIX + name for name in prior_names]
    fallback_locales = [dict(entry, nativeName=row['value']) for entry, row in zip(previous, fallback)]
    archive, pack_sha, preserved = adapt_archive(resources, english, target, fallback_locales, identity)
    assert len(preserved) == 19 + len(previous)
    previous_fonts = pinned(assets['project.configbin'])
    target_config = custom_project_config(previous_fonts, [*previous, identity])
    faces = set(identity['fontFaceOverrides'].values())
    fonts = {}
    for face in sorted(faces):
        asset = face.lower() + '.binfont'
        data = (baseline / asset).read_bytes()
        assert sha(data) == audit['outputs'][asset]['sha256']
        fonts['fonts/' + asset] = data
    overlay = common_updates(resources, target_config, fonts)
    common = verify_common_overlay(resources, previous_fonts, custom_project_config(previous_fonts, previous),
                                   target_config, fonts, identity['nativeName'], overlay)

    font_index = next(row for row in records_from_bytes(archive, 'localizations')
                      if row['name'] == 'fonts.config')
    raw = read_payload(io.BytesIO(archive['localizations.dat']), font_index)
    assert sha(raw) == preserved.pop('fonts.config')
    registry = extend_registry(raw, faces)
    archive = append_overrides(archive, 'localizations', {'fonts.config': registry})
    after = records_from_bytes(archive, 'localizations')
    assert [row['identity'] for row in after] == sorted(row['identity'] for row in after)
    with io.BytesIO(archive['localizations.dat']) as stream:
        for row in after:
            name = row['name']
            data = read_payload(stream, row)
            if name == 'fonts.config':
                assert data == registry
            elif name == identity['filename']:
                assert sha(data) == pack_sha
            elif name != 'english.lang':
                assert sha(data) == preserved[name]
    report = {
        'locale': 'ro', 'status': 'Passed in-memory archive, descriptor, and font binding preflight',
        'target': target_ref, 'preflight': preflight_ref, 'runtimeIdentity': identity,
        'sourcePackage': zip_ref, 'sourceInstallReadBack': install_ref,
        'descriptorSha256': sha(new_descriptor), 'native': native_check, 'signingDerivative': signatures,
        'existingBridgeSha256': bridge_hash, 'previousCustomPacksPreserved': len(previous),
        'priorDescriptorsPreserved': len(old_descriptor), 'preservedArchivePayloads': preserved,
        'englishOriginalBodiesPreserved': 23475, 'languagePackSha256': pack_sha,
        'archiveHashes': {name: sha(data) for name, data in archive.items()},
        'fontRegistrySha256': sha(registry), 'fontAssets': {name: sha(raw) for name, raw in fonts.items()},
        'commonOverlay': common, 'builtInSlotsReplaced': 0,
        'scope': 'Draft preflight. App, installer ZIP and runtime unchanged.',
    }
    if corrected is None:
        return report
    old_common, common_index, common_strings, tail = overlay
    return report, {
        'baseApp': app, 'predecessor': manifest, 'oldCommon': old_common,
        'commonTail': tail, 'fonts': fonts, 'project': target_config,
        'replacements': {
            **{'Contents/Resources/' + name: content for name, content in archive.items()},
            'Contents/Resources/common.idx': common_index,
            'Contents/Resources/common.str': common_strings,
            DESCRIPTOR: new_descriptor,
        },
    }


def main():
    if not __debug__:
        raise RuntimeError('Package preflight requires enabled validation assertions')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--baseline', type=Path, required=True)
    cli.add_argument('--predecessor', choices=('hu', 'nl'), required=True)
    cli.add_argument('--output', type=Path, required=True)
    config = cli.parse_args()
    output = config.output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and not output.exists()
    result = prepare(config.baseline.resolve(strict=True), config.predecessor)
    with output.open('xb') as out:
        out.write(encode(result))
    print(f"Verified Romanian bindings and preserved {result['previousCustomPacksPreserved']} prior custom locales.")


if __name__ == '__main__':
    main()
