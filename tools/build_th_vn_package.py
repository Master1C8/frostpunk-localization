#!/usr/bin/env python3
"""Assemble and read back a Thai VN ZIP from the exact three-locale baseline."""
import argparse
from copy import deepcopy
import io
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_es419_draft import ROOT, encode, load, ordinal, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_es419_vn_package import verified_payload
from build_th_bitmap_probe import add_font_registry, verify_bitmap
from build_th_corpus_font import file_ref
from build_th_probe import CONFIG, DESCRIPTOR, pinned
from build_zh_tw_probe import adapt_archive
from frostpunk_archive_overlay import records_from_bytes
from frostpunk_assets import archive_records, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale, custom_project_config
from frostpunk_language_pack import parse_pack
from frostpunk_locale_formats import format_adaptation_applied, load_format_adaptations
from install_th_probe_fixture import RESOURCES, common_updates
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
INSTALLER = ROOT / 'tools/ru_vn_installer.py'
COMMON_DAT = RESOURCES + '/common.dat'
COMMON_STR = RESOURCES + '/common.str'
SIGNED_FILES = ('Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources')
REVIEWER = {'provider': 'openai', 'name': 'gpt-6.1-sol', 'reasoning': 'high'}


def verify_localizations(vendor, archive, english, translated, locales, preserved):
    stock = archive_records(vendor, 'localizations')
    rows = records_from_bytes(archive, 'localizations')
    identities = [r['identity'] for r in rows]
    assert identities == sorted(identities) == list(names_from_str(archive['localizations.str']))
    assert len(stock) == 20 and len(rows) == len(stock) + len(locales) == 24
    by_name = {r['name']: r for r in rows}
    assert by_name.keys() == {r['name'] for r in stock} | {locale['filename'] for locale in locales}
    latest = locales[-1]
    with (vendor/'localizations.dat').open('rb') as before, io.BytesIO(archive['localizations.dat']) as after:
        for row in stock:
            name = row['name']
            actual = by_name[name]
            assert row['hashLE'] == actual['identity'].to_bytes(4, 'little').hex()
            assert row['compressionFlag'] == actual['compressionFlag']
            original = read_payload(before, row)
            installed = read_payload(after, actual)
            if name == 'english.lang':
                assert original == english and installed == add_autonyms(english, locales)
            elif name == 'fonts.config':
                assert sha(original) == preserved[name] and installed != original
            else:
                assert original == installed and sha(original) == preserved[name]
        for locale in locales:
            raw = read_payload(after, by_name[locale['filename']])
            pack = parse_pack(raw)
            assert (pack['name'], pack['guid'], pack['nativeName']) == (
                locale['name'], locale['guidHex'], locale['nativeName'])
            if locale == latest:
                assert pack['lang'] == add_autonyms(translated, locales)
            else:
                assert sha(raw) == preserved[locale['filename']]


def verify_common(app, original_rows, project, resource, bitmap):
    patched_rows = archive_records(app, 'common')
    by_name = {r['name']: r for r in patched_rows}
    assert by_name.keys() == {r['name'] for r in original_rows} | {resource}
    names = names_from_str((app/'common.str').read_bytes())
    assert [r['name'] for r in patched_rows] == list(names.values()) and list(names) == sorted(names)
    for row in original_rows:
        if row['name'] != 'project.configbin':
            current = by_name[row['name']]
            assert all(current[k] == v for k, v in row.items() if k != 'ordinal')
    with (app/'common.dat').open('rb') as stream:
        assert read_payload(stream, by_name['project.configbin']) == project
        assert read_payload(stream, by_name[resource]) == bitmap


