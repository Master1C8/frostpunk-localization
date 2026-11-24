#!/usr/bin/env python3
"""Verify Hindi render data against a pinned predecessor without changing its app."""
import argparse
from functools import lru_cache
import io
import json
from pathlib import Path
import struct
from zipfile import ZipFile

from build_es419_draft import encode, sha
from build_hi_cluster_probe import DEVANAGARI, segments
from build_hi_corpus_fonts import VARIANT
from build_hi_game_probe import ATLAS_NAME, ORIGINAL, ENGINE, BRIDGE, append_picker_atlas, extend_project
from build_hi_probe import LOCALE
from build_vi_probe import common_updates
from build_vi_vn_package import register_fonts
from build_zh_tw_probe import adapt_archive
from frostpunk_archive_overlay import engine_gzip, records_from_bytes
from frostpunk_assets import RECORD, archive_records, build_lang, file_digest, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import check_locale
from frostpunk_language_pack import parse_pack
from ru_vn_installer import state, verify_signature
from sign_ru_native_candidate import verify_signer_changes
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


RESOURCE = 'Contents/Resources'
DESCRIPTOR = f'{RESOURCE}/VNLocalizations/locales.json'
ENGLISH = 'localization/assets/localizations/english.lang'


def ref(path):
    path = (ROOT / path).resolve()
    return {'path': str(path.relative_to(ROOT)), 'sha256': file_digest(path)}


def predecessor_delivery(checkpoint):
    locales = checkpoint['locales']
    persian = locales['fa']['package'].get('final')
    if persian is not None:
        return 'PersianVN', persian
    return 'RomanianVN', locales['ro']['finalPackage']


def prior_locales(resources, descriptor, english):
    rows = archive_records(resources, 'localizations')
    names = descriptor['languages']
    with (resources / 'localizations.dat').open('rb') as archive:
        fallback = read_payload(archive, next(row for row in rows if row['name'] == 'english.lang'))
        packs = {}
        for row in rows:
            if row['name'].endswith('.lngp'):
                pack = parse_pack(read_payload(archive, row))
                assert pack['name'] not in packs
                packs[pack['name']] = (pack['guid'], row['name'])
    source = parse_lang(english)
    fallback_rows = parse_lang(fallback)
    assert build_lang(fallback_rows[:len(source)]) == english
    prior = []
    for row in fallback_rows[len(source):]:
        prefix = 'UI/Menu/Settings/LanguageNames/'
        name = row['key'].removeprefix(prefix)
        assert row['key'] == prefix + name and name in packs
        guid, filename = packs[name]
        assert guid == names[name]['guidHex']
        prior.append({'name': name, 'guidHex': guid, 'filename': filename, 'nativeName': row['value']})
    assert [old['name'] for old in prior] == list(names) and packs.keys() == names.keys()
    assert len({check_locale(item) for item in [*prior, LOCALE]}) == len(prior) + 1
    assert LOCALE['name'] not in names and all(LOCALE['filename'] != old['filename'] for old in prior)
    return prior


def native_descriptor(descriptor, native, occurrences, original, display):
    previous = descriptor['languages']
    slots = []
    template = previous['RussianVN']['nativeText']
    assert {slot['id'] for slot in template} == native['values'].keys()
    for slot in template:
        identity = slot['id']
        row = occurrences[identity]
        item = native['values'][identity]
        start, end = row['sourceSpan']
        storage = original[start:end]
        assert storage.decode('utf-16le') == row['value'] and storage.hex() == slot['sourceHex']
        assert sha(storage) == row['valueSha256'] == item['sourceValueSha256']
        assert int(slot['address'], 16) == int(row['address'])
        assert original[end:end + 2] == bytes(2)
        logical = item['value']
        assert sha(logical.encode('utf-16le')) == item['targetLogicalUtf16Sha256']
        packed = display(logical).encode('utf-16le')
        assert len(packed) // 2 == item['displayUtf16Units'] <= len(storage) // 2
        slots.append({**slot, 'targetHex': packed.ljust(len(storage), bytes(1)).hex()})
    new = {**descriptor, 'languages': {**previous, LOCALE['name']: {
        'guidHex': LOCALE['guidHex'], 'referenceLanguage': 'Russian', 'isoCode': 'hi',
        'nativeText': slots,
    }}}
    assert {key: new['languages'][key] for key in previous} == previous
    return encode(new)


