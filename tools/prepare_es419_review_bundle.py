#!/usr/bin/env python3
"""Freeze the complete es-419 draft, source evidence and editorial regression IDs."""
import argparse
import json
from pathlib import Path
import subprocess

from build_es419_draft import GLOSSARY, LOCALE, ROOT, encode, load, sha
from frostpunk_assets import archive_records, build_lang, parse_lang, read_payload
from frostpunk_native_strings import decode_macho, extract_strings
from frostpunk_native_text_patch import patch_literal_data
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target


def json_lines(rows):
    return b''.join((json.dumps(row, ensure_ascii=True, separators=(',', ':')) + '\n').encode()
                    for row in rows)


def verify_original_resources(decisions):
    dependency = decisions['sourceDependencies']
    root = Path(dependency['archiveRoot'])
    indices = {}
    verified = {}
    for path, expected in dependency['decodedSha256'].items():
        _, _, archive, inner = path.split('/', 3)
        if inner.endswith('.texture.zst'):
            inner = inner.removesuffix('.zst')
        if archive not in indices:
            indices[archive] = {r['name']: r for r in archive_records(root, archive)}
        with (root / (archive + '.dat')).open('rb') as stream:
            actual = sha(read_payload(stream, indices[archive][inner]))
        if actual != expected:
            raise ValueError(f'Original special-scene dependency differs: {path}')
        verified[path] = actual
    return {'archiveRoot': str(root), 'decodedSha256': verified}


