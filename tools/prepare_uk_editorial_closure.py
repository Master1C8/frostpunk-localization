#!/usr/bin/env python3
"""Prepare the exact independent review set for the corrected Ukrainian draft."""
import argparse
from collections import defaultdict
from pathlib import Path
import re

from apply_uk_semantic_corrections import adjudicated_edits, fingerprint
from build_es419_draft import GLOSSARY, ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_native_text_patch import patch_literal_data
from prepare_es419_editorial_closure import has_term, inflected, spellings, words
from prepare_es419_review_bundle import json_lines
from prepare_vi_editorial_closure import closure_context, native_pairs, referenced_units
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash
from validate_source import validate_target

SOURCE = ROOT / 'localization/source'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
WORKFLOW = Path.home() / '.codex/instructions/game-localization-audit-workflow.md'
NATIVE_HOURS = 'native.__ustring:20365152'
CONCEPT_ID = re.compile(r'frostpunk-[a-z0-9-]+')


def lang_ids(*values):
    return [f'english.lang:{i}' for i in values]


def dependencies(before, current, edits, canonical, localized):
    by_id = {r['id']: r for r in current}
    linked_concepts = defaultdict(set)
    changed_values = {}
    for old, new in zip(before, current):
        if old['target'] != new['target']:
            changed_values[new['id']] = (words(old['target']), words(new['target']))
    for identity, decision in edits.items():
        notes = [decision['reason'], *decision['dependencies']]
        for note in notes:
            for name in CONCEPT_ID.findall(note):
                assert name in localized
                linked_concepts[name].add(identity)
        related = set().union(*(referenced_units(note, by_id) for note in notes))
        # Explicit scene links retain sibling choices without treating generic
        # buttons and empty rows from unrelated scenes as semantic duplicates.
        if related - {identity}:
            yield {'id': f'linked-{identity}', 'reason': decision['reason'],
                   'sourceIds': [i for i in by_id if i in related or i == identity]}

    source_tokens = {}
    by_token = defaultdict(set)
    for row in current:
        identity = row['id']
        label = words(row['source'])
        leaf = words(row.get('key', '').rsplit('/', 1)[-1])
        source_tokens[identity] = (label, leaf)
        for token in set(label + leaf):
            by_token[token].add(identity)
    for item in canonical:
        identity = item['id']
        source_forms = set().union(*(inflected(form, False) for form in spellings(item['term'])))
        target_forms = spellings(localized[identity]['term'])
        if identity == 'frostpunk-technology-tree':
            source_forms.add(words('Tech Tree'))
        candidates = set().union(*(by_token[form[0]] for form in source_forms))
        relevant = set()
        label_or_term_edits = set(linked_concepts[identity])
        for unit in candidates:
            label, leaf = source_tokens[unit]
            if identity == 'frostpunk-cold' and 'blooded' in label:
                continue
            if not (has_term(label, source_forms) or (len(label) <= 5 and
                    (leaf in source_forms or (leaf[-1:] in {('label',), ('title',), ('name',)}
                                              and leaf[:-1] in source_forms)))):
                continue
            relevant.add(unit)
            if unit in changed_values:
                old, new = changed_values[unit]
                if label in source_forms or has_term(old, target_forms) != has_term(new, target_forms):
                    label_or_term_edits.add(unit)
        if label_or_term_edits:
            relevant.update(label_or_term_edits)
            yield {'id': identity,
                   'reason': 'Source label or visible concept linked to Ukrainian correction evidence.',
                   'sourceIds': [i for i in by_id if i in relevant]}

    yield {'id': 'world-map-resource-quantity',
           'reason': 'Review quantity fragments and resource-name template together. Actual resource forms and renderer dispatch need runtime evidence.',
           'sourceIds': lang_ids(19120, 19121, 19122, 19123, 19124, 23447)}
    yield {'id': 'last-autumn-logistical-limit',
           'reason': 'Tutorial, difficulty settings, transport controls and explanatory text share one limit.',
           'sourceIds': lang_ids(12635, 18639, 18640, 18641, 18642, 21949, 23107, 23112)}
    yield {'id': 'time-abbreviations-and-work-rigor',
           'reason': 'Compare compact UI duration labels with the exact three-unit native full-day label.',
           'sourceIds': [*lang_ids(22034, 22035, 22038, 22039, 22040, 22041), NATIVE_HOURS]}
    yield {'id': 'guard-station-or-faith-keepers',
           'reason': 'Review every wording and legacy marker variant of the same either-or prerequisite.',
           'sourceRegex': [r'\brequires an active guard station or faith keepers\b']}
    yield {'id': 'named-uss-wrecks',
           'reason': 'Review the proper names where wreck descriptions, labels and map states repeat or shorten them.',
           'sourceRegex': [r'\bU\.?S\.?S\.?\b']}
    yield {'id': 'steam-core-inflection',
           'reason': 'Review the shared resource name in singular and plural, including previously malformed stems.',
           'sourceRegex': [r'\bsteam cores?\b'], 'targetRegex': [r'\bпаров\w*\s+осерд\w*\b']}


