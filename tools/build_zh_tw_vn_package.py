#!/usr/bin/env python3
"""Package the pinned zh-TW LANG and native text using the existing VN loader."""
import argparse
from copy import deepcopy
from hashlib import sha256
import io
from pathlib import Path
import struct
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_es419_vn_package import verified_payload
from build_zh_tw_probe import (
    ARCHIVE, CONFIG, DESCRIPTOR, RESOURCE_DIR, ROOT, adapt_archive, encode, load, pinned, sha,
)
from frostpunk_archive_overlay import engine_gzip, records_from_bytes
from frostpunk_assets import RECORD, archive_records, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale, custom_project_config, project_font_rules
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
COMMON_DAT = RESOURCE_DIR + '/common.dat'
SIGNED = ('Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources')
REVIEWER = {'provider': 'openai', 'name': 'gpt-6.1-sol', 'reasoning': 'high'}
INSTALLER = ROOT / 'tools/ru_vn_installer.py'


def ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': file_sha(path)}


def review_inputs(checkpoint, candidate):
    editorial = checkpoint['editorial']
    if candidate:
        review = editorial['independentReviewInput']
        return review['correctedPairedCorpus'], review['candidateLang'], editorial['correctedCandidate']['fontCoverage'], None
    acceptance_ref = editorial.get('independentEditorialAcceptance')
    if acceptance_ref is None:
        raise ValueError('Final package requires independent editorial acceptance. Use --candidate for a static preview.')
    acceptance = load(pinned(acceptance_ref))
    assert (acceptance['locale'], acceptance['status'], acceptance['reviewerModel']) == ('zh-TW', 'accepted', REVIEWER)
    return acceptance['corpus'], acceptance['target'], acceptance['fontCoverage'], acceptance_ref


def verify_languages(source, archive, english, preserved, locales):
    original_rows = archive_records(source, ARCHIVE)
    target_rows = records_from_bytes(archive, ARCHIVE)
    identities = [row['identity'] for row in target_rows]
    assert identities == sorted(identities) == list(names_from_str(archive[ARCHIVE + '.str']))
    target = {row['name']: row for row in target_rows}
    assert len(original_rows) == 20 and len(target) == 23
    with (source / (ARCHIVE + '.dat')).open('rb') as original, io.BytesIO(archive[ARCHIVE + '.dat']) as installed:
        for row in original_rows:
            name = row['name']
            assert row['hashLE'] == struct.pack('<I', target[name]['identity']).hex()
            assert row['compressionFlag'] == target[name]['compressionFlag']
            data = read_payload(original, row)
            if name == 'english.lang':
                assert data == english
                assert read_payload(installed, target[name]) == add_autonyms(english, locales)
            else:
                assert data == read_payload(installed, target[name])
                assert sha(data) == preserved[name]


def common_overlay(resources, source_config, previous, locale):
    rows = archive_records(resources, 'common')
    project, = [row for row in rows if row['name'] == 'project.configbin']
    expected = custom_project_config(source_config, previous)
    config = custom_project_config(source_config, previous + [locale])
    dat_path = resources / 'common.dat'
    digest = sha256()
    with dat_path.open('rb') as stream:
        assert read_payload(stream, project) == expected
        stream.seek(0)
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            digest.update(block)
    before = digest.hexdigest()
    tail = engine_gzip(config) if project['compressionFlag'] else config
    digest.update(tail)
    index = bytearray((resources / 'common.idx').read_bytes())
    pos = 11 + project['ordinal'] * RECORD.size + 4
    struct.pack_into('<QQQ', index, pos, len(tail), len(config), dat_path.stat().st_size)
    return bytes(index), tail, config, rows, project['ordinal'], before, digest.hexdigest()


def verify_fonts(resources, rows, source_config, locale, font_ref, target_ref, native_ref):
    receipt = load(pinned(font_ref))
    assert (receipt['compiledLangSha256'], receipt['nativeAuthoredSha256']) == (
        target_ref['sha256'], native_ref['sha256'])
    mapping = [(role, face, suffix.hex()) for (language, role, face), suffix in project_font_rules(source_config)
               if language == locale['fontReferenceLanguage']]
    rules = receipt['candidateRules']
    assert len(rules) == 4
    assert mapping == [(r['role'], r['face'], r['ruleSuffixHex']) for r in rules]
    entries = {row['name']: row for row in rows}
    with (resources / 'common.dat').open('rb') as stream:
        for rule in rules:
            assert sha(read_payload(stream, entries[rule['resource']])) == rule['fontSha256']
            assert all(not group['missing'] for group in rule['groups'].values())
    return rules


