#!/usr/bin/env python3
"""Prepare a fresh muted runtime attempt for the exact installed Czech ZIP."""
import argparse
import json
from pathlib import Path
import shutil
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, load, sha
from build_uk_vn_package import ref
from frostpunk_assets import parse_lang
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from verify_cs_semantic_adjudication import pinned

RUNTIME = ROOT / 'localization/runtime'
HELPER_SOURCE = RUNTIME / 'cs-synthetic-hud-native-ocr-20261122'
HELPERS = {
    'background-input': '89fa7739b856fd10cd8cbac69ac2beabf6121197020c6a17df1f9bef4f4c3be6',
    'native-probe': '2a35d7fee5079981f50ef4de90a35648b70071ed4a65f5af0c36f31b997b8137',
    'recognize': 'f88fe663c1f6d2dcefad5c2831b641255ba0c42b56fe4326b0a2102c03392d8e',
    'recognize-fast': 'b8b65f4f3fc136e31aef884f7f0832c68b4588b25069528e1ba8b4390c2956b6',
    'sdl-queued-input.dylib': '617d0273670dd7c000baf7d160e50382ef0cdd106c403845b766879f0b609f7e',
    'openal-silent.dylib': 'c66ae458203691bb1e272f4e24e3616aef905a4ab105ce1952b16b186889941b',
    'run_isolated_probe.py': 'fb2f8aebf6c0a5f766be2b9f83328f2679b61b53f94b9297bf5742074c2eacdd',
}
CONFIG = Path('home/Library/Application Support/11bitstudios/Frostpunk/config.bin')
ANCHORS = {
    'title': (22141, 'UI/Menu/MainPanel/PressStart'),
    'settings': (22148, 'UI/Menu/MainPanel/Settings'),
    'apply': (22051, 'UI/Menu/Buttons/Apply'),
    'newHome': (22138, 'UI/Menu/MainPanel/NewGame'),
    'openingChoice': (7079, 'Generated/DilemmasConfig/Dilemmas/Main Scenario + GAME ENDING EVENTS/Entries/Intro/Choices/And so it begins/Text'),
    'ok': (21981, 'UI/Buttons/Ok'),
    'bookOfLaws': (22611, 'UI/OtherPanels/Sociotech/Title'),
    'signLaw': (22608, 'UI/OtherPanels/Sociotech/Sign'),
    'workingHours': (22765, 'UI/SelectionPanel/Controls/EmploymentManagement/WorkRigor/WorkingHours'),
}


def validate_install(checkpoint, build_path):
    auth = checkpoint.get('runtimeAuthorization', {})
    if auth.get('ownerAuthorizationEvidence') != 'Authorize the final isolated runtime test':
        raise ValueError('Final muted Czech runtime requires separate owner authorization')
    accepted = checkpoint['independentEditorialReview'].get('acceptance')
    if accepted is None:
        raise ValueError('Final runtime requires independent Czech editorial acceptance')
    report = load(build_path.read_bytes())
    assert report['locale'] == 'cs' and report['editorialAcceptance'] == accepted
    assert report['target'] == checkpoint['draft']['compiledLang']
    package_ref = report['package']
    package = ROOT / package_ref['path']
    assert package.name == 'frostpunk-cs-vn-1.6.1.zip' and file_sha(package) == package_ref['sha256']
    with ZipFile(package) as archive:
        manifest_raw = archive.read('manifest.json')
    assert sha(manifest_raw) == report['packageManifestSha256']
    manifest = load(manifest_raw)
    assert manifest['runtimeName'] == 'CzechVN' and manifest['displayName'] == 'Čeština (VN)'
    assert manifest['editorialAcceptance'] == accepted
    receipt = load(pinned(report['installationReadBack']))
    assert receipt['package'] == package_ref and receipt['readBack'] == receipt['installation'] == 'passed'
    app = (ROOT / receipt['app']).resolve(strict=True)
    assert app == build_path.parent / 'installation-test/Frostpunk.app'
    assert state(app, manifest) == 'installed'
    verify_signature(app)
    require_closed(app)
    return report, receipt, app


def previous_apply(folder, package_ref, app):
    assert folder.parent == RUNTIME and folder.is_dir()
    setup = load((folder / 'setup.json').read_bytes())
    process = load((folder / 'process-final.json').read_bytes())
    apply = load((folder / 'phase-passed.json').read_bytes())
    assert setup['app'] == str(app) and setup['package'] == package_ref and setup['phase'] == 'apply'
    assert process['exitCode'] == 0 and process['executable'] == str(app / 'Contents/MacOS/Frostpunk')
    assert apply['name'] == 'CzechVN'
    profile = folder / CONFIG
    assert file_sha(profile) == apply['configSha256'] and profile.read_bytes().count(b'CzechVN') == 1
    return profile, {'applyConfigSha256': apply['configSha256'], 'previousProcess': process['pid'],
                     'previousApply': ref(folder / 'phase-passed.json')}


def expected_anchors(target_ref):
    rows = parse_lang(pinned(target_ref))
    result = {}
    for name, (ordinal, key) in ANCHORS.items():
        row = rows[ordinal]
        assert row['ordinal'] == ordinal and row['key'] == key and row['value'].strip()
        result[name] = {'id': f'english.lang:{ordinal}', 'target': row['value']}
    return result


def prepare(build_path, output, from_apply):
    assert output.parent == RUNTIME and not output.exists()
    assert (ROOT / 'dist') in build_path.parents and build_path.name == 'build.json'
    checkpoint = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']['cs']
    report, _, app = validate_install(checkpoint, build_path)
    anchors = expected_anchors(report['target'])
    assert all(file_sha(HELPER_SOURCE / name) == digest for name, digest in HELPERS.items())
    profile, prior = (None, {}) if from_apply is None else previous_apply(from_apply, report['package'], app)
    phase = 'apply' if profile is None else 'restart'
    home = output / 'home'
    sandbox = (
        '(version 1)\n(allow default)\n(deny file-write*)\n'
        f'(allow file-write* (subpath {json.dumps(str(home))}) (literal "/dev/null"))\n(deny network*)\n'
    )
    output.mkdir()
    home.mkdir()
    (output / 'previews').mkdir()
    for name, digest in HELPERS.items():
        target = shutil.copy2(HELPER_SOURCE / name, output / name)
        assert file_sha(Path(target)) == digest
    if profile is not None:
        config = output / CONFIG
        config.parent.mkdir(parents=True)
        shutil.copy2(profile, config)
        assert file_sha(config) == prior['applyConfigSha256']
    profile_path = output / 'game.sb'
    profile_path.write_text(sandbox, encoding='utf-8')
    data = {
        'schemaVersion': 1, 'locale': 'cs', 'phase': phase, 'app': str(app), 'package': report['package'],
        'installationReadBack': report['installationReadBack'], 'authorization': checkpoint['runtimeAuthorization'],
        'launcher': ref(output / 'run_isolated_probe.py'), 'sandbox': ref(profile_path), 'helpers': HELPERS.copy(),
        'expectedAnchors': anchors,
        'boundary': 'Prepared only. No game process started.', **prior,
    }
    with (output / 'setup.json').open('xb') as stream:
        stream.write(encode(data))
    return output / 'setup.json'


def main():
    if not __debug__:
        raise RuntimeError('Runtime preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--from-apply', type=Path)
    args = parser.parse_args()
    from_apply = args.from_apply.resolve() if args.from_apply else None
    print(prepare(args.build.resolve(), args.output.resolve(), from_apply))


if __name__ == '__main__':
    main()
