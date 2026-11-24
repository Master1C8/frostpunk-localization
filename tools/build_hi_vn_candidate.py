#!/usr/bin/env python3
"""Build and verify a local Hindi installer for editorial review or delivery."""

import argparse
from copy import deepcopy
from pathlib import Path
import struct
import subprocess
from zipfile import ZipFile

from build_es419_draft import encode, load, sha
from build_es419_vn_package import verified_payload
from build_hi_corpus_fonts import VARIANT
from build_uk_vn_package import replace_tail, write_zip
from build_vi_vn_package import install_check
from frostpunk_assets import RECORD, archive_records, names_from_str, read_payload
from frostpunk_language_pack import parse_pack
from prepare_hi_package import ATLAS_NAME, BRIDGE, ENGINE, ORIGINAL, RESOURCE, predecessor_delivery, prepare, ref
from ru_vn_installer import require_closed, state, verify_signature
from verify_hi_independent_delta import verify as verify_delta
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


COMMON_DATA = f'{RESOURCE}/common.dat'


def installed_archive(app, stem):
    resources = app / RESOURCE
    records = archive_records(resources, stem)
    names = names_from_str((resources / f'{stem}.str').read_bytes())
    assert list(names) == sorted(names)
    assert list(names.values()) == [row['name'] for row in records]
    return resources, {row['name']: row for row in records}


def compact_archive(stock, app, stem):
    """Keep the pristine DAT prefix and copy each live appended payload exactly."""
    resources, records = installed_archive(app, stem)
    data = resources / f'{stem}.dat'
    index = resources / f'{stem}.idx'
    prefix = (stock / RESOURCE / data.name).stat().st_size
    original_size = data.stat().st_size
    offsets = bytearray(index.read_bytes())
    live = bytearray()
    with data.open('rb') as stream:
        for row in records.values():
            start, length = row['offset'], row['compressedBytes']
            if start < prefix:
                assert start + length <= prefix
                continue
            position = 11 + row['ordinal'] * RECORD.size + 20
            assert struct.unpack_from('<Q', offsets, position) == (start,)
            struct.pack_into('<Q', offsets, position, prefix + len(live))
            stream.seek(start)
            payload = stream.read(length)
            assert len(payload) == length
            live.extend(payload)
    replace_tail(data, prefix, live)
    index.write_bytes(offsets)
    _, current = installed_archive(app, stem)
    assert current.keys() == records.keys()
    for name, before in records.items():
        after = current[name]
        assert {k: v for k, v in before.items() if k != 'offset'} == {
            k: v for k, v in after.items() if k != 'offset'
        }
        if before['offset'] < prefix:
            assert after['offset'] == before['offset']
    with data.open('rb') as stream:
        stream.seek(prefix)
        assert stream.read() == live
    assert len(live) <= original_size - prefix
    return prefix, bytes(live), original_size - prefix - len(live)


def verify_resources(app, originals, assembly, replacements, tail):
    for relative, expected in replacements.items():
        assert (app / relative).read_bytes() == expected, relative
    resources, common = installed_archive(app, 'common')
    with (resources / 'common.dat').open('rb') as stream:
        stream.seek(assembly['commonTailStart'])
        assert stream.read() == tail
        for name, digest in {
            ATLAS_NAME: assembly['pickerSha256'],
            f'fonts/{VARIANT}.binfont': originals['atlasSha256'],
        }.items():
            assert sha(read_payload(stream, common[name])) == digest, name
    _, loc = installed_archive(app, 'localizations')
    with (resources / 'localizations.dat').open('rb') as stream:
        for name, digest in assembly['precedingLanguagePayloads'].items():
            actual = read_payload(stream, loc[name])
            if name == 'english.lang':
                assert actual[8:len(originals['english'])] == originals['english'][8:]
            else:
                assert sha(actual) == digest, name
        identity = assembly['identity']
        raw = read_payload(stream, loc[identity['filename']])
        assert sha(raw) == assembly['languagePackSha256']
        pack = parse_pack(raw)
        assert (pack['name'], pack['guid'], pack['nativeName']) == (
            identity['name'], identity['guidHex'], identity['nativeName'],
        )
        assert sha(read_payload(stream, loc['fonts.config'])) == assembly['fontRegistrySha256']
    for relative, expected in originals['retainedCode'].items():
        assert ref(app / relative)['sha256'] == expected, relative