def main():
    if not __debug__:
        raise RuntimeError('Closure generation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and output != ROOT / 'dist' and not output.exists()
    inputs = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in inputs:
            inputs[path] = path.read_bytes()
        raw = inputs[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def read(ref):
        return load(pin(**ref))

    def ref(path):
        path = (ROOT / path).resolve()
        display = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(display), 'sha256': sha(pin(path))}

    uk = load(pin(CHECKPOINT))['locales']['uk']
    draft = uk['draft']
    state = draft['semanticAudit']
    baseline_ref = state['baseline']
    baseline = read(baseline_ref)
    cycle_ref = state['correctionCycle']['manifest']
    cycle = read(cycle_ref)
    assert cycle['semanticBaseline'] == baseline_ref and cycle['beforeLang'] == baseline['target']
    assert cycle['adjudicationReceipts'] == state['adjudication']['receipts']
    assert cycle['adjudicationAmendment'] == state['adjudication']['buildPreflightAmendment']
    assert cycle['afterLang'] == draft['artifact'] and cycle['buildVerification'] == draft['verification']
    build = read(cycle['buildVerification'])
    rebuild = read(cycle['rebuildVerification'])
    assert build['compiledLangSha256'] == cycle['afterLang']['sha256']
    assert all(build[k] == rebuild[k] for k in build if k != 'artifact')
    after_raw = pin(**cycle['afterLang'])
    assert after_raw == pin(rebuild['artifact'], rebuild['compiledLangSha256'])
    assert cycle['configuration'] == draft['configuration']
    read(cycle['configuration'])
    read(cycle['specialSceneDecisions'])

    directory = Path(baseline_ref['path']).parent

    def archived(name):
        record = baseline['outputs'][name]
        raw = pin(directory / name, record['sha256'])
        assert len(raw) == record['bytes']
        return raw

    previous = [load(line) for line in archived('paired-corpus.jsonl').splitlines()]
    before = {r['id']: r for r in previous}
    assert len(before) == len(previous) == 23479
    edits = adjudicated_edits(state, baseline, before, pin)
    source = parse_lang(pin(**baseline['source']))
    source_target = parse_lang(pin(**baseline['target']))
    translated = parse_lang(after_raw)
    assert len(source) == len(source_target) == len(translated) == 23475
    validate_target(source, translated)
    current = []
    for row, english, old, new in zip(previous, source, source_target, translated):
        assert row['id'] == f"english.lang:{english['ordinal']}" and row['key'] == english['key']
        assert (row['source'], row['target']) == (english['value'], old['value'])
        current.append(dict(row, target=new['value'], targetUtf16Sha256=fingerprint(new['value'])))

    native_state = draft['nativeDisplayDraft']
    schema = read(state['correctionCycle']['nativeSchemaBinding'])
    assert schema['previousAuthored'] == cycle['native']['authored']
    assert schema['previousVerification'] == cycle['native']['staticVerification']
    assert schema['authored'] == native_state['authored'] and schema['verification'] == native_state['staticVerification']
    native = read(native_state['authored'])
    native_static = read(native_state['staticVerification'])
    assert native_static['authored'] == native_state['authored']
    native_bytes, native_proof = patch_literal_data(pin(**native_static['original']), native)
    assert sha(native_bytes) == schema['targetSha256'] == native_static['targetSha256'] == native_proof['targetSha256']
    roles = read(native['sourceRoleLedger'])
    native_order = list(before)[len(current):]
    native_current = list(native_pairs(native, roles, native_order, native_state['authored']['path']))
    for row in native_current:
        start, end = row['sourceSpan']
        assert native_bytes[start:end].decode('utf-16le').rstrip('\0') == row['target']
    current.extend(dict(row, ordinal=None) for row in native_current)
    order = [r['id'] for r in current]
    assert order == list(before)
    changed = [i for i in order if i in edits]
    assert changed == cycle['changedLang'] + cycle['changedNative']
    assert all(row['target'] == (edits[row['id']]['target'] if row['id'] in edits else before[row['id']]['target'])
               for row in current)

    regressions_raw = archived('mandatory-regressions.json')
    regressions = load(regressions_raw)
    mandatory = regressions['ids']
    assert len(mandatory) == len(set(mandatory)) == state['mandatoryRegressionsReviewed']
    assert set(mandatory) == set().union(*map(set, regressions['components'].values()))
    glossary_raw = archived('glossary-uk.json')
    localized = load(glossary_raw)
    canonical = load(pin(GLOSSARY / 'glossary.json', build['sourceGlossaryRawSha256']))
    assert len(canonical) == 328 and list(localized) == [x['id'] for x in canonical]
    assert sha(encode(localized)) == build['targetGlossaryLayerSha256']
    cases_path = SOURCE / 'special-scenes.json'
    cases = load(pin(cases_path, build['registrySha256']))['cases']
    runtime = set(native_order)
    runtime.update(i for c in cases if c['id'] in cycle['specialSceneChanges'] for i in c['sourceIds'])
    contexts, standalone, memberships = closure_context(current, set(changed))
    context_files = {
        cases_path: 'Versioned shared special scenes and exact occurrence membership.',
        SOURCE / 'consumer-coverage.json': 'Confirmed and unresolved game text consumers.',
        SOURCE / 'cinematic-structure.json': 'Serialized sequence, branches and adjacent lines.',
        SOURCE / 'credits-contract.json': 'Editable credit headings and preserved attributions.',
        native['sourceRoleLedger']['path']: 'Native consumers and generated data scope.',
        native_state['staticVerification']['path']: 'Exact native slot readback against the original executable.',
        cycle['specialSceneDecisions']['path']: 'Locale decisions and updated affected case fingerprints.',
    }
    plan = {'schemaVersion': 1, 'cycle': 1,
            'contextIds': [i for i in order if i in contexts], 'contextMembership': memberships,
            'standaloneReasons': standalone, 'runtimeIds': [i for i in order if i in runtime],
            'cycleCorrectedIds': changed,
            'nativeContext': {NATIVE_HOURS: {'unitIds': [NATIVE_HOURS, *lang_ids(22038)],
                              'files': [native['sourceRoleLedger']['path'],
                                        native_state['staticVerification']['path']]}},
            'selectors': list(dependencies(previous, current, edits, canonical, localized)),
            'contextFiles': [dict(ref(path), reason=reason) for path, reason in context_files.items()]}
    closure = build_closure(previous, current, plan, mandatory)
    assert closure['changedIds'] == changed
    assert set(changed) | set(mandatory) <= set(closure['closureIds'])
    by_id = {r['id']: r for r in current}
    pairs = [dict(by_id[i], baselineTarget=before[i]['target'],
                  baselineTargetUtf16Sha256=before[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    outputs = {
        'closure-plan.json': encode(plan, errors='backslashreplace'),
        'closure.json': encode(closure, errors='backslashreplace'),
        'changed-ids.txt': ('\n'.join(changed) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'mandatory-regressions.json': regressions_raw, 'review-rows.jsonl': json_lines(pairs),
        'glossary-uk.json': glossary_raw,
    }
    assert sha(outputs['changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(outputs['closure-ids.txt']) == closure['closureIdsSha256']
    recipe = ref(Path(__file__))
    workflow = ref(WORKFLOW)
    for name in ('apply_uk_semantic_corrections.py', 'ru_editorial_review_sets.py',
                 'prepare_es419_editorial_closure.py', 'prepare_vi_editorial_closure.py',
                 'prepare_es419_review_bundle.py'):
        pin(ROOT / 'tools' / name)
    manifest = {'schemaVersion': 1, 'locale': 'uk', 'cycle': 1, 'recipe': recipe,
                'baseline': baseline_ref, 'corrections': cycle_ref, 'target': cycle['afterLang'],
                'native': native_state['authored'], 'workflow': workflow,
                'glossaryLayerSha256': build['targetGlossaryLayerSha256'],
                'units': {'semanticCoverage': len(current), 'changed': len(changed),
                          'closure': len(pairs), 'mandatoryRegressions': len(mandatory)},
                'components': {name: {k: v for k, v in d.items() if k != 'ids'}
                               for name, d in closure['components'].items()},
                'changedIdsSha256': closure['changedIdsSha256'], 'closureIdsSha256': closure['closureIdsSha256'],
                'mandatoryIdsSha256': ids_hash(mandatory),
                'inputs': [dict(ref(path), bytes=len(raw)) for path, raw in sorted(inputs.items())],
                'outputs': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in outputs.items()},
                'editorialAcceptance': 'Independent review pending separate owner authorization.'}
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in outputs.items()},
                         inputs, output / 'manifest.json', encode(manifest))
    print(manifest['units'])


if __name__ == '__main__':
    main()
