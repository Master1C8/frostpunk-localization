#!/usr/bin/env python3
"""Freeze the full zh-TW semantic review corpus and its dependencies."""
import argparse
from pathlib import Path
import subprocess

from build_es419_draft import ROOT, encode, load, ordinal, sha
from frostpunk_assets import archive_records, build_lang, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config
from frostpunk_native_strings import decode_macho, extract_strings
from frostpunk_native_text_patch import patch_literal_data
from prepare_es419_review_bundle import json_lines, verify_original_resources
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target

LOCALE = ROOT / 'localization/locales/zh-TW'


def authoring_index(build, pin):
    owners, reasons, packets = {}, {}, []
    for record in build['batches']:
        path = record['path']
        batch = load(pin(path, record['sha256']))
        ids = set(batch['translations'])
        if 'creditsHeadings' in batch:
            derived = load(pin(batch['creditsHeadings'], record['derived']['headingsSha256']))
            assert derived['sourceId'] not in ids
            ids.add(derived['sourceId'])
        if 'subtitleCues' in batch:
            derived = load(pin(batch['subtitleCues'], record['derived']['cueSha256']))
            assert not ids & derived['tracks'].keys()
            ids.update(derived['tracks'])
        assert len(ids) == record['dispositions'] and not ids & owners.keys(), path
        owners.update(dict.fromkeys(ids, path))
        reasons.update(batch.get('intentionalUnchanged', {}))
        packets.append({'id': Path(path).stem, 'authoringPath': path,
                        'ids': sorted(ids, key=ordinal)})
    return owners, reasons, packets


def paired_row(identity, source, target, **context):
    return {'id': identity, **context, 'source': source, 'target': target,
            'sourceUtf16Sha256': sha(source.encode('utf-16le', 'surrogatepass')),
            'targetUtf16Sha256': sha(target.encode('utf-16le', 'surrogatepass'))}


def native_rows(state, readiness, pin):
    ref = state['nativeDisplayDraft']
    draft = load(pin(ref['path'], ref['sha256']))
    receipt = load(pin(ref['staticReceipt'], ref['staticReceiptSha256']))
    assert receipt['authoredSha256'] == ref['sha256']
    ledger = draft['sourceRoleLedger']
    assert (ledger['path'], ledger['sha256']) == (readiness['ledger'], readiness['ledgerSha256'])
    roles = load(pin(ledger['path'], ledger['sha256']))
    original_path = Path(state['probe']['app']) / 'Contents/Resources/VNLocalizations/Frostpunk.original'
    assert str(original_path) == receipt['originalExecutable']
    original = pin(original_path, draft['sourceSha256'])
    rebuilt, evidence = patch_literal_data(original, draft)
    assert sha(rebuilt) == receipt['targetSha256'] == ref['candidateUnsignedSha256']
    edits = {r['id']: r for r in draft['edits']}
    exact = draft['intentionalUnchanged']
    assert set(evidence['changedSourceIds']) == edits.keys()
    paired = []
    for row in roles['rows']:
        if row['category'] != 'confirmed-display-with-authored-adaptation':
            continue
        identity = row['id']
        start, end = row['sourceSpan']
        source = original[start:end].decode('utf-16le')
        target = rebuilt[start:end].decode('utf-16le').rstrip('\0')
        assert source == row['value']
        assert target == (edits[identity]['target'] if identity in edits else exact[identity]['value'])
        context = {
            'authorContext': edits.get(identity, {}).get('context'),
            'sourceRole': row['reason'],
            'sourceDisposition': row.get('reviewDisposition'),
        }
        paired.append(paired_row(identity, source, target, ordinal=None, role='display',
                                 sourceSpan=row['sourceSpan'], owner=ref['path'],
                                 intentionalUnchanged=exact.get(identity, {}).get('reason'),
                                 consumerContext=context))
    assert len(paired) == ref['confirmedDisplayUnits'] == 4
    assert {r['id'] for r in paired} == edits.keys() | exact.keys() == set(receipt['confirmedNativeIds'])
    generated = draft['preservedGeneratedData']
    row, = [r for r in roles['rows'] if r['id'] == generated['id']]
    start, end = row['sourceSpan']
    assert original[start:end + 2] == rebuilt[start:end + 2] == generated['value'].encode('utf-16le') + b'\0\0'
    return paired, original