def accepted_evidence(editorial, closure_ref, closure):
    independent = editorial['independent']
    acceptance_ref = independent.get('acceptedDeltaVerification')
    if acceptance_ref is None:
        raise ValueError('The final Hindi installer requires a verified clean correction delta.')
    accepted = load(read_pinned(acceptance_ref))
    if accepted['complete'] is not True or accepted['clean'] is not True:
        raise ValueError('The final Hindi installer requires a verified clean correction delta.')
    assert not accepted['findings'] and not accepted['unresolved'] and accepted['receipts']
    assert accepted['correctedLANG'] == closure['correctedLANG']
    assert accepted['nativeVerification'] == closure['nativeVerification']
    delta_ref = accepted['deltaManifest']
    delta = load(read_pinned(delta_ref))
    packets = load(read_pinned(delta['currentPackets']))
    assert packets['closureManifest'] == closure_ref
    assert accepted['authorization'] == independent['deltaAuthorization']
    directories = {(ROOT / receipt['path']).resolve(strict=True).parent for receipt in accepted['receipts']}
    assert len(directories) == 1
    receipt_directory = next(iter(directories))
    assert receipt_directory.is_relative_to(ROOT / 'dist')
    assert accepted == verify_delta(delta_ref, receipt_directory, accepted['authorization'])
    return acceptance_ref


