#!/usr/bin/env python3
"""Build a complete text package candidate, or a release with pinned acceptance.

No installation, game launch, publication or source mutation. Plan first,
independent ZIP/checksum writes, completion last; no multi-file rollback.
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
from frostpunk_assets import RECORD, parse_lang, build_lang, read_payload
from frostpunk_native_text_patch import patch_literal_data
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target
from rebind_source_classification import write_rebind_outputs
from localization_input_fingerprints import verify_authored_inputs

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
encode = lambda obj: (json.dumps(obj, ensure_ascii=True, indent=2)+'\n').encode()


def validate_acceptance(acceptance, expected):
    if acceptance.get('schemaVersion') != 1 or acceptance.get('locale') != 'ru' or acceptance.get('status') != 'passed':
        raise ValueError('Final editorial acceptance is not passed')
    editorial = acceptance['editorial']
    if (editorial['completeSemanticUnits'] != expected['editorialUnits'] or
            editorial['independentClean'] is not True or
            editorial['regressionCatalogClean'] is not True or
            editorial['unresolvedObjectiveFindings'] != 0):
        raise ValueError('Final semantic/independent/regression acceptance is incomplete')
    reviewers = [editorial.get('semanticReviewerSession'), editorial.get('independentReviewerSession')]
    if any(not isinstance(s, str) or not s for s in reviewers) or len(set(reviewers)) != 2 or expected['coordinatorSession'] in reviewers:
        raise ValueError('Distinct independent reviewer identities required')
    if acceptance['inputHashes'] != expected['inputHashes']:
        raise ValueError('Final accepted input hashes differ')
    if set(acceptance['proofs']) != {'semantic', 'independent', 'closure', 'regressions'}:
        raise ValueError('Required editorial evidence bindings absent')
    for record in acceptance['proofs'].values():
        p = (ROOT/record['path']).resolve()
        if not p.is_relative_to(ROOT) or sha(p.read_bytes()) != record['sha256']:
            raise ValueError('Editorial evidence identity differs')


def build(acceptance_path=None):
    checkpoint_path = ROOT/'localization/CHECKPOINT.json'
    checkpoint_raw = checkpoint_path.read_bytes()
    checkpoint_data = json.loads(checkpoint_raw)
    checkpoint = checkpoint_data['ruDraft']
    manifest_path = ROOT/checkpoint['manifest']
    manifest_raw = manifest_path.read_bytes()
    draft = json.loads(manifest_raw)
    native_receipt_path = ROOT/checkpoint['nativeTextAdaptation']['receipt']
    native_receipt_raw = native_receipt_path.read_bytes()
    native_receipt = json.loads(native_receipt_raw)
    native_authored_path = ROOT/checkpoint['nativeTextAdaptation']['authored']
    native_authored_raw = native_authored_path.read_bytes()
    native_authored = json.loads(native_authored_raw)
    glossary_path = ROOT/'localization/glossary/locales/ru/draft.json'
    acceptance = None
    expected = {'editorialUnits': draft['totalRecords']+len(native_authored['edits']),
                'coordinatorSession': checkpoint_data['activeGoal']['threadId'],
                'inputHashes': {'sourceLangSha256': draft['sourceLangSha256'],
                                'sourceInventorySha256': draft['sourceInventorySha256'],
                                'sourceGlossaryRawSha256': draft['sourceGlossaryRawSha256'],
                                'ruGlossaryRawSha256': sha(glossary_path.read_bytes()),
                                'langSha256': draft['artifactSha256'],
                                'nativeSha256': native_receipt['sha256']}}
    if acceptance_path is not None:
        acceptance = json.loads(acceptance_path.read_bytes())
        validate_acceptance(acceptance, expected)
    if draft['locale'] != 'ru' or draft['sourceLocale'] != 'en':
        raise ValueError('Wrong locale/source binding')
    config = json.loads((ROOT/'localization/locales/ru/config.json').read_bytes())
    if config['runtimeBinding'].get('deliveryMechanism') == 'independent-guid':
        raise ValueError('Legacy replacement delivery is retired. Use tools/build_ru_vn_package.py for the independent RussianVN package.')
    if config['runtimeBinding']['existingResource'] != 'russian.lang':
        raise ValueError('Russian runtime resource binding differs')
    source_inventory_path = ROOT/'localization/source/english-occurrences.jsonl'
    source_glossary_path = ROOT/'localization/glossary/glossary.json'
    if sha(source_inventory_path.read_bytes()) != draft['sourceInventorySha256'] or sha(source_glossary_path.read_bytes()) != draft['sourceGlossaryRawSha256']:
        raise ValueError('Canonical source inventory/glossary differs')
    master = ROOT.parent/'SiteForMods/data/games/frostpunk'
    if sha((master/'glossary.json').read_bytes()) != draft['sourceGlossaryRawSha256']:
        raise ValueError('Master canonical source glossary differs')
    ru_entries = json.loads(glossary_path.read_bytes())['entries']
    ru_layer = {r['id']: {'term': r['term'], 'meaning': r['meaning']} for r in ru_entries}
    if json.loads((master/'glossary-translations.json').read_bytes())['ru'] != ru_layer:
        raise ValueError('Master canonical Russian layer differs')
    payload_path = ROOT/draft['artifact']
    payload = payload_path.read_bytes()
    source_path = ROOT/'localization/assets/localizations/english.lang'
    source = source_path.read_bytes()
    if sha(payload) != draft['artifactSha256'] or sha(source) != draft['sourceLangSha256']:
        raise ValueError('Compiled LANG source/target differs')
    src_rows, target_rows = parse_lang(source), parse_lang(payload)
    validate_target(src_rows, target_rows)
    if build_lang(target_rows) != payload or len(target_rows) != 23475:
        raise ValueError('Compiled LANG reconstruction differs')
    authored_fingerprints = verify_authored_inputs(ROOT, draft['batches'])
    for path, digest in draft['validationDependencies'].items():
        if sha((ROOT/path).read_bytes()) != digest:
            raise ValueError('LANG validation dependency changed')
    originals = {f'localizations{ext}': (BASE/'Resources'/f'localizations{ext}').read_bytes()
                 for ext in ('.dat', '.idx', '.str')}
    inventory = json.loads((ROOT/'localization/discovery/installation.json').read_bytes())
    known = {Path(r['path']).name: r for r in inventory['files']}
    for name, raw in originals.items():
        if sha(raw) != known[name]['sha256']:
            raise ValueError('Original archive identity differs: '+name)
    archives = append_overrides(originals, 'localizations', {'russian.lang': payload})
    before = records_from_bytes(originals, 'localizations')
    after = records_from_bytes(archives, 'localizations')
    if len(before) != 20 or [r['name'] for r in before] != [r['name'] for r in after]:
        raise ValueError('Archive membership/order differs')
    if not archives['localizations.dat'].startswith(originals['localizations.dat']) or archives['localizations.str'] != originals['localizations.str']:
        raise ValueError('Original DAT prefix/STR differs')
    russian = next(r for r in before if r['name'] == 'russian.lang')
    index_start = 11+russian['ordinal']*RECORD.size+4
    if (archives['localizations.idx'][:index_start] != originals['localizations.idx'][:index_start] or
            archives['localizations.idx'][index_start+24:] != originals['localizations.idx'][index_start+24:]):
        raise ValueError('IDX bytes outside Russian size/offset fields differ')
    with io.BytesIO(originals['localizations.dat']) as old_handle, io.BytesIO(archives['localizations.dat']) as new_handle:
        for old, new in zip(before, after):
            value = read_payload(new_handle, new)
            if new['name'] == 'russian.lang':
                if value != payload:
                    raise ValueError('Packaged Russian LANG differs')
            elif old != new or value != read_payload(old_handle, old):
                raise ValueError('Unrelated locale resource changed')
    original_native = (BASE/'MacOS/Frostpunk').read_bytes()
    native_path = ROOT/native_receipt['artifact']
    native = native_path.read_bytes()
    if sha(native) != native_receipt['sha256']:
        raise ValueError('Native signed artifact differs')
    unsigned, _ = patch_literal_data(original_native, native_authored)
    native_preservation = verify_signer_changes(unsigned, native)
    checked = subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(native_path)], capture_output=True)
    if checked.returncode or native_receipt['signature']['entitlements'] != {}:
        raise ValueError('Native signature/entitlement contract differs')
    files = {'Resources/'+name: raw for name, raw in archives.items()}
    files['MacOS/Frostpunk'] = native
    old_files = {'Resources/'+name: raw for name, raw in originals.items()}
    old_files['MacOS/Frostpunk'] = original_native
    status = 'accepted text release' if acceptance else 'review candidate; editorial acceptance pending'
    product = {'schemaVersion': 2, 'game': 'Frostpunk', 'contentVersion': '1.6.1',
               'platform': 'GOG macOS x86_64', 'locale': 'ru', 'runtimeLanguage': 'Russian',
               'status': status, 'langSha256': sha(payload), 'nativeSha256': sha(native),
               'editorialUnits': expected['editorialUnits'], 'langDispositions': 23475,
               'nativeDisplayUnits': len(native_authored['edits']),
               'sourceFiles': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in old_files.items()},
               'targetFiles': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in files.items()},
               'nativeSignature': 'local ad-hoc mod signature, empty entitlements; not publisher Developer ID',
               'preservation': 'Original DAT prefix, all STR bytes,19 unrelated active entries, all native code/other data exact except declared text slots and required signing metadata.',
               'scope': 'Independent Russian text from original source; video, textures, fonts and voices unchanged.',
               'runtime': 'owner-skipped; loader/font/layout/whole-app acceptance unverified',
               'manualReplacement': 'four files, not an atomic transaction; preserve backups and other directory contents',
               'authorship': 'Official Russian wording was not a translation source.'}
    guide = (ROOT/'localization/locales/ru/package/README.template.ru.txt').read_text()
    guide = guide.replace('{{STATUS}}', 'Редакторская проверка завершена. Текстовый пакет готов.' if acceptance else
                          'Кандидат для проверки: итоговый редакторский допуск ещё не получен.')
    guide = guide.replace('{{LANGSHA}}', sha(payload)).replace('{{NATIVESHA}}', sha(native))
    entries = {'manifest.json': encode(product), 'README.ru.txt': guide.encode(),
               'check_game.py': (ROOT/'tools/check_ru_package_game.py').read_bytes()}
    entries.update({'Contents/'+name: raw for name, raw in files.items()})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if name == 'Contents/MacOS/Frostpunk' else 0o100644) << 16
            archive.writestr(info, entries[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    zipped = buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
        if archive.namelist() != sorted(entries) or archive.testzip() is not None:
            raise ValueError('Package ZIP membership/CRC differs')
        for name, raw in entries.items():
            if archive.read(name) != raw:
                raise ValueError('Package member readback differs')
        if (archive.getinfo('Contents/MacOS/Frostpunk').external_attr >> 16) & 0o777 != 0o755:
            raise ValueError('Native ZIP mode differs')
    flavor = 'release' if acceptance else 'review'
    stem = 'frostpunk-independent-ru-text-1.6.1-'+sha(payload)[:12]+'-'+sha(native)[:12]+'-'+flavor
    target = ROOT/'dist'/('releases' if acceptance else 'candidates')/(stem+'.zip')
    evidence = ROOT/'localization/locales/ru/package'/stem
    checksum = target.with_suffix('.zip.sha256')
    if any(p.exists() for p in (target, checksum, evidence)):
        raise ValueError('Existing package outcome requires reconciliation')
    deps = [Path(__file__).resolve(), ROOT/'tools/check_ru_package_game.py', ROOT/'tools/frostpunk_archive_overlay.py',
            ROOT/'tools/frostpunk_assets.py', ROOT/'tools/frostpunk_native_text_patch.py', ROOT/'tools/sign_ru_native_candidate.py',
            ROOT/'tools/localization_input_fingerprints.py',
            ROOT/'localization/locales/ru/package/README.template.ru.txt']
    frozen = {checkpoint_path: checkpoint_raw, manifest_path: manifest_raw, source_path: source,
              payload_path: payload, native_path: native, native_authored_path: native_authored_raw,
              native_receipt_path: native_receipt_raw, BASE/'MacOS/Frostpunk': original_native}
    frozen.update({BASE/'Resources'/name: raw for name, raw in originals.items()})
    frozen[source_inventory_path] = source_inventory_path.read_bytes()
    frozen[source_glossary_path] = source_glossary_path.read_bytes()
    frozen[glossary_path] = glossary_path.read_bytes()
    frozen.update({p: p.read_bytes() for p in deps})
    frozen.update({ROOT/path: (ROOT/path).read_bytes() for path in authored_fingerprints})
    if acceptance_path is not None:
        frozen[acceptance_path] = acceptance_path.read_bytes()
    report = {'schemaVersion': 2, 'kind': status, 'package': {'path': str(target.relative_to(ROOT)), 'sha256': sha(zipped), 'bytes': len(zipped)},
              'manifest': product, 'archiveVerification': {'entriesDecoded': len(after), 'unrelatedEntriesExact': 19,
              'originalDatPrefixExact': archives['localizations.dat'].startswith(originals['localizations.dat']),
              'strExact': archives['localizations.str'] == originals['localizations.str'],
              'changedIndexOrdinals': [r['ordinal'] for a, r in zip(before, after) if a != r]},
              'nativePreservation': native_preservation, 'zipMembersReadbackExact': len(entries), 'nativeZipMode': '0755',
              'acceptance': str(acceptance_path.relative_to(ROOT)) if acceptance_path else None,
              'sourceHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'inputs': {str(p.relative_to(ROOT)): sha(raw) for p, raw in frozen.items()},
              'environment': {'python': platform.python_version(), 'zlib': zlib.ZLIB_RUNTIME_VERSION},
              'runtimeExercised': False, 'installed': False, 'published': False}
    target.parent.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True)
    write_rebind_outputs({target: zipped, checksum: (sha(zipped)+'  '+target.name+'\n').encode()}, frozen,
                         evidence/'build.json', encode(report))
    print(json.dumps({'package': str(target.relative_to(ROOT)), 'sha256': sha(zipped), 'bytes': len(zipped),
                      'status': status, 'members': len(entries), 'runtimeExercised': False}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--review-candidate', action='store_true')
    mode.add_argument('--acceptance', type=Path)
    args = parser.parse_args()
    build(args.acceptance.resolve() if args.acceptance else None)