def main(output, rebuild_receipt):
    if not __debug__:
        raise RuntimeError('Review preflight requires enabled validation assertions')
    output = output.resolve()
    if not output.is_relative_to(ROOT / 'dist') or output == ROOT / 'dist' or output.exists():
        raise ValueError('Use a new output directory under project dist/')
    frozen = {}

    def pin(path, expected=None):
        path = ROOT / path
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        if expected is not None and sha(raw) != expected:
            raise ValueError(f'Review input fingerprint differs: {path}')
        return raw

    def reference(path):
        path = ROOT / path
        return {'path': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                'sha256': sha(pin(path))}

    config_path = LOCALE / 'config.json'
    config = load(pin(config_path))
    model = {'provider': 'openai', 'name': 'gpt-6.1-sol', 'reasoning': 'high'}
    assert config['model'] == model
    for path, digest in config['processBinding'].items():
        pin(path, digest)
    state = config['pretranslation']
    build = state['verification']
    source_path = 'localization/assets/localizations/english.lang'
    inventory_path = 'localization/source/english-occurrences.jsonl'
    original = pin(source_path, build['sourceLangSha256'])
    inventory_raw = pin(inventory_path, build['sourceInventorySha256'])
    translated = pin(build['artifact'], build['compiledLangSha256'])
    receipt_path = Path(build['artifact']).with_name('verification.json')
    assert load(pin(receipt_path)) == build
    rebuild = load(pin(rebuild_receipt))
    assert rebuild['artifact'] != build['artifact']
    assert {k: v for k, v in rebuild.items() if k != 'artifact'} == {
        k: v for k, v in build.items() if k != 'artifact'}
    assert pin(rebuild['artifact'], build['compiledLangSha256']) == translated
    assert build['preservationAndReadback'] == 'passed'
    source, target = parse_lang(original), parse_lang(translated)
    inventory = [load(line) for line in inventory_raw.splitlines()]
    assert len(source) == len(target) == len(inventory) == build['totalRecords'] == 23475
    assert build_lang(source) == original and build_lang(target) == translated
    assert validate_target(source, target)
    protection = load(pin('localization/source/preserve-exactly.json', build['protectionSha256']))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    assert len(locks) == build['wholeValueLocksChecked'] == 804

    glossary = load(pin(GLOSSARY / 'glossary.json', build['sourceGlossaryRawSha256']))
    layer = load(pin(GLOSSARY / 'glossary-translations.json'))['es-419']
    assert sha(encode(layer)) == build['targetGlossaryLayerSha256']
    assert len(glossary) == config['glossary']['entries'] == 328
    assert [row['id'] for row in glossary] == list(layer)
    for key in ('baselineReview', 'extensionReview'):
        pin(config['glossary'][key])
    roster = 'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json'
    selection = load(pin(roster))
    pin(selection['sourceRoleSelection']['path'], selection['sourceRoleSelection']['sha256'])
    pin(selection['canonicalSource']['path'], selection['canonicalSource']['sha256'])
    history_sha = selection['sourceInventory']['sha256']
    history = pin(f'localization/source/history/{history_sha}/english-occurrences.jsonl', history_sha)
    old_inventory = [load(line) for line in history.splitlines()]
    assert len(old_inventory) == len(inventory)
    assert all((a['id'], a['key'], a['value']) == (b['id'], b['key'], b['value'])
               for a, b in zip(old_inventory, inventory))

    registry = load(pin('localization/source/special-scenes.json', build['registrySha256']))
    cases = {case['id']: case for case in registry['cases']}
    decision_ref = state['specialSceneDecisions']
    decisions = load(pin(decision_ref['path'], decision_ref['sha256']))
    assert decisions['status'] == 'passed for ordinary translation'
    assert set(cases) == set(decisions['cases']) == set(build['completeDraftCases'])
    target_by_id = {row['id']: value['value'] for row, value in zip(inventory, target)}
    for case_id, case in cases.items():
        case_values = [[key, target_by_id[key]] for key in case['sourceIds']]
        assert sha(encode(case_values)) == decisions['cases'][case_id]['targetValuesSha256'], case_id
    resource_check = verify_original_resources(decisions)
    for probe in decisions['probes'].values():
        pin(probe['path'], probe['sha256'])
    for path in ('credits-contract.json', 'cinematic-structure.json', 'consumer-coverage.json',
                 'catalog-audit.json', 'native-text-inventory.json'):
        pin('localization/source/' + path)

    owners, reasons, packets = {}, {}, []
    for record in build['batches']:
        path = record['path']
        batch = load(pin(path, record['sha256']))
        ids = set(batch['translations'])
        for field in ('creditsHeadings', 'subtitleCues'):
            if field in batch:
                adapter_path = batch[field]
                derived = load(pin(adapter_path))
                proof = record['derived']
                digest_key = 'headingsSha256' if field == 'creditsHeadings' else 'cueSha256'
                assert sha(pin(adapter_path)) == proof[digest_key]
                additions = {derived['sourceId']} if field == 'creditsHeadings' else set(derived['tracks'])
                assert not additions & ids
                ids.update(additions)
        assert len(ids) == record['dispositions'] and not ids & owners.keys()
        owners.update(dict.fromkeys(ids, path))
        reasons.update(batch.get('intentionalUnchanged', {}))
        packets.append({'id': Path(path).stem, 'authoringPath': path,
                        'ids': sorted(ids, key=lambda key: int(key.split(':')[1]))})
    assert {row['id'] for row in inventory} == owners.keys()
    assert set(reasons) == set(build['unchangedDispositions'])

    def pair(identity, a, b, **context):
        return {'id': identity, **context, 'source': a, 'target': b,
                'sourceUtf16Sha256': sha(a.encode('utf-16le', 'surrogatepass')),
                'targetUtf16Sha256': sha(b.encode('utf-16le', 'surrogatepass'))}

    paired, unchanged_display = [], []
    for row, a, b in zip(inventory, source, target):
        identity = row['id']
        assert identity == f"english.lang:{a['ordinal']}"
        assert a['key'] == b['key'] == row['key'] and a['value'] == row['value']
        assert (a['value'] == b['value']) == (identity in reasons)
        if identity in locks:
            assert b['value'] == a['value'] == locks[identity]
        elif identity in reasons and row['role'] in ('display', 'mixed'):
            unchanged_display.append(identity)
        paired.append(pair(identity, a['value'], b['value'], ordinal=a['ordinal'], key=a['key'],
                           role=row['role'], owner=owners[identity],
                           intentionalUnchanged=reasons.get(identity), wholeValueLock=identity in locks))
    assert sum(r['source'] != r['target'] for r in paired) == build['changedRecords']

    native_ref = state['nativeDisplayDraft']
    native = load(pin(native_ref['path'], native_ref['sha256']))
    static = load(pin(native_ref['staticReceipt'], native_ref['staticReceiptSha256']))
    assert static['authoredSha256'] == native_ref['sha256']
    role_ref = native['sourceRoleLedger']
    roles = load(pin(role_ref['path'], role_ref['sha256']))
    native_source = ROOT / config['rendererProbe']['localRuntimeRoot'] / (
        'Frostpunk.app/Contents/Resources/VNLocalizations/Frostpunk.original')
    original_native = pin(native_source, native['sourceSha256'])
    compiled_native, evidence = patch_literal_data(original_native, native)
    assert sha(compiled_native) == static['targetSha256']
    edits = {row['id']: row for row in native['edits']}
    exact = native['intentionalUnchanged']
    native_ids = []
    for row in roles['rows']:
        if row['category'] != 'confirmed-display-with-authored-adaptation':
            continue
        identity = row['id']
        start, stop = row['sourceSpan']
        assert original_native[start:stop].decode('utf-16le') == row['value']
        actual = compiled_native[start:stop].decode('utf-16le').rstrip('\0')
        if identity in edits:
            assert actual == edits[identity]['target']
            context = edits[identity]['context']
        else:
            assert actual == exact[identity]['value'] == row['value']
            context = row['reason']
        paired.append(pair(identity, row['value'], actual, ordinal=None, role='display',
                           sourceSpan=row['sourceSpan'], owner=native_ref['path'],
                           intentionalUnchanged=exact.get(identity, {}).get('reason'),
                           consumerContext=context))
        native_ids.append(identity)
    assert set(native_ids) == edits.keys() | exact.keys() and len(native_ids) == 4
    assert set(evidence['changedSourceIds']) == edits.keys()
    packets.append({'id': 'native-confirmed-display', 'authoringPath': native_ref['path'],
                    'ids': native_ids})
    assert len(paired) == 23479

    previous_catalog = 'localization/locales/ru/audit/regressions-20261101-v2/catalog.json'
    regressions = load(pin(previous_catalog))
    for name, item in regressions['inputs'].items():
        if name == 'nativeInventory':
            # The archive retains this ledger as a reproducible output.
            source_rows = extract_strings(original_native, decode_macho(original_native))
            assert sha(json_lines(source_rows)) == item['sha256']
            continue
        pin(item['path'], item['sha256'])
    components = {item['id']: item['sourceIds'] for item in regressions['components']}
    assert set(components['all-special-scenes']) == {key for c in cases.values() for key in c['sourceIds']}
    assert set(components['confirmed-native-display']) == set(native_ids)
    components['intentional-unchanged-display'] = unchanged_display
    regression_ids = {key for keys in components.values() for key in keys}
    assert regression_ids <= {row['id'] for row in paired}
    catalog = {'sourceCatalog': reference(previous_catalog), 'components': components,
               'ids': [row['id'] for row in paired if row['id'] in regression_ids]}
    pending = {output / 'paired-corpus.jsonl': json_lines(paired),
               output / 'packet-index.json': encode(packets),
               output / 'mandatory-regressions.json': encode(catalog),
               output / 'glossary-es-419.json': encode(layer)}
    source_readiness = 'localization/source/review/native-source-dispositions-20261101/current-decision.json'
    readiness = load(pin(source_readiness))
    assert readiness['ledgerSha256'] == role_ref['sha256']
    for path in (Path(__file__).resolve(), 'tools/build_es419_draft.py', 'tools/frostpunk_assets.py',
                 'tools/frostpunk_native_strings.py', 'tools/frostpunk_native_text_patch.py', 'tools/validate_source.py',
                 'tools/rebind_source_classification.py', 'localization/project.json'):
        pin(path)
    manifest = {
        'schemaVersion': 1, 'kind': 'complete pinned semantic review input',
        'createdFromHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'locale': 'es-419', 'sourceLocale': 'en', 'gameContentVersion': config['gameContentVersion'],
        'platform': config['platform'], 'model': model, 'previousAcceptedEs419Release': None,
        'source': reference(source_path), 'inventory': reference(inventory_path),
        'target': reference(build['artifact']), 'targetManifest': reference(receipt_path),
        'native': {'authored': reference(native_ref['path']), 'staticReceipt': reference(native_ref['staticReceipt']),
                   'sourceSha256': native['sourceSha256'], 'units': len(native_ids),
                   'verifiedPhysicalLedger': regressions['inputs']['nativeInventory']},
        'records': len(paired), 'packets': len(packets), 'changedLangValues': build['changedRecords'],
        'intentionalUnchangedDisplayLangValues': len(unchanged_display),
        'mandatoryRegressionUnits': len(regression_ids), 'semanticCoverageCredited': 0,
        'sourceRoleEvidence': reference(source_readiness),
        'originalSourceQuestions': readiness['remainingClassifiedQuestions'],
        'specialSceneResources': resource_check,
        'imageTextScope': 'Text-only locale draft. The registered Folio illustration is an original preserved resource.',
        'runtime': 'Final package checks pending. Prior locale selector and rendering probes used a synthetic payload.',
        'frozenInputs': [reference(path) for path in frozen],
        'outputs': {path.name: {'sha256': sha(raw), 'bytes': len(raw)} for path, raw in pending.items()},
    }
    output.mkdir()
    write_rebind_outputs(pending, frozen, output / 'manifest.json', encode(manifest))
    print(f'{len(paired)} paired records; {len(packets)} packets; {len(regression_ids)} regression units.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--rebuild-receipt', required=True, type=Path)
    args = parser.parse_args()
    main(args.output, args.rebuild_receipt)