def common_append(resources, project, atlas, picker):
    atlas_name = f'fonts/{VARIANT}.binfont'
    old, index, names, tail = common_updates(resources, project, {atlas_name: atlas})
    start = (resources / 'common.dat').stat().st_size
    packed_picker = engine_gzip(picker)
    index = bytearray(index)
    sorted_names = names_from_str(names)
    assert list(sorted_names) == sorted(sorted_names)
    picker_row = list(sorted_names.values()).index(ATLAS_NAME)
    assert old[next(i for i, row in enumerate(old) if row['name'] == ATLAS_NAME)]['compressionFlag'] == 1
    struct.pack_into('<QQQ', index, 11 + picker_row * RECORD.size + 4,
                     len(packed_picker), len(picker), start + len(tail))
    tail += packed_picker
    # The common archive validator uses DAT length for range checks. Read
    # changed entries from the appended bytes without copying the stock prefix.
    data_size = range(start + len(tail))
    rows = records_from_bytes({'common.dat': data_size, 'common.idx': index, 'common.str': names}, 'common')
    before = {item['name']: item for item in old}
    replacements = {'project.configbin': project, atlas_name: atlas, ATLAS_NAME: picker}
    assert {row['name'] for row in rows} == before.keys() | {atlas_name}
    with io.BytesIO(tail) as stream:
        for row in rows:
            name = row['name']
            if name in replacements:
                assert row['offset'] >= start
                assert read_payload(stream, {**row, 'offset': row['offset'] - start}) == replacements[name]
            else:
                original = before[name]
                assert row['identity'].to_bytes(4, 'little').hex() == original['hashLE']
                assert all(row[key] == original[key] for key in (
                    'compressedBytes', 'uncompressedBytes', 'offset', 'compressionFlag',
                ))
    return bytes(index), names, start, tail


