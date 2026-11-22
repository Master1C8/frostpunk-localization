#!/usr/bin/env python3
"""Verify the Czech add-on bindings against the pinned Arabic package."""
import argparse
from pathlib import Path
import plistlib
import subprocess
from zipfile import ZipFile

from build_ar_probe import NATIVE_BRIDGE
from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_id_vn_package import DESC, RESOURCE
from build_uk_vn_package import common_overlay, ref
from build_zh_tw_probe import adapt_archive
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_cs_picker_font import ANCHORS, replace_placeholder_tiles
from frostpunk_custom_locales import check_locale, custom_project_config
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from verify_cs_semantic_adjudication import pinned
from verify_id_corpus_fonts import PICKER_FONT, PICKER_PREFIX

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
PICKER_LICENSE_SHA256 = 'cee9892f9f0cc8fe882c9e9537ee6a89621d86ee7ceaf70b02e2b2b1c25c061a'


def records(resources, family):
    return {r['name']: r for r in archive_records(resources, family)}


def prepare(checkpoint):
    locale = checkpoint['locales']['cs']
    draft = locale['draft']
    base_reference = locale['packagePreflight']
    zip_ref = base_reference['zip']
    assert file_sha(ROOT / zip_ref['path']) == zip_ref['sha256']
    build_path = (ROOT / zip_ref['path']).with_name('build.json')
    predecessor_build_ref = ref(build_path)
    predecessor_build = load(pinned(predecessor_build_ref))
    assert predecessor_build['package'] == zip_ref
    assert predecessor_build['installationReadBack'] == base_reference['installationReadBack']
    install = load(pinned(base_reference['installationReadBack']))
    assert install['package'] == zip_ref and install['readBack'] == 'passed'
    base = (ROOT / install['app']).resolve(strict=True)
    source = (ROOT / predecessor_build['sourceApp']).resolve(strict=True)
    assert base == (ROOT / base_reference['installedApp']).resolve(strict=True) and base != source
    with ZipFile(ROOT / zip_ref['path']) as package:
        manifest_bytes = package.read('manifest.json')
        assert sha(manifest_bytes) == base_reference['manifestSha256'] and package.testzip() is None
        manifest = load(manifest_bytes)
        original_descriptor = package.read('payload/locales.json')
        licenses = {name: package.read(name) for name in manifest['fontLicenses']}
    assert {k: sha(data) for k, data in licenses.items()} == manifest['fontLicenses']
    for app, expected in ((base, 'installed'), (source, 'original')):
        require_closed(app)
        verify_signature(app)
        assert state(app, manifest) == expected
    previous_descriptor = load(original_descriptor)
    assert (base / DESC).read_bytes() == original_descriptor
    assert manifest['runtimeName'] == 'ArabicVN' and manifest['builtInSlotsReplaced'] == 0
    assert 'ArabicVN' in previous_descriptor['languages'] and 'UkrainianVN' in previous_descriptor['languages']
    previous_names = base_reference['existingVnLocales']
    assert list(previous_descriptor['languages']) == previous_names and len(previous_names) == 8

    def read_config(name):
        return load((ROOT / f'localization/locales/{name}.json').read_bytes())

    thai = read_config('th/config')
    previous = [*thai['probe']['previousLocales'], thai['runtimeIdentity']]
    previous.extend(read_config(name)['runtimeIdentity'] for name in
                    ('vi/probe-config', 'id/probe-config', 'uk/probe-config', 'ar/translation'))
    assert [item['name'] for item in previous] == previous_names
    identity = locale['runtimeIdentity']
    assert identity == load(pinned(draft['config']))['runtimeIdentity']
    assert (identity['name'], identity['nativeName'], check_locale(identity).hex()) == (
        locale['runtimeLanguageId'], locale['autonym'], locale['runtimeGuidHex'])
    assert identity['name'] not in previous_names

    assets = {Path(item['path']).name: item for item in locale['sourceBinding']['inputs']}
    english = pinned(assets['english.lang'])
    compiled = pinned(draft['compiledLang'])
    en, cs = parse_lang(english), parse_lang(compiled)
    assert len(en) == len(cs) == 23475 and validate_target(en, cs)
    verification = load(pinned(draft['verification']))
    assert verification['wholeValueLocksChecked'] == 804
    assert verification['compiledLangSha256'] == draft['compiledLang']['sha256']
    native = load(pinned(draft['nativeAuthored']))
    native_static = load(pinned(draft['nativeVerification']))
    original, engine = ((base / path).read_bytes() for path in (RUNTIME_ORIGINAL, RUNTIME_ENGINE))
    assert sha(original) == native['sourceSha256'] == manifest['originalExecutableSha256']
    assert sha(engine) == manifest['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    entitlements = subprocess.run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(base / RUNTIME_ENGINE)],
                                  check=True, capture_output=True).stdout
    assert plistlib.loads(entitlements) == {}
    descriptor_raw, native_readback = adapt_descriptor(original, load(original_descriptor), native,
                                                       identity, previous_names)
    assert native_readback['targetSha256'] == native_static['targetSha256']
    descriptor = load(descriptor_raw)
    assert descriptor['languages']['ArabicVN'] == previous_descriptor['languages']['ArabicVN']
    assert descriptor['languages']['ArabicVN']['nativeRTLProbe'] is True
    assert not descriptor['languages'][identity['name']].get('nativeRTLProbe')
    bridge_sha = file_sha(base / NATIVE_BRIDGE)
    assert bridge_sha == manifest['files'][NATIVE_BRIDGE]['target']
    probe = load(pinned(locale['probe']['fixture']))
    assert probe['bridge']['sha256'] == bridge_sha

    base_resources = base / RESOURCE
    language_records = records(base_resources, 'localizations')
    with (base_resources / 'localizations.dat').open('rb') as stream:
        fallback = parse_lang(read_payload(stream, language_records['english.lang']))[len(en):]
    assert [r['key'] for r in fallback] == [PICKER_PREFIX + name for name in previous_names]
    assert not any(set(r['value']) & ANCHORS.keys() for r in (*fallback, *en) if r['key'].startswith(PICKER_PREFIX))
    fallback_locales = [dict(old, nativeName=r['value']) for old, r in zip(previous, fallback)]
    archive, pack_sha, preserved = adapt_archive(base_resources, english, compiled, fallback_locales, identity)
    assert len(preserved) == 27 and sum(name.endswith('.lngp') for name in preserved) == 8
    project_source = pinned(assets['project.configbin'])
    project = custom_project_config(project_source, [*previous, identity])
    assert sha(project) == locale['probe']['archiveReadBack']['projectSha256']
    base_common = records(base_resources, 'common')
    with (base_resources / 'common.dat').open('rb') as stream:
        old_picker = read_payload(stream, base_common[PICKER_FONT])
        assert read_payload(stream, base_common['project.configbin']) == custom_project_config(project_source, previous)
    repair_ref = locale['probe']['pickerRepair']['receipt']
    repair = load(pinned(repair_ref))
    supplement = ROOT / 'dist/th-font-upstream-20261117/NotoSans.ttf'
    assert file_sha(supplement) == repair['supplementSource']
    license_path = ROOT / repair['license']
    assert file_sha(license_path) == PICKER_LICENSE_SHA256
    license_name = 'licenses/' + license_path.name
    assert license_name not in licenses or licenses[license_name] == license_path.read_bytes()
    licenses[license_name] = license_path.read_bytes()
    picker = replace_placeholder_tiles(old_picker, supplement)
    assert sha(picker) == repair['atlasSha256']
    old, index, strings, start, tail = common_overlay(base_resources, project, {}, picker, sha(old_picker))
    assert strings == (base_resources / 'common.str').read_bytes()
    replacements = {RESOURCE + '/' + key: data for key, data in archive.items()}
    replacements.update({DESC: descriptor_raw, RESOURCE + '/common.idx': index})
    assert replacements.keys() <= manifest['files'].keys()
    return {
        'source': source, 'base': base, 'predecessor': manifest, 'licenses': licenses,
        'oldCommon': old, 'project': project, 'start': start, 'tail': tail, 'replacements': replacements,
        'pickerSha256': sha(picker), 'preserved': preserved, 'identity': identity,
        'plan': {
            'schemaVersion': 1, 'locale': 'cs', 'target': draft['compiledLang'], 'native': draft['nativeAuthored'],
            'sourceApp': str(source.relative_to(ROOT)), 'arabicPackage': zip_ref,
            'arabicBuild': predecessor_build_ref, 'sourceCommitForArabicPackage': base_reference['commit'],
            'arabicBridgeSha256': bridge_sha, 'arabicDescriptorExact': True,
            'runtimeIdentity': identity, 'languagePackSha256': pack_sha,
            'commonSuffixOffset': start, 'commonSuffixSha256': sha(tail),
            'projectConfigSha256': sha(project), 'pickerSha256': sha(picker), 'pickerRepair': repair_ref,
            'replacements': {name: sha(data) for name, data in replacements.items()},
            'nativeReadBack': native_readback, 'originalExecutableSha256': sha(original),
            'signingDerivativeSha256': sha(engine), 'signerProof': signer,
            'originalEnglishBodiesExact': len(en), 'previousCustomPacksByteExact': len(previous),
            'preservedLocalizationPayloads': preserved,
            'fontLicenses': {name: sha(data) for name, data in licenses.items()},
            'boundary': 'In-memory preflight; ZIP creation, installation and runtime remain gated.',
        },
    }


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and output.parent.is_dir() and not output.exists()
    result = prepare(load(CHECKPOINT.read_bytes()))
    with output.open('xb') as stream:
        stream.write(encode(result['plan']))
    print(output)


if __name__ == '__main__':
    main()
