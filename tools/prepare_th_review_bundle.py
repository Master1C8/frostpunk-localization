#!/usr/bin/env python3
"""Freeze the complete Thai corpus for the universal semantic review."""
import argparse
from pathlib import Path
import subprocess

from build_es419_draft import GLOSSARY, ROOT, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_native_strings import decode_macho, extract_strings
from frostpunk_native_text_patch import patch_literal_data
from frostpunk_locale_formats import format_adaptation_applied, load_format_adaptations
from prepare_es419_review_bundle import json_lines
from prepare_zh_tw_review_bundle import authoring_index, paired_row
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target


LOCALE = Path('localization/locales/th')
REGRESSIONS = 'localization/locales/ru/audit/regressions-20261101-v2/catalog.json'
ROSTER = 'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json'
MODEL = {'provider': 'openai', 'name': 'gpt-6.1-sol', 'reasoning': 'high'}


def compare_lang(inventory, source, target, owners, reasons, locks, format_adaptations=None):
    paired = []
    adaptations = format_adaptations or {}
    for row, before, after in zip(inventory, source, target):
        identity = row['id']
        assert ordinal(identity) == row['ordinal'] == before['ordinal'] == after['ordinal']
        assert row['key'] == before['key'] == after['key'] and row['value'] == before['value']
        assert (before['value'] == after['value']) == (identity in reasons), identity
        adapted = format_adaptation_applied(before, after['value'], adaptations)
        if identity in locks:
            assert before['value'] == locks[identity], identity
            assert adapted or after['value'] == locks[identity], identity
        paired.append(paired_row(identity, before['value'], after['value'], ordinal=row['ordinal'],
                                 key=row['key'], role=row['role'], owner=owners[identity],
                                 intentionalUnchanged=reasons.get(identity), wholeValueLock=identity in locks))
        if adapted:
            paired[-1]['approvedFormatAdaptation'] = adaptations[identity]
    return paired


def compare_native(native, readiness, executable, inventory_raw, pin):
    authored = native['authored']
    receipt = load(pin(**native['readbackReceipt']))
    draft = load(pin(**authored))
    assert draft['locale'] == 'th' and draft['sourceLocale'] == 'en'
    assert receipt['authoredSha256'] == authored['sha256']
    assert draft['sourceSha256'] == native['sourceSha256'] == receipt['sourceSha256']
    ledger = draft['sourceRoleLedger']
    assert (ledger['path'], ledger['sha256']) == (readiness['ledger'], readiness['ledgerSha256'])
    assert readiness['status'] == 'passed'
    roles = load(pin(**ledger))
    original = pin(executable, native['sourceSha256'])
    assert json_lines(extract_strings(original, decode_macho(original))) == inventory_raw
    rebuilt, evidence = patch_literal_data(original, draft)
    assert sha(rebuilt) == evidence['targetSha256'] == receipt['targetSha256'] == native['unsignedReadbackSha256']
    edits = {row['id']: row for row in draft['edits']}
    exact = draft['intentionalUnchanged']
    assert set(evidence['changedSourceIds']) == set(receipt['changedSourceIds']) == edits.keys()
    assert not edits.keys() & exact.keys()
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
        paired.append(paired_row(identity, source, target, ordinal=None, role='display',
                                 sourceSpan=row['sourceSpan'], owner=authored['path'],
                                 intentionalUnchanged=exact.get(identity, {}).get('reason'),
                                 consumerContext={'sourceRole': row['reason'],
                                                  'authorContext': edits.get(identity, {}).get('context')}))
    assert len(paired) == receipt['nativeDispositions'] == 4
    assert {row['id'] for row in paired} == edits.keys() | exact.keys()
    generated = draft['preservedGeneratedData']
    row, = [row for row in roles['rows'] if row['id'] == generated['id']]
    start, end = row['sourceSpan']
    assert original[start:end + 2] == rebuilt[start:end + 2] == generated['value'].encode('utf-16le') + b'\0\0'
    return paired


