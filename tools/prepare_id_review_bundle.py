#!/usr/bin/env python3
"""Bind the complete Indonesian source and target for the semantic audit."""
import argparse
from collections import defaultdict
from pathlib import Path
import subprocess

from build_es419_draft import GLOSSARY, ROOT, case_values_sha256, encode, load, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_native_text_patch import patch_literal_data
from prepare_es419_review_bundle import json_lines
from prepare_th_review_bundle import compare_lang
from prepare_zh_tw_review_bundle import authoring_index, paired_row
from rebind_source_classification import write_rebind_outputs
from validate_source import validate_target

LOCALE = Path('localization/locales/id')
REGRESSIONS = Path('localization/locales/ru/audit/regressions-20261101-v3/catalog.json')
ROSTER = Path('localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json')


def native_pairs(state, source_roles, pin):
    authorship = {'path': state['authored'], 'sha256': state['authoredSha256']}
    draft = load(pin(**authorship))
    receipt = load(pin(state['receipt'], state['receiptSha256']))
    assert draft['locale'] == 'id' and draft['sourceLocale'] == 'en'
    assert receipt['authoredSha256'] == authorship['sha256']
    assert draft['sourceRoleLedger'] == {'path': source_roles['ledger'], 'sha256': source_roles['ledgerSha256']}
    rows = load(pin(**draft['sourceRoleLedger']))['rows']
    original = pin(receipt['sourcePath'], draft['sourceSha256'])
    adapted, proof = patch_literal_data(original, draft)
    assert sha(adapted) == proof['targetSha256'] == receipt['targetSha256']
    edits = {r['id']: r for r in draft['edits']}
    exact = draft['intentionalUnchanged']
    assert set(proof['changedSourceIds']) == set(receipt['changedSourceIds']) == edits.keys()
    pair = []
    for row in rows:
        if row['category'] != 'confirmed-display-with-authored-adaptation':
            continue
        identity = row['id']
        start, end = row['sourceSpan']
        source = original[start:end].decode('utf-16le')
        target = adapted[start:end].decode('utf-16le').rstrip('\0')
        assert source == row['value']
        assert target == (edits[identity]['target'] if identity in edits else exact[identity]['value'])
        pair.append(paired_row(identity, source, target, ordinal=None, role='display',
                               sourceSpan=row['sourceSpan'], owner=authorship['path'],
                               intentionalUnchanged=exact.get(identity, {}).get('reason'),
                               consumerContext={'sourceRole': row['reason'],
                                                'authorContext': edits.get(identity, {}).get('context')}))
    assert {r['id'] for r in pair} == edits.keys() | exact.keys()
    assert len(pair) == receipt['displayDispositions'] == 4
    generated = draft['preservedGeneratedData']
    row, = [r for r in rows if r['id'] == generated['id']]
    start, end = row['sourceSpan']
    assert original[start:end + 2] == adapted[start:end + 2] == generated['value'].encode('utf-16le') + b'\0\0'
    return pair


