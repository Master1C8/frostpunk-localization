#!/usr/bin/env python3
"""Rebuild the archived independent-language package without an installed game.

Compile every authored LANG record and native bridge component, verify their
binding to v5, then package the pinned runtime inputs and current installer.
Changed text/native inputs require a new integration/review binding; refuse stale
payload reuse. This command never installs, launches or signs an entire game.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from frostpunk_assets import RECORD, names_from_str, read_payload
from frostpunk_custom_locales import RU, build_russian_archive, custom_project_config


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT / 'dist' or not output.is_relative_to(ROOT / 'dist') or output.exists():
        raise ValueError('Use a new output directory under project dist/')
    run(sys.executable, '-B', 'Scripts/restore_private_sources.py', '--group', 'build-context')
    run(sys.executable, '-B', 'Scripts/restore_archival_inputs.py', '--input', 'current-independent-v5')
    run(sys.executable, '-B', 'tools/build_ru_draft.py')
    draft = load(ROOT / 'localization/locales/ru/build/draft-manifest.json')
    if draft['artifactSha256'] != 'fed0491edc82f2f3a6ab8cf9af17e9d27f83b3302a0962ccbebf7ee9ff83f510':
        raise ValueError('Changed wording compiled; create a new integration/review binding before packaging')
    if (draft['authoredStrings'], draft['totalRecords']) != (23475, 23475):
        raise ValueError('Incomplete authored source')
    payload = ROOT / '.build/accepted-delivery'
    manifest = load(payload / 'manifest.json')
    base = ROOT / 'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents'
    originals = {f'localizations{ext}': (base / f'Resources/localizations{ext}').read_bytes()
                 for ext in ('.dat', '.idx', '.str')}
    rebuilt, _ = build_russian_archive(originals, (ROOT / draft['artifact']).read_bytes())
    for name, data in rebuilt.items():
        if sha(data) != manifest['files']['Contents/Resources/' + name]['target']:
            raise ValueError('Recompiled independent archive differs: ' + name)
    tail = rebuilt['localizations.dat'][len(originals['localizations.dat']):]
    if tail != (payload / 'payload/localizations.dat.append').read_bytes():
        raise ValueError('Recompiled archive append differs')

    # Recompile and verify the small common configuration independently of the
    # 615 MB unchanged DAT prefix. The exact whole-game source/target hashes stay
    # in the package manifest; no synthetic full archive is claimed here.
    config = custom_project_config((ROOT / 'localization/assets/common/project.configbin').read_bytes(), [RU])
    idx = (payload / 'payload/common.idx').read_bytes()
    old_idx = (base / 'Resources/common.idx').read_bytes()
    names = names_from_str((base / 'Resources/common.str').read_bytes())
    common_size = next(r['size'] for r in load(ROOT / 'localization/discovery/installation.json')['files']
                       if r['path'].endswith('/common.dat'))
    selected = []
    for ordinal in range(struct.unpack_from('<Q', idx, 3)[0]):
        start = 11 + ordinal * RECORD.size
        identity, packed, size, offset, flag = RECORD.unpack_from(idx, start)
        if names[identity] != 'project.configbin':
            if idx[start:start + RECORD.size] != old_idx[start:start + RECORD.size]:
                raise ValueError('Unrelated common index changed')
            continue
        selected.append(ordinal)
        data = read_payload(io.BytesIO((payload / 'payload/common.dat.append').read_bytes()),
                            dict(offset=offset-common_size, compressedBytes=packed,
                                 uncompressedBytes=size, compressionFlag=flag, name='project.configbin'))
        if data != config:
            raise ValueError('Recompiled font/language configuration differs')
    if len(selected) != 1:
        raise ValueError('Ambiguous common configuration')

    output.mkdir(parents=True)
    run(sys.executable, '-B', 'native/locale-bridge/build.py', '--output', str(output / 'native'))
    native = load(output / 'native/build.json')
    accepted_native = load(ROOT / 'localization/locales/ru/binding-vn-20261101/delivery-v5/native-build.json')
    if native['sourceSha256'] != accepted_native['sourceSha256']:
        raise ValueError('Changed native source compiled; create a new integration/review binding before packaging')
    for name in ('VNFrostpunkLanguages.dylib', 'FrostpunkVNLauncher'):
        if native['artifacts'][name] != accepted_native['artifacts'][name]:
            raise ValueError('Native production component differs: ' + name)
    run(sys.executable, '-B', 'tools/prepare_ru_vn_engine.py', '--source', str(base / 'MacOS/Frostpunk'),
        '--output', str(output / 'engine'))
    if sha((output / 'engine/Frostpunk.vn-engine').read_bytes()) != manifest['runtimeSha256']:
        raise ValueError('Signing-only runtime differs')

    archive = output / 'frostpunk-russian-vn-1.6.1-independent-v5.zip'
    members = {}
    for path in sorted(payload.rglob('*')):
        if path.is_file():
            name = path.relative_to(payload).as_posix()
            members[name] = (ROOT / 'tools/ru_vn_installer.py').read_bytes() if name == 'install.py' else path.read_bytes()
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in members.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if Path(name).name in
                                 ('FrostpunkVNLauncher', 'VNFrostpunkLanguages.dylib', 'Frostpunk.vn-engine') else 0o644) << 16
            z.writestr(info, data)
    with zipfile.ZipFile(archive) as z:
        if {name: z.read(name) for name in z.namelist()} != members:
            raise ValueError('Package readback differs')
    receipt = dict(status='built-and-readback-verified', package=archive.name,
                   sha256=sha(archive.read_bytes()), bytes=archive.stat().st_size,
                   authoredRecords=23475, sourceAndNativeRecompiled=True,
                   rebuiltIndependentArchiveSha256=sha(rebuilt['localizations.dat']),
                   runtime='not launched; historical v5 title observation only; full gameplay/visual QA unverified')
    (output / 'verification.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
