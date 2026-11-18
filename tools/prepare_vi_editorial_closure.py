#!/usr/bin/env python3
"""Generate the Vietnamese correction-cycle dependency and review inputs."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import unicodedata

from build_es419_draft import GLOSSARY, ROOT, encode, load, ordinal, sha
from frostpunk_assets import parse_lang
from prepare_es419_editorial_closure import has_term, inflected, source_parent, spellings, words
from prepare_es419_review_bundle import json_lines
from prepare_zh_tw_review_bundle import authoring_index, paired_row
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash
from validate_source import validate_target


CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
SOURCE = ROOT / 'localization/source'
REGRESSIONS = ROOT / 'localization/locales/ru/audit/regressions-20261101-v2/catalog.json'
ROSTER = ROOT / 'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json'
TARGET_WORD = re.compile(r'[^\W_]+')
EXPLICIT_ID = re.compile(r'english\.lang:\d+|native\.__ustring:\d+')
ORDINAL_RANGE = re.compile(r'(?<!\w)(\d{4,5})[–—-](\d{4,5})(?!\w)')
ORDINAL_ALTERNATIVES = re.compile(r'(?<!\w)\d{4,5}(?:/\d{4,5})+(?!\w)')
HOPE_METRIC = re.compile(
    r'\bHope\b|\bhope\s*[:+$%]|\b(?:raise|gain|increase|reduce|lose|restore)\s+hope\b'
)


def vietnamese_words(value):
    return tuple(TARGET_WORD.findall(unicodedata.normalize('NFC', value.casefold())))


def glossary_selectors(terms, layer, baseline, current, changed):
    fields = {}
    assert len(baseline) == len(current)
    by_id = {row['id']: row for row in current}
    for old, row in zip(baseline, current):
        assert old['id'] == row['id']
        fields[row['id']] = (words(row['source']), words(row.get('key') or ''),
                             vietnamese_words(old['target']), vietnamese_words(row['target']))
    for entry in terms:
        identity = entry['id']
        original = set().union(*(inflected(form, False) for form in spellings(entry['term'])))
        approved = {tokens for part in layer[identity]['term'].split(' / ') if (tokens := vietnamese_words(part))}
        if identity == 'frostpunk-technology-tree':
            original.add(words('Tech Tree'))
        if not original or not approved:
            continue

        def describes(source, key):
            return has_term(source, original) or (len(source) <= 5 and has_term(key, original))

        def applicable(i):
            if identity != 'frostpunk-hope':
                return True
            row = by_id[i]
            key = words(row.get('key') or '')
            source = row['source']
            return (words(source) in original or 'hope' in key
                    or HOPE_METRIC.search(source) is not None)

        triggers = set()
        for i in changed:
            source, key, old, new = fields[i]
            if old == new or not applicable(i):
                continue
            if source in original or (
                describes(source, key) and has_term(old, approved) != has_term(new, approved)
            ):
                triggers.add(i)
        if not triggers:
            continue
        related = []
        for i, (source, key, old, new) in fields.items():
            if applicable(i) and (i in triggers or describes(source, key) or old in approved or new in approved):
                related.append(i)
        yield {
            'id': identity, 'reason': 'A display label or its use of the approved Vietnamese term changed.',
            'sourceIds': related, 'triggers': [i for i in fields if i in triggers],
            'sourceForms': sorted(original), 'targetForms': sorted(approved),
        }


def referenced_units(note, by_id):
    ids = set(EXPLICIT_ID.findall(note))
    for first, last in ORDINAL_RANGE.findall(note):
        if 0 <= int(first) <= int(last) < 23475:
            ids.update(f'english.lang:{i}' for i in range(int(first), int(last) + 1))
    for group in ORDINAL_ALTERNATIVES.findall(note):
        ids.update(f'english.lang:{i}' for i in group.split('/'))
    return ids & by_id.keys()


def semantic_selectors(packets, current, changed):
    by_id = {row['id']: row for row in current}
    by_source = defaultdict(set)
    for row in current:
        by_source[row['source']].add(row['id'])
    for ref, packet in packets:
        notes = [(text, referenced_units(text, by_id)) for text in packet.get('crossReferences', ())]
        for row in packet.get('crossPacketChecks', ()):
            members = set(row.get('ids', ())) | by_source.get(row.get('source'), set())
            assert members <= by_id.keys()
            notes.append((row['decision'], members))
        for n, (text, members) in enumerate(notes, start=1):
            if len(members) > 1 and members & changed:
                yield {
                    'id': f'{Path(ref["path"]).stem[:12]}-context-{n}',
                    'reason': text, 'sourceIds': [i for i in by_id if i in members],
                }


def native_pairs(draft, role_ledger, order, owner):
    entries = {row['id']: row for row in draft['edits']}
    locks = draft['intentionalUnchanged']
    confirmed = {row['id']: row for row in role_ledger['rows']
                 if row['category'] == 'confirmed-display-with-authored-adaptation'}
    assert len(order) == 4 and set(order) == confirmed.keys() == entries.keys() | locks.keys()
    for identity in order:
        source = confirmed[identity]
        if identity in entries:
            entry = entries[identity]
            assert entry['source'] == source['value'] and entry['sourceSpan'] == source['sourceSpan']
            target, context = entry['target'], entry['context']
        else:
            assert locks[identity]['value'] == source['value']
            target, context = source['value'], locks[identity]['reason']
        yield paired_row(identity, source['value'], target, role='display',
                         owner=owner, sourceSpan=source['sourceSpan'], consumerContext=context)


def closure_context(rows, changed):
    members = defaultdict(list)
    groups = {}
    for row in rows:
        key = row.get('key')
        if key is None:
            continue
        group = source_parent(key)
        parts = key.split('/')
        if parts[0] == 'Oneliners' and len(parts) == 4:
            group = '/'.join(parts[:3])
        groups[row['id']] = group
        members[group].append(row['id'])
    hit = {groups[i] for i in changed if i in groups}
    contexts = {i for group in hit for i in members[group]}
    standalone = {i: f'Owner {group} is listed in contextMembership.'
                  for i, group in groups.items() if i in changed and '/Entries/' not in group}
    return contexts, standalone, {group: members[group] for group in sorted(hit)}


def main():
    if not __debug__:
        raise RuntimeError('Closure preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if output.exists() or output == ROOT / 'dist' or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a fresh output directory under dist/')

    inputs = {}

    def pin(path, digest=None):
        path = (ROOT / path).resolve()
        if path not in inputs:
            inputs[path] = path.read_bytes()
        raw = inputs[path]
        assert digest is None or digest == sha(raw), path
        return raw

    def reference(path):
        path = (ROOT / path).resolve()
        label = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(label), 'sha256': sha(pin(path))}

    def read(ref):
        return load(pin(ref['path'], ref['sha256']))

    state = load(CHECKPOINT.read_bytes())['vi']
    editorial = state['editorial']
    baseline = read(editorial['baseline'])
    applied = read(editorial['correctionCycle'])
    union = read(editorial['semanticUnion'])
    fonts = read(editorial['corpusFonts']['candidate'])
    assert baseline['locale'] == applied['locale'] == fonts['locale'] == 'vi'
    assert applied['baseline'] == editorial['baseline'] and applied['semanticUnion'] == editorial['semanticUnion']
    assert union['coverage'] == {'lang': 23475, 'native': baseline['nativeDisplayIds']}
    assert fonts['target'] == applied['newLang'] and fonts['native'] == applied['nativeAuthored']
    for face in fonts['faces'].values():
        pin(face['asset']['path'], face['asset']['sha256'])
    build = read(applied['buildVerification'])
    assert build['compiledLangSha256'] == applied['newLang']['sha256']
    replay = read(applied['rebuildVerification'])
    assert {k: v for k, v in build.items() if k != 'artifact'} == {k: v for k, v in replay.items() if k != 'artifact'}
    assert build['artifact'] == applied['newLang']['path']
    if applied['cycle'] == 1:
        assert 'previousClosure' not in applied
        before_target = {'path': read(baseline['draftReceipt'])['artifact'], 'sha256': baseline['langSha256']}
        before_native_ref = baseline['nativeDraft']
        earlier_unchanged = None
    else:
        earlier = read(applied['previousClosure'])
        assert earlier['locale'] == 'vi' and earlier['cycle'] + 1 == applied['cycle']
        assert earlier['baseline'] == editorial['baseline']
        earlier_correction = read(earlier['corrections'])
        before_target, before_native_ref = earlier['target'], earlier['native']
        assert (earlier_correction['newLang'], earlier_correction['nativeAuthored']) == (
            before_target, before_native_ref)
        earlier_build = read(earlier_correction['buildVerification'])
        assert (earlier_build['artifact'], earlier_build['compiledLangSha256']) == (
            before_target['path'], before_target['sha256'])
        earlier_unchanged = set(earlier_build['unchangedDispositions'])
    inventory = [load(line) for line in pin(baseline['inventory']['path'], baseline['inventory']['sha256']).splitlines()]
    original = parse_lang(pin('localization/assets/localizations/english.lang', build['sourceLangSha256']))
    before = parse_lang(pin(before_target['path'], before_target['sha256']))
    after = parse_lang(pin(applied['newLang']['path'], applied['newLang']['sha256']))
    assert len(original) == len(before) == len(after) == len(inventory) == 23475
    validate_target(original, before)
    validate_target(original, after)
    owners, reasons, _ = authoring_index(build, pin)
    protection = load(pin(SOURCE / 'preserve-exactly.json', build['protectionSha256']))
    locked = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    paired = ([], [])
    for source, inventory_row, old, new in zip(original, inventory, before, after):
        identity = inventory_row['id']
        assert source['key'] == inventory_row['key'] == old['key'] == new['key']
        assert source['value'] == inventory_row['value'] and identity == f"english.lang:{source['ordinal']}"
        if identity in locked:
            assert source['value'] == old['value'] == new['value'] == locked[identity]
        for destination, row, unchanged in zip(
                paired, (old, new), (reasons if earlier_unchanged is None else earlier_unchanged, reasons)):
            assert (row['value'] == source['value']) == (identity in unchanged)
            destination.append(paired_row(identity, source['value'], row['value'], key=row['key'],
                                          role=inventory_row['role'], owner=owners[identity],
                                          wholeValueLock=identity in locked,
                                          intentionalUnchanged=reasons.get(identity) if identity in unchanged else None))

    old_native, new_native = [read(ref) for ref in (before_native_ref, applied['nativeAuthored'])]
    role_ref = new_native['sourceRoleLedger']
    assert old_native['sourceRoleLedger'] == role_ref
    roles = read(role_ref)
    static_native = read(applied['nativeVerification'])
    assert static_native['authored'] == applied['nativeAuthored']
    assert static_native['check']['unchangedBytesOutsideTextSlots']
    for rows, draft, ref in zip(paired, (old_native, new_native),
                                (before_native_ref, applied['nativeAuthored'])):
        rows.extend(native_pairs(draft, roles, baseline['nativeDisplayIds'], ref['path']))
    previous, current = paired
    by_id = {row['id']: row for row in current}
    changed_order = applied['changedLang'] + applied['changedNative']
    changed = set(changed_order)
    assert len(changed) == len(changed_order)

    cases = load(pin(SOURCE / 'special-scenes.json', build['registrySha256']))['cases']
    context_spec = {
        SOURCE / 'special-scenes.json': 'Shared cases, playback order and asset dependencies.',
        SOURCE / 'consumer-coverage.json': 'Known and unresolved runtime consumer bindings.',
        SOURCE / 'cinematic-structure.json': 'Cinematic frame, basket and branch assembly.',
        SOURCE / 'credits-contract.json': 'Protected credit framing, names and span identities.',
        ROOT / role_ref['path']: 'Native display controller evidence, count suffix and protected literal roles.',
        ROSTER: 'Source role and speaker evidence for forms of address.',
        ROOT / editorial['corpusFonts']['candidate']['path']: 'Corpus-backed font-role bindings and remaining runtime questions.',
        ROOT / applied['nativeVerification']['path']: 'Exact native read-back evidence and current boundary.',
    }
    adjudicated_context = []
    dependency_ref = applied.get('dependencyDecisions')
    if dependency_ref is not None:
        decisions = read(dependency_ref)
        assert applied['cycle'] > 1 and decisions['locale'] == 'vi'
        assert decisions['previousClosure'] == applied['previousClosure']
        assert decisions['target'] == applied['newLang'] and decisions['native'] == applied['nativeAuthored']
        context_spec[ROOT / dependency_ref['path']] = 'Adjudicated cross-context dependencies for this correction cycle.'
        for identity, decision in decisions['byCorrection'].items():
            assert identity in changed and decision['dependencies'], identity
            read(decision['evidence'])
            assert all(i in by_id and i != identity and reason.strip()
                       for i, reason in decision['dependencies'].items()), identity
            adjudicated_context.append({
                'id': 'independent-context-' + identity,
                'reason': 'Correction requires its explicitly adjudicated contextual dependencies.',
                'sourceIds': [i for i in by_id if i in decision['dependencies']],
            })
    catalog = load(pin(REGRESSIONS))
    for ref in catalog['inputs'].values():
        pin(ref['path'], ref['sha256'])
    regression_components = {row['id']: row['sourceIds'] for row in catalog['components']}
    assert set(regression_components['all-special-scenes']) == {i for case in cases for i in case['sourceIds']}
    assert set(regression_components['confirmed-native-display']) == set(baseline['nativeDisplayIds'])
    regression_components['intentional-unchanged-display'] = [
        row['id'] for row in current if row['id'] in reasons and not row['wholeValueLock']
        and row['role'] in {'display', 'mixed'}
    ]
    regression_components['vietnamese-font-and-locale-roles'] = [
        row['id'] for row in current if (row.get('key') or '').startswith((
            'UI/Menu/Settings/LanguageNames/', 'UI/OtherPanels/Population/', 'UI/OtherPanels/Time/'))
    ] + baseline['nativeDisplayIds']
    mandatory_set = set().union(*map(set, regression_components.values()))
    assert mandatory_set <= by_id.keys()
    mandatory = [i for i in by_id if i in mandatory_set]

    contexts, standalone, membership = closure_context(current, changed)
    terms = load(pin(GLOSSARY / 'glossary.json', build['sourceGlossaryRawSha256']))
    layer = load(pin(GLOSSARY / 'glossary-translations.json'))['vi']
    assert [row['id'] for row in terms] == list(layer) and len(layer) == 328
    assert sha(encode(layer)) == build['targetGlossaryLayerSha256'] == baseline['glossaryOrderedLayerSha256']
    packets = [(ref, read(ref)) for ref in editorial['semanticPackets']]
    glossary = list(glossary_selectors(terms, layer, previous, current, changed))
    runtime = set(baseline['nativeDisplayIds'])
    runtime.update(i for case in cases if case['id'] in applied['specialSceneChanges'] for i in case['sourceIds'])
    plan = {
        'schemaVersion': 1, 'cycle': applied['cycle'],
        'contextIds': [i for i in by_id if i in contexts], 'contextMembership': membership,
        'standaloneReasons': standalone, 'runtimeIds': [i for i in by_id if i in runtime],
        'nativeContext': {i: {'files': [role_ref['path']], 'unitIds': baseline['nativeDisplayIds']}
                          for i in applied['changedNative']},
        'cycleCorrectedIds': changed_order,
        'selectors': glossary + list(semantic_selectors(packets, current, changed)) + adjudicated_context,
        'contextFiles': [dict(reference(path), reason=reason) for path, reason in context_spec.items()],
    }
    closure = build_closure(previous, current, plan, mandatory)
    assert closure['changedIds'] == changed_order and mandatory_set <= set(closure['closureIds'])
    assert all(i in contexts or i in plan['nativeContext'] for i in changed)
    old_by_id = {row['id']: row for row in previous}
    review = [dict(by_id[i], baselineTarget=old_by_id[i]['target'],
                   baselineTargetUtf16Sha256=old_by_id[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    outputs = {
        'closure-plan.json': encode(plan, errors='backslashreplace'),
        'closure.json': encode(closure, errors='backslashreplace'),
        'changed-ids.txt': ('\n'.join(changed_order) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'mandatory-regressions.json': encode({'sourceCatalog': reference(REGRESSIONS), 'ids': mandatory,
                                              'components': regression_components}),
        'review-rows.jsonl': json_lines(review),
        'glossary-vi.json': encode(layer),
    }
    assert sha(outputs['changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(outputs['closure-ids.txt']) == closure['closureIdsSha256']
    workflow = Path.home() / '.codex/instructions/game-localization-audit-workflow.md'
    recipe = reference(Path(__file__))
    config = read(applied['configuration'])
    current_workflow = reference(workflow)
    for name in ('ru_editorial_review_sets.py', 'prepare_es419_editorial_closure.py', 'prepare_zh_tw_review_bundle.py'):
        pin(ROOT / 'tools' / name)
    manifest = {
        'schemaVersion': 1, 'locale': 'vi', 'cycle': applied['cycle'], 'recipe': recipe,
        'baseline': editorial['baseline'], 'corrections': editorial['correctionCycle'],
        'target': applied['newLang'], 'native': applied['nativeAuthored'],
        'fonts': editorial['corpusFonts']['candidate'], 'glossaryLayerSha256': build['targetGlossaryLayerSha256'],
        'auditWorkflow': current_workflow,
        'historicalAuthoringWorkflowSha256': config['processBinding'][str(workflow)],
        'units': {'semanticCoverage': len(current), 'changed': len(changed),
                  'closure': len(review), 'mandatoryRegressions': len(mandatory)},
        'components': {name: {k: v for k, v in entry.items() if k != 'ids'}
                       for name, entry in closure['components'].items()},
        'changedIdsSha256': closure['changedIdsSha256'], 'closureIdsSha256': closure['closureIdsSha256'],
        'mandatoryIdsSha256': ids_hash(mandatory),
        'imageTextPlans': baseline['textBearingImagePlans'],
        'inputs': [dict(reference(path), bytes=len(raw)) for path, raw in sorted(inputs.items())],
        'outputs': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in outputs.items()},
        'editorialAcceptance': 'Independent review pending separate owner authorization.',
    }
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in outputs.items()},
                         inputs, output / 'manifest.json', encode(manifest))
    print(manifest['units'])


if __name__ == '__main__':
    main()
