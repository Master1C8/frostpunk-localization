#!/usr/bin/env python3
"""Prepare the separately authorized muted runtime test of the exact Hungarian ZIP."""
import argparse
import json
from pathlib import Path
import shutil
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, load, sha
from build_hu_vn_package import accepted_evidence
from build_uk_vn_package import ref
from prepare_cs_final_runtime import CONFIG, HELPERS, HELPER_SOURCE, RUNTIME, expected_anchors, runtime_driver
from prepare_hu_package import CHECKPOINT
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from verify_cs_semantic_adjudication import pinned

APPLY_SOURCE = RUNTIME / 'hu-synthetic-apply-template-20261122'
APPLY_DRIVER_SHA = '59e91fd9ef42df8bda962909247e285a5eb3c1f99adf6d1ea82810ff1e8fcc66'
REFERENCES = {
    'menu.ocr.json': 'e4ab4298d6376e6ff2c68d954ace7e4959021c6d292948f08daccabc19ecc191',
    'menu.png': '3d42ce93e53a3db5ad1a91bdaf9c2efc229483d23d4f754b399c6930e462e6a7',
    'settings.ocr.json': '08c8b9dc997de2a846a0d869e4eeb218d65bddeca0de8db41b8c282de55ecaf6',
    'settings.png': 'a46e26f7149f77907d12624911c6a794e4837aa8e73743fc1b7ab8ffb0d46f60',
    'title-ready.ocr.json': 'a674e09a3b92ff7071ce45f615eb8195dc01db50d436871e81f18867c6662c0b',
    'title-ready.png': 'e87d845e50da26f0044a4d7b6597032fbfafa511f76ca282f1440f2ac2d316d9',
    'verified-hungarian-label.png': '8f0a5470b42baf84f1ce4ebb274b69b05bd891ac9da54ec0ee7ac255bbcf2d95',
}
def validate_install(hu, build_path):
    auth = hu.get('finalRuntimeAuthorization', {})
    if auth.get('authorized') is not True or not auth.get('ownerResponse', '').strip():
        raise ValueError('Final muted Hungarian runtime requires separate owner authorization')
    accepted, acceptance = accepted_evidence(hu)
    report = load(build_path.read_bytes())
    assert report['locale'] == 'hu' and report['editorialAcceptance'] == accepted
    assert report['target'] == acceptance['target']
    package_ref = report['package']
    assert package_ref == auth['package']
    package = ROOT / package_ref['path']
    assert package == build_path.parent / 'frostpunk-hu-vn-1.6.1.zip'
    assert file_sha(package) == package_ref['sha256']
    with ZipFile(package) as archive:
        manifest_raw = archive.read('manifest.json')
    assert sha(manifest_raw) == report['packageManifestSha256']
    manifest = load(manifest_raw)
    assert manifest['runtimeName'] == hu['runtimeLanguageId'] and manifest['displayName'] == hu['autonym']
    assert manifest['editorialAcceptance'] == accepted
    receipt = load(pinned(report['installationReadBack']))
    assert receipt['package'] == package_ref and receipt['readBack'] == receipt['installation'] == 'passed'
    app = (ROOT / receipt['app']).resolve(strict=True)
    assert app == build_path.parent / 'installation-test/Frostpunk.app'
    require_closed(app)
    verify_signature(app)
    assert state(app, manifest) == 'installed'
    return report, app


def previous_apply(folder, package_ref, app):
    assert folder.parent == RUNTIME and folder.is_dir()
    setup = load((folder / 'setup.json').read_bytes())
    process = load((folder / 'process-final.json').read_bytes())
    apply = load((folder / 'phase-passed.json').read_bytes())
    assert setup['app'] == str(app) and setup['package'] == package_ref and setup['phase'] == 'apply'
    assert process['exitCode'] == 0 and process['executable'] == str(app / 'Contents/MacOS/Frostpunk')
    assert apply['name'] == 'HungarianVN' and apply['labelCorrelation'] > 0.90
    profile = folder / CONFIG
    assert file_sha(profile) == apply['configSha256'] and profile.read_bytes().count(b'HungarianVN') == 1
    return profile, {'applyConfigSha256': apply['configSha256'], 'previousProcess': process['pid'],
                     'previousApply': ref(folder / 'phase-passed.json')}


