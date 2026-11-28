#!/usr/bin/env python3
"""Restore alternate paths for verified Frostpunk QA files and packages."""
import argparse
import json
from pathlib import Path

from restore_private_sources import ROOT, relative, safe_target
from restore_stock_copies import restore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=ROOT / 'archival-history-aliases-20261129.json')
    parser.add_argument('--source-root', help='Project-relative root containing recovered originals')
    parser.add_argument('--rehearse', help='Project-relative generated rehearsal root')
    parser.add_argument('paths', metavar='PATH', nargs='+')
    args = parser.parse_args()
    aliases = json.loads(args.manifest.read_bytes())['files']
    unknown = set(args.paths) - aliases.keys()
    if unknown:
        parser.error('Paths missing from the alias index: ' + ', '.join(sorted(unknown)))
    sources = ROOT / relative(args.source_root) if args.source_root else ROOT
    root = ROOT / relative(args.rehearse) if args.rehearse else ROOT
    for name in args.paths:
        pin = aliases[name]
        source = safe_target(sources, pin['source']['path'])
        status = restore(root, source.parent, name, {**pin, 'stockFile': source.name})
        print(json.dumps({'path': name, 'status': status}), flush=True)


if __name__ == '__main__':
    main()
