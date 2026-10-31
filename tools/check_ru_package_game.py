#!/usr/bin/env python3
"""Read-only compatibility check shipped with the text package; no installation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def file_sha(path):
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def inspect_game(game, manifest):
    if manifest.get('locale') != 'ru' or manifest.get('runtimeLanguage') != 'Russian':
        raise ValueError('Unsupported package locale binding')
    game = Path(game).expanduser().resolve()
    resources = game/'Contents/Resources' if game.suffix.casefold() == '.app' else game
    actual = {}
    for name in manifest['sourceArchives']:
        path = resources/name
        if not path.is_file() or path.is_symlink():
            return {'status': 'unsupported', 'reason': 'missing or redirected archive', 'file': name}
        actual[name] = file_sha(path)
    if actual == {name: row['sha256'] for name, row in manifest['sourceArchives'].items()}:
        state = 'supported-original'
    elif actual == {name: row['sha256'] for name, row in manifest['targetArchives'].items()}:
        state = 'already-installed'
    else:
        return {'status': 'unsupported', 'reason': 'archive hashes differ; preserve this installation and other mods'}
    custom = resources/'custom_localizations.dat'
    if custom.exists() and custom.stat().st_size:
        return {'status': 'needs-review', 'reason': 'existing custom localization archive may override the package',
                'archiveState': state}
    return {'status': state, 'runtimeLanguage': 'Russian', 'resources': str(resources),
            'installationChanged': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', required=True, type=Path, help='Frostpunk.app or its Resources directory')
    parser.add_argument('--manifest', type=Path, default=Path(__file__).resolve().parent/'manifest.json')
    args = parser.parse_args()
    result = inspect_game(args.game, json.loads(args.manifest.read_bytes()))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['status'] in ('supported-original', 'already-installed') else 2


if __name__ == '__main__':
    sys.exit(main())
