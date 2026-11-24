#!/usr/bin/env python3
"""Build and statically verify the Romanian package with the stock installer."""
import argparse
from copy import deepcopy
from pathlib import Path
import subprocess
from zipfile import ZipFile

from build_ar_probe import NATIVE_BRIDGE
from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import DESCRIPTOR, RUNTIME_ENGINE, RUNTIME_ORIGINAL
from build_es419_vn_package import verified_payload
from build_id_vn_package import RESOURCE
from build_uk_vn_package import COMMON_DATA, ref, replace_tail, verify_common, write_zip
from build_vi_vn_package import install_check
from build_zh_tw_probe import pinned
from prepare_ro_package import prepare
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from verify_ro_cinematic_joins import verify as verify_cinematic_joins
from verify_ro_independent_review import verify


def accepted_evidence(locale, closure_ref, closure, coverage_ref):
    acceptance_ref = locale.get('independentEditorialAcceptance')
    if acceptance_ref is None:
        raise ValueError('A final Romanian ZIP requires independent editorial acceptance')
    acceptance = load(pinned(acceptance_ref))
    assert acceptance['locale'] == 'ro' and acceptance['status'] == 'accepted'
    assert acceptance['closureManifest'] == closure_ref and acceptance['target'] == closure['target']
    assert acceptance['native'] == closure['native'] and acceptance['fontCoverage'] == coverage_ref
    assert acceptance['authorization'] == locale['independentReviewAuthorization']
    assert acceptance['authorization']['ownerResponse'] == 'разрешаю'
    assert len(acceptance['cycles']) == closure['cycle'] >= 2
    previous = None
    for cycle, item in enumerate(acceptance['cycles'], 1):
        manifest_ref = item['manifest']
        manifest = load(pinned(manifest_ref))
        assert manifest['cycle'] == cycle and manifest['model'] == closure['model']
        assert manifest['source'] == closure['source'] and manifest['native'] == closure['native']
        assert manifest.get('previousClosure') == previous
        report = load(pinned(item['verification']))
        receipt_dir = (ROOT / item['receiptDirectory']).resolve(strict=True)
        assert report == verify(manifest_ref, receipt_dir, allow_partial=False)
        previous = manifest_ref
    assert previous == closure_ref and report['status'] == 'clean' and not report['findings']
    assert report['target'] == closure['target']
    assert acceptance['reproducedClosure']['path'] != closure_ref['path']
    assert pinned(acceptance['reproducedClosure']) == pinned(closure_ref)
    first_build = load(pinned(closure['verification']))
    second_build = load(pinned(closure['cleanRebuild']))
    assert first_build['compiledLang'] == closure['target']
    assert first_build['compiledLang']['path'] != second_build['compiledLang']['path']
    assert pinned(first_build['compiledLang']) == pinned(second_build['compiledLang'])
    return acceptance_ref


def bind_uppercase_bridge(build_path, locale, identity, preflight, manifest, replacements):
    prototype_ref = locale['romanianUppercaseBridgePrototype']
    prototype = load(pinned(prototype_ref))['prototype']
    original_build = load(pinned(prototype['build']))
    build = load(build_path.read_bytes())
    bridge_path = build_path.with_name(Path(NATIVE_BRIDGE).name)
    bridge = bridge_path.read_bytes()
    assert build['sourceSha256'] == original_build['sourceSha256']
    assert sha(bridge) == build['artifacts'][bridge_path.name] == prototype['dylib']['sha256']
    assert preflight['existingBridgeSha256'] == manifest['files'][NATIVE_BRIDGE]['target']
    descriptor = load(replacements[DESCRIPTOR])
    romanian = descriptor['languages'][identity['name']]
    assert romanian['guidHex'] == identity['guidHex']
    assert all('nativeRomanianUppercase' not in row for row in descriptor['languages'].values())
    romanian['nativeRomanianUppercase'] = True
    replacements[DESCRIPTOR] = encode(descriptor)
    replacements[NATIVE_BRIDGE] = bridge
    preflight['descriptorSha256'] = sha(replacements[DESCRIPTOR])
    preflight['installedBridgeSha256'] = sha(bridge)
    preflight['uppercaseBridgePrototype'] = prototype_ref
    manifest['uppercaseBridgePrototype'] = prototype_ref


