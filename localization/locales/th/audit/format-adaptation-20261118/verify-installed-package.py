#!/usr/bin/env python3
"""Install and read back the accepted Thai ZIP in a fresh disposable bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path('/Users/antonkrutov/Desktop/frostpunk')
sys.path.insert(0, str(ROOT / 'tools'))
from build_th_probe import CONFIG, DESCRIPTOR, pinned
from build_th_vn_package import RESOURCES, verify_common, verify_localizations
from build_th_corpus_font import file_ref
from frostpunk_assets import archive_records, parse_lang
from frostpunk_custom_locales import custom_project_config
from ru_vn_installer import require_closed, sha, state, verify_signature


def call(install, app, apply=False):
    command = [sys.executable, '-B', str(install)]
    if apply:
        command.append('--apply')
    return subprocess.run([*command, str(app)], check=False, capture_output=True, text=True)


def successful(result):
    result.check_returncode()
    return json.loads(result.stdout)


def main():
    if not __debug__:
        raise RuntimeError('Installation read-back requires active assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--source-app', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert Path.cwd() == ROOT
    build_path, source, output = (path.resolve() for path in (args.build,args.source_app,args.output))
    dist = ROOT / 'dist'
    assert build_path.is_relative_to(dist) and output.is_relative_to(dist) and output != dist
    assert source.is_dir() and source.name == 'Frostpunk.app' and source not in output.parents
    assert not output.exists()
    build = json.loads(build_path.read_bytes())
    acceptance = json.loads(pinned(build['editorialAcceptance']))
    corpus = json.loads(pinned(build['corpus']))
    font = json.loads(pinned(build['font']))
    assert build['status'] == 'editorial-accepted' and acceptance['status'] == 'accepted'
    assert acceptance['target'] == corpus['target'] == font['target']
    assert acceptance['corpus'] == build['corpus'] and acceptance['fontCoverage'] == build['font']
    source_resources = source / RESOURCES
    cfg = json.loads(CONFIG.read_bytes())
    locales = [*cfg['probe']['previousLocales'], cfg['runtimeIdentity']]
    package = ROOT / build['package']['path']
    assert package.name == 'frostpunk-th-vn-1.6.1.zip'
    assert sha(package) == build['package']['sha256']
    checksum = pinned(build['checksum']).decode('ascii')
    assert checksum == f"{build['package']['sha256']}  {package.name}\n"

    with ZipFile(package) as archive:
        raw = archive.read('manifest.json')
        assert hashlib.sha256(raw).hexdigest() == build['packageManifestSha256']
        manifest = json.loads(raw)
        assert manifest['packageStatus'] == 'editorial-accepted'
        assert manifest['editorialAcceptance']['targetSha256'] == acceptance['target']['sha256']
        assert manifest['editorialAcceptance']['sha256'] == build['editorialAcceptance']['sha256']
        assert manifest.get('protectedFormatAuthorization') == acceptance.get('protectedFormatAuthorization')
        assert manifest.get('approvedProtectedFormats', []) == acceptance.get('approvedProtectedFormats', [])
        constraints = [json.loads(pinned(reference))
                       for reference in acceptance.get('retainedSourceConstraints', [])]
        limitations = [record['knownLimitation'] for record in constraints]
        assert manifest['textLimitations'] == limitations
        readme = archive.read('README.txt').decode('utf-8')
        assert all(limitation in readme for limitation in limitations)
        assert manifest['runtimeName'] == locales[-1]['name']
        assert manifest['displayName'] == locales[-1]['nativeName']
        assert state(source, manifest) == 'original'
        verify_signature(source)
        expected = set(manifest['payloadHashes']) | set(manifest['fontLicenses'])
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert set(names) == expected | {'README.txt','manifest.json','install.py'}
        assert archive.testzip() is None
        output.mkdir()
        extracted = output / 'extracted'
        archive.extractall(extracted)
    for name, digest in manifest['fontLicenses'].items():
        assert sha(extracted / name) == digest

    app = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp','-cRP',str(source),str(app)], check=True)
    require_closed(app)
    install = extracted / 'install.py'
    preflight = successful(call(install, app))
    assert preflight['state'] == 'original'
    bad = extracted / 'payload/common.str'
    original = bad.read_bytes()
    bad.write_bytes(original + b'\x00')
    denied = call(install, app, apply=True)
    assert denied.returncode == 1 and denied.stderr.strip() == 'ERROR: Package payload differs: payload/common.str'
    assert state(app, manifest) == 'original'
    assert not list(output.glob('Frostpunk.app.VN-backup-*'))
    bad.write_bytes(original)
    actual = successful(call(install, app, apply=True))
    assert actual['status'] == 'installed' and state(app, manifest) == 'installed'
    verify_signature(app)
    backup = Path(actual['backup'])
    assert backup.parent == output
    for name, rule in manifest['files'].items():
        if rule['source'] is not None:
            assert sha(backup / 'original' / name) == rule['source']

    resources = app / RESOURCES
    archive = {f'localizations.{suffix}': (resources / f'localizations.{suffix}').read_bytes()
               for suffix in ('dat','idx','str')}
    english, thai = pinned(corpus['source']), pinned(corpus['target'])
    if manifest.get('protectedFormatAuthorization'):
        authorization = json.loads(pinned(manifest['protectedFormatAuthorization']))
        english_rows, thai_rows = parse_lang(english), parse_lang(thai)
        for rule in authorization['adaptations']:
            index = int(rule['id'].split(':')[1])
            assert english_rows[index]['key'] == thai_rows[index]['key'] == rule['key']
            assert english_rows[index]['value'] == rule['source']
            assert thai_rows[index]['value'] == rule['target']
    verify_localizations(source_resources, archive, english, thai, locales, build['retainedLocalizations'])
    source_config, = [pinned(i) for i in cfg['source']['inputs'] if i['path'].endswith('/project.configbin')]
    base = ROOT / cfg['probe']['baseApp']
    verify_common(resources, archive_records(base / RESOURCES, 'common'),
                  custom_project_config(source_config, locales), font['bitmapResource'], pinned(font['bitmap']))
    descriptor = json.loads((app / DESCRIPTOR).read_bytes())
    assert all(descriptor['languages'][item['name']]['guidHex'] == item['guidHex'] for item in locales)
    repeat = successful(call(install, app, apply=True))
    assert repeat == {'status':'already installed'} and state(app, manifest) == 'installed'
    assert state(source, manifest) == 'original'
    receipt = {
        'schemaVersion':1, 'package':build['package'], 'build':file_ref(build_path),
        'manifestSha256':build['packageManifestSha256'], 'editorialAcceptance':build['editorialAcceptance'],
        'app':str(app.relative_to(ROOT)), 'preflight':preflight, 'corruptPayloadRejection':denied.stderr.strip(),
        'installation':actual, 'repeatInstallation':repeat, 'vendorStateAfter':'original',
        'builtInLanguagesPreservedByteExact':15, 'englishOriginalRecordBodiesPreserved':23475,
        'englishCustomAutonyms':4, 'previousVNPackPayloadsPreservedByteExact':3,
        'retainedTextLimitations':limitations,
        'approvedProtectedFormats':manifest.get('approvedProtectedFormats', []),
        'sourceUnits':23479, 'runtimeIdentity':locales[-1], 'runtime':'not-run', 'gameLaunches':0,
    }
    with (output / 'receipt.json').open('x') as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(output / 'receipt.json')


if __name__ == '__main__':
    main()
