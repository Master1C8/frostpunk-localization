#!/usr/bin/env python3
"""Restore selected vendor files from a byte-matched owned GOG installation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import zipfile

from restore_private_sources import ROOT, copy_hashed, relative, safe_target, sha


def restore(root, stock, name, pin, package_root=ROOT):
    target = safe_target(root, name)
    vendor_name = relative(pin['stockFile'])
    if vendor_name.parent != Path('.') or pin['mode'] & ~0o777:
        raise ValueError('Invalid stock file pin: ' + name)
    source = stock / vendor_name
    append = pin.get('append')
    source_bytes = append['stockBytes'] if append else pin['bytes']
    if source.is_symlink() or not source.is_file() or source.stat().st_size != source_bytes:
        raise ValueError('Stock file size or type differs: ' + name)
    if os.path.lexists(target):
        if (not target.is_file() or target.stat().st_size != pin['bytes']
                or stat.S_IMODE(target.stat().st_mode) != pin['mode']
                or sha(target) != pin['sha256']):
            raise ValueError('Existing file preserved: ' + name)
        return 'already-present'

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.stock-restore-', dir=target.parent) as temporary:
        staged = Path(temporary) / 'stock'
        digest = hashlib.sha256()
        with source.open('rb') as original, staged.open('xb') as destination:
            copy_hashed(original, destination, [digest])
            if append:
                if digest.hexdigest() != append['stockSha256']:
                    raise ValueError('Stock prefix checksum differs: ' + name)
                package = safe_target(package_root, append['package'])
                if sha(package) != append['packageSha256']:
                    raise ValueError('Pinned package checksum differs: ' + name)
                member_name = str(relative(append['member']))
                with zipfile.ZipFile(package) as container:
                    if container.namelist().count(member_name) != 1:
                        raise ValueError('Pinned append is missing or ambiguous: ' + name)
                    member = container.getinfo(member_name)
                    if stat.S_ISLNK(member.external_attr >> 16):
                        raise ValueError('Pinned append is a symlink: ' + name)
                    with container.open(member) as stream:
                        copy_hashed(stream, destination, [digest])
        if (staged.stat().st_size != pin['bytes'] or digest.hexdigest() != pin['sha256']
                or sha(staged) != pin['sha256']):
            raise ValueError('Stock file checksum differs: ' + name)
        staged.chmod(pin['mode'])
        os.link(staged, safe_target(root, name))
    return 'restored'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=ROOT / 'archival-stock-copies-20261129.json')
    parser.add_argument('--stock-resources', type=Path, required=True)
    parser.add_argument('--package-root', help='Project-relative root containing recovered package inputs')
    parser.add_argument('--rehearse', help='Project-relative generated rehearsal root')
    parser.add_argument('paths', metavar='PATH', nargs='+')
    args = parser.parse_args()
    files = json.loads(args.manifest.read_bytes())['files']
    unknown = set(args.paths) - files.keys()
    if unknown:
        parser.error('Paths missing from the stock index: ' + ', '.join(sorted(unknown)))
    root = ROOT / relative(args.rehearse) if args.rehearse else ROOT
    package_root = ROOT / relative(args.package_root) if args.package_root else ROOT
    stock = args.stock_resources.resolve(strict=True)
    for name in args.paths:
        print(json.dumps({'path': name, 'status': restore(root, stock, name, files[name], package_root)}), flush=True)


if __name__ == '__main__':
    main()