def run(closure_path, output, accepted=False, uppercase_bridge=None):
    checkpoint = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']
    closure_ref = ref(closure_path)
    closure = load(pinned(closure_ref))
    assert closure['locale'] == 'ro' and closure['sourceUnits'] == 23479
    assert closure['mandatoryRegressions'] == 4386
    if not accepted:
        assert closure['cycle'] == 1 and closure['independentReview'] == 'awaiting current owner authorization'
    bindings = ('delta.json', 'review-ids.txt') if accepted else ('changed-ids.txt', 'closure-ids.txt')
    for name in ('scope.json', 'closure.json', 'font-coverage.json', *bindings):
        expected = closure['outputs'][name]
        path = closure_path.parent / name
        assert path.stat().st_size == expected['bytes'] and file_sha(path) == expected['sha256']
    if not accepted:
        assert closure['closureIdsSha256'] == file_sha(closure_path.parent / 'closure-ids.txt')
        assert closure['changedIdsSha256'] == file_sha(closure_path.parent / 'changed-ids.txt')
    coverage_ref = ref(closure_path.parent / 'font-coverage.json')
    coverage = load(pinned(coverage_ref))
    assert coverage['target'] == closure['target'] and coverage['native'] == closure['native']
    assert all(not group['missing'] for face in coverage['faces'].values()
               for group in face['coverage'].values())
    acceptance_ref = accepted_evidence(checkpoint['ro'], closure_ref, closure, coverage_ref) if accepted else None
    cinematic_joins = verify_cinematic_joins(pinned(closure['target'])) if accepted else None

    baseline = (ROOT / closure['baseline']['path']).parent
    dutch = checkpoint['nl']['finalPackage']
    build = load(pinned(dutch['build']))
    assert build['package'] == dutch['package'] and build['installationReadBack'] == dutch['installationReadBack']
    source = (ROOT / build['sourceApp']).resolve(strict=True)
    assert source.is_relative_to(ROOT / 'dist')
    preflight, data = prepare(baseline, 'nl', corrected=closure)
    base = data['baseApp']
    predecessor = data['predecessor']
    assert preflight['sourcePackage'] == dutch['package'] and source != base
    assert preflight['previousCustomPacksPreserved'] == preflight['priorDescriptorsPreserved'] == 11
    assert preflight['builtInSlotsReplaced'] == 0
    require_closed(source)
    verify_signature(source)
    assert state(source, predecessor) == 'original'

    manifest = deepcopy(predecessor)
    previous_editorial = {key: manifest.pop(key) for key in (
        'editorialCandidate', 'nativeDraft', 'editorialAcceptance', 'fontCoverage', 'independentReviewInput')}
    identity = preflight['runtimeIdentity']
    manifest.update(
        runtimeName=identity['name'], displayName=identity['nativeName'],
        packageStatus='editorial-accepted' if accepted else 'editorial-review-candidate',
        editorialCandidate=closure['target'],
        nativeDraft=closure['native']['authored'], fontCoverage=coverage_ref, independentReviewInput=closure_ref,
        predecessorDutchVN={'package': dutch['package'], **previous_editorial},
    )
    if accepted:
        manifest['editorialAcceptance'] = acceptance_ref
    custom = {'runtimeName': identity['name'], 'displayName': identity['nativeName'], 'guidHex': identity['guidHex']}
    manifest['customLocales'].append(custom)
    assert len({item['runtimeName'] for item in manifest['customLocales']}) == len(manifest['customLocales']) == 12
    with ZipFile(ROOT / dutch['package']['path']) as archive:
        licenses = {name: archive.read(name) for name in manifest['fontLicenses']}
    assert {name: sha(content) for name, content in licenses.items()} == manifest['fontLicenses']

    replacements = data['replacements']
    if uppercase_bridge is not None:
        assert accepted
        bind_uppercase_bridge(uppercase_bridge, checkpoint['ro'], identity, preflight, manifest, replacements)
    output.mkdir()
    build_copy = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(build_copy)], check=True)
    require_closed(build_copy)
    for relative, content in replacements.items():
        (build_copy / relative).write_bytes(content)
    start = preflight['commonOverlay']['oldDataSize']
    replace_tail(build_copy / COMMON_DATA, start, data['commonTail'])
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(build_copy)], check=True)
    for relative in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][relative]['target'] = file_sha(build_copy / relative)
    assert state(source, manifest) == 'original' and state(build_copy, manifest) == 'installed'
    verify_signature(build_copy)

    payload = verified_payload(source, build_copy, manifest)
    manifest['payloadHashes'] = {name: sha(content) for name, content in payload.items()}
    if uppercase_bridge is not None:
        name = 'frostpunk-ro-vn-1.6.1-uppercase-candidate.zip'
    else:
        name = 'frostpunk-ro-vn-1.6.1.zip' if accepted else 'frostpunk-ro-vn-1.6.1-review.zip'
    package = output / name
    manifest_hash = write_zip(package, payload, manifest, licenses)
    del payload
    checksum = package.with_suffix('.zip.sha256')
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')
    subprocess.run(['/usr/bin/shasum', '-a', '256', '--check', checksum.name], cwd=output, check=True)

    def verify_installed(clone):
        verify_signature(clone)
        assert state(clone, manifest) == 'installed'
        assert file_sha(clone / RUNTIME_ORIGINAL) == manifest['originalExecutableSha256']
        assert file_sha(clone / RUNTIME_ENGINE) == manifest['runtimeSha256']
        assert all((clone / relative).read_bytes() == content for relative, content in replacements.items())
        verify_common(base / RESOURCE, clone / RESOURCE, data['oldCommon'], start, data['commonTail'],
                      data['project'], data['fonts'], preflight['commonOverlay']['picker']['sha256'])

    install = install_check(package, source, output, manifest, verify_installed)
    assert state(source, manifest) == 'original' and state(base, predecessor) == 'installed'
    report = dict(preflight, package=ref(package), checksum=ref(checksum), packageManifestSha256=manifest_hash,
                  installationReadBack=install, editorialClosure=closure_ref, fontCoverage=coverage_ref,
                  packageSize=package.stat().st_size, sourceApp=str(source.relative_to(ROOT)),
                  status=('editorial-accepted' if accepted else 'review candidate') + '; exact ZIP installed and read back',
                  independentReview='clean final unchanged hashes' if accepted else 'awaiting current owner authorization',
                  runtime='uppercase bridge candidate, not run' if uppercase_bridge is not None else 'not run')
    if accepted:
        report['editorialAcceptance'] = acceptance_ref
        report['cinematicJoinVerification'] = cinematic_joins
    with (output / 'build.json').open('xb') as stream:
        stream.write(encode(report))
    print(package)


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--closure', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--accepted', action='store_true', help='Require completed independent acceptance for a release ZIP')
    parser.add_argument('--uppercase-bridge', type=Path, help='Build a casing validation candidate from the pinned bridge build receipt')
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    bridge = args.uppercase_bridge
    if bridge is not None:
        if not args.accepted:
            parser.error('--uppercase-bridge requires --accepted')
        bridge = bridge.resolve(strict=True)
    run(args.closure.resolve(strict=True), output, args.accepted, bridge)


if __name__ == '__main__':
    main()