def write_zip(path, payload, manifest, locale_names, candidate):
    status = ('Static build candidate. Independent zh-TW editorial acceptance is pending.' if candidate else
              'Independent zh-TW editorial acceptance passed. Final game checks are recorded separately.')
    readme = f"""Frostpunk GOG macOS x86_64 1.6.1
Separate languages: {', '.join(locale_names)}
{status}

Close the game and use a clean copy of the exact GOG build.
Check:   python3 install.py "/path/to/Frostpunk.app"
Install: python3 install.py --apply "/path/to/Frostpunk.app"

Select a language in Settings and click Apply. The built-in languages remain available.
The installer keeps a checksummed sibling backup and the original executable.
The mod uses a local ad-hoc signature.

To restore with Frostpunk closed, copy the backup's original/Contents over the
game Contents. Remove only files listed with a null source in manifest.json.
Keep the backup until the restored bundle verifies as original.
"""
    members = dict(payload)
    members.update({'manifest.json': encode(manifest), 'install.py': INSTALLER.read_bytes(),
                    'README.txt': readme.encode('utf-8')})
    with ZipFile(path, 'x', compression=ZIP_DEFLATED, compresslevel=9) as package:
        for name, data in sorted(members.items()):
            entry = ZipInfo(name, date_time=(2026, 11, 13, 0, 0, 0))
            entry.external_attr = (0o755 if name == 'install.py' else 0o644) << 16
            package.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as package:
        assert package.namelist() == sorted(members) and package.testzip() is None
        assert all(package.read(name) == data for name, data in members.items())
    return sha(members['manifest.json'])


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-app', type=Path, required=True)
    parser.add_argument('--base-app', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--candidate', action='store_true')
    args = parser.parse_args()
    source, base, output = (path.resolve() for path in (args.source_app, args.base_app, args.output))
    dist = ROOT / 'dist'
    if source == base or any(path.name != 'Frostpunk.app' or not path.is_dir() for path in (source, base)):
        raise ValueError('Select separate original and combined VN Frostpunk.app bundles')
    if not base.is_relative_to(dist) or not output.is_relative_to(dist) or output == dist or output.exists():
        raise ValueError('Use the project-owned baseline and a new project dist directory')
    if any(path in output.parents for path in (base, source)):
        raise ValueError('Output must be outside input bundles')

    checkpoint = load(CHECKPOINT.read_bytes())['locales']['zh-TW']
    corpus_ref, target_ref, font_ref, acceptance_ref = review_inputs(checkpoint, args.candidate)
    config_raw = pinned(checkpoint['configuration'])
    assert config_raw == CONFIG.read_bytes()
    config = load(config_raw)
    probe = config['probe']
    previous, locale = probe['previousLocales'], config['runtimeIdentity']
    locales = previous + [locale]
    assert locale == checkpoint['runtimeIdentity'] and len({check_locale(x) for x in locales}) == 3
    corpus = load(pinned(corpus_ref))
    assert (corpus['locale'], corpus['target'], corpus['records']) == ('zh-TW', target_ref, 23479)
    english = pinned(corpus['source'])
    source_inputs = config['source']['inputs']
    assert corpus['source'] in source_inputs
    source_config = pinned(next(r for r in source_inputs if r['path'].endswith('/project.configbin')))
    translated = pinned(target_ref)
    english_rows, translated_rows = parse_lang(english), parse_lang(translated)
    assert len(english_rows) == len(translated_rows) == 23475
    validate_target(english_rows, translated_rows)
    native_ref = corpus['native']['authored']
    native = load(pinned(native_ref))
    assert corpus['native']['units'] == len(native['edits']) + len(native['intentionalUnchanged']) == 4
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

    resources = base / RESOURCE_DIR
    original = (base / RUNTIME_ORIGINAL).read_bytes()
    assert sha(original) == baseline['originalExecutableSha256'] == native['sourceSha256']
    assert file_sha(base / RUNTIME_ENGINE) == baseline['runtimeSha256']
    verify_signer_changes(original, (base / RUNTIME_ENGINE).read_bytes())
    descriptor = load((base / DESCRIPTOR).read_bytes())
    for existing in previous:
        assert all(descriptor['languages'][existing['name']][key] == existing[key]
                   for key in ('guidHex', 'referenceLanguage', 'isoCode'))
    descriptor_bytes, native_check = adapt_descriptor(
        original, descriptor, native, locale, previous_names=[x['name'] for x in previous])
    archive, pack_sha, preserved = adapt_archive(resources, english, translated, previous, locale)
    verify_languages(source / RESOURCE_DIR, archive, english, preserved, locales)
    index, tail, target_config, common_rows, ordinal, common_before, common_after = common_overlay(
        resources, source_config, previous, locale)
    assert common_before == baseline['files'][COMMON_DAT]['target']
    font_rules = verify_fonts(resources, common_rows, source_config, locale, font_ref, target_ref, native_ref)

    replacements = {RESOURCE_DIR + '/' + name: data for name, data in archive.items()}
    replacements.update({RESOURCE_DIR + '/common.idx': index, DESCRIPTOR: descriptor_bytes})
    hashes = {path: sha(raw) for path, raw in replacements.items()}
    hashes[COMMON_DAT] = common_after
    plan = {
        'schemaVersion': 1, 'baseline': probe['basePackage'], 'baselineApp': str(base.relative_to(ROOT)),
        'corpus': corpus_ref, 'target': target_ref, 'nativeDraft': native_ref, 'fontCoverage': font_ref,
        'editorialAcceptance': acceptance_ref, 'configuration': checkpoint['configuration'],
        'locales': locales, 'files': {path: {'before': baseline['files'][path]['target'], 'after': digest}
                                    for path, digest in hashes.items()},
        'derivedSignatureFiles': list(SIGNED),
    }
    output.mkdir()
    plan_path = output / 'binding-plan.json'
    plan_path.write_bytes(encode(plan))
    app = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(app)], check=True)
    assert not (app / 'Contents').is_symlink()
    require_closed(app)
    for path, raw in replacements.items():
        (app / path).write_bytes(raw)
    with (app / COMMON_DAT).open('ab') as stream:
        stream.write(tail)
    for path, digest in hashes.items():
        assert file_sha(app / path) == digest
    readback = archive_records(app / RESOURCE_DIR, 'common')
    assert readback[:ordinal] == common_rows[:ordinal] and readback[ordinal + 1:] == common_rows[ordinal + 1:]
    with (app / COMMON_DAT).open('rb') as stream:
        assert read_payload(stream, readback[ordinal]) == target_config
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    verify_signature(app)

    manifest = deepcopy(baseline)
    manifest.pop('editorialAcceptance')
    manifest.update(displayName=locale['nativeName'], runtimeName=locale['name'],
                    editorialCandidate=target_ref, nativeDraft=native_ref)
    manifest['customLocales'] = [{'runtimeName': x['name'], 'displayName': x['nativeName'], 'guidHex': x['guidHex']}
                                 for x in locales]
    manifest['packageStatus'] = 'editorial-review-candidate' if args.candidate else 'editorial-accepted'
    if acceptance_ref is not None:
        manifest['editorialAcceptance'] = {
            'sha256': acceptance_ref['sha256'], 'reviewerModel': REVIEWER, 'targetSha256': target_ref['sha256'],
        }
    hashes.update({path: file_sha(app / path) for path in SIGNED})
    for path, digest in hashes.items():
        manifest['files'][path]['target'] = digest
    assert state(app, manifest) == 'installed'
    payload = verified_payload(source, app, manifest)
    manifest['payloadHashes'] = {name: sha(data) for name, data in payload.items()}
    filename = 'frostpunk-zh-TW-vn-1.6.1' + ('-review-candidate' if args.candidate else '')
    zip_path = output / (filename + '.zip')
    manifest_sha = write_zip(zip_path, payload, manifest, [x['nativeName'] for x in locales], args.candidate)
    package_ref = ref(zip_path)
    checksum = zip_path.with_suffix('.zip.sha256')
    checksum.write_text(f"{package_ref['sha256']}  {zip_path.name}\n", encoding='ascii')
    receipt = {
        'schemaVersion': 1, 'status': manifest['packageStatus'], 'package': package_ref,
        'bytes': zip_path.stat().st_size, 'checksum': ref(checksum), 'manifestSha256': manifest_sha,
        'installer': ref(INSTALLER), 'plan': ref(plan_path), 'app': str(app.relative_to(ROOT)),
        'sourceUnits': 23479, 'langRecords': 23475, 'packRecordsWithAutonyms': 23478,
        'changedLangRecords': sum(a['value'] != b['value'] for a, b in zip(english_rows, translated_rows)),
        'langPackSha256': pack_sha, 'projectConfigSha256': sha(target_config),
        'preservedArchivePayloads': preserved, 'englishAutonymsAdded': len(locales),
        'builtInSlotsReplaced': 0, 'fontRules': font_rules, 'nativeChangedIds': native_check['changedSourceIds'],
        'nativeIntentionalUnchangedIds': list(native['intentionalUnchanged']),
        'changedBundleFiles': hashes, 'runtime': 'not-run',
    }
    (output / 'build.json').write_bytes(encode(receipt))
    print(zip_path)


if __name__ == '__main__':
    main()
