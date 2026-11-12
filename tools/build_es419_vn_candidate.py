#!/usr/bin/env python3
"""Bind the corrected es-419 LANG to an isolated Frostpunk app with Russian VN."""
import argparse
from hashlib import sha256
import io
from pathlib import Path
import struct
import subprocess

from build_es419_draft import LOCALE, ROOT, encode, load, sha
from frostpunk_archive_overlay import append_overrides, engine_gzip, records_from_bytes
from frostpunk_assets import RECORD, archive_records, parse_lang, read_payload
from frostpunk_custom_locales import RU, add_autonyms, check_locale, custom_project_config
from frostpunk_language_pack import add_pack_to_localizations, build_pack, parse_pack
from frostpunk_native_strings import decode_macho, extract_strings
from frostpunk_native_text_patch import patch_literal_data
from ru_vn_installer import apply, require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes


RU_DELIVERY = ROOT / 'localization/locales/ru/binding-vn-20261101/delivery-v5/build.json'
SELECTOR_PROBE = ROOT / 'localization/runtime/es-419-20261111/binding.json'
RESOURCE_STEM = 'localizations'
ARCHIVE_NAMES = ('localizations.idx', 'localizations.str', 'localizations.dat')
RUNTIME_ORIGINAL = 'Contents/Resources/VNLocalizations/Frostpunk.original'
RUNTIME_ENGINE = 'Contents/MacOS/Frostpunk.vn-engine'
DESCRIPTOR = 'Contents/Resources/VNLocalizations/locales.json'


def pinned(ref):
    path = ROOT / ref['path']
    raw = path.read_bytes()
    if sha(raw) != ref['sha256']:
        raise ValueError(f'Pinned input differs: {path}')
    return raw


def adapt_localizations(files, original_english, translated, locale):
    rows = records_from_bytes(files, RESOURCE_STEM)
    old = {row['name']: row for row in rows}
    assert len(old) == 21 and RU['filename'] in old
    assert set(name for name in old if name.endswith('.lngp')) == {RU['filename']}
    with io.BytesIO(files['localizations.dat']) as stream:
        assert read_payload(stream, old['english.lang']) == add_autonyms(original_english, [RU])
    fallback = add_autonyms(original_english, [RU, locale])
    overlay = append_overrides(files, RESOURCE_STEM, {'english.lang': fallback})
    target = add_autonyms(translated, [RU, locale])
    pack = build_pack(target, guid=check_locale(locale), name=locale['name'], native_name=locale['nativeName'])
    parsed = parse_pack(pack)
    assert parsed['lang'] == target
    assert target[8:len(translated)] == translated[8:]
    out = add_pack_to_localizations(overlay, pack, filename=locale['filename'])
    assert out['localizations.dat'].startswith(files['localizations.dat'])
    new_rows = records_from_bytes(out, RESOURCE_STEM)
    new = {row['name']: row for row in new_rows}
    assert new.keys() == old.keys() | {locale['filename']}
    identities = [row['identity'] for row in new_rows]
    assert identities == sorted(identities)
    preserved = {}
    with io.BytesIO(files['localizations.dat']) as before, io.BytesIO(out['localizations.dat']) as after:
        for name in old.keys() - {'english.lang'}:
            assert {k:v for k,v in old[name].items() if k != 'ordinal'} == {
                k:v for k,v in new[name].items() if k != 'ordinal'}
            original = read_payload(before, old[name])
            assert read_payload(after, new[name]) == original
            preserved[name] = sha(original)
        assert read_payload(after, new['english.lang']) == fallback
        assert read_payload(after, new[locale['filename']]) == pack
    return out, sha(pack), preserved


def adapt_common(resources, locale):
    stem = 'common'
    index_path = resources / 'common.idx'
    dat_path = resources / 'common.dat'
    original_index = index_path.read_bytes()
    records = archive_records(resources, stem)
    record, = [row for row in records if row['name'] == 'project.configbin']
    source = (ROOT/'localization/assets/common/project.configbin').read_bytes()
    with dat_path.open('rb') as stream:
        assert read_payload(stream, record) == custom_project_config(source, [RU])
    target = custom_project_config(source, [RU, locale])
    tail = engine_gzip(target) if record['compressionFlag'] else target
    size = dat_path.stat().st_size
    position = 11 + record['ordinal'] * RECORD.size + 4
    new_index = bytearray(original_index)
    struct.pack_into('<QQQ', new_index, position, len(tail), len(target), size)
    assert new_index[:position] == original_index[:position]
    assert new_index[position + 24:] == original_index[position + 24:]
    return bytes(new_index), tail, target