def regression_sets(catalog, cases, paired, native):
    components = {r['id']: r['sourceIds'] for r in catalog['components']}
    assert len(components) == len(catalog['components'])
    assert set(components['all-special-scenes']) == {i for case in cases for i in case['sourceIds']}
    assert set(components['confirmed-native-display']) == {r['id'] for r in native}
    components['id-intentional-unchanged-display'] = [
        r['id'] for r in paired if r['role'] in {'mixed', 'display'} and r.get('intentionalUnchanged')
        and not r.get('wholeValueLock') and r['ordinal'] is not None
    ]
    quantifiers = {'Only a few', 'All of our', 'More than half', 'Almost all of our', 'No', 'Not many'}
    levels = defaultdict(dict)
    for r in paired:
        key = r.get('key', '')
        if key.startswith('Generated/ModifiersConfig/Modifiers/') and r['source'] in quantifiers:
            owner = key.rsplit('/', 2)[0]
            assert owner.endswith('/Bonus levels') and r['source'] not in levels[owner]
            levels[owner][r['source']] = r['id']
    assert len(levels) == 9 and all(quantifiers == group.keys() for group in levels.values())
    components['id-modifier-quantifier-fragments'] = [i for group in levels.values() for i in group.values()]
    for name, prefix, count in (
        ('id-settlement-resource-fragments', 'Generated/WorldMapConfig/Site Resource Amount Descriptions/', 5),
        ('id-workforce-confirmations', 'Interaction/CommandConfirmations/', 10),
        ('id-workforce-warnings', 'Interaction/Warnings/', 5),
    ):
        ids = [r['id'] for r in paired if r.get('key', '').startswith(prefix)]
        assert len(ids) == count, (name, len(ids))
        components[name] = ids
    return components


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fonts', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if not __debug__ or output == ROOT / 'dist' or not output.is_relative_to(ROOT / 'dist') or output.exists():
        raise ValueError('Use enabled assertions and a new audit directory below dist/')
    frozen = {}

    def pin(path, sha256=None):
        path = ROOT / path
        if path not in frozen:
            frozen[path] = path.read_bytes()
        if sha256 is not None and sha(frozen[path]) != sha256:
            raise ValueError(f'Pinned audit input differs: {path}')
        return frozen[path]

    def ref(path):
        raw = pin(path)
        full = ROOT / path
        return {'path': str(full.relative_to(ROOT) if full.is_relative_to(ROOT) else full),
                'sha256': sha(raw)}

    config = load(pin(LOCALE / 'translation.json'))
    model = {k: config['model'][k] for k in ('provider', 'name', 'reasoning')}
    assert model == {'provider': 'openai', 'name': 'gpt-6.2-sol', 'reasoning': 'medium'}
    assert (config['siteLocale'], config['sourceLocale']) == ('id', 'en')
    assert not config.get('protectedFormatAdaptation')
    for path, digest in config['processBinding'].items():
        pin(path, digest)
    source_refs = {Path(r['path']).name: r for r in config['source']['inputs']}
    for r in source_refs.values():
        pin(**r)
    state = load((ROOT / 'localization/CHECKPOINT.json').read_bytes())['locales']['id']
    draft = state['translation']
    raw = pin(draft['verification'], draft['verificationSha256'])
    build = load(raw)
    rebinding = draft['reproducibleBuild']
    rebuilt = load(pin(rebinding['verification'], rebinding['verificationSha256']))
    assert build['artifact'] != rebuilt['artifact']
    assert {k: v for k, v in build.items() if k != 'artifact'} == {k: v for k, v in rebuilt.items() if k != 'artifact'}
    translated = pin(build['artifact'], build['compiledLangSha256'])
    assert translated == pin(rebuilt['artifact'], rebuilt['compiledLangSha256'])
    original = pin(**source_refs['english.lang'])
    assert sha(original) == build['sourceLangSha256']
    inventory = [load(r) for r in pin(**source_refs['english-occurrences.jsonl']).splitlines()]
    source, target = parse_lang(original), parse_lang(translated)
    assert len(source) == len(target) == len(inventory) == build['authoredDispositions'] == build['totalRecords'] == 23475
    assert build_lang(source) == original and build_lang(target) == translated and validate_target(source, target)
    assert build['preservationAndReadback'] == 'passed'

    glossary = config['glossary']
    canonical = load(pin(GLOSSARY / 'glossary.json', glossary['sourceSha256']))
    layer = load(pin(GLOSSARY / 'glossary-translations.json'))['id']
    assert [r['id'] for r in canonical] == list(layer) and len(layer) == glossary['entries'] == 328
    assert sha(encode(layer)) == glossary['layerSha256'] == build['targetGlossaryLayerSha256']
    assert glossary['sourceSha256'] == build['sourceGlossaryRawSha256']
    for key in ('baselineReview', 'extensionReview'):
        pin(state['glossary'][key], state['glossary'][key + 'Sha256'])
    selection = load(pin(ROSTER))
    assert load(pin(**selection['canonicalSource'])) == canonical
    pin(**selection['sourceRoleSelection'])

    registry = load(pin(**source_refs['special-scenes.json']))
    decisions = load(pin(**config['pretranslation']['specialSceneDecisions']))
    cases = registry['cases']
    assert {c['id'] for c in cases} == set(decisions['cases']) == set(build['completeDraftCases'])
    assert len(cases) == 11
    for case in cases:
        assert case_values_sha256(case, target) == decisions['cases'][case['id']]['targetValuesSha256']
    fonts = load(pin(args.fonts))
    assert fonts['target'] == ref(build['artifact'])
    assert fonts['native']['sha256'] == draft['nativeStaticReadback']['authoredSha256']
    assert len(fonts['roles']) == 4 and not fonts['picker']['coverage']['indonesianPickerLabel']['missing']
    for role in fonts['roles'].values():
        for group in ('gameTextOutsideAutonymTableAndCredits', 'credits', 'native'):
            assert not role['coverage'][group]['missing']

    protection = load(pin(**source_refs['preserve-exactly.json']))
    locks = {r['id']: r['value'] for r in protection['wholeValueLocks']}
    assert len(locks) == build['wholeValueLocksChecked'] == 804
    owners, unchanged, packets = authoring_index(build, pin)
    assert owners.keys() == {r['id'] for r in inventory} and locks.keys() <= unchanged.keys()
    assert set(unchanged) == set(build['unchangedDispositions'])
    paired = compare_lang(inventory, source, target, owners, unchanged, locks)
    roles = load(pin(**source_refs['current-decision.json']))
    native = native_pairs(draft['nativeStaticReadback'], roles, pin)
    paired.extend(native)
    packets.append({'id': 'native-confirmed-display', 'authoringPath': native[0]['owner'],
                    'ids': [r['id'] for r in native]})
    assert len(paired) == 23479
    catalog = load(pin(REGRESSIONS))
    for r in catalog['inputs'].values():
        pin(**r)
    groups = regression_sets(catalog, cases, paired, native)
    regressions = {identity for members in groups.values() for identity in members}
    assert regressions <= {r['id'] for r in paired}

    for path in (Path(__file__), 'tools/verify_id_corpus_fonts.py', 'tools/build_id_draft.py',
                 'tools/build_es419_draft.py', 'tools/frostpunk_assets.py', 'tools/validate_source.py',
                 'tools/prepare_es419_review_bundle.py', 'tools/prepare_zh_tw_review_bundle.py',
                 'tools/prepare_th_review_bundle.py', 'tools/frostpunk_native_text_patch.py',
                 'tools/rebind_source_classification.py', 'localization/project.json'):
        pin(path)
    pending = {
        output / 'paired-corpus.jsonl': json_lines(paired),
        output / 'packet-index.json': encode(packets),
        output / 'glossary-id.json': encode(layer),
        output / 'mandatory-regressions.json': encode({
            'sourceCatalog': ref(REGRESSIONS), 'components': groups,
            'ids': [r['id'] for r in paired if r['id'] in regressions],
        }),
    }
    manifest = {
        'schemaVersion': 1, 'locale': 'id', 'sourceLocale': 'en', 'authoringModel': model,
        'contentVersion': config['gameContentVersion'], 'platform': config['platform'],
        'createdFromHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'source': source_refs['english.lang'], 'inventory': source_refs['english-occurrences.jsonl'],
        'target': ref(build['artifact']), 'targetManifest': ref(draft['verification']),
        'equivalentRebuildManifest': ref(rebinding['verification']), 'fonts': ref(args.fonts),
        'records': len(paired), 'packets': len(packets), 'native': draft['nativeStaticReadback'],
        'wholeValueLocks': len(locks), 'regressionUnits': len(regressions), 'semanticCoverageCredited': 0,
        'previousAcceptedLocaleRelease': None,
        'imageTextScope': 'Original image assets retained; no translated texture or video plans in scope.',
        'runtimeBoundary': 'Synthetic picker, Apply and restart only. Runtime on the complete target is unrun.',
        'originalSourceQuestions': roles['remainingClassifiedQuestions'],
        'frozenInputs': [ref(path) for path in frozen],
        'outputs': {path.name: {'sha256': sha(raw), 'bytes': len(raw)} for path, raw in pending.items()},
    }
    output.mkdir()
    write_rebind_outputs(pending, frozen, output / 'manifest.json', encode(manifest))
    assert all(path.read_bytes() == raw for path, raw in pending.items())
    print(f'{len(paired)} paired records, {len(packets)} authoring packets, {len(regressions)} regression units')


if __name__ == '__main__':
    main()
