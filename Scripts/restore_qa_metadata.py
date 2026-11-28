#!/usr/bin/env python3
"""Restore macOS capture attributes after recovering exact QA PNG bytes."""
import argparse
import json
from pathlib import Path
import stat
import subprocess

from restore_private_sources import ROOT, relative, safe_target, sha

CAPTURE_ATTRIBUTES = {
    'com.apple.FinderInfo', 'com.apple.lastuseddate#PS', 'com.apple.provenance',
    'com.apple.metadata:kMDItemIsScreenCapture',
    'com.apple.metadata:kMDItemScreenCaptureGlobalRect',
    'com.apple.metadata:kMDItemScreenCaptureType',
}


def attributes(path):
    names = subprocess.check_output(['/usr/bin/xattr', str(path)], text=True).splitlines()
    if set(names) - CAPTURE_ATTRIBUTES:
        raise ValueError('Unexpected capture attributes: ' + str(path))
    return {
        name: bytes.fromhex(subprocess.check_output(
            ['/usr/bin/xattr', '-px', name, str(path)], text=True)).hex()
        for name in names
    }


def restore(root, name, pin):
    path = safe_target(root, name)
    if (path.suffix != '.png' or not path.is_file() or path.stat().st_size != pin['bytes']
            or stat.S_IMODE(path.stat().st_mode) != pin['mode'] or sha(path) != pin['sha256']):
        raise ValueError('PNG bytes or mode differ: ' + name)
    wanted = {key: bytes.fromhex(value).hex() for key, value in pin['xattrs'].items()}
    current = attributes(path)
    if set(wanted) - CAPTURE_ATTRIBUTES or any(wanted.get(key) != value for key, value in current.items()):
        raise ValueError('Existing capture attributes preserved: ' + name)
    for key in wanted.keys() - current.keys():
        subprocess.run(['/usr/bin/xattr', '-wx', key, wanted[key], str(path)], check=True)
    if attributes(path) != wanted or sha(path) != pin['sha256']:
        raise ValueError('Capture metadata or file readback differs: ' + name)
    return 'already-present' if wanted == current else 'restored'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metadata', type=Path, default=ROOT / '.build/qa-native-metadata-20261129.json')
    parser.add_argument('--rehearse', help='Project-relative root containing restored PNGs')
    parser.add_argument('paths', metavar='PATH', nargs='+')
    args = parser.parse_args()
    pins = json.loads(args.metadata.read_bytes())['files']
    unknown = set(args.paths) - pins.keys()
    if unknown:
        parser.error('Paths missing from the metadata index: ' + ', '.join(sorted(unknown)))
    root = ROOT / relative(args.rehearse) if args.rehearse else ROOT
    for path in args.paths:
        print(json.dumps({'path': path, 'status': restore(root, path, pins[path])}), flush=True)


if __name__ == '__main__':
    main()
