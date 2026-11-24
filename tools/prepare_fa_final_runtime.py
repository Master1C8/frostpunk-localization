#!/usr/bin/env python3
"""Prepare guarded picker or restart QA for the accepted Persian installer ZIP."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

from build_fa_cumulative_bridge import CHECKPOINT, ROOT, encode, pin, ref, sha
from prepare_hu_final_runtime import REFERENCES as MENU_REFERENCES
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature


RUNTIME = ROOT / 'localization/runtime'
TEMPLATE = RUNTIME / 'fa-synthetic-renderer-fresh-profile-20261124'
APPLY_DRIVER = '46d47fd2183ff5be6fd7a70db25d2dc656851fe6c61118fda1d2469d1af8b64c'
CONFIG = Path('home/Library/Application Support/11bitstudios/Frostpunk/config.bin')
REFERENCES = {name: MENU_REFERENCES[name] for view in ('menu', 'settings', 'title-ready')
              for name in (view + '.png', view + '.ocr.json')}
HELPERS = {
    'run_isolated_probe.py': 'fb2f8aebf6c0a5f766be2b9f83328f2679b61b53f94b9297bf5742074c2eacdd',
    'native-probe': '2a35d7fee5079981f50ef4de90a35648b70071ed4a65f5af0c36f31b997b8137',
    'background-input': '89fa7739b856fd10cd8cbac69ac2beabf6121197020c6a17df1f9bef4f4c3be6',
    'openal-silent.dylib': 'c66ae458203691bb1e272f4e24e3616aef905a4ab105ce1952b16b186889941b',
    'sdl-queued-input.dylib': '151c52a7d496593345926710f91b3a53fafe4673f2fe9e1a78a3a9dd378c0f2c',
}


def picker_driver():
    driver = pin({'path': TEMPLATE / 'drive-apply.py', 'sha256': APPLY_DRIVER}).decode()
    replacements = {
        'assert len(indexes)==12 and set(indexes.values())==set(range(16,28))':
            "expected=set(read(r/'setup.json')['customRuntimeNames'])\n"
            "    assert set(indexes)==expected and set(indexes.values())==set(range(16,16+len(expected)))",
        'assert 1<=steps<=12': 'assert 1<=steps<=len(expected)',
        "    config=r/'home/Library/Application Support/11bitstudios/Frostpunk/config.bin'":
            """    gate=time.monotonic()+120
    while time.monotonic()<gate and not (r/'apply.request').exists():
        time.sleep(0.5)
    assert (r/'apply.request').exists(), 'Picker verification timed out'
    config=r/'home/Library/Application Support/11bitstudios/Frostpunk/config.bin'""",
    }
    for old, new in replacements.items():
        assert driver.count(old) == 1, old
        driver = driver.replace(old, new, 1)
    compile(driver, 'drive-apply.py', 'exec')
    return driver.encode()


def prepare(output, previous_apply):
    locale = json.loads(CHECKPOINT.read_bytes())['locales']['fa']
    packaging = locale['package']
    if 'final' not in packaging:
        raise ValueError('Exact Persian runtime requires the accepted final ZIP.')
    final = packaging['final']
    authorization = packaging['finalRuntimeAuthorization']
    package = final['package']
    assert authorization['authorized'] is True and authorization['ownerResponse'].strip()
    assert authorization['package'] == package
    proof = json.loads(pin(final['integrityVerification']))
    assert proof['package'] == package and proof['independentEditorialReview'] == 'accepted'
    anchors = json.loads(pin(final['runtimeAnchors']))
    assert anchors['package'] == package and anchors['integrity'] == final['integrityVerification']
    zip_path = ROOT / package['path']
    assert file_sha(zip_path) == package['sha256']
    with ZipFile(zip_path) as archive:
        raw = archive.read('manifest.json')
    assert sha(raw) == final['packageManifestSha256']
    manifest = json.loads(raw)
    assert manifest['packageStatus'] == 'editorial-accepted' and manifest['runtimeName'] == 'PersianVN'
    assert manifest['editorialAcceptance'] == locale['editorial']['independentAcceptance']
    install = json.loads(pin(final['installationReadBack']))
    assert install['package'] == package and install['installation'] == install['readBack'] == 'passed'
    reference_app = (ROOT / install['app']).resolve(strict=True)
    assert reference_app == zip_path.parent / 'installation-test/Frostpunk.app'
    config = None
    details = {}
    if previous_apply:
        assert previous_apply.parent == RUNTIME
        prior = json.loads((previous_apply / 'setup.json').read_bytes())
        stopped = json.loads((previous_apply / 'process-final.json').read_bytes())
        applied = json.loads((previous_apply / 'phase-passed.json').read_bytes())
        app = Path(prior['app']).resolve(strict=True)
        assert app == previous_apply / 'Frostpunk.app' and prior['phase'] == 'apply'
        assert prior['package'] == package and applied['name'] == 'PersianVN'
        assert stopped['executable'] == str(app / 'Contents/MacOS/Frostpunk')
        config = (previous_apply / CONFIG).read_bytes()
        assert sha(config) == applied['configSha256'] and config.count(b'PersianVN') == 1
        details = {
            'priorPID': stopped['pid'], 'configSha256': sha(config),
            'previousApply': ref(previous_apply / 'phase-passed.json'),
            'previousProcess': ref(previous_apply / 'process-final.json'),
        }
    else:
        app = reference_app
    require_closed(app)
    verify_signature(app)
    assert state(app, manifest) == 'installed'
    for name, digest in HELPERS.items():
        pin({'path': TEMPLATE / name, 'sha256': digest})
    if previous_apply is None:
        for name, digest in REFERENCES.items():
            pin({'path': TEMPLATE / 'reference' / name, 'sha256': digest})
        driver = picker_driver()

    output.mkdir()
    home = output / 'home'
    home.mkdir()
    (output / 'previews').mkdir()
    for name in HELPERS:
        shutil.copy2(TEMPLATE / name, output / name)
        assert file_sha(output / name) == HELPERS[name]
    sandbox = (
        '(version 1)\n(allow default)\n(deny file-write*)\n'
        f'(allow file-write* (subpath {json.dumps(str(home))}) (literal "/dev/null"))\n(deny network*)\n'
    )
    (output / 'game.sb').write_text(sandbox, encoding='utf-8')
    if previous_apply is None:
        app = output / 'Frostpunk.app'
        subprocess.run(['/bin/cp', '-cRP', str(reference_app), str(app)], check=True)
        assert state(app, manifest) == 'installed'
        (output / 'reference').mkdir()
        for name in REFERENCES:
            shutil.copy2(TEMPLATE / 'reference' / name, output / 'reference' / name)
            assert file_sha(output / 'reference' / name) == REFERENCES[name]
        (output / 'drive-apply.py').write_bytes(driver)
        details['pickerDriver'] = ref(output / 'drive-apply.py')
    else:
        profile = output / CONFIG
        profile.parent.mkdir(parents=True)
        profile.write_bytes(config)
        assert file_sha(profile) == details['configSha256']
    data = {
        'siteLocale': 'fa', 'app': str(app), 'package': package, 'authorization': authorization,
        'phase': 'restart' if previous_apply else 'apply',
        'customRuntimeNames': [row['runtimeName'] for row in manifest['customLocales']],
        'runtimeAnchors': final['runtimeAnchors'], 'sandbox': ref(output / 'game.sb'),
        'launcher': ref(output / 'run_isolated_probe.py'), 'helpers': HELPERS,
        'boundary': 'Prepared only. The game has not been launched by this command.',
        **details,
    }
    (output / 'setup.json').write_bytes(encode(data))
    return ref(output / 'setup.json')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--from-apply', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.parent != RUNTIME or output.exists():
        parser.error('Choose a fresh localization/runtime directory.')
    print(json.dumps(prepare(output, args.from_apply.resolve() if args.from_apply else None)))