def zip_payload(path, payload, licenses, manifest, candidate):
    status = ('Static review candidate. Independent Thai editorial acceptance is pending.' if candidate else
              'Independent Thai editorial review passed.')
    limitations = '\n'.join(manifest.get('textLimitations', []))
    readme = f"""Frostpunk GOG macOS x86_64 1.6.1
Separate languages: {', '.join(row['displayName'] for row in manifest['customLocales'])}
{status}
{limitations}
Thai rendering, Apply and restart persistence await isolated game testing.

Close Frostpunk and select a clean copy of the exact GOG build.
Check:   python3 install.py "/path/to/Frostpunk.app"
Install: python3 install.py --apply "/path/to/Frostpunk.app"

Select a language in Settings and click Apply. Built-in languages remain available.
The installer keeps a checksummed sibling backup and the original executable.
The mod uses a local ad-hoc signature. Font notices are in licenses/.

To restore the original with Frostpunk closed, copy the backup's original/Contents
over the game Contents. Remove only files listed with a null source in manifest.json.
Keep the backup until the restored bundle verifies as original.
"""
    files = {**payload, **licenses, 'manifest.json': encode(manifest),
             'install.py': INSTALLER.read_bytes(), 'README.txt': readme.encode('utf-8')}
    with ZipFile(path, 'x', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name, date_time=(2026, 11, 17, 0, 0, 0))
            entry.external_attr = (0o755 if name == 'install.py' else 0o644) << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as archive:
        assert archive.namelist() == sorted(files) and archive.testzip() is None
        assert all(archive.read(name) == data for name, data in files.items())
        return sha(archive.read('manifest.json'))


