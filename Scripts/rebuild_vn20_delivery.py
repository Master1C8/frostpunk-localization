#!/usr/bin/env python3
"""Reproduce a pinned Frostpunk VN20 release from its verified archival ZIP."""
import argparse
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from restore_archival_inputs import relative, sha

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from build_es419_vn_package import verified_payload
from ru_vn_installer import apply, state, verify_signature

WINDOWS_PE_EPOCH = '1795986719'


def verified_members(archive, target, expected):
    names = [member.filename for member in archive.infolist()]
    if len(set(names)) != len(names) or set(names) != expected.keys():
        raise ValueError('Release ZIP member inventory differs')
    for member in archive.infolist():
        path = target / relative(member.filename)
        data = archive.read(member)
        if hashlib.sha256(data).hexdigest() != expected[member.filename]:
            raise ValueError(f'Release ZIP member differs: {member.filename}')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def windows_payload(package, scratch, fingerprints):
    installer = scratch / 'windows-build'
    subprocess.run(
        [sys.executable, '-B', str(ROOT / 'installer/build.py'), 'windows',
         '--output', str(installer), '--package', str(package / 'Localization'),
         '--manifest-sha256', fingerprints['Localization/manifest.json']],
        env={**os.environ, 'SOURCE_DATE_EPOCH': WINDOWS_PE_EPOCH}, check=True,
    )
    with ZipFile(installer / 'frostpunk-installer-windows-release.zip') as build:
        return {name: build.read(name) for name in build.namelist()}


def macos_payload(package, scratch, stock):
    manifest = json.loads((package / 'manifest.json').read_bytes())
    if state(stock, manifest) != 'original':
        raise ValueError('Use an exact stock GOG Frostpunk.app')
    verify_signature(stock)
    mod = scratch / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(stock), str(mod)], check=True)
    if apply(mod, package, manifest)['status'] != 'installed':
        raise ValueError('The recovered installer did not apply to the exact stock app')
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(mod)], check=True)
    if state(mod, manifest) != 'installed':
        raise ValueError('The rebuilt macOS installer target differs')
    verify_signature(mod)
    return verified_payload(stock, mod, manifest)


def rebuild(platform, archive_path, output, stock, pin):
    output = output.parent.resolve() / output.name
    if output.exists() or output.is_symlink():
        raise ValueError('Use a new release output ZIP')
    if archive_path.stat().st_size != pin['bytes'] or sha(archive_path) != pin['archiveSha256']:
        raise ValueError('Recovery archive differs from the pinned delivery')
    if not output.parent.is_dir() or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Choose an existing generated output directory under dist/')
    expected = pin['files']
    with TemporaryDirectory(prefix='.vn20-rebuild-', dir=output.parent) as work:
        scratch = Path(work)
        package = scratch / 'recovered'
        package.mkdir()
        artifact = scratch / 'release.zip'
        with ZipFile(archive_path) as reference:
            verified_members(reference, package, expected)
            if platform == 'windows':
                rebuilt = windows_payload(package, scratch, expected)
            else:
                rebuilt = macos_payload(package, scratch, stock)
            if not rebuilt.keys() <= expected.keys():
                raise ValueError('New files appeared in the rebuilt package')
            with ZipFile(artifact, 'x') as release:
                for member in reference.infolist():
                    name = member.filename
                    data = rebuilt[name] if name in rebuilt else (package / name).read_bytes()
                    if hashlib.sha256(data).hexdigest() != expected[name]:
                        raise ValueError(f'Rebuilt member differs: {name}')
                    release.writestr(copy(member), data, compress_type=member.compress_type, compresslevel=6)
        if sha(artifact) != pin['archiveSha256']:
            raise ValueError('Rebuilt archive bytes differ from the pinned release')
        os.link(artifact, output)
    return pin['archiveSha256']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('platform', choices=('windows', 'macos'))
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stock', type=Path, help='Exact stock GOG Frostpunk.app for macOS')
    parser.add_argument('--pins', type=Path, default=ROOT / 'archival-deliveries-20261130.json')
    args = parser.parse_args()
    if (args.platform == 'macos') != bool(args.stock):
        parser.error('Supply --stock for macOS only')
    delivery, = (row for row in json.loads(args.pins.read_bytes())['inputs']
                 if row['id'] == args.platform + '-vn-20261130')
    checksum = rebuild(args.platform, args.archive.resolve(), args.output.absolute(),
                       args.stock.resolve() if args.stock else None, delivery)
    print(f'Byte-exact {args.platform} release SHA-256 {checksum}')


if __name__ == '__main__':
    main()