def main(output):
    if not __debug__:
        raise RuntimeError('Review preflight requires enabled validation assertions')
    output = output.resolve()
    dist = ROOT / 'dist'
    if not output.is_relative_to(dist) or output == dist or output.exists():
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

    def read_ref(ref):
        return pin(ref['path'], ref['sha256'])

    def reference(path):
        path = ROOT / path
        return {'path': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                'sha256': sha(pin(path))}

    config = load(pin(LOCALE / 'config.json'))
    model = {'provider': 'openai', 'name': 'gpt-6.1-sol', 'reasoning': 'high'}
    assert config['siteLocale'] == 'zh-TW' and config['sourceLocale'] == 'en'
    assert {k: config['model'][k] for k in model} == model
    for path, digest in config['processBinding'].items():
        pin(path, digest)
    source_refs = {Path(r['path']).name: r for r in config['source']['inputs']}
    for ref in source_refs.values():
        read_ref(ref)

    state = load(pin('localization/CHECKPOINT.json'))['locales']['zh-TW']
    draft = state['draft']
    build = load(read_ref(draft['verification']))
    rebuild = load(read_ref(state['editorial']['rebuildVerification']))
    assert rebuild['artifact'] != build['artifact']
    assert {k: v for k, v in rebuild.items() if k != 'artifact'} == {
        k: v for k, v in build.items() if k != 'artifact'}
    translated = read_ref(draft['compiledLang'])
    assert build['artifact'] == draft['compiledLang']['path']
    assert pin(rebuild['artifact'], build['compiledLangSha256']) == translated
    assert build['preservationAndReadback'] == 'passed'
    original = pin(source_refs['english.lang']['path'], build['sourceLangSha256'])
    inventory_raw = pin(source_refs['english-occurrences.jsonl']['path'], build['sourceInventorySha256'])
    inventory = [load(line) for line in inventory_raw.splitlines()]
    source, target = parse_lang(original), parse_lang(translated)
    assert len(source) == len(target) == len(inventory) == build['totalRecords'] == build['authoredDispositions'] == 23475
    assert build_lang(source) == original and build_lang(target) == translated
    assert validate_target(source, target)
    protection = load(pin(source_refs['preserve-exactly.json']['path'], build['protectionSha256']))
    locks = {r['id']: r['value'] for r in protection['wholeValueLocks']}
    assert len(locks) == build['wholeValueLocksChecked'] == 804

    glossary = config['glossary']
    canonical = load(read_ref(glossary['source']))
    layer = load(pin(glossary['canonicalTranslationsPath']))['zh-TW']
    assert sha(encode(layer)) == glossary['layerSha256'] == build['targetGlossaryLayerSha256']
    assert glossary['source']['sha256'] == build['sourceGlossaryRawSha256']
    assert [r['id'] for r in canonical] == list(layer) and len(layer) == glossary['entries'] == 328
    for key in ('baselineReview', 'baselineCoverage', 'extensionReview'):
        read_ref(glossary[key])
    roster = 'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json'
    selection = load(pin(roster))
    read_ref(selection['sourceRoleSelection'])
    read_ref(selection['canonicalSource'])
    history_sha = selection['sourceInventory']['sha256']
    history = pin(f'localization/source/history/{history_sha}/english-occurrences.jsonl', history_sha)
    old = [load(line) for line in history.splitlines()]
    assert len(old) == len(inventory)
    assert all((a['id'], a['key'], a['value']) == (b['id'], b['key'], b['value']) for a, b in zip(old, inventory))

    registry = load(pin(source_refs['special-scenes.json']['path'], build['registrySha256']))
    cases = {c['id']: c for c in registry['cases']}
    decisions = load(read_ref(config['pretranslation']['specialSceneDecisions']))
    assert decisions['status'] == 'passed for ordinary translation'
    assert set(cases) == set(decisions['cases']) == set(build['completeDraftCases'])
    for case_id, case in cases.items():
        values = [[i, target[ordinal(i)]['value']] for i in case['sourceIds']]
        assert sha(encode(values)) == decisions['cases'][case_id]['targetValuesSha256'], case_id
    read_ref(decisions['probe'])
    read_ref(state['probe']['receipt'])
    fonts = load(read_ref(draft['latestAuthoredFontCoverage']))
    assert fonts['compiledLangSha256'] == build['compiledLangSha256']
    assert fonts['nativeAuthoredSha256'] == state['nativeDisplayDraft']['sha256']
    assert len(fonts['candidateRules']) == 4
    assert not any(group['missing'] for rule in fonts['candidateRules'] for group in rule['groups'].values())
    deps = decisions['sourceDependencies']
    paths = dict(deps['decodedSha256'])
    project_path = source_refs['project.configbin']['path']
    project_source = pin(project_path, paths.pop(project_path))
    archive_root = ROOT / deps['readOnlyArchiveRoot']
    resources = verify_original_resources({'sourceDependencies': {
        'archiveRoot': archive_root, 'decodedSha256': paths}})
    project, = [row for row in archive_records(archive_root, 'common') if row['name'] == 'project.configbin']
    with (archive_root / 'common.dat').open('rb') as stream:
        actual_config = read_payload(stream, project)
    assert actual_config == custom_project_config(project_source, config['probe']['previousLocales'])
    resources['originalProjectConfig'] = reference(project_path)
    resources['previousLocaleProjectConfigSha256'] = sha(actual_config)

    owners, reasons, packets = authoring_index(build, pin)
    assert {r['id'] for r in inventory} == owners.keys()
    assert set(reasons) == set(build['unchangedDispositions'])
    paired, exact_display = [], []
    for row, a, b in zip(inventory, source, target):
        identity = row['id']
        assert ordinal(identity) == a['ordinal'] == b['ordinal']
        assert a['key'] == b['key'] == row['key'] and a['value'] == row['value']
        assert (a['value'] == b['value']) == (identity in reasons)
        if identity in locks:
            assert a['value'] == b['value'] == locks[identity]
        elif identity in reasons and row['role'] in ('display', 'mixed'):
            exact_display.append(identity)
        paired.append(paired_row(identity, a['value'], b['value'], ordinal=a['ordinal'],
                                 key=a['key'], role=row['role'], owner=owners[identity],
                                 intentionalUnchanged=reasons.get(identity), wholeValueLock=identity in locks))
    assert sum(r['source'] != r['target'] for r in paired) == build['changedRecords']
    readiness_path = source_refs['current-decision.json']['path']
    readiness = load(pin(readiness_path))
    assert readiness['status'] == 'passed'
    native, native_original = native_rows(state, readiness, pin)
    native_ids = [r['id'] for r in native]
    paired.extend(native)
    packets.append({'id': 'native-confirmed-display', 'authoringPath': native[0]['owner'], 'ids': native_ids})
    assert len(paired) == 23479

    catalog_path = 'localization/locales/ru/audit/regressions-20261101-v2/catalog.json'
    catalog = load(pin(catalog_path))
    for name, item in catalog['inputs'].items():
        if name == 'nativeInventory':
            physical = extract_strings(native_original, decode_macho(native_original))
            assert sha(json_lines(physical)) == item['sha256']
        else:
            read_ref(item)
    components = {c['id']: c['sourceIds'] for c in catalog['components']}
    assert len(components) == len(catalog['components'])
    assert set(components['all-special-scenes']) == {i for c in cases.values() for i in c['sourceIds']}
    assert set(components['confirmed-native-display']) == set(native_ids)
    components['intentional-unchanged-display'] = exact_display
    regression_ids = {i for ids in components.values() for i in ids}
    assert regression_ids <= {r['id'] for r in paired}
    regressions = {'sourceCatalog': reference(catalog_path), 'components': components,
                   'ids': [r['id'] for r in paired if r['id'] in regression_ids]}
    pending = {output / 'paired-corpus.jsonl': json_lines(paired),
               output / 'packet-index.json': encode(packets),
               output / 'mandatory-regressions.json': encode(regressions),
               output / 'glossary-zh-TW.json': encode(layer)}
    for path in (Path(__file__), 'tools/build_es419_draft.py', 'tools/build_zh_tw_draft.py',
                 'tools/prepare_es419_review_bundle.py', 'tools/frostpunk_assets.py',
                 'tools/frostpunk_custom_locales.py', 'tools/frostpunk_native_strings.py',
                 'tools/frostpunk_native_text_patch.py', 'tools/validate_source.py',
                 'tools/rebind_source_classification.py', 'localization/project.json'):
        pin(path)
    native_ref = state['nativeDisplayDraft']
    manifest = {
        'schemaVersion': 1, 'kind': 'complete pinned semantic review input',
        'createdFromHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'locale': 'zh-TW', 'sourceLocale': 'en', 'gameContentVersion': config['gameContentVersion'],
        'platform': config['platform'], 'model': model, 'previousAcceptedLocaleRelease': None,
        'source': reference(source_refs['english.lang']['path']),
        'inventory': reference(source_refs['english-occurrences.jsonl']['path']),
        'target': reference(build['artifact']), 'targetManifest': draft['verification'],
        'native': {'authored': reference(native_ref['path']), 'staticReceipt': reference(native_ref['staticReceipt']),
                   'units': len(native_ids), 'verifiedPhysicalLedger': catalog['inputs']['nativeInventory']},
        'records': len(paired), 'packets': len(packets), 'changedLangValues': build['changedRecords'],
        'intentionalUnchangedDisplayLangValues': len(exact_display),
        'mandatoryRegressionUnits': len(regression_ids), 'semanticCoverageCredited': 0,
        'sourceRoleEvidence': reference(readiness_path),
        'originalSourceQuestions': readiness['remainingClassifiedQuestions'],
        'specialSceneResources': resources,
        'imageTextScope': 'Text-only locale. The registered Folio illustration is preserved as an original resource.',
        'runtime': 'Final package checks pending. Prior locale selection and rendering used a synthetic payload.',
        'frozenInputs': [reference(path) for path in frozen],
        'outputs': {p.name: {'sha256': sha(raw), 'bytes': len(raw)} for p, raw in pending.items()},
    }
    output.mkdir()
    write_rebind_outputs(pending, frozen, output / 'manifest.json', encode(manifest))
    print(f'{len(paired)} paired records; {len(packets)} authoring packets; {len(regression_ids)} regression units.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    main(parser.parse_args().output)
