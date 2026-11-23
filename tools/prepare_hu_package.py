#!/usr/bin/env python3
"""Verify Hungarian release bindings in memory against the pinned Czech install."""
import argparse
from pathlib import Path
import plistlib
import subprocess
from zipfile import ZipFile

from build_ar_probe import NATIVE_BRIDGE
from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_id_vn_package import DESC, RESOURCE
from build_uk_vn_package import ref
from build_vi_probe import common_updates
from build_zh_tw_probe import adapt_archive
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import check_locale, custom_project_config
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from verify_cs_semantic_adjudication import pinned
from verify_hu_corpus_fonts import verify as verify_fonts
from verify_id_corpus_fonts import PICKER_FONT, PICKER_PREFIX

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def prepare(locales):
    hu, cs = locales['hu'], locales['cs']
    draft, base = hu['draft'], hu['basePackage']
    zip_ref = base['zip']
    cs_package = cs['finalPackage']
    assert zip_ref == cs_package['zip'] and base['installedReference'] == cs_package['installationReadBack']
    install = load(pinned(base['installedReference']))
    build = load(pinned(cs_package['build']))
    assert install['package'] == build['package'] == zip_ref and install['readBack'] == 'passed'
    base_app = (ROOT / install['app']).resolve(strict=True)
    source = (ROOT / build['sourceApp']).resolve(strict=True)
    assert source != base_app
    zip_path = ROOT / zip_ref['path']
    assert file_sha(zip_path) == zip_ref['sha256']
    with ZipFile(zip_path) as package:
        manifest_raw = package.read('manifest.json')
        assert sha(manifest_raw) == cs_package['packageManifestSha256'] and package.testzip() is None
        manifest = load(manifest_raw)
        descriptor_raw = package.read('payload/locales.json')
        licenses = {name: package.read(name) for name in manifest['fontLicenses']}
    assert {name: sha(data) for name, data in licenses.items()} == manifest['fontLicenses']
    assert (base_app / DESC).read_bytes() == descriptor_raw
    for app, expected in ((base_app, 'installed'), (source, 'original')):
        require_closed(app)
        verify_signature(app)
        assert state(app, manifest) == expected

    assert manifest['runtimeName'] == 'CzechVN' and manifest['builtInSlotsReplaced'] == 0
    previous_names = base['existingCustomLocales']
    assert len(previous_names) == 9
    assert [item['runtimeName'] for item in manifest['customLocales']] == previous_names
    prior_descriptors = load(descriptor_raw)['languages']
    assert list(prior_descriptors) == previous_names and prior_descriptors['ArabicVN']['nativeRTLProbe'] is True
    directory = ROOT / 'localization/locales'
    thai = load((directory / 'th/config.json').read_bytes())
    previous = [*thai['probe']['previousLocales'], thai['runtimeIdentity']]
    for name in ('vi/probe-config', 'id/probe-config', 'uk/probe-config', 'ar/translation'):
        previous.append(load((directory / (name + '.json')).read_bytes())['runtimeIdentity'])
    previous.append(cs['runtimeIdentity'])
    assert [item['name'] for item in previous] == previous_names

    identity = hu['runtimeIdentity']
    assert identity == load(pinned(hu['configuration']))['runtimeIdentity']
    assert (identity['name'], identity['nativeName'], check_locale(identity).hex()) == (
        hu['runtimeLanguageId'], hu['autonym'], hu['runtimeGuidHex'])
    assert identity['name'] not in previous_names

    assets = {Path(item['path']).name: item for item in hu['sourceBinding']['inputs']}
    english = pinned(assets['english.lang'])
    compiled = pinned(draft['compiledLang'])
    original_rows = parse_lang(english)
    target_rows = parse_lang(compiled)
    assert len(original_rows) == len(target_rows) == 23475
    validate_target(original_rows, target_rows)
    native = load(pinned(draft['nativeAuthored']))
    native_static = load(pinned(draft['nativeVerification']))
    original, engine = ((base_app / path).read_bytes() for path in (RUNTIME_ORIGINAL, RUNTIME_ENGINE))
    assert sha(original) == native['sourceSha256'] == manifest['originalExecutableSha256']
    assert sha(engine) == manifest['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    entitlements = subprocess.run(
        ['/usr/bin/codesign', '-d', '--entitlements', ':-', str(base_app / RUNTIME_ENGINE)],
        check=True, capture_output=True).stdout
    assert plistlib.loads(entitlements) == {}
    new_descriptor, native_readback = adapt_descriptor(
        original, load(descriptor_raw), native, identity, previous_names)
    assert native_readback['targetSha256'] == native_static['targetSha256']
    assert sha(new_descriptor) == native_static['descriptorSha256']
    new_descriptors = load(new_descriptor)['languages']
    assert all(new_descriptors[name] == value for name, value in prior_descriptors.items())
    assert not new_descriptors[identity['name']].get('nativeRTLProbe')
    bridge_sha = file_sha(base_app / NATIVE_BRIDGE)
    probe = load(pinned({key: hu['probe']['fixture'][key] for key in ('path', 'sha256')}))
    assert bridge_sha == manifest['files'][NATIVE_BRIDGE]['target'] == probe['bridge']['sha256']

    resources = base_app / RESOURCE
    lang_records = {r['name']: r for r in archive_records(resources, 'localizations')}
    with (resources / 'localizations.dat').open('rb') as stream:
        fallback = parse_lang(read_payload(stream, lang_records['english.lang']))[len(original_rows):]
    assert [row['key'] for row in fallback] == [PICKER_PREFIX + name for name in previous_names]
    fallback_locales = [dict(entry, nativeName=row['value']) for entry, row in zip(previous, fallback)]
    archive, pack_sha, preserved = adapt_archive(resources, english, compiled, fallback_locales, identity)
    assert len(preserved) == 28 and sum(name.endswith('.lngp') for name in preserved) == 9

    project_source = pinned(assets['project.configbin'])
    project = custom_project_config(project_source, [*previous, identity])
    old_common, index, strings, tail = common_updates(resources, project, {})
    start = (resources / 'common.dat').stat().st_size
    assert strings == (resources / 'common.str').read_bytes()
    by_name = {r['name']: r for r in old_common}
    wanted_fonts = {name: entry['sha256'] for name, entry in hu['probe']['assets'].items()}
    with (resources / 'common.dat').open('rb') as stream:
        assert read_payload(stream, by_name['project.configbin']) == custom_project_config(project_source, previous)
        assert {name: sha(read_payload(stream, by_name[name])) for name in wanted_fonts} == wanted_fonts
    coverage_ref = hu['fontCorpusCoverage']['receipt']
    coverage_raw = pinned(coverage_ref)
    assert coverage_raw == encode(verify_fonts(locales))
    coverage = load(coverage_raw)
    assert coverage['projectConfigSha256'] == sha(project)
    replacements = {RESOURCE + '/' + key: value for key, value in archive.items()}
    replacements.update({DESC: new_descriptor, RESOURCE + '/common.idx': index})
    assert replacements.keys() <= manifest['files'].keys()
    return {
        'source': source, 'base': base_app, 'predecessor': manifest, 'licenses': licenses,
        'oldCommon': old_common, 'project': project, 'start': start, 'tail': tail,
        'replacements': replacements, 'pickerSha256': wanted_fonts[PICKER_FONT],
        'plan': {
            'schemaVersion': 1, 'locale': 'hu', 'target': draft['compiledLang'], 'native': draft['nativeAuthored'],
            'fontCoverage': coverage_ref, 'sourceApp': str(source.relative_to(ROOT)), 'czechPackage': zip_ref,
            'czechBuild': cs_package['build'], 'sourceCommitForCzechPackage': base['verifiedAtCommit'],
            'bridgeSha256': bridge_sha, 'allPriorDescriptorsExact': len(prior_descriptors),
            'arabicDescriptorExact': True, 'runtimeIdentity': identity, 'languagePackSha256': pack_sha,
            'commonSuffixOffset': start, 'commonSuffixSha256': sha(tail), 'projectConfigSha256': sha(project),
            'bitmapPayloads': wanted_fonts, 'replacements': {name: sha(data) for name, data in replacements.items()},
            'nativeReadBack': native_readback, 'originalExecutableSha256': sha(original),
            'signingDerivativeSha256': sha(engine), 'signerProof': signer,
            'originalEnglishBodiesExact': len(original_rows), 'previousCustomPacksByteExact': len(previous),
            'preservedLocalizationPayloads': preserved, 'fontLicenses': manifest['fontLicenses'],
            'boundary': 'In-memory binding check. ZIP assembly requires independent editorial acceptance.',
        },
    }


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output.resolve()
    assert (ROOT / 'dist') in output.parents and output.parent.is_dir() and not output.exists()
    result = prepare(load(CHECKPOINT.read_bytes())['locales'])
    with output.open('xb') as stream:
        stream.write(encode(result['plan']))
    print(ref(output))


if __name__ == '__main__':
    main()
