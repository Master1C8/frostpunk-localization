#!/usr/bin/env python3
"""Build a Windows GOG localization data probe without changing built-in packs."""

import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import struct
import tempfile

from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_assets import HEADER, build_lang, digest, file_digest, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale
from frostpunk_language_pack import add_pack_to_localizations, build_pack, parse_pack

WINDOWS_BASE = {
    'Frostpunk.exe': 'e1ef4ad73339bb93bf1d257150abc0cf6c92b850107266495da041a45463576e',
    'localizations.idx': '9a2fe478d3e9389ec45480880e4986ae0bf112945e81764eab209011e4fe5aa1',
    'localizations.dat': 'b9bc04bb696c95c0fc354694622c11760fb687b1078e008f5545de5f3ac0e983',
}
MAC_ENGLISH = 'de699eadec1bae4a6e538be511cc0569946c6ed29383ddbdcf6115e6095bacd2'
LANGUAGE_LABEL_PREFIX = 'UI/Menu/Settings/LanguageNames/'


def english(files):
    rows = records_from_bytes(files, 'localizations')
    match, = (row for row in rows if row['name'] == 'english.lang')
    return read_payload(io.BytesIO(files['localizations.dat']), match)


def groups(rows):
    result = defaultdict(list)
    for row in rows:
        result[row['key']].append(row)
    return result


def rebind(mac_english, win_english, translated, locale):
    """Reuse a target only when its complete ordered source group is exact."""
    mac = parse_lang(mac_english)
    windows = parse_lang(win_english)
    target = parse_lang(translated)
    key_order = [row['key'] for row in mac]
    if [row['key'] for row in target[:len(mac)]] != key_order:
        raise ValueError('Target LANG must retain the original Mac source key order and multiplicity')
    extras = target[len(mac):]
    if any(not row['key'].startswith(LANGUAGE_LABEL_PREFIX) for row in extras):
        raise ValueError('Target contains an unbound extra record')

    mac_groups = groups(mac)
    win_groups = groups(windows)
    transfer = {}
    windows_only = []
    changed = []
    for key, win_members in win_groups.items():
        mac_members = mac_groups.get(key)
        if mac_members is None:
            windows_only.extend(win_members)
            continue
        if [row['value'] for row in mac_members] != [row['value'] for row in win_members]:
            changed.extend(win_members)
            continue
        for mac_row, win_row in zip(mac_members, win_members):
            transfer[win_row['ordinal']] = target[mac_row['ordinal']]['value']

    result = [
        {'ordinal': row['ordinal'], 'key': row['key'], 'value': transfer.get(row['ordinal'], row['value'])}
        for row in windows
    ]
    label_key = LANGUAGE_LABEL_PREFIX + locale['name']
    if label_key in win_groups:
        raise ValueError('The Windows source already contains the probe identity')
    result.append({'ordinal': len(result), 'key': label_key, 'value': locale['nativeName']})
    binary = build_lang(result)
    if [(r['key'], r['value']) for r in parse_lang(binary)] != [(r['key'], r['value']) for r in result]:
        raise ValueError('The rebound Windows LANG failed read-back')
    return binary, {
        'macRows': len(mac),
        'windowsRows': len(windows),
        'exactSourceRowsReused': len(transfer),
        'windowsOnlyRows': windows_only,
        'changedWindowsRows': changed,
        'macOnlyRows': [row for row in mac if row['key'] not in win_groups],
    }


def build(args):
    if args.output.exists() or args.output.is_symlink():
        raise ValueError('Use a new probe output directory')
    for name, expected in WINDOWS_BASE.items():
        if file_digest(args.windows / name) != expected:
            raise ValueError(f'Unsupported Windows GOG source: {name}')
    if file_digest(args.pack) != args.pack_sha256:
        raise ValueError('Input translation pack differs from the supplied SHA-256')

    names = (args.mac_resources / 'localizations.str').read_bytes()
    mac = english({
        f'localizations.{extension}': (args.mac_resources / f'localizations.{extension}').read_bytes()
        for extension in ('idx', 'dat', 'str')
    })
    if digest(mac) != MAC_ENGLISH:
        raise ValueError('The English Mac source differs from the reviewed source')
    windows_archive = {
        'localizations.idx': (args.windows / 'localizations.idx').read_bytes(),
        'localizations.dat': (args.windows / 'localizations.dat').read_bytes(),
        'localizations.str': names,
    }
    windows = english(windows_archive)

    original = parse_pack(args.pack.read_bytes())
    locale = {'name': original['name'], 'guidHex': original['guid'], 'nativeName': original['nativeName']}
    guid = check_locale(locale)
    lang, binding = rebind(mac, windows, original['lang'], locale)
    port = build_pack(lang, guid=guid, name=locale['name'], native_name=locale['nativeName'])
    empty = HEADER + struct.pack('<Q', 0)
    if args.mount == 'main':
        fallback = add_autonyms(windows, [locale])
        archive = append_overrides(windows_archive, 'localizations', {'english.lang': fallback})
    else:
        archive = {'localizations.dat': b'', 'localizations.idx': empty, 'localizations.str': empty}
    probe = add_pack_to_localizations(archive, port, filename=locale['name'].lower() + '.lngp')
    if args.mount == 'custom':
        probe = {'custom_' + name: value for name, value in probe.items()}
    manifest = {
        'status': 'data-probe-only',
        'runtimeVerification': 'pending',
        'platform': 'GOG Windows x64',
        'productId': '1648559910',
        'buildId': '59827525015101244',
        'mount': args.mount,
        'locale': locale,
        'windowsBaseline': WINDOWS_BASE,
        'windowsEnglishSha256': digest(windows),
        'macPackSha256': args.pack_sha256,
        'files': {name: digest(value) for name, value in probe.items()},
        'sourceBinding': binding,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.windows-probe-', dir=args.output.parent) as temp:
        stage = Path(temp) / 'output'
        stage.mkdir()
        for name, value in probe.items():
            (stage / name).write_bytes(value)
        (stage / 'probe.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        stage.rename(args.output)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--windows', type=Path, required=True, help='Read-only Windows GOG reference directory')
    parser.add_argument('--mac-resources', type=Path, required=True, help='Original macOS source archive directory')
    parser.add_argument('--pack', type=Path, required=True, help='Existing macOS LNGP file to rebind')
    parser.add_argument('--pack-sha256', required=True)
    parser.add_argument('--mount', choices=('custom', 'main'), default='custom')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = build(args)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
    source = result['sourceBinding']
    print(f"Reused {source['exactSourceRowsReused']} exact source rows. Windows review pending for "
          f"{len(source['windowsOnlyRows']) + len(source['changedWindowsRows'])} rows.")


if __name__ == '__main__':
    main()