def prepare(checkpoint, font_receipt, base_receipt):
    lane = checkpoint['locales']['hi']
    font = json.loads(read_pinned(font_receipt))
    base = json.loads(read_pinned(base_receipt))
    assert base['readBack'] == 'passed'
    zip_path = ROOT / base['package']['path']
    assert file_digest(zip_path) == base['package']['sha256']
    with ZipFile(zip_path) as archive:
        manifest_raw = archive.read('manifest.json')
        manifest = json.loads(manifest_raw)
    assert manifest['runtimeName'] in {'RomanianVN', 'PersianVN'} and manifest['builtInSlotsReplaced'] == 0
    assert manifest['contentVersion'] == '1.6.1' and manifest['packageStatus'] == 'editorial-accepted'
    app = (ROOT / base['app']).resolve(strict=True)
    assert app.name == 'Frostpunk.app' and app.is_relative_to(ROOT / 'dist')
    assert state(app, manifest) == 'installed'
    verify_signature(app)
    resources = app / RESOURCE
    descriptor = json.loads((app / DESCRIPTOR).read_bytes())
    binding = json.loads(read_pinned(lane['sourceBinding']))
    sources = {item['path']: item for item in binding['inputs']}
    english = read_pinned(sources[ENGLISH])
    prior = prior_locales(resources, descriptor, english)
    assert len(prior) == len(manifest['customLocales'])
    assert [(item['name'], item['guidHex']) for item in prior] == [
        (item['runtimeName'], item['guidHex']) for item in manifest['customLocales']]

    logical = read_pinned(font['lang'])
    assert font['native']['sha256'] == lane['nativeTranslation']['sha256']
    authored = json.loads(read_pinned(font['native']))
    aliases = font['aliases']
    inverse = {value: key for key, value in aliases.items()}
    assert len(aliases) == len(inverse) == font['graphemeCount']
    assert all(len(value) == 1 and 0xE000 <= ord(value) < 0xF900 for value in inverse)

    @lru_cache(maxsize=None)
    def render_run(run):
        return ''.join(aliases[g] for g in segments(run))

    def display(value):
        assert not set(value).intersection(inverse)
        return DEVANAGARI.sub(lambda m: render_run(m[0]), value)

    source_rows = parse_lang(logical)
    rendered = build_lang([dict(row, value=display(row['value'])) for row in source_rows])
    verified = parse_lang(rendered)
    assert len(source_rows) == len(verified) == 23475
    assert all((a['key'], a['value']) == (b['key'], ''.join(inverse.get(c, c) for c in b['value']))
               for a,b in zip(source_rows, verified, strict=True))
    fallback_autonym = display(LOCALE['nativeName'])
    assert fallback_autonym == font['hindiAutonymDisplay']
    archive, pack_hash, preserved = adapt_archive(
        resources, english, rendered, prior, LOCALE, fallback_autonym=fallback_autonym)
    archive, registry = register_fonts(archive, [VARIANT], preserved['fonts.config'])
    packed = {row['name']: row for row in records_from_bytes(archive, 'localizations')}
    with io.BytesIO(archive['localizations.dat']) as stream:
        pack = parse_pack(read_payload(stream, packed[LOCALE['filename']]))
        assert pack['nativeName'] == LOCALE['nativeName'] and pack['guid'] == LOCALE['guidHex']
        assert build_lang(parse_lang(pack['lang'])[:len(verified)]) == rendered
        assert read_payload(stream, packed['fonts.config']) == registry

    original = (app / ORIGINAL).read_bytes()
    engine = (app / ENGINE).read_bytes()
    assert sha(original) == authored['originalExecutable']['sha256'] == manifest['originalExecutableSha256']
    signer = verify_signer_changes(original, engine)
    assert sha(engine) == manifest['runtimeSha256']
    occurrences = {}
    for line in read_pinned(sources['localization/source/native-string-occurrences.jsonl']).splitlines():
        row = json.loads(line)
        if row['id'] in authored['values']:
            assert row['id'] not in occurrences
            occurrences[row['id']] = row
    native = native_descriptor(descriptor, authored, occurrences, original, display)

    font_dir = (ROOT / font_receipt['path']).parent
    body, supplement = (
        read_pinned({'path': str((font_dir / name).relative_to(ROOT)), 'sha256': font['artifacts'][name]})
        for name in ('hindi-vn.binfont', 'picker-supplement.binfont')
    )
    common = {row['name']: row for row in archive_records(resources, 'common')}
    with (resources / 'common.dat').open('rb') as stream:
        current_project = read_payload(stream, common['project.configbin'])
        current_picker = read_payload(stream, common[ATLAS_NAME])
    project, roles = extend_project(current_project, [item['name'] for item in prior], VARIANT)
    picker = append_picker_atlas(current_picker, supplement, set(map(ord, set(fallback_autonym) & inverse.keys())))
    common_index, strings, start, tail = common_append(resources, project, body, picker)

    replacements = {f'{RESOURCE}/{name}': data for name, data in archive.items()}
    replacements.update({DESCRIPTOR: native, f'{RESOURCE}/common.idx': common_index,
                         f'{RESOURCE}/common.str': strings})
    assert replacements.keys() <= manifest['files'].keys()
    report = {
        'status': 'Hindi in-memory delivery bindings verified',
        'baseRuntimeName': manifest['runtimeName'],
        'basePackage': base['package'], 'baseInstallReadBack': base_receipt,
        'baseManifestSha256': sha(manifest_raw), 'identity': LOCALE,
        'target': font['lang'], 'native': font['native'], 'fontReceipt': font_receipt,
        'previousVnPacks': [item['name'] for item in prior], 'builtInSlotsReplaced': 0,
        'precedingLanguagePayloads': {name: digest for name, digest in preserved.items() if name != 'fonts.config'},
        'fontRegistrySha256': sha(registry), 'englishOriginalBodiesExact': len(source_rows),
        'displayLANGSha256': sha(rendered), 'languagePackSha256': pack_hash, 'fontRoles': roles,
        'pickerSha256': sha(picker), 'commonTailStart': start, 'commonTailSha256': sha(tail),
        'originalExecutableSha256': sha(original), 'signingDerivativeSha256': sha(engine),
        'bridge': ref(app / BRIDGE), 'signerProof': signer,
        'replacements': {name: sha(data) for name, data in replacements.items()},
        'boundary': 'Read-only rehearsal. Delivery requires the accepted logical text and final atlas hashes.',
    }
    return report, replacements, tail


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--atlas-receipt', type=Path, required=True)
    parser.add_argument('--base-readback', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not __debug__ or ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Use enabled assertions and a fresh output under dist.')
    checkpoint = json.loads(CHECKPOINT.read_bytes())
    atlas_ref, base_ref = ref(args.atlas_receipt), ref(args.base_readback)
    lane = checkpoint['locales']['hi']
    permitted_atlas = {
        lane['probe']['fullDraftAtlas']['receipt']['sha256'],
        lane['editorial']['correctedAtlas']['receipt']['sha256'],
    }
    assert atlas_ref['sha256'] in permitted_atlas
    predecessor, delivery = predecessor_delivery(checkpoint)
    assert delivery['installationReadBack'] == base_ref
    report, _, _ = prepare(checkpoint, atlas_ref, base_ref)
    assert report['baseRuntimeName'] == predecessor and report['basePackage'] == delivery['package']
    with output.open('xb') as file:
        file.write(encode(report))
    print(output)