def main(output, first_receipt, rebuild_receipt):
    if not __debug__:
        raise RuntimeError('Review preflight requires enabled validation assertions')
    output = output.resolve()
    if not output.is_relative_to(ROOT / 'dist') or output == ROOT / 'dist' or output.exists():
        raise ValueError('Use a new output directory under project dist/')

    frozen = {}

    def pin(path, sha256=None):
        path = ROOT / path
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        if sha256 is not None and sha(raw) != sha256:
            raise ValueError(f'Review input fingerprint differs: {path}')
        return raw

    def reference(path):
        path = ROOT / path
        label = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(label), 'sha256': sha(pin(path))}

    config = load(pin(LOCALE / 'translation.json'))
    assert config['siteLocale'] == 'th' and config['sourceLocale'] == 'en'
    if config.get('protectedFormatAdaptation'):
        pin(**config['protectedFormatAdaptation'])
    format_adaptations = load_format_adaptations(config)
    assert {key: config['model'][key] for key in MODEL} == MODEL
    for path, digest in config['processBinding'].items():
        pin(path, digest)
    source_refs = {Path(ref['path']).name: ref for ref in config['source']['inputs']}
    for ref in source_refs.values():
        pin(**ref)
    probe_config = load(pin(LOCALE / 'config.json'))
    assert config['runtimeIdentity'] == probe_config['runtimeIdentity']
    for key in ('referenceFont', 'license'):
        ref = probe_config['probe'][key]
        pin(ref['path'], ref['sha256'])
    state = load(pin('localization/CHECKPOINT.json'))['locales']['th']

    build, rebuild = (load(pin(path)) for path in (first_receipt, rebuild_receipt))
    assert build['artifact'] != rebuild['artifact']
    assert {k: v for k, v in build.items() if k != 'artifact'} == {
        k: v for k, v in rebuild.items() if k != 'artifact'}
    original = pin(source_refs['english.lang']['path'], build['sourceLangSha256'])
    inventory_raw = pin(source_refs['english-occurrences.jsonl']['path'], build['sourceInventorySha256'])
    translated = pin(build['artifact'], build['compiledLangSha256'])
    assert translated == pin(rebuild['artifact'], build['compiledLangSha256'])
    inventory = [load(line) for line in inventory_raw.splitlines()]
    source, target = parse_lang(original), parse_lang(translated)
    count = config['source']['langRecords']
    assert len(source) == len(target) == len(inventory) == build['totalRecords'] == build['authoredDispositions'] == count
    assert build['preservationAndReadback'] == 'passed' and validate_target(source, target, format_adaptations)
    assert build_lang(source) == original and build_lang(target) == translated
    protection = load(pin(source_refs['preserve-exactly.json']['path'], build['protectionSha256']))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    assert len(locks) == build['wholeValueLocksChecked'] == 804

    glossary_config = config['glossary']
    glossary_source = pin(GLOSSARY / 'glossary.json', glossary_config['sourceSha256'])
    assert sha(glossary_source) == build['sourceGlossaryRawSha256']
    glossary = load(pin(GLOSSARY / 'glossary-translations.json'))['th']
    assert [entry['id'] for entry in load(glossary_source)] == list(glossary)
    assert len(glossary) == glossary_config['entries'] == 328
    assert sha(encode(glossary)) == glossary_config['layerSha256'] == build['targetGlossaryLayerSha256']
    for key in ('baselineReview', 'extensionReview'):
        pin(**state['glossary'][key])
    roster = load(pin(ROSTER))
    assert pin(**roster['canonicalSource']) == glossary_source
    pin(**roster['sourceRoleSelection'])
    historic_hash = roster['sourceInventory']['sha256']
    history = pin(f'localization/source/history/{historic_hash}/english-occurrences.jsonl', historic_hash)
    historic_rows = [load(line) for line in history.splitlines()]
    assert len(historic_rows) == count
    assert all((a['id'], a['key'], a['value']) == (b['id'], b['key'], b['value'])
               for a, b in zip(historic_rows, inventory))

    registry = load(pin(source_refs['special-scenes.json']['path'], build['registrySha256']))
    cases = {case['id']: case for case in registry['cases']}
    decisions = load(pin(**config['pretranslation']['specialSceneDecisions']))
    assert decisions['status'] == 'passed for ordinary translation'
    assert set(cases) == set(decisions['cases']) == set(build['completeDraftCases'])
    for name, case in cases.items():
        values = [[identity, target[ordinal(identity)]['value']] for identity in case['sourceIds']]
        assert sha(encode(values)) == decisions['cases'][name]['targetValuesSha256'], name
    pin(**decisions['probe'])

    owners, reasons, packets = authoring_index(build, pin)
    adapted_ids = {identity for identity in format_adaptations
                   if format_adaptation_applied(source[ordinal(identity)], target[ordinal(identity)]['value'],
                                                format_adaptations)}
    assert owners.keys() == {row['id'] for row in inventory} and locks.keys() - adapted_ids <= reasons.keys()
    assert set(reasons) == set(build['unchangedDispositions'])
    paired = compare_lang(inventory, source, target, owners, reasons, locks, format_adaptations)
    assert sum(row['source'] != row['target'] for row in paired) == build['changedRecords']
    exact_display = [row['id'] for row in paired if row['intentionalUnchanged'] and not row['wholeValueLock']
                     and row['role'] in ('display', 'mixed')]
    native_ref = state['translateEdit']['nativeDisplayDraft']
    readiness = load(pin(**source_refs['current-decision.json']))
    executable = Path(probe_config['probe']['baseApp']) / 'Contents/Resources/VNLocalizations/Frostpunk.original'
    native = compare_native(native_ref, readiness, executable, pin(**source_refs['native-string-occurrences.jsonl']), pin)
    paired.extend(native)
    native_ids = [row['id'] for row in native]
    packets.append({'id': 'native-confirmed-display', 'authoringPath': native[0]['owner'], 'ids': native_ids})
    assert len(native) == config['source']['nativeDisplayUnits'] and len(paired) == count + len(native)

    catalog = load(pin(REGRESSIONS))
    for ref in catalog['inputs'].values():
        pin(**ref)
    components = {component['id']: component['sourceIds'] for component in catalog['components']}
    assert len(components) == len(catalog['components'])
    assert set(components['all-special-scenes']) == {identity for case in cases.values() for identity in case['sourceIds']}
    assert set(components['confirmed-native-display']) == set(native_ids)
    components['intentional-unchanged-display'] = exact_display
    regression_ids = {identity for group in components.values() for identity in group}
    assert regression_ids <= {row['id'] for row in paired}
    regressions = {'sourceCatalog': reference(REGRESSIONS), 'components': components,
                   'ids': [row['id'] for row in paired if row['id'] in regression_ids]}

    pending = {output / 'paired-corpus.jsonl': json_lines(paired), output / 'packet-index.json': encode(packets),
               output / 'mandatory-regressions.json': encode(regressions), output / 'glossary-th.json': encode(glossary)}
    for path in (Path(__file__), 'tools/prepare_zh_tw_review_bundle.py', 'tools/prepare_es419_review_bundle.py',
                 'tools/build_es419_draft.py', 'tools/build_th_draft.py', 'tools/frostpunk_assets.py',
                 'tools/frostpunk_native_strings.py', 'tools/frostpunk_native_text_patch.py',
                 'tools/validate_source.py', 'tools/frostpunk_locale_formats.py',
                 'tools/rebind_source_classification.py', 'localization/project.json'):
        pin(path)
    manifest = {
        'schemaVersion': 1, 'kind': 'complete pinned Thai semantic review input',
        'createdFromHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'locale': 'th', 'sourceLocale': 'en', 'gameContentVersion': config['gameContentVersion'],
        'platform': config['platform'], 'authoringModel': MODEL, 'previousAcceptedLocaleRelease': None,
        'source': source_refs['english.lang'], 'inventory': source_refs['english-occurrences.jsonl'],
        'target': reference(build['artifact']), 'targetManifest': reference(first_receipt),
        'equivalentRebuildManifest': reference(rebuild_receipt), 'records': len(paired), 'packets': len(packets),
        'native': native_ref, 'technicalWholeValueLocks': len(locks), 'changedLangValues': build['changedRecords'],
        'intentionalUnchangedDisplayLangValues': len(exact_display), 'mandatoryRegressionUnits': len(regression_ids),
        'semanticCoverageCredited': 0, 'originalSourceQuestions': readiness['remainingClassifiedQuestions'],
        'imageTextScope': 'Text and fonts. The original Folio artwork is retained.',
        'runtimeBoundary': 'Thai picker, Apply, persistence and contextual rendering remain unverified.',
        'frozenInputs': [reference(path) for path in frozen],
        'outputs': {path.name: {'sha256': sha(raw), 'bytes': len(raw)} for path, raw in pending.items()},
    }
    if format_adaptations:
        manifest.update(protectedFormatAuthorization=config['protectedFormatAdaptation'],
                        approvedProtectedFormats=sorted(adapted_ids),
                        technicalWholeValueLocksExact=len(locks) - len(adapted_ids))
    output.mkdir(parents=True)
    write_rebind_outputs(pending, frozen, output / 'manifest.json', encode(manifest))
    assert all(path.read_bytes() == raw for path, raw in pending.items())
    print(f'{len(paired)} paired records; {len(packets)} authoring packets; {len(regression_ids)} regression units.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--build-receipt', required=True, type=Path)
    parser.add_argument('--rebuild-receipt', required=True, type=Path)
    args = parser.parse_args()
    main(args.output, args.build_receipt, args.rebuild_receipt)
