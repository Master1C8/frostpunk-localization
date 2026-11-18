#!/usr/bin/env python3
"""Freeze the bound, signed es-419 candidate as a checked local installer."""
import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import zipfile

from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RU_DELIVERY, pinned
from ru_vn_installer import sha as file_sha, state, verify_signature


def appended_bytes(source, target, limit=-1):
    with source.open('rb') as original, target.open('rb') as installed:
        for chunk in iter(lambda:original.read(4*1024*1024), b''):
            if installed.read(len(chunk)) != chunk:
                raise ValueError(f'Original archive prefix differs: {target.name}')
        appended = installed.read(limit)
        if limit >= 0 and len(appended) != limit:
            raise ValueError(f'Packaged archive append is short: {target.name}')
        return appended


def verified_payload(source, target, manifest):
    payload = {}
    for relative, rule in manifest['files'].items():
        if 'mode' in rule:
            assert (target/relative).stat().st_mode & 0o777 == rule['mode']
        if 'append' in rule:
            picker = rule.get('appendPickerFont')
            limit = picker['packagedTailBytes'] if picker else -1
            payload[rule['append']] = appended_bytes(source/rule['copySource'], target/relative, limit)
        elif 'copySource' in rule:
            assert file_sha(source/rule['copySource']) == rule['target']
        else:
            payload[rule['payload']] = (target/relative).read_bytes()
    assert payload.keys() == manifest['payloadHashes'].keys()
    return payload


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--source-app', type=Path, required=True)
    parser.add_argument('--russian-package', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    app, source, russian, output = (path.resolve() for path in
                                     (args.app, args.source_app, args.russian_package, args.output))
    archive = output.with_name(output.name+'.zip')
    checksum = archive.with_suffix('.zip.sha256')
    receipt_path = output.with_name(output.name+'-build.json')
    dist = ROOT/'dist'
    if not (app.is_relative_to(dist) and output.is_relative_to(dist)) or output == dist:
        raise ValueError('Use the bound candidate app and a new package path under dist/')
    if app == source or any(path.exists() for path in (output, archive, checksum, receipt_path)):
        raise ValueError('Use distinct apps and new package outputs')
    binding_path = app.parent/'spanish-binding.json'
    binding = load(binding_path.read_bytes())
    assert binding['app'] == str(app.relative_to(ROOT))
    russian_binding = load(RU_DELIVERY.read_bytes())
    russian_raw = (russian/'manifest.json').read_bytes()
    assert sha(russian_raw) == russian_binding['manifestSha256'] == binding['russianManifestSha256']
    accepted = load(russian_raw)
    assert state(source, accepted) == 'original'
    verify_signature(source)
    manifest = deepcopy(accepted)
    locale = binding['locale']
    manifest.update(displayName=locale['nativeName'], runtimeName=locale['name'],
                    customLocales=[{'runtimeName':accepted['runtimeName'],'displayName':accepted['displayName']},
                                   {'runtimeName':locale['name'],'displayName':locale['nativeName'],
                                    'guidHex':locale['guidHex']}],
                    editorialCandidate=binding['draft'], nativeDraft=binding['nativeDraft'])
    acceptance_ref = binding.get('editorialAcceptance')
    if acceptance_ref is not None:
        acceptance = load(pinned(acceptance_ref))
        assert (acceptance['locale'], acceptance['status']) == ('es-419', 'accepted')
        assert acceptance['corpus'] == binding['candidate'] and acceptance['target'] == binding['draft']
        manifest['editorialAcceptance'] = {
            'sha256':acceptance_ref['sha256'],
            'reviewerModel':acceptance['reviewerModel'],
            'targetSha256':acceptance['target']['sha256'],
        }
    for record in binding['files']:
        rule = manifest['files'][record['path']]
        assert rule['target'] == record['before']
        rule['target'] = record['after']
    for relative, digest in binding['signedFileSha256'].items():
        manifest['files'][relative]['target'] = digest
    assert manifest['builtInSlotsReplaced'] == 0
    assert state(app, manifest) == 'installed'
    verify_signature(app)
    payload = verified_payload(source, app, manifest)
    manifest['payloadHashes'] = {name:sha(raw) for name,raw in payload.items()}
    installer = ROOT/'tools/ru_vn_installer.py'
    output.mkdir(parents=True)
    for name, raw in payload.items():
        member = output/name
        member.parent.mkdir(parents=True, exist_ok=True)
        with member.open('xb') as stream:
            stream.write(raw)
    shutil.copy2(installer, output/'install.py')
    manifest_raw = encode(manifest)
    (output/'manifest.json').write_bytes(manifest_raw)
    editorial_status = ('Independent text review passed. Game checks were performed on the earlier candidate.\n'
                        'Further game testing stopped at the owner request.'
                        if acceptance_ref is not None else
                        'Local candidate pending independent editorial acceptance.')
    (output/'README.txt').write_text(f'''Frostpunk GOG macOS 1.6.1
Separate languages: {locale['nativeName']} and {accepted['displayName']}
{editorial_status}

Close the game. Use an unmodified copy of the exact GOG macOS x86_64 build.
Check:   python3 install.py "/path/to/Frostpunk.app"
Install: python3 install.py --apply "/path/to/Frostpunk.app"

Open Frostpunk, choose the language in Settings, and use Apply. Both built-in
Spanish and built-in Russian stay available. The installer preserves the
original executable in Contents/Resources/VNLocalizations and retains a
checksummed sibling backup. The local ad-hoc signature is for the mod.

To restore with Frostpunk closed, copy the backup's original/Contents over the
game Contents. Remove only the new files listed with a null source in the
package manifest. Preserve the backup until the restored build verifies.
''', encoding='utf-8')
    files = sorted(path for path in output.rglob('*') if path.is_file())
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipped:
        for path in files:
            name = str(path.relative_to(output))
            entry = zipfile.ZipInfo(name, date_time=(2026, 11, 12, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (path.stat().st_mode & 0o777) << 16
            zipped.writestr(entry, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(archive) as zipped:
        assert zipped.namelist() == [str(path.relative_to(output)) for path in files]
        assert zipped.testzip() is None
        for path in files:
            assert zipped.read(str(path.relative_to(output))) == path.read_bytes()
    zip_sha = file_sha(archive)
    checksum.write_text(f'{zip_sha}  {archive.name}\n', encoding='ascii')
    receipt = {
        'path':str(archive.relative_to(ROOT)), 'sha256':zip_sha,'bytes':archive.stat().st_size,
        'manifestSha256':sha(manifest_raw),'installerSha256':file_sha(installer),
        'bindingSha256':file_sha(binding_path),'candidateLang':binding['draft'],
        'builtInSlotsReplaced':0,'status':'ZIP content and exact base and candidate trees verified. Acceptance pending.',
    }
    if acceptance_ref is not None:
        receipt['editorialAcceptance'] = acceptance_ref
        receipt['status'] = 'ZIP content and exact base and installed trees verified. Independent text review accepted.'
    receipt_path.write_bytes(encode(receipt))
    print(archive)


if __name__ == '__main__':
    main()