def driver_for(phase):
    if phase == 'apply':
        return pinned({'path': str((APPLY_SOURCE / 'drive-apply.py').relative_to(ROOT)),
                       'sha256': APPLY_DRIVER_SHA})
    assert phase == 'restart'
    driver = runtime_driver('restart').decode('utf-8')
    assert driver.count('CzechVN') == 3
    driver = driver.replace('CzechVN', 'HungarianVN')
    replacements = {
        "'cs-CZ', 'en-US'": "'en-US', 'hu-HU'",
        "matching = [item for item in items if target == normal(item['text'])]": """matching = [
                    item for item in items
                    if target == normal(item['text']) or (
                        name == 'title' and normal(item['text']).endswith(target)
                        and 0.8 <= item['width'] <= 0.96 and 0.3 <= item['height'] <= 0.7)
                ]""",
        "wait_ocr('title',(570,1160,1420,485),[anchors['title']],anchors['title'],165)":
            "wait_ocr('title',(740,1420,1120,112),"
            "[' '.join(anchors['title'].split()[-3:])],' '.join(anchors['title'].split()[-3:]),235)",
        "wait_ocr('opening',(661,1015,211,97),[anchors['openingChoice']],anchors['openingChoice'],95)":
            "wait_ocr('opening',(625,980,315,170),[anchors['openingChoice']],anchors['openingChoice'],125)",
        "    sdl(win,1071,541)": """    detail = prep(node, 'sign-law', (1750,1095,260,110))
    print('Sign law OCR:',ocr(detail,'sign-law'),flush=True)
    sdl(win,1071,541)""",
    }
    for source, target in replacements.items():
        assert driver.count(source) == 1, source
        driver = driver.replace(source, target, 1)
    compile(driver, 'drive-restart.py', 'exec')
    return driver.encode('utf-8')


def prepare(build_path, output, from_apply):
    assert output.parent == RUNTIME and not output.exists()
    assert (ROOT / 'dist') in build_path.parents and build_path.name == 'build.json'
    locales = load(CHECKPOINT.read_bytes())['locales']
    hu = locales['hu']
    report, app = validate_install(hu, build_path)
    anchors = expected_anchors(report['target'])
    profile, prior = (None, {}) if from_apply is None else previous_apply(from_apply, report['package'], app)
    phase = 'apply' if profile is None else 'restart'
    driver = driver_for(phase)
    assert all(file_sha(HELPER_SOURCE / name) == digest for name, digest in HELPERS.items())
    if phase == 'apply':
        assert all(file_sha(APPLY_SOURCE / 'reference' / name) == digest for name, digest in REFERENCES.items())
    layout = load(pinned(locales['cs']['probe']['runtime']['adaptationLayoutGate']['evidence']))
    guard = pinned(layout['recipe'])
    anchor = (ROOT / layout['reference']['path']).resolve(strict=True)
    assert file_sha(anchor) == layout['reference']['sha256']

    home = output / 'home'
    sandbox = (
        '(version 1)\n(allow default)\n(deny file-write*)\n'
        f'(allow file-write* (subpath {json.dumps(str(home))}) (literal "/dev/null"))\n(deny network*)\n')
    output.mkdir()
    home.mkdir()
    (output / 'previews').mkdir()
    for name, digest in HELPERS.items():
        target = shutil.copy2(HELPER_SOURCE / name, output / name)
        assert file_sha(Path(target)) == digest
    if phase == 'apply':
        references = output / 'reference'
        references.mkdir()
        for name, digest in REFERENCES.items():
            target = shutil.copy2(APPLY_SOURCE / 'reference' / name, references / name)
            assert file_sha(Path(target)) == digest
    if profile is not None:
        (output / 'verify_cs_adaptation_frame.py').write_bytes(guard)
        config = output / CONFIG
        config.parent.mkdir(parents=True)
        shutil.copy2(profile, config)
        assert file_sha(config) == prior['applyConfigSha256']
    driver_path = output / f'drive-{phase}.py'
    driver_path.write_bytes(driver)
    profile_path = output / 'game.sb'
    profile_path.write_text(sandbox, encoding='utf-8')
    data = {
        'schemaVersion': 1, 'locale': 'hu', 'phase': phase, 'app': str(app), 'package': report['package'],
        'installationReadBack': report['installationReadBack'], 'authorization': hu['finalRuntimeAuthorization'],
        'launcher': ref(output / 'run_isolated_probe.py'), 'sandbox': ref(profile_path), 'helpers': HELPERS.copy(),
        'driver': ref(driver_path), 'applyReferences': REFERENCES if phase == 'apply' else {},
        'adaptationLayoutGate': {'reference': str(anchor), 'referenceSha256': layout['reference']['sha256']},
        'expectedAnchors': anchors, 'boundary': 'Prepared only. No game process started.', **prior,
    }
    if phase == 'restart':
        data['adaptationLayoutGate']['recipe'] = ref(output / 'verify_cs_adaptation_frame.py')
    path = output / 'setup.json'
    with path.open('xb') as stream:
        stream.write(encode(data))
    return path


def main():
    if not __debug__:
        raise RuntimeError('Runtime preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--from-apply', type=Path)
    args = parser.parse_args()
    print(prepare(args.build.resolve(), args.output.resolve(),
                  args.from_apply.resolve() if args.from_apply else None))


if __name__ == '__main__':
    main()
