#!/usr/bin/env python3
"""Verify Czech corpus coverage against bitmap faces read from a task-owned app."""
import argparse
from pathlib import Path
import unicodedata

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import project_font_rules
from verify_cs_semantic_adjudication import pinned
from verify_id_corpus_fonts import PICKER_FONT, PICKER_PREFIX, alphabet, measure


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    app = args.app.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    assert (ROOT / 'dist') in app.parents and app.name == 'Frostpunk.app'
    locale = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']['cs']
    target_ref = locale['draft']['compiledLang']
    native_ref = locale['draft']['nativeAuthored']
    identity = locale['runtimeIdentity']
    assert identity['name'] == 'CzechVN'
    rows = parse_lang(pinned(target_ref))
    assert len(rows) == 23475
    native = load(pinned(native_ref))
    native_values = [e['target'] for e in native['edits']]
    native_values += [entry['value'] for entry in native['intentionalUnchanged'].values()]
    assert len(native_values) == 4
    resources = app / 'Contents/Resources'
    archive = {item['name']: item for item in archive_records(resources, 'common')}
    groups = {
        'gameText': alphabet(r['value'] for r in rows if not r['key'].startswith((PICKER_PREFIX, 'CREDITS'))),
        'credits': alphabet(r['value'] for r in rows if r['key'] == 'CREDITS'),
        'native': alphabet(native_values),
    }
    picker_rows = [r for r in rows if r['key'].startswith(PICKER_PREFIX)]
    picker_groups = {
        'czechAutonym': alphabet([identity['nativeName']]),
        'storedLanguageNames': alphabet(r['value'] for r in picker_rows),
    }
    repair_ref = locale['probe']['pickerRepair']['receipt']
    repair = load(pinned(repair_ref))
    project_ref, = [r for r in locale['sourceBinding']['inputs'] if r['path'].endswith('/project.configbin')]
    mapped = identity['fontFaceOverrides']
    vendor_roles = {fields[1] for fields, _ in project_font_rules(pinned(project_ref))
                    if fields[0] == identity['fontReferenceLanguage']}
    assert mapped.keys() == vendor_roles
    faces = {}
    with (resources / 'common.dat').open('rb') as stream:
        project = read_payload(stream, archive['project.configbin'])
        assert sha(project) == locale['probe']['archiveReadBack']['projectSha256']
        for role, face in mapped.items():
            path = f'fonts/{face}.binfont'
            report = measure(read_payload(stream, archive[path]), groups)
            assert report['sha256'] == locale['probe']['fontCoverage'][path]['sha256']
            assert all(not test['missing'] for test in report['coverage'].values()), (role, report)
            faces[role] = {'archivePath': path, **report}
        picker = measure(read_payload(stream, archive[PICKER_FONT]), picker_groups)
    assert picker['sha256'] == repair['atlasSha256']
    assert all(not test['missing'] for test in picker['coverage'].values()), picker
    report = {
        'schemaVersion': 1, 'locale': 'cs', 'target': target_ref, 'native': native_ref,
        'langUnits': len(rows), 'nativeUnits': len(native_values),
        'sourceOfFontAssets': str(app.relative_to(ROOT)), 'sourceProjectConfig': project_ref,
        'projectConfigSha256': sha(project),
        'fontRoleMappings': mapped, 'faces': faces, 'picker': {'archivePath': PICKER_FONT, **picker},
        'pickerRepair': repair_ref, 'pickerLangRows': len(picker_rows),
        'nonNFCOrdinals': [r['ordinal'] for r in rows if not unicodedata.is_normalized('NFC', r['value'])],
        'scope': 'Bitmap records cover the complete corrected Czech corpus. Displayed ink shape, narrow-field fit, HUD and runtime label reachability need game QA.',
    }
    with output.open('xb') as stream:
        stream.write(encode(report))
    print(f'{len(rows)} LANG records; {len(native_values)} native display units; {len(mapped)} text faces and repaired picker')


if __name__ == '__main__':
    main()
