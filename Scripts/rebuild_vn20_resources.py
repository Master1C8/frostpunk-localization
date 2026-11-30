#!/usr/bin/env python3
"""Regenerate the Frostpunk VN20 resources and Windows bridge from pinned inputs."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

from restore_archival_inputs import ROOT, sha

sys.path.insert(0, str(ROOT / 'tools'))
from frostpunk_archive_overlay import records_from_bytes
from frostpunk_assets import digest, read_payload
from frostpunk_language_pack import parse_pack

SOURCES = Path(__file__).with_name('vn20-source')
STAGES = (
    'build-windows-text-catalog', 'prepare-project-bindings', 'recover-new-font-inputs',
    'prepare-greek-playfair', 'build-windows-resource-candidate-greek', 'rebuild-macos-text',
    'build-macos-resource-candidate-greek',
)


def stage_packs(archive, out):
    pins = json.loads((ROOT / 'archival-deliveries-20261130.json').read_bytes())
    mac, = (pin for pin in pins['inputs'] if pin['id'] == 'macos-vn-20261130')
    if sha(archive) != mac['archiveSha256']:
        raise ValueError('Mac release used as the LNGP source differs')
    catalog_file = SOURCES / 'packed-language-inputs.json'
    catalog = json.loads(catalog_file.read_bytes())
    inputs = json.loads((ROOT / 'localization/discovery/installation.json').read_bytes())
    prefix, = (row['size'] for row in inputs['files'] if row['path'].endswith('/Resources/localizations.dat'))
    with ZipFile(archive) as release:
        files = {f'localizations.{ext}': release.read('payload/localizations.'+ext) for ext in ('idx', 'str')}
        files['localizations.dat'] = bytes(prefix) + release.read('payload/localizations.dat.append')
    records = {row['name']:row for row in records_from_bytes(files, 'localizations') if row['name'].endswith('.lngp')}
    if len(records) != 20 or records.keys() != {row['filename'] for row in catalog.values()}:
        raise ValueError('Pinned Mac pack set differs')
    out.mkdir()
    for row in catalog.values():
        record = records[row['filename']]
        if record['offset'] < prefix:
            raise ValueError('Custom pack points into the stock prefix')
        data = read_payload(io.BytesIO(files['localizations.dat']), record)
        pack = parse_pack(data)
        if (digest(data), pack['name'], pack['guid']) != (row['sha256'], row['runtimeName'], row['guid']):
            raise ValueError(f'Packed locale differs: {row["filename"]}')
        (out / row['filename']).write_bytes(data)
    shutil.copyfile(catalog_file, out / 'catalog.json')


def stage_playfair(archives, out):
    receipt = SOURCES / 'greek-playfair-input.json'
    pin = json.loads(receipt.read_bytes())
    block = pin['block']
    source = archives / Path(block['path']).name
    if sha(source) != block['archiveSha256']:
        raise ValueError('Greek QA variant archive differs')
    with ZipFile(source) as archive:
        data = archive.read(block['member'])
    if len(data) != pin['compressedBytes'] or hashlib.sha256(data).hexdigest() != pin['sha256']:
        raise ValueError('Greek font payload differs')
    out.mkdir()
    shutil.copyfile(receipt, out / 'receipt.json')
    (out / 'playfair.ttf.binfont').write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('output','macos-release','macos-stock','windows-stock','archives'):
        parser.add_argument('--'+flag,type=Path,required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.parent != ROOT / 'dist' or out.exists():
        parser.error('Use a fresh direct subdirectory of the canonical dist/')
    out.mkdir()
    (out/'inputs').symlink_to(args.archives.resolve(), target_is_directory=True)
    (out/'windows-stock').symlink_to(args.windows_stock.resolve(), target_is_directory=True)
    restored = out/'restored-macos'
    restored.mkdir()
    (restored/'Frostpunk.app').symlink_to(args.macos_stock.resolve(), target_is_directory=True)
    for name in (*[stage+'.py' for stage in STAGES], 'resume.json'):
        shutil.copyfile(SOURCES/name, out/name)
    stage_packs(args.macos_release.resolve(), out/'candidate-locale-catalog')
    stage_playfair(args.archives.resolve(), out/'greek-playfair-qa-input')
    for stage in STAGES:
        subprocess.run([sys.executable,'-B',str(out/(stage+'.py'))], check=True,
                       env={**os.environ,'PYTHONPATH':str(ROOT/'tools')})
    text = out/'candidate-windows-text'
    subprocess.run([
        'x86_64-w64-mingw32-gcc','-std=c11','-O2','-Wall','-Wextra','-Werror','-shared',
        '-I',str(text),'-DFROSTPUNK_LOCALE_REGISTRY_HEADER="locale-registry.inc"',
        'native/locale-bridge/windows/locale_bridge.c','native/locale-bridge/windows/dinput8.def',
        '-Wl,--no-insert-timestamp,--image-base=0x27e5f0000','-o',str(text/'dinput8.dll'),
    ], cwd=ROOT, check=True)


if __name__ == '__main__':
    main()
