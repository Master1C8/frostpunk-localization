#!/usr/bin/env python3
"""Verify Hungarian corpus coverage against the pinned probe bitmap payloads."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config, project_font_rules
from frostpunk_language_pack import parse_pack
from verify_cs_semantic_adjudication import pinned
from verify_id_corpus_fonts import PICKER_FONT, PICKER_PREFIX, alphabet, measure


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--app', type=Path, help='Verify the installed Hungarian payload and bitmap files')
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and not output.exists()
    locales = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']
    report = verify(locales, args.app)
    with output.open('xb') as stream:
        stream.write(encode(report))
    print(f"{report['langUnits']} LANG records, {report['nativeUnits']} native units, "
          f"{len(report['fontRoleMappings'])} game faces and Hungarian picker.")


def verify(locales, installed_app=None):
    state = locales['hu']
    draft, identity, probe = state['draft'], state['runtimeIdentity'], state['probe']
    lang_ref, native_ref = draft['compiledLang'], draft['nativeAuthored']
    rows, native = parse_lang(pinned(lang_ref)), load(pinned(native_ref))
    native_values = [e['target'] for e in native['edits']]
    native_values += [e['value'] for e in native['intentionalUnchanged'].values()]
    assert identity['name'] == 'HungarianVN' and len(rows) == 23475 and len(native_values) == 4

    project_ref, = [r for r in state['sourceBinding']['inputs'] if r['path'].endswith('/project.configbin')]
    vendor_project = pinned(project_ref)
    mapped = identity['fontFaceOverrides']
    assert set(mapped) == {fields[1] for fields, _ in project_font_rules(vendor_project)
                          if fields[0] == identity['fontReferenceLanguage']}
    fixture = load(pinned({key: probe['fixture'][key] for key in ('path', 'sha256')}))
    assert fixture['runtimeIdentity'] == identity
    if installed_app is None:
        resources = ROOT / probe['fixture']['app'] / 'Contents/Resources'
        descriptor = load(pinned(fixture['descriptor']))
        bitmap_source = probe['fixture']
    else:
        resources = installed_app.resolve(strict=True) / 'Contents/Resources'
        descriptor = load((resources / 'VNLocalizations/locales.json').read_bytes())
        bitmap_source = {'installedApp': str(resources.parent.parent.relative_to(ROOT))}
    locale_root = ROOT / 'localization/locales'
    thai = load((locale_root / 'th/config.json').read_bytes())
    previous = [*thai['probe']['previousLocales'], thai['runtimeIdentity']]
    for path in ('vi/probe-config', 'id/probe-config', 'uk/probe-config', 'ar/translation'):
        previous.append(load((locale_root / (path + '.json')).read_bytes())['runtimeIdentity'])
    identities = [*previous, locales['cs']['runtimeIdentity'], identity]
    assert list(descriptor['languages']) == [entry['name'] for entry in identities]
    archive = {r['name']: r for r in archive_records(resources, 'common')}
    lang_archive = {r['name']: r for r in archive_records(resources, 'localizations')}
    with (resources / 'localizations.dat').open('rb') as stream:
        english = parse_lang(read_payload(stream, lang_archive['english.lang']))
        if installed_app is not None:
            pack = parse_pack(read_payload(stream, lang_archive[identity['filename']]))
            assert (pack['name'], pack['guid'], pack['nativeName']) == (
                identity['name'], identity['guidHex'], identity['nativeName'])
            installed_rows = parse_lang(pack['lang'])
            assert [(row['key'], row['value']) for row in installed_rows[:len(rows)]] == [
                (row['key'], row['value']) for row in rows]
    groups = {
        'gameText': alphabet(r['value'] for r in rows if not r['key'].startswith((PICKER_PREFIX, 'CREDITS'))),
        'credits': alphabet(r['value'] for r in rows if r['key'].startswith('CREDITS')),
        'native': alphabet(native_values),
        'hungarianSample': alphabet([probe['gameFontSample']]),
    }
    picker_rows = [r['value'] for r in rows if r['key'].startswith(PICKER_PREFIX)]
    inherited_rows = [r['value'] for r in english[len(rows):] if r['key'].startswith(PICKER_PREFIX)]
    picker_groups = {
        'hungarianAutonym': alphabet([identity['nativeName']]),
        'originalPickerRows': alphabet(picker_rows),
        'inheritedPickerRows': alphabet(inherited_rows),
    }
    reports = {}
    with (resources / 'common.dat').open('rb') as stream:
        project = read_payload(stream, archive['project.configbin'])
        assert project == custom_project_config(vendor_project, identities)
        for name, expected in probe['assets'].items():
            result = measure(read_payload(stream, archive[name]), picker_groups if name == PICKER_FONT else groups)
            assert result['sha256'] == expected['sha256']
            reports[name] = result
    for face in mapped.values():
        assert all(not group['missing'] for group in reports[f'fonts/{face}.binfont']['coverage'].values())
    picker = reports[PICKER_FONT]['coverage']
    assert not picker['hungarianAutonym']['missing'] and not picker['originalPickerRows']['missing']
    return {
        'schemaVersion': 1, 'locale': 'hu', 'target': lang_ref, 'native': native_ref,
        'langUnits': len(rows), 'nativeUnits': len(native_values),
        'bitmapSource': bitmap_source, 'projectConfigSha256': sha(project),
        'fontRoleMappings': mapped, 'faces': reports,
        'scope': 'Static bitmap coverage for the current Hungarian draft and Hungarian picker label. '
                 'Inherited picker gaps are recorded separately. Game rendering and fit remain open.',
    }


if __name__ == '__main__':
    main()
