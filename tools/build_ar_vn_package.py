#!/usr/bin/env python3
"""Preflight or assemble the accepted Arabic add-on and install-check its ZIP."""
import argparse
from copy import deepcopy
import io
from pathlib import Path
import plistlib
import subprocess
from zipfile import ZipFile

from build_ar_probe import NATIVE_BRIDGE, PICKER_CONTROL
from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_es419_vn_package import verified_payload
from build_id_vn_package import DESC, RESOURCE, archive_proof
from build_uk_vn_package import common_overlay, ref, replace_tail, verify_common, write_zip
from build_vi_vn_package import install_check, register_fonts, resources_archive
from build_zh_tw_probe import adapt_archive, pinned
from frostpunk_assets import parse_lang
from frostpunk_custom_locales import check_locale, custom_project_config
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from verify_ar_independent_review import verify as verify_editorial

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
COMMON_DATA = RESOURCE + '/common.dat'


def accepted_evidence(ar, closure_ref, target, fonts_ref):
    approval = ar['independentEditorialReview'].get('acceptance')
    if approval is None:
        raise ValueError('Final Arabic ZIP requires independent editorial acceptance')
    acceptance = load(pinned(approval))
    expected = {'locale': 'ar', 'status': 'accepted', 'closureManifest': closure_ref,
                'target': target, 'fontCoverage': fonts_ref}
    if any(acceptance.get(k) != value for k, value in expected.items()):
        raise ValueError('Arabic acceptance differs from the package inputs')
    verification_ref = acceptance['verification']
    verification = load(pinned(verification_ref))
    bindings = {k: verification[k] for k in ('authorization', 'index')}
    replay = verify_editorial(closure_ref, *(load(pinned(bindings[k])) for k in ('authorization', 'index')))
    if verification != {**replay, **bindings} or not replay['clean'] or replay['findings'] or replay['contextFindings']:
        raise ValueError('Independent Arabic review is not clean for the exact corpus')
    return approval


def tested_renderer(report, original_sha):
    diagnostic = report['diagnostic']
    setup = load(pinned(diagnostic['setup']))
    run = load(pinned(diagnostic['process']))
    installed = load(pinned(diagnostic['postRunInstalled']))
    build = load(pinned(diagnostic['build']))
    bridge_sha = build['artifacts'][Path(NATIVE_BRIDGE).name]
    if (report['locale'] != 'ar' or report['exactZip'] != setup['zip'] or report['exactZip'] != installed['baselineZip']
            or installed['originalExecutableSha256'] != original_sha
            or bridge_sha != setup['changedFiles'][NATIVE_BRIDGE]
            or bridge_sha != installed['bridgeSha256'] or installed['status'] != 'passed'
            or run['exitCode'] != 0 or Path(run['executable']) != Path(setup['app']) / 'Contents/MacOS/Frostpunk'):
        raise ValueError('Arabic renderer receipt differs from the tested installation')
    return diagnostic['build']


