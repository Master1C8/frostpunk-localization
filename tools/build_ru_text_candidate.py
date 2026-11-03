#!/usr/bin/env python3
"""Build a structurally verified review candidate, never a release acceptance.

The Russian LANG is appended to the original archive; all original DAT bytes
remain as a prefix,19 unrelated entries and STR stay exact. Nothing is installed.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import subprocess
import zipfile
import zlib

from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_assets import parse_lang, build_lang, read_payload
from validate_source import validate_target
from rebind_source_classification import write_rebind_outputs

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/Resources'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
encode = lambda value: (json.dumps(value, ensure_ascii=True, indent=2)+'\n').encode()


def build(locale):
    if locale != 'ru':
        raise ValueError('Explicit supported locale ru required')
    config = json.loads((ROOT/'localization/locales/ru/config.json').read_bytes())
    if config['runtimeBinding'].get('deliveryMechanism') == 'independent-guid':
        raise ValueError('Legacy replacement candidate is retired; use tools/build_ru_vn_package.py for RussianVN.')
    if config['siteLocale'] != locale or config['runtimeBinding']['existingResource'] != 'russian.lang':
        raise ValueError('Russian runtime resource binding differs')
    manifest_path = ROOT/'localization/locales/ru/build/draft-manifest.json'
    draft_raw = manifest_path.read_bytes()
    draft = json.loads(draft_raw)
    if draft['locale'] != 'ru' or draft['sourceLocale'] != 'en':
        raise ValueError('Wrong authored corpus locale')
    payload_path = ROOT/draft['artifact']
    payload = payload_path.read_bytes()
    source_path = ROOT/'localization/assets/localizations/english.lang'
    source = source_path.read_bytes()
    if sha(payload) != draft['artifactSha256'] or sha(source) != draft['sourceLangSha256']:
        raise ValueError('Candidate LANG source or target differs')
    original_rows, target_rows = parse_lang(source), parse_lang(payload)
    validate_target(original_rows, target_rows)
    if build_lang(target_rows) != payload or len(target_rows) != 23475:
        raise ValueError('Candidate LANG reconstruction differs')
    for row in draft['batches']:
        if sha((ROOT/row['path']).read_bytes()) != row['sha256']:
            raise ValueError('Authored batch changed since compilation')
    installation_path = ROOT/'localization/discovery/installation.json'
    known = {Path(r['path']).name: r for r in json.loads(installation_path.read_bytes())['files']}
    originals = {f'localizations{extension}': (BASE/f'localizations{extension}').read_bytes()
                 for extension in ('.dat', '.idx', '.str')}
    for name, raw in originals.items():
        if sha(raw) != known[name]['sha256']:
            raise ValueError('Original source archive differs: '+name)
    output = append_overrides(originals, 'localizations', {'russian.lang': payload})
    before = records_from_bytes(originals, 'localizations')
    after = records_from_bytes(output, 'localizations')
    if [r['name'] for r in after] != [r['name'] for r in before]:
        raise ValueError('Candidate archive membership/order differs')
    decoded = 0
    with io.BytesIO(output['localizations.dat']) as target_handle, io.BytesIO(originals['localizations.dat']) as old_handle:
        for a, b in zip(before, after):
            value = read_payload(target_handle, b)
            if b['name'] == 'russian.lang':
                assert value == payload
            else:
                assert a == b and value == read_payload(old_handle, a)
                assert output['localizations.dat'][a['offset']:a['offset']+a['compressedBytes']] == originals['localizations.dat'][a['offset']:a['offset']+a['compressedBytes']]
            decoded += 1
    package_manifest = {
        'schemaVersion': 1, 'game': 'Frostpunk', 'contentVersion': '1.6.1',
        'platform': 'GOG macOS x86_64', 'locale': 'ru', 'runtimeLanguage': 'Russian',
        'status': 'review-candidate; source and editorial acceptance pending',
        'authorship': 'Independent Russian text authored from the original English; official Russian wording is not a source.',
        'payloadSha256': sha(payload), 'storedRecords': 23475,
        'sourceArchives': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in originals.items()},
        'targetArchives': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in output.items()},
        'preservation': 'All original DAT bytes retained,19 unrelated active entries and all STR bytes exact. Only Russian IDX sizes/offset and appended payload differ.',
        'runtime': 'not-run; owner skipped loader/font verification. No runtime acceptance claimed.',
        'excludedEdits': ['video', 'textures', 'fonts', 'voice', 'executable code'],
    }
    guide = '''# Frostpunk independent Russian text — review candidate

This candidate is structurally verified. Source-scope and editorial acceptance are
still pending; it is not the accepted final release.

Supported source: GOG Frostpunk1.6.1 for macOS x86_64, with the exact archive hashes
in manifest.json. Other builds and existing archive modifications need a separate
compatibility check. No Windows runtime claim is made.

The package uses the game's Russian language slot. Select Russian in the game.
Video, textures, fonts, voices and executable code are unchanged. Native text
scope and loader/font behavior remain explicitly unverified in this candidate.

Before applying an accepted release: close the game, keep a backup of all three
original localizations files, and run the read-only check with Python3:

    python3 check_game.py --game /path/to/Frostpunk.app

An unsupported or needs-review result must be resolved before replacement; keep
other mods and custom localization archives. The check does not install anything.
For manual application, copy all three files from Resources/ into the game's
Contents/Resources directory. Keep the original backups to restore the game.
This three-file manual operation is not an atomic transaction. Never replace
files while the game is running. This candidate was not installed or launched.
'''.encode()
    entries = {'manifest.json': encode(package_manifest), 'README.md': guide,
               'check_game.py': (ROOT/'tools/check_ru_package_game.py').read_bytes()}
    entries.update({'Resources/'+name: raw for name, raw in output.items()})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, entries[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    zipped = buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
        assert archive.namelist() == sorted(entries)
        assert archive.testzip() is None
        for name, raw in entries.items():
            assert archive.read(name) == raw
    stem = 'frostpunk-independent-ru-text-1.6.1-'+sha(payload)[:12]
    target_zip = ROOT/'dist/candidates'/(stem+'.zip')
    evidence = ROOT/'localization/locales/ru/package'/stem
    if target_zip.exists() or evidence.exists():
        raise ValueError('Existing package outcome requires reconciliation')
    target_zip.parent.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True)
    report = {'schemaVersion': 1, 'kind': 'review candidate only',
              'sourceHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'package': {'path': str(target_zip.relative_to(ROOT)), 'sha256': sha(zipped), 'bytes': len(zipped)},
              'manifest': package_manifest,
              'archiveVerification': {'decodedEntries': decoded, 'unrelatedEntriesExact': 19,
                                      'originalDatPrefixExact': True, 'strExact': True,
                                      'changedIndexOrdinals': [r['ordinal'] for a, r in zip(before, after) if a != r],
                                      'zipMembersReadBackExact': len(entries), 'runtimeExercised': False},
              'inputs': {'draftManifest': {'path': str(manifest_path.relative_to(ROOT)), 'sha256': sha(draft_raw)},
                         'sourceInstallationInventory': {'path': str(installation_path.relative_to(ROOT)), 'sha256': sha(installation_path.read_bytes())}},
              'dependencies': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in [Path(__file__).resolve(), ROOT/'tools/frostpunk_archive_overlay.py', ROOT/'tools/frostpunk_assets.py', ROOT/'tools/check_ru_package_game.py']},
              'environment': {'python': platform.python_version(), 'zlib': zlib.ZLIB_RUNTIME_VERSION},
              'acceptance': {'source': 'needs-review', 'semantic': 'not-run', 'independentDiff': 'not-run',
                             'packageStructure': 'passed', 'runtime': 'owner-skipped; unverified'},
              'installationChanged': False, 'publicationPerformed': False}
    frozen = {manifest_path: draft_raw, payload_path: payload, source_path: source}
    frozen.update({BASE/name: raw for name, raw in originals.items()})
    write_rebind_outputs({target_zip: zipped}, frozen, evidence/'build.json', encode(report))
    print(json.dumps({'candidate': str(target_zip.relative_to(ROOT)), 'bytes': len(zipped),
                      'sha256': sha(zipped), 'decodedEntries': decoded, 'runtime': 'not-run'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--locale', required=True, choices=['ru'])
    args = parser.parse_args()
    build(args.locale)
