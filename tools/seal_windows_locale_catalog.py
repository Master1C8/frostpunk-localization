#!/usr/bin/env python3
"""Seal a prepared locale catalog using a read-back receipt from stock Windows."""

import argparse
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from build_windows_locale_catalog import COMMON_INDEX_SHA256, WINDOWS_BASE
from frostpunk_assets import digest, file_digest

ROOT = Path(__file__).resolve().parents[1]
COMMON_DAT_SHA256 = 'ab0219b82434bd48b2aecd363c89faea19e30d68282e5438d3f119981261bb9e'
FILE_SOURCES = {
    'localizations.dat': WINDOWS_BASE['localizations.dat'],
    'localizations.idx': WINDOWS_BASE['localizations.idx'],
    'localizations.str': None,
    'common.dat': COMMON_DAT_SHA256,
    'common.idx': COMMON_INDEX_SHA256,
    'dinput8.dll': None,
}


def seal(catalog, common_receipt, output):
    if output.exists() or output.is_symlink():
        raise ValueError('Use a new output directory')
    prepared = json.loads((catalog / 'catalog.json').read_text())
    receipt = json.loads(common_receipt.read_text())
    source = catalog / 'payload'
    if receipt['commonSourceSha256'] != COMMON_DAT_SHA256:
        raise ValueError('Wrong stock Windows archive in combined hash receipt')
    common_target = receipt['commonTargetSha256']
    if not re.fullmatch('[a-f0-9]{64}', common_target):
        raise ValueError('Missing SHA-256 of installed common.dat')
    files = []
    payload_bytes = 0
    for name, original in FILE_SOURCES.items():
        append = name == 'common.dat'
        resource = name + '.append' if append else name
        path = source / resource
        payload_bytes += path.stat().st_size
        checksum = file_digest(path)
        if append and checksum != receipt['commonPayloadSha256']:
            raise ValueError('The combined hash receipt used a different common archive append')
        file = {'path': name, 'sourceSha256': original,
                'targetSha256': common_target if append else checksum,
                'payload': 'payload/' + resource, 'payloadSha256': checksum}
        if append:
            file['append'] = True
        files.append(file)
    if payload_bytes > 200_000_000:
        raise ValueError('Windows installer payload exceeds 200 MB')
    locales = sorted(entry['isoCode'] for entry in prepared['locales'])
    if not locales or len(set(locales)) != len(locales):
        raise ValueError('Invalid locale list in prepared catalog')
    manifest = dict(schemaVersion=1, game='Frostpunk', platform='GOG Windows x64',
                    contentVersion='1.6.1', gogProductId='1648559910', builtInSlotsReplaced=0,
                    executableSha256=WINDOWS_BASE['Frostpunk.exe'], locales=locales, files=files)
    manifest_bytes = (json.dumps(manifest, indent=2) + '\n').encode()
    manifest_sha = digest(manifest_bytes)
    worker = (ROOT / 'installer/windows/install.ps1').read_text(encoding='utf-8')
    if worker.count('@MANIFEST_SHA256@') != 1:
        raise ValueError('Windows installer worker manifest marker differs')
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.frostpunk-windows-', dir=output.parent) as temporary:
        result = Path(temporary) / 'package'
        localization = result / 'Localization'
        (localization / 'payload').mkdir(parents=True)
        for file in files:
            destination = localization / file['payload']
            shutil.copyfile(source / destination.name, destination)
            if file_digest(destination) != file['payloadSha256']:
                raise ValueError(f'Package copy differs: {destination.name}')
        (localization / 'manifest.json').write_bytes(manifest_bytes)
        (result / 'install.ps1').write_text(worker.replace('@MANIFEST_SHA256@', manifest_sha))
        result.rename(output)
    return manifest_sha, payload_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('catalog', 'common-receipt', 'output'):
        parser.add_argument('--' + flag, type=Path, required=True)
    args = parser.parse_args()
    manifest_sha, size = seal(args.catalog, args.common_receipt, args.output)
    print(f'Manifest SHA-256 {manifest_sha}')
    print(f'Payload bytes {size}')


if __name__ == '__main__':
    main()
