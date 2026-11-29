#!/usr/bin/env python3
"""Restore indexed copies from stock GOG files, Git blobs, or retained files."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import zipfile

from restore_private_sources import ROOT, copy_hashed, relative, safe_target, sha
from restore_qa_metadata import CAPTURE_ATTRIBUTES, attributes


def fingerprint(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def populate(destination, source, stock_root, source_root, digest, package_checks=None):
    if package_checks is None:
        package_checks = {}
    kind = source['kind']
    if kind == 'concatenation':
        for part in source['parts']:
            if part['kind'] not in {'stock', 'package'}:
                raise ValueError('Invalid concatenation source')
            populate(destination, part, stock_root, source_root, digest, package_checks)
        return
    if kind == 'git':
        blob = source['blob']
        if not re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}', blob):
            raise ValueError('Invalid Git blob identity')
        with subprocess.Popen(['git', 'cat-file', 'blob', blob], cwd=ROOT, stdout=subprocess.PIPE) as job:
            copy_hashed(job.stdout, destination, [digest])
            if job.wait():
                raise ValueError('Unable to read Git blob: ' + blob)
        return
    if kind == 'stock' and stock_root is not None:
        base = stock_root
    elif kind == 'retained':
        base = source_root
    elif kind == 'package':
        package = safe_target(source_root, source['path'])
        before = fingerprint(package)
        archived = source['archiveSha256']
        proof = package_checks.get(package)
        if proof is None and sha(package) == archived:
            proof = package_checks[package] = (archived, before)
        if proof != (archived, before):
            raise ValueError('Package checksum differs: ' + str(package))
        member_name = str(relative(source['member']))
        with zipfile.ZipFile(package) as container:
            if container.namelist().count(member_name) != 1:
                raise ValueError('Missing or ambiguous package member: ' + member_name)
            member = container.getinfo(member_name)
            if member.is_dir() or stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError('Unsupported package member: ' + member_name)
            with container.open(member) as stream:
                copy_hashed(stream, destination, [digest])
        if fingerprint(package) != before:
            raise ValueError('Package changed during restoration: ' + str(package))
        return
    else:
        raise ValueError('Missing source root for ' + kind)
    path = base / relative(source['path'])
    if path.resolve() != path or not path.is_file():
        raise ValueError('Missing or redirected source: ' + str(path))
    with path.open('rb') as stream:
        copy_hashed(stream, destination, [digest])


def recorded_attributes(path, wanted):
    observed = attributes(path)
    if 'com.apple.provenance' not in wanted:
        observed.pop('com.apple.provenance', None)
    return observed


def restore(entry, root, stock_root=None, source_root=ROOT):
    name = entry['path']
    target = safe_target(root, name)
    mode = entry['mode']
    wanted = entry.get('xattrs', {})
    if mode & ~0o777 or set(wanted) - CAPTURE_ATTRIBUTES:
        raise ValueError('Unsupported mode or attributes: ' + name)
    if os.path.lexists(target):
        if (not target.is_file() or target.stat().st_size != entry['bytes']
                or stat.S_IMODE(target.stat().st_mode) != mode or sha(target) != entry['sha256']
                or recorded_attributes(target, wanted) != wanted):
            raise ValueError('Existing file preserved: ' + name)
        return 'already-present'
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.exact-restore-', dir=target.parent) as temporary:
        staged = Path(temporary) / 'copy'
        digest = hashlib.sha256()
        with staged.open('xb') as destination:
            populate(destination, entry['source'], stock_root, source_root, digest)
        if (staged.stat().st_size != entry['bytes'] or digest.hexdigest() != entry['sha256']
                or sha(staged) != entry['sha256']):
            raise ValueError('Restored bytes differ: ' + name)
        staged.chmod(mode)
        for key, value in wanted.items():
            hexadecimal = bytes.fromhex(value).hex()
            subprocess.run(['/usr/bin/xattr', '-wx', key, hexadecimal, str(staged)], check=True)
        if recorded_attributes(staged, wanted) != wanted:
            raise ValueError('Attribute readback differs: ' + name)
        os.link(staged, safe_target(root, name))
    return 'restored'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--stock-app', type=Path)
    parser.add_argument('--source-root', help='Project-relative root for retained file copies')
    parser.add_argument('--rehearse', help='Project-relative generated rehearsal root')
    parser.add_argument('--under', help='Restore indexed paths under one project-relative directory')
    parser.add_argument('paths', nargs='*')
    args = parser.parse_args()
    if bool(args.paths) == bool(args.under):
        parser.error('Provide exact paths or one --under directory')
    root = ROOT / relative(args.rehearse) if args.rehearse else ROOT
    source_root = ROOT / relative(args.source_root) if args.source_root else ROOT
    stock_root = args.stock_app.resolve(strict=True) if args.stock_app else None
    requested = {str(relative(name)) for name in args.paths}
    prefix = str(relative(args.under)) + '/' if args.under else None
    with gzip.open(args.index, 'rt', encoding='utf-8') as index:
        selected = [row for line in index if (row := json.loads(line))['path'] in requested
                    or prefix and row['path'].startswith(prefix)]
    paths = {row['path'] for row in selected}
    if not selected or len(selected) != len(paths) or requested - paths:
        parser.error('Missing or ambiguous paths in the index')
    for row in selected:
        status = restore(row, root, stock_root, source_root)
        print(json.dumps({'path': row['path'], 'status': status}), flush=True)


if __name__ == '__main__':
    main()