def adapt_descriptor(original, descriptor, native, locale, previous_names=(RU['name'],)):
    languages = descriptor['languages']
    assert tuple(languages) == tuple(previous_names) and locale['name'] not in languages
    existing = dict(languages)
    russian = existing[RU['name']]
    shared_slots = {edit['id']:edit for edit in russian['nativeText']}
    rows = {row['id']:row for row in extract_strings(original, decode_macho(original))}
    patched, check = patch_literal_data(original, native)
    custom = {key:locale[key] for key in ('guidHex', 'referenceLanguage', 'isoCode')}
    custom['nativeText'] = []
    assert set(shared_slots) == {edit['id'] for edit in native['edits']} | native['intentionalUnchanged'].keys()
    for edit in native['edits']:
        identity = edit['id']
        start, end = edit['sourceSpan']
        address = hex(rows[identity]['address'])
        source = original[start:end]
        assert source.decode('utf-16le') == edit['source']
        assert address == shared_slots[identity]['address']
        assert source.hex() == shared_slots[identity]['sourceHex']
        custom['nativeText'].append({
            'id':identity, 'address':address, 'sourceHex':source.hex(), 'targetHex':patched[start:end].hex(),
        })
    for identity, disposition in native['intentionalUnchanged'].items():
        assert rows[identity]['value'] == disposition['value']
    languages[locale['name']] = custom
    assert all(languages[name] == value for name, value in existing.items())
    return encode(descriptor), check


def write_atomic(path, raw):
    temporary = path.with_name('.'+path.name+'.es419-stage')
    with temporary.open('xb') as stream:
        stream.write(raw)
    temporary.replace(path)