def main():
    if not __debug__:
        raise RuntimeError('Package requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-app', type=Path, required=True)
    parser.add_argument('--font-receipt', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--candidate', action='store_true')
    args = parser.parse_args()
    source, font_path, out = ((ROOT/p).resolve() for p in (args.source_app, args.font_receipt, args.output))
    dist = ROOT / 'dist'
    if out.exists() or any(p == dist or not p.is_relative_to(dist) for p in (font_path, out)):
        raise ValueError('Use a bound font receipt and fresh output directory under dist/')
    th = load(CHECKPOINT.read_bytes())['locales']['th']
    editorial = th['editorial']
    constraint_refs = editorial.get('retainedSourceConstraints', [])
    constraints = [load(pinned(reference)) for reference in constraint_refs]
    acceptance_ref = None
    if args.candidate:
        candidate = editorial['correctedCandidate']
        corpus_ref, target_ref = candidate['pairedCorpus'], candidate['lang']
    else:
        acceptance_ref = editorial.get('independentEditorialAcceptance')
        if acceptance_ref is None:
            raise ValueError('Final package requires independent editorial acceptance. Use --candidate for static checks.')
        receipt = load(pinned(acceptance_ref))
        assert (receipt['locale'], receipt['status'], receipt['reviewerModel']) == ('th', 'accepted', REVIEWER)
        assert receipt.get('retainedSourceConstraints', []) == constraint_refs
        corpus_ref, target_ref = receipt['corpus'], receipt['target']
        assert receipt['fontCoverage'] == file_ref(font_path)
    corpus = load(pinned(corpus_ref))
    assert (corpus['locale'], corpus['target'], corpus['records']) == ('th', target_ref, 23479)
    format_configuration_ref, = [reference for reference in corpus['frozenInputs']
                                if reference['path'] == 'localization/locales/th/translation.json']
    format_configuration = load(pinned(format_configuration_ref))
    format_adaptations = load_format_adaptations(format_configuration)
    native_ref = corpus['native']['authored']
    native = load(pinned(native_ref))
    pinned(corpus['native']['readbackReceipt'])
    assert len(native['edits']) + len(native['intentionalUnchanged']) == 4
    config_raw = pinned(th['configuration'])
    assert config_raw == CONFIG.read_bytes()
    config = load(config_raw)
    probe, locale = config['probe'], config['runtimeIdentity']
    previous = probe['previousLocales']
    locales = previous + [locale]
    assert locale == th['runtimeIdentity'] and len({check_locale(x) for x in locales}) == 4
    base = (ROOT/probe['baseApp']).resolve()
    if source == base or any(not p.is_dir() or p.name != 'Frostpunk.app' or p in out.parents for p in (source, base)):
        raise ValueError('Select separate original and pinned combined app bundles')

    font_ref = file_ref(font_path)
    font = load(pinned(font_ref))
    assert (font['corpus'], font['target'], font['native']) == (corpus_ref, target_ref, native_ref)
    bitmap = pinned(font['bitmap'])
    alphabet = {chr(int(cp.removeprefix('U+'), 16)) for cp in font['codepoints']}
    assert len(alphabet) == font['atlas']['codepoints'] and verify_bitmap(bitmap, alphabet) == font['atlas']['height']
    bitmap_name = font['bitmapResource']
    licenses = {'licenses/NotoSansThaiLooped-OFL.txt': pinned(font['primaryLicense'])}
    supplemental = load(pinned(font['supplementaryFaces']))
    for item in supplemental['sources']:
        licenses['licenses/' + Path(item['license']['path']).name] = pinned(item['license'])

    with ZipFile(io.BytesIO(pinned(probe['basePackage']))) as package:
        assert package.testzip() is None
        baseline = load(package.read('manifest.json'))
    assert (baseline['runtimeName'], baseline['builtInSlotsReplaced']) == (previous[-1]['name'], 0)
    assert baseline['editorialAcceptance']['reviewerModel'] == REVIEWER
    assert state(source, baseline) == 'original'
    require_closed(base)
    assert state(base, baseline) == 'installed'
    verify_signature(source)
    verify_signature(base)
    original = (base/RUNTIME_ORIGINAL).read_bytes()
    engine = (base/RUNTIME_ENGINE).read_bytes()
    assert sha(original) == baseline['originalExecutableSha256'] == native['sourceSha256']
    assert sha(engine) == baseline['runtimeSha256']
    verify_signer_changes(original, engine)

    english, translated = pinned(corpus['source']), pinned(target_ref)
    english_rows, thai_rows = parse_lang(english), parse_lang(translated)
    assert len(english_rows) == len(thai_rows) == 23475
    validate_target(english_rows, thai_rows, format_adaptations)
    for constraint in constraints:
        assert constraint['locale'] == 'th' and constraint['knownLimitation'].strip()
        protection = load(pinned(constraint['sourceProtection']))
        locked, = [row for row in protection['wholeValueLocks'] if row['id'] == constraint['id']]
        index = ordinal(constraint['id'])
        assert locked['value'] == constraint['source'] == constraint['target']
        assert english_rows[index]['value'] == thai_rows[index]['value'] == locked['value']
    resources = base / RESOURCES
    original_descriptor = load((base/DESCRIPTOR).read_bytes())
    for item in previous:
        assert all(original_descriptor['languages'][item['name']][key] == item[key]
                   for key in ('guidHex', 'referenceLanguage', 'isoCode'))
    desc, native_check = adapt_descriptor(original, deepcopy(original_descriptor), native, locale,
                                          previous_names=[r['name'] for r in previous])
    assert {k: v for k, v in load(desc)['languages'].items() if k != locale['name']} == original_descriptor['languages']
    archive, pack_sha, preserved = adapt_archive(resources, english, translated, previous, locale)
    archive, registry_sha = add_font_registry(archive, font['primaryFace']['path'].rsplit('/', 1)[1])
    verify_localizations(source / RESOURCES, archive, english, translated, locales, preserved)

    source_config, = [pinned(r) for r in config['source']['inputs'] if r['path'].endswith('/project.configbin')]
    project = custom_project_config(source_config, locales)
    old_common, index, strings, tail = common_updates(resources, project, bitmap_name, bitmap)
    old_project, = [row for row in old_common if row['name'] == 'project.configbin']
    with (resources/'common.dat').open('rb') as stream:
        assert read_payload(stream, old_project) == custom_project_config(source_config, previous)

    replacements = {f'{RESOURCES}/{filename}': raw for filename, raw in archive.items()}
    replacements.update({DESCRIPTOR: desc, RESOURCES+'/common.idx': index, COMMON_STR: strings})
    manifest = deepcopy(baseline)
    manifest.pop('editorialAcceptance')
    original_strings = manifest['guards'].pop(COMMON_STR)
    manifest['files'][COMMON_STR] = {'source': original_strings, 'target': sha(strings), 'payload': 'payload/common.str'}
    manifest['payloadHashes']['payload/common.str'] = sha(strings)
    manifest.update(displayName=locale['nativeName'], runtimeName=locale['name'],
                    editorialCandidate=target_ref, nativeDraft=native_ref, fontCoverage=font_ref,
                    fontLicenses={name: sha(data) for name, data in licenses.items()},
                    packageStatus='editorial-review-candidate' if args.candidate else 'editorial-accepted')
    manifest['customLocales'] = [{'runtimeName': r['name'], 'displayName': r['nativeName'], 'guidHex': r['guidHex']}
                                 for r in locales]
    manifest['textLimitations'] = [constraint['knownLimitation'] for constraint in constraints]
    if format_adaptations:
        manifest['protectedFormatAuthorization'] = format_configuration['protectedFormatAdaptation']
        manifest['approvedProtectedFormats'] = [identity for identity in format_adaptations
                                              if format_adaptation_applied(english_rows[ordinal(identity)],
                                                                           thai_rows[ordinal(identity)]['value'],
                                                                           format_adaptations)]
    assert manifest['customLocales'][:-1] == baseline['customLocales']
    if acceptance_ref is not None:
        manifest['editorialAcceptance'] = {'sha256': acceptance_ref['sha256'], 'reviewerModel': REVIEWER,
                                           'targetSha256': target_ref['sha256']}

    assert state(source, manifest) == 'original'
    hashes = {name: sha(raw) for name, raw in replacements.items()}
    out.mkdir()
    app = out/'Frostpunk.app'
    plan = {'basePackage': probe['basePackage'], 'corpus': corpus_ref, 'font': font_ref,
            'editorialAcceptance': acceptance_ref, 'retainedLocalizations': preserved,
            'replacements': hashes, 'commonTailSha256': sha(tail)}
    plan_path = out/'binding-plan.json'
    plan_path.write_bytes(encode(plan))
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    assert not app.is_symlink() and not (app/'Contents').is_symlink()
    require_closed(app)
    for path, raw in replacements.items():
        (app/path).write_bytes(raw)
    with (app/COMMON_DAT).open('ab') as stream:
        stream.write(tail)
    assert all(file_sha(app/name) == digest for name, digest in hashes.items())
    verify_common(app / RESOURCES, old_common, project, bitmap_name, bitmap)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    hashes.update({name: file_sha(app/name) for name in (*SIGNED_FILES, COMMON_DAT)})
    for name, digest in hashes.items():
        manifest['files'][name]['target'] = digest
    assert state(app, manifest) == 'installed'
    verify_signature(app)
    payload = verified_payload(source, app, manifest)
    manifest['payloadHashes'] = {name: sha(data) for name, data in payload.items()}
    zip_path = out/('frostpunk-th-vn-1.6.1' + ('-review-candidate' if args.candidate else '') + '.zip')
    manifest_sha = zip_payload(zip_path, payload, licenses, manifest, args.candidate)
    package_ref = file_ref(zip_path)
    checksum = zip_path.with_suffix('.zip.sha256')
    checksum.write_text(f"{package_ref['sha256']}  {zip_path.name}\n", encoding='ascii')
    receipt = dict(plan, status=manifest['packageStatus'], package=package_ref, checksum=file_ref(checksum),
                   builtInSlotsReplaced=0, packageManifestSha256=manifest_sha, plan=file_ref(plan_path),
                   projectConfigSha256=sha(project), fontRegistrySha256=registry_sha, langPackSha256=pack_sha,
                   unchangedCommonRecords=len(old_common)-1,
                   existingArchivePayloadsPreserved=len(preserved)-1,
                   existingLanguagePayloadsPreserved=sum(n.endswith(('.lang', '.lngp')) for n in preserved),
                   nativeChangedIds=native_check['changedSourceIds'], runtime='not-run')
    (out/'build.json').write_bytes(encode(receipt))
    print(zip_path)


if __name__ == '__main__':
    main()