def build(output, accepted=False, cycle=None):
    checkpoint = load(CHECKPOINT.read_bytes())
    hi = checkpoint['locales']['hi']
    editorial = hi['editorial']
    if cycle is None:
        target = editorial['correctionApplication']['correctedLANG']
        atlas_ref = editorial['correctedAtlas']['receipt']
        closure_ref = editorial['dependencyClosure']['manifest']
        rehearsal_ref = editorial['correctedPackageRehearsal']['receipt']
    else:
        correction = editorial['independent'][f'correctionCycle{cycle}']
        target = correction['logicalLANG']
        atlas_ref = correction['atlas']
        closure_ref = correction['closureManifest']
        rehearsal_ref = correction['readOnlyPackageRehearsal']
        assert read_pinned(closure_ref) == read_pinned(correction['closureRebuild'])
        assert read_pinned(atlas_ref) == read_pinned(correction['atlasRebuild'])
    atlas = load(read_pinned(atlas_ref))
    closure = load(read_pinned(closure_ref))
    if cycle is not None:
        assert closure['cycle'] == cycle
    assert target == atlas['lang'] == closure['correctedLANG']
    assert atlas['native']['sha256'] == hi['nativeTranslation']['sha256']
    acceptance = accepted_evidence(editorial, closure_ref, closure) if accepted else None
    predecessor, delivery = predecessor_delivery(checkpoint)
    assembly, replacements, tail = prepare(checkpoint, atlas_ref, delivery['installationReadBack'])
    assert assembly['baseRuntimeName'] == predecessor
    rehearsal = load(read_pinned(rehearsal_ref))
    assert assembly == rehearsal
    base_receipt = load(read_pinned(delivery['installationReadBack']))
    base_build = load(read_pinned(delivery['build']))
    base, source = ((ROOT / item).resolve(strict=True) for item in (base_receipt['app'], base_build['sourceApp']))
    assert base != source and all(p.name == 'Frostpunk.app' and p.is_relative_to(ROOT / 'dist')
                                  for p in (base, source))
    package_ref = delivery['package']
    path = ROOT / package_ref['path']
    assert ref(path) == package_ref == assembly['basePackage']
    with ZipFile(path) as archive:
        raw = archive.read('manifest.json')
        assert sha(raw) == assembly['baseManifestSha256'] == delivery['packageManifestSha256']
        previous = load(raw)
        licenses = {name: archive.read(name) for name in previous['fontLicenses']}
    assert {name: sha(raw) for name, raw in licenses.items()} == previous['fontLicenses']
    for app, expected in ((source, 'original'), (base, 'installed')):
        require_closed(app)
        verify_signature(app)
        assert state(app, previous) == expected
    source_binding = load(read_pinned(hi['sourceBinding']))
    english_ref = next(item for item in source_binding['inputs'] if item['path'].endswith('/english.lang'))
    originals = {
        'english': read_pinned(english_ref),
        'atlasSha256': atlas['artifacts']['hindi-vn.binfont'],
        'retainedCode': {
            BRIDGE: assembly['bridge']['sha256'], ORIGINAL: assembly['originalExecutableSha256'],
            ENGINE: assembly['signingDerivativeSha256'],
        },
    }
    prior_count = len(previous['customLocales'])
    assert prior_count == len(assembly['previousVnPacks'])
    assert [entry['runtimeName'] for entry in previous['customLocales']] == assembly['previousVnPacks']
    identity = assembly['identity']
    assert assembly['builtInSlotsReplaced'] == 0
    assert identity['guidHex'] not in {row['guidHex'] for row in previous['customLocales']}
    license_path = Path(atlas_ref['path']).with_name('OFL.txt')
    licenses['licenses/NotoSansDevanagari-OFL.txt'] = read_pinned({
        'path': license_path, 'sha256': atlas['artifacts']['OFL.txt'],
    })
    manifest = deepcopy(previous)
    prior_acceptance = manifest.pop('editorialAcceptance')
    manifest.update(
        runtimeName=identity['name'], displayName=identity['nativeName'],
        packageStatus='editorial-accepted' if acceptance else 'editorial-review-candidate',
        editorialCandidate=target,
        nativeDraft=hi['nativeTranslation'], fontCoverage=atlas_ref, independentReviewInput=closure_ref,
        fontLicenses={name: sha(data) for name, data in licenses.items()},
    )
    if acceptance:
        manifest['editorialAcceptance'] = acceptance
    manifest[f'predecessor{predecessor}'] = {'package': package_ref, 'editorialAcceptance': prior_acceptance}
    manifest['customLocales'].append({
        'runtimeName': identity['name'], 'displayName': identity['nativeName'], 'guidHex': identity['guidHex'],
    })

    output.mkdir()
    stage = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(stage)], check=True)
    require_closed(stage)
    for relative, data in replacements.items():
        (stage / relative).write_bytes(data)
    common = stage / COMMON_DATA
    assert common.stat().st_size == assembly['commonTailStart']
    with common.open('ab') as file:
        file.write(tail)
    prefix, tail, removed_common = compact_archive(source, stage, 'common')
    _, _, removed_localizations = compact_archive(source, stage, 'localizations')
    assembly = {**assembly, 'commonTailStart': prefix}
    for stem in ('common', 'localizations'):
        name = f'{RESOURCE}/{stem}.idx'
        replacements[name] = (stage / name).read_bytes()
    localization_data = f'{RESOURCE}/localizations.dat'
    replacements[localization_data] = (stage / localization_data).read_bytes()
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(stage)], check=True)
    for relative in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk',
                     'Contents/_CodeSignature/CodeResources'):
        manifest['files'][relative]['target'] = ref(stage / relative)['sha256']

    def verify_installed(app):
        verify_signature(app)
        assert state(app, manifest) == 'installed'
        verify_resources(app, originals, assembly, replacements, tail)

    verify_installed(stage)
    payload = verified_payload(source, stage, manifest)
    manifest['payloadHashes'] = {name: sha(data) for name, data in payload.items()}
    suffix = '' if acceptance else '-review'
    package = output / f'frostpunk-hi-vn-1.6.1{suffix}.zip'
    manifest_hash = write_zip(package, payload, manifest, licenses)
    del payload
    assert package.stat().st_size <= 200_000_000, 'Package exceeds the VN installer size ceiling'
    checksum = package.with_suffix('.zip.sha256')
    package_ref = ref(package)
    checksum.write_text(f'{package_ref["sha256"]}  {package.name}\n', encoding='ascii')
    subprocess.run(['/usr/bin/shasum', '-a', '256', '--check', checksum.name], cwd=output, check=True)
    installation = install_check(package, source, output, manifest, verify_installed)
    assert state(source, previous) == 'original' and state(base, previous) == 'installed'
    report = {
        'schemaVersion': 1, 'siteLocale': 'hi',
        'status': 'local editorial-accepted installer' if acceptance else 'local editorial review candidate',
        'correctedLANG': target, 'atlas': atlas_ref, 'closure': closure_ref, 'package': package_ref,
        'checksum': ref(checksum), 'manifestSha256': manifest_hash, 'packageBytes': package.stat().st_size,
        'installationReadBack': installation, 'languagePackSha256': assembly['languagePackSha256'],
        'archiveCompaction': {'commonBytesRemoved': removed_common,
                              'localizationBytesRemoved': removed_localizations},
        'priorVnPacksPreserved': prior_count, 'basePackage': assembly['basePackage'],
        'builtInSlotsReplaced': 0, 'runtime': 'not run',
        'builder': ref(Path(__file__).resolve()),
    }
    if acceptance:
        report['editorialAcceptance'] = acceptance
        report['sourceApp'] = str(source.relative_to(ROOT))
    with (output / 'build.json').open('xb') as file:
        file.write(encode(report))
    return package_ref


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi candidate builder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--accepted', action='store_true', help='Require and bind a clean independent correction delta.')
    parser.add_argument('--cycle', type=int, help='Use the checkpointed artifacts from this correction cycle.')
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist.')
    print(build(output, accepted=args.accepted, cycle=args.cycle))


if __name__ == '__main__':
    main()