def main():
    if not __debug__:
        raise RuntimeError('Candidate binding requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--russian-package', type=Path, required=True)
    args = parser.parse_args()
    app, russian_package = args.app.resolve(), args.russian_package.resolve()
    dist = ROOT/'dist'
    if not app.is_relative_to(dist) or not app.is_dir() or app.name != 'Frostpunk.app' or app.parent == dist:
        raise ValueError('Select the task-owned Frostpunk.app copy in its own project dist directory')
    plan_path = app.parent/'spanish-binding-plan.json'
    receipt_path = app.parent/'spanish-binding.json'
    if plan_path.exists() or receipt_path.exists():
        raise ValueError('Existing binding attempt requires reconciliation')
    require_closed(app)

    state_data = load((ROOT/'localization/CHECKPOINT.json').read_bytes())['es419']
    audit = state_data['semanticAudit']
    acceptance_ref = audit.get('independentEditorialAcceptance')
    if acceptance_ref is None:
        candidate = audit['independentReviewInput']['manifest']
    else:
        acceptance = load(pinned(acceptance_ref))
        assert (acceptance['locale'], acceptance['status']) == ('es-419', 'accepted')
        candidate = acceptance['corpus']
    review = load(pinned(candidate))
    if acceptance_ref is not None:
        assert acceptance['target'] == review['target']
    translated = pinned(review['target'])
    original_english = pinned(review['source'])
    native = load(pinned(review['native']['authored']))
    assert len(parse_lang(translated)) == len(parse_lang(original_english)) == 23475

    ru_receipt = load(RU_DELIVERY.read_bytes())
    ru_manifest_path = russian_package/'manifest.json'
    if file_sha(ru_manifest_path) != ru_receipt['manifestSha256']:
        raise ValueError('Accepted Russian VN manifest differs')
    ru_manifest = load(ru_manifest_path.read_bytes())
    assert ru_manifest['builtInSlotsReplaced'] == 0 and ru_manifest['runtimeName'] == RU['name']
    ru_state = state(app, ru_manifest)
    if ru_state == 'original':
        result = apply(app, russian_package, ru_manifest)
        assert result['status'] == 'installed'
    else:
        assert ru_state == 'installed'
        verify_signature(app)

    selector_ref = next(ref for ref in review['frozenInputs'] if ROOT/ref['path'] == SELECTOR_PROBE)
    selector = load(pinned(selector_ref))
    locale = selector['locale']
    assert (locale['name'],locale['isoCode'],locale['referenceLanguage'],locale['fontReferenceLanguage']) == (
        state_data['runtimeName'],'es-419','Spanish','Spanish')
    assert locale['nativeName'] == state_data['displayName']
    assert check_locale(locale) != check_locale(RU)

    original_native = (app/RUNTIME_ORIGINAL).read_bytes()
    assert sha(original_native) == ru_manifest['originalExecutableSha256'] == native['sourceSha256']
    engine = app/RUNTIME_ENGINE
    verify_signer_changes(original_native, engine.read_bytes())
    assert file_sha(engine) == ru_manifest['runtimeSha256']
    descriptor = load((app/DESCRIPTOR).read_bytes())
    descriptor_bytes, native_check = adapt_descriptor(original_native, descriptor, native, locale)
    resources = app/'Contents/Resources'
    base = {name:(resources/name).read_bytes() for name in ARCHIVE_NAMES}
    localizations, pack_sha, preserved = adapt_localizations(base, original_english, translated, locale)
    common_index, common_tail, common_target = adapt_common(resources, locale)
    pending = {resources/name:raw for name,raw in localizations.items()}
    pending[resources/'common.idx'] = common_index
    pending[app/DESCRIPTOR] = descriptor_bytes
    common_dat = resources/'common.dat'
    hasher = sha256()
    with common_dat.open('rb') as stream:
        for part in iter(lambda:stream.read(4*1024*1024),b''):
            hasher.update(part)
    common_before = hasher.hexdigest()
    assert common_before == ru_manifest['files']['Contents/Resources/common.dat']['target']
    hasher.update(common_tail)
    common_after = hasher.hexdigest()
    signed_files = ('Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources')
    plan = {
        'schemaVersion':1,'app':str(app.relative_to(ROOT)),'candidate':candidate,
        'draft':review['target'],'nativeDraft':review['native']['authored'],'locale':locale,
        'russianManifestSha256':ru_receipt['manifestSha256'],'packSha256':pack_sha,
        'commonConfigurationSha256':sha(common_target),'builtInSlotsReplaced':0,
        'files':[{'path':str(path.relative_to(app)), 'before':file_sha(path), 'after':sha(raw)}
                 for path,raw in pending.items()] + [
                     {'path':str(common_dat.relative_to(app)), 'before':common_before, 'after':common_after}],
        'signedMetadataFiles':list(signed_files),'preservedArchivePayloads':preserved,
        'nativeTextIds':native_check['changedSourceIds'],
    }
    if acceptance_ref is not None:
        plan['editorialAcceptance'] = acceptance_ref
    assert all(not path.with_name('.'+path.name+'.es419-stage').exists() for path in pending)
    require_closed(app)
    with plan_path.open('xb') as stream:
        stream.write(encode(plan))
    for path, raw in pending.items():
        write_atomic(path, raw)
    with common_dat.open('ab') as stream:
        stream.write(common_tail)
    for record in plan['files']:
        assert file_sha(app/record['path']) == record['after']
    common_row, = [row for row in archive_records(resources, 'common') if row['name'] == 'project.configbin']
    with common_dat.open('rb') as stream:
        assert read_payload(stream, common_row) == common_target
    subprocess.run(['/usr/bin/codesign','--force','--sign','-','--timestamp=none',str(app)],check=True)
    verify_signature(app)
    assert file_sha(engine) == ru_manifest['runtimeSha256']
    for relative in (RUNTIME_ORIGINAL,'Contents/Frameworks/VNFrostpunkLanguages.dylib'):
        assert file_sha(app/relative) == ru_manifest['files'][relative]['target']
    status = ('Accepted text bound and verified in an isolated signed app. Further game testing stopped.'
              if acceptance_ref is not None else
              'Candidate resources verified in isolated signed app. Gameplay and independent review pending.')
    receipt = dict(plan, signedFileSha256={path:file_sha(app/path) for path in signed_files},
                   status=status)
    with receipt_path.open('xb') as stream:
        stream.write(encode(receipt))
    print(f"{len(preserved)} previous archive payloads exact; {len(native_check['changedSourceIds'])} es-419 native edits.")
    print(receipt_path)


if __name__ == '__main__':
    main()