def multiline_renderer(ar, original_sha):
    runtime = ar['finalPackage']['runtime']
    refs = {name: {key: runtime[field][key] for key in ('path', 'sha256')}
            for name, field in (('opening', 'rtlGeneralOpeningDiagnostic'), ('city', 'rtlGeneralCityDiagnostic'))}
    opening, city = (load(pinned(refs[case])) for case in ('opening', 'city'))
    if (opening['locale'] != 'ar' or city['locale'] != 'ar' or city['openingDiagnostic'] != refs['opening']
            or opening['occurrence'] != 'english.lang:7080'
            or city['occurrences'] != ['english.lang:12461', 'english.lang:12462']
            or city['exactZip'] != opening['untouchedZip']):
        raise ValueError('Arabic renderer receipts do not bind the two required game controls')
    bridge_build = opening['diagnostic']['build']
    if city['diagnostic']['build'] != bridge_build:
        raise ValueError('Arabic renderer receipts cover different builds')
    bridge_sha = load(pinned(bridge_build))['artifacts'][Path(NATIVE_BRIDGE).name]
    for receipt in (opening, city):
        setup = load(pinned(receipt['diagnostic']['setup']))
        run = load(pinned(receipt['diagnostic']['process']))
        if (setup['authoringSha256'] != original_sha or setup['changedFiles'][NATIVE_BRIDGE] != bridge_sha
                or run['exitCode'] != 0 or Path(run['executable']) != Path(setup['app']) / 'Contents/MacOS/Frostpunk'):
            raise ValueError('Arabic renderer receipt differs from the tested installation')
    mixed = runtime.get('plainMixedArabicDiagnostic')
    if mixed is not None:
        refs['plainMixed'] = {key: mixed[key] for key in ('path', 'sha256')}
        report = load(pinned(refs['plainMixed']))
        if (report['retainedMultilineEvidence'] != {k: refs[k] for k in ('opening', 'city')}
                or report['verifiedNative']['id'] != 'native.__ustring:20365152'
                or report['verifiedNative']['value'] != '24س' or report['verifiedNative']['digits'] != '24'
                or not report['openingAndCityControlsPassed']):
            raise ValueError('Arabic mixed renderer receipt does not bind the tested controls and native label')
        bridge_build = tested_renderer(report, original_sha)
    combined = runtime.get('combinedColorDiagnostic')
    if combined is not None:
        refs['color'] = {key: combined[key] for key in ('path', 'sha256')}
        report = load(pinned(refs['color']))
        corpus = load(pinned(report['corpus']))
        if (report['plainMixedEvidence'] != refs.get('plainMixed')
                or report['camera']['occurrence'] != 'english.lang:19168'
                or not report['camera']['referenceHighlightMaskMatched']
                or report['camera']['highlightDiceOverlap'] <= 0.995
                or not corpus['plainOutputMatchesPriorRendererExactly']
                or not corpus['asciiTokensAndLineBreaksPreserved']):
            raise ValueError('Arabic color renderer receipt does not preserve the tested mixed and styled controls')
        bridge_build = tested_renderer(report, original_sha)
    return bridge_build, refs


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--preflight', action='store_true', help='Verify binding, without writing an application or ZIP')
    parser.add_argument('--multiline-renderer', action='store_true',
                        help='Use the Arabic bridge verified on the opening card and the initial city message')
    args = parser.parse_args()
    output = args.output.resolve()
    assert not output.exists() and ROOT / 'dist' in output.parents
    checkpoint = load(CHECKPOINT.read_bytes())
    ar = checkpoint['locales']['ar']
    uk = checkpoint['locales']['uk']['finalPackage']
    draft = ar['draft']
    target = draft['compiledLang']
    fonts_ref = draft['corpusFonts']
    closure_ref = ar['semanticAudit']['correctionClosure']['manifest']
    editorial = None if args.preflight else accepted_evidence(ar, closure_ref, target, fonts_ref)
    fonts = load(pinned(fonts_ref))
    native_ref = draft['nativeAuthored']
    config = load(pinned(ar['configuration']))
    locale = config['runtimeIdentity']
    assert locale == fonts['runtimeIdentity'] and fonts['target'] == target and fonts['native'] == native_ref
    assert locale['name'] == ar['runtimeLanguageId'] and locale['nativeName'] == ar['autonym']
    assert locale['guidHex'] == ar['runtimeGuidHex'] == check_locale(locale).hex()
    assert {r['role']: r['face'] for r in fonts['roleMappings']} == locale['fontFaceOverrides']
    thai, vi, idn, ukrainian = [load((ROOT / f'localization/locales/{p}.json').read_bytes())
                              for p in ('th/config', 'vi/probe-config', 'id/probe-config', 'uk/probe-config')]
    previous = thai['probe']['previousLocales'] + [d['runtimeIdentity'] for d in (thai, vi, idn, ukrainian)]
    locales = [*previous, locale]
    assert len({check_locale(r) for r in locales}) == len(locales) == 8

    previous_build = load(pinned(uk['build']))
    source = (ROOT / previous_build['sourceApp']).resolve(strict=True)
    base = (ROOT / load(pinned(uk['installationReadBack']))['app']).resolve(strict=True)
    assert source != base and source.name == base.name == 'Frostpunk.app'
    assert uk['zip'] == ar['probe']['baseZip'] and uk['installationReadBack'] == ar['probe']['baseInstallationReadBack']
    with ZipFile(io.BytesIO(pinned(uk['zip']))) as package:
        raw = package.read('manifest.json')
        assert sha(raw) == uk['packageManifestSha256'] and package.testzip() is None
        predecessor = load(raw)
        licenses = {k: package.read(k) for k in predecessor['fontLicenses']}
    assert {name: sha(raw) for name, raw in licenses.items()} == predecessor['fontLicenses']
    assert predecessor['builtInSlotsReplaced'] == 0 and predecessor['runtimeName'] == previous[-1]['name']
    for path, expected in ((source, 'original'), (base, 'installed')):
        require_closed(path)
        verify_signature(path)
        assert state(path, predecessor) == expected

    assets = {Path(item['path']).name: item for item in config['source']['inputs']}
    english, arabic = (pinned(r) for r in (assets['english.lang'], target))
    source_rows, target_rows = map(parse_lang, (english, arabic))
    assert len(source_rows) == len(target_rows) == 23475 and validate_target(source_rows, target_rows)
    build = load(pinned(draft['verification']))
    assert build['compiledLangSha256'] == target['sha256'] and build['wholeValueLocksChecked'] == 804
    native = load(pinned(native_ref))
    native_static = load(pinned(draft['nativeStaticVerification']))
    assert native_static['authored'] == native_ref and len(native['edits']) == 4
    original, engine = ((base / name).read_bytes() for name in (RUNTIME_ORIGINAL, RUNTIME_ENGINE))
    assert sha(original) == predecessor['originalExecutableSha256'] == native['sourceSha256']
    assert sha(engine) == predecessor['runtimeSha256']
    signer = verify_signer_changes(original, engine)
    entitlement = subprocess.run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(base / RUNTIME_ENGINE)],
                                 check=True, capture_output=True).stdout
    assert plistlib.loads(entitlement) == {}

    evidence = load(pinned(ar['probe']['followupEvidence']))
    bridge_build_ref = evidence['nativePath']['bridgeBuild']
    renderer_refs = None
    if args.multiline_renderer:
        bridge_build_ref, renderer_refs = multiline_renderer(ar, sha(original))
    bridge_build = load(pinned(bridge_build_ref))
    bridge_file = Path(bridge_build_ref['path']).with_name(Path(NATIVE_BRIDGE).name)
    bridge = pinned({'path': str(bridge_file), 'sha256': bridge_build['artifacts'][bridge_file.name]})
    bridge_source = bridge_file.parent / 'source/locale_bridge.mm'
    renderer_source = pinned({'path': str(bridge_source), 'sha256': bridge_build['sourceSha256'][bridge_source.name]})
    pinned(evidence['nativePath']['bridgeExperiment'])
    assert evidence['nativePath']['binarySha256'] == sha(original)
    assert bridge_build['test'].startswith('PASS:') and b'Native RTL renderer activated for ArabicVN' in bridge
    assert locale['guidHex'].encode() in renderer_source and b'originalRTLCheck(manager)' in renderer_source
    descriptor, native_check = adapt_descriptor(original, load((base / DESC).read_bytes()), native,
                                                 locale, previous_names=[r['name'] for r in previous])
    assert native_check['targetSha256'] == native_static['targetSha256']
    descriptor = load(descriptor)
    descriptor['languages'][locale['name']]['nativeRTLProbe'] = True
    descriptor_raw = encode(descriptor)

    base_resources, source_resources = base / RESOURCE, source / RESOURCE
    archive, pack_sha, preserved = adapt_archive(base_resources, english, arabic, previous, locale,
                                                 fallback_autonym=PICKER_CONTROL)
    archive, registry = register_fonts(archive, list(dict.fromkeys(locale['fontFaceOverrides'].values())),
                                       preserved['fonts.config'])
    preserved['fonts.config'] = sha(registry)
    archive_proof(source_resources, archive, english, arabic, locales, preserved, fallback_autonym=PICKER_CONTROL)
    project = custom_project_config(pinned(assets['project.configbin']), locales)
    face_assets = {name: pinned(record['asset']) for name, record in fonts['assets'].items()}
    assert {f'fonts/{name.lower()}.binfont' for name in locale['fontFaceOverrides'].values()} == face_assets.keys()
    picker = pinned(fonts['picker']['asset'])
    prior_picker = load(pinned(uk['fonts']))['picker']['asset']['sha256']
    old, idx, strings, start, tail = common_overlay(base_resources, project, face_assets, picker, prior_picker)
    manifest = deepcopy(predecessor)
    assert 'appendPickerFont' not in manifest['files'][COMMON_DATA]
    replacements = {RESOURCE + '/' + name: data for name, data in archive.items()}
    replacements.update({DESC: descriptor_raw, RESOURCE + '/common.idx': idx, RESOURCE + '/common.str': strings,
                         NATIVE_BRIDGE: bridge})
    assert replacements.keys() <= manifest['files'].keys()
    for ref_ in (fonts['fontLicense'], *(e['license'] for e in load(pinned(fonts['supplementarySource']))['sources'])):
        license_name = 'licenses/' + Path(ref_['path']).name
        data = pinned(ref_)
        assert license_name not in licenses or licenses[license_name] == data
        licenses[license_name] = data
    plan = {
        'schemaVersion': 1, 'locale': 'ar', 'sourceApp': str(source.relative_to(ROOT)), 'basePackage': uk['zip'],
        'target': target, 'native': native_ref, 'fonts': fonts_ref, 'closure': closure_ref,
        'commonSuffixOffset': start, 'commonSuffixSha256': sha(tail),
        'replacements': {k: sha(v) for k, v in replacements.items()}, 'signerProof': signer,
        'originalEnglishBodiesExact': len(source_rows), 'previousCustomPacksByteExact': len(previous),
        'languagePackSha256': pack_sha, 'nativeReadBack': native_check, 'bridgeBuild': bridge_build_ref,
        'englishFallbackAutonymRepresentation': PICKER_CONTROL,
        'runtime': 'pending on installed exact ZIP',
    }
    if renderer_refs is not None:
        plan['rendererEvidence'] = renderer_refs
    output.mkdir()
    plan_file = output / 'binding-plan.json'
    plan_file.write_bytes(encode(plan))
    if args.preflight:
        print(plan_file)
        return

    previous_review = {key: manifest.pop(key) for key in (
        'editorialAcceptance', 'editorialCandidate', 'nativeDraft', 'fontCoverage', 'independentReviewInput')}
    manifest.update(runtimeName=locale['name'], displayName=locale['nativeName'], packageStatus='editorial-accepted',
                    editorialCandidate=target, nativeDraft=native_ref, fontCoverage=fonts_ref,
                    independentReviewInput=closure_ref, editorialAcceptance=editorial,
                    predecessorUkrainianVN={'package': uk['zip'], **previous_review},
                    fontLicenses={k: sha(v) for k, v in licenses.items()})
    manifest['customLocales'].append({'runtimeName': locale['name'], 'displayName': locale['nativeName'],
                                      'guidHex': locale['guidHex']})
    if renderer_refs is not None:
        manifest['arabicRendererEvidence'] = renderer_refs
    app = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    require_closed(app)
    for path, data in replacements.items():
        (app / path).write_bytes(data)
    replace_tail(app / COMMON_DATA, start, tail)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    for name in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][name]['target'] = file_sha(app / name)
    assert manifest['files'][NATIVE_BRIDGE]['target'] == sha(bridge)
    assert state(source, manifest) == 'original' and state(app, manifest) == 'installed'
    verify_signature(app)
    payload = verified_payload(source, app, manifest)
    manifest['payloadHashes'] = {name: sha(v) for name, v in payload.items()}
    package = output / 'frostpunk-ar-vn-1.6.1.zip'
    checksum = package.with_suffix('.zip.sha256')
    manifest_sha = write_zip(package, payload, manifest, licenses)
    del payload
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')
    subprocess.run(['/usr/bin/shasum', '-a', '256', '--check', checksum.name], cwd=output, check=True)

    def verify_installed(clone):
        assert state(clone, manifest) == 'installed'
        verify_signature(clone)
        assert file_sha(clone / RUNTIME_ORIGINAL) == sha(original)
        assert file_sha(clone / RUNTIME_ENGINE) == sha(engine)
        assert (clone / DESC).read_bytes() == descriptor_raw
        assert file_sha(clone / NATIVE_BRIDGE) == sha(bridge)
        verify_common(base_resources, clone / RESOURCE, old, start, tail, project, face_assets, sha(picker))
        archive_proof(source_resources, resources_archive(clone / RESOURCE), english, arabic, locales,
                      preserved, fallback_autonym=PICKER_CONTROL)

    readback = install_check(package, source, output, manifest, verify_installed)
    assert state(source, manifest) == 'original' and state(base, predecessor) == 'installed'
    report = dict(plan, package=ref(package), checksum=ref(checksum), packageManifestSha256=manifest_sha,
                  bindingPlan=ref(plan_file), installationReadBack=readback, editorialAcceptance=editorial,
                  status='editorial-accepted; exact ZIP installed and read back', packageSize=package.stat().st_size,
                  preservedLocalizationPayloads=preserved, recipe=ref(Path(__file__)))
    (output / 'build.json').write_bytes(encode(report))
    print(package)


if __name__ == '__main__':
    main()
