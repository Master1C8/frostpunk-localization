"""Reproduce the Swahili correction closure from the two verified corpora."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import tempfile

from prepare_corrections import pinned
from review_semantics import CONTINUATION, complete_groups, parent
from verify_text import LOCALE, ROOT, SOURCE, digest, load, require
from prepare_es419_editorial_closure import has_term, inflected, spellings, words
from prepare_vi_editorial_closure import referenced_units
from ru_editorial_review_sets import build_closure, compare_corpora, ids_hash
from ru_regression_catalog import resolve

REGRESSIONS = ROOT / 'localization/locales/ru/audit/regressions-20261101-v3/spec.json'
WORKFLOW = Path.home() / '.codex/instructions/game-localization-audit-workflow.md'


def reference(path):
    return {'path': os.path.relpath(path.resolve(), LOCALE), 'sha256': digest(path.read_bytes())}


def data(obj):
    return (json.dumps(obj, ensure_ascii=True, indent=2) + '\n').encode('ascii')


def replace_state(state):
    with tempfile.NamedTemporaryFile(dir=LOCALE, delete=False) as stream:
        stream.write(data(state))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, CONTINUATION)


def adapt(row, inventory):
    context = inventory.get(row['id'], {})
    copy = {**row, 'role': context.get('role', 'confirmed-native-display'),
            'sourceSpan': context.get('sourceSpan')}
    for key in ('source', 'target'):
        copy[key + 'Utf16Sha256'] = digest(row[key].encode('utf-16le', 'surrogatepass'))
    return copy


def glossary_selectors(previous, current, changed, glossary, layer):
    token_rows = {}
    index = defaultdict(set)
    for before, after in zip(previous, current):
        identity = after['id']
        leaf = (after.get('key') or '').rsplit('/', 1)[-1]
        fields = tuple(map(words, (after['source'], leaf, before['target'], after['target'])))
        token_rows[identity] = fields
        for token in set().union(*fields):
            index[token].add(identity)
    for term in glossary:
        concept = term['id']
        primary = spellings(term['term'])
        english = set().union(*(inflected(form, False) for form in primary))
        kiswahili = spellings(layer[concept]['term'])
        if concept == 'frostpunk-technology-tree':
            english.add(words('Tech Tree'))
        if not english or not kiswahili:
            continue

        def describes(source, key):
            return has_term(source, english) or (
                len(source) <= 5 and (key in english or key[: -1] in english
                                       and key[-1:] in {('label',), ('title',), ('name',)}))

        triggers = []
        for identity in changed:
            source, key, old, new = token_rows[identity]
            if describes(source, key) and (source in english
                                         or has_term(old, kiswahili) != has_term(new, kiswahili)):
                triggers.append(identity)
        if not triggers:
            continue
        candidates = set(triggers)
        for form in english | kiswahili:
            candidates.update(index[form[0]])
        selected = set(triggers)
        for identity in candidates:
            source, key, old, new = token_rows[identity]
            if describes(source, key) or old in kiswahili or new in kiswahili:
                selected.add(identity)
        yield {'id': concept, 'reason': 'Corrected a display label or changed the approved Kiswahili term in an associated source use.',
               'triggerIds': triggers, 'sourceIds': [row['id'] for row in current if row['id'] in selected]}


def derive(state):
    correction = state['correctionClosure']
    proof = json.loads(pinned(correction['validation']))
    before_raw = pinned(state['semanticAudit']['baselineProjection'])
    after_raw = pinned(correction['candidateProjection'])
    require(digest(after_raw) == proof['auditProjectionSha256'], 'Candidate differs from verified projection')
    source_bindings = json.loads(pinned(state['sourceBindings']))
    source_inventory = SOURCE / 'english-occurrences.jsonl'
    inventory_raw = source_inventory.read_bytes()
    require(digest(inventory_raw) == state['sourceBindings']['sourceInventorySha256'], 'Inventory changed')
    inventory = {r['id']: r for r in map(json.loads, inventory_raw.splitlines())}
    before = [adapt(row, inventory) for row in map(json.loads, before_raw.splitlines())]
    after = [adapt(row, inventory) for row in map(json.loads, after_raw.splitlines())]
    by_id = {row['id']: row for row in after}
    require(list(by_id) == [*inventory, *proof['nativeDisplayIds']] and len(after) == 23479,
            'Correction closure corpus scope differs')
    changed = compare_corpora(before, after)
    edits = json.loads(pinned(correction['correctionMap']))
    require(changed == list(edits) and all(
        i in inventory and not by_id[i]['wholeValueLocked']
        and by_id[i]['target'] == edits[i]['replacement'] for i in changed),
        'Actual candidate changes differ from the authorized correction map')

    special = SOURCE / 'special-scenes.json'
    special_raw = special.read_bytes()
    require(digest(special_raw) == state['sourceBindings']['specialScenesSha256'],
            'Special source topology changed')
    registry = json.loads(special_raw)
    spec = load(REGRESSIONS)
    require(spec['inventory']['sha256'] == digest(inventory_raw)
            and spec['specialScenes']['sha256'] == digest(special_raw)
            and spec['nativeSourceIds'] == proof['nativeDisplayIds'],
            'Source regression catalog binds another corpus')
    mandatory = resolve(after, registry, spec)

    glossary_path = ROOT / 'localization/glossary/glossary.json'
    layer_path = ROOT / 'localization/glossary/glossary-translations.json'
    layer = load(layer_path)['sw']
    require(digest(glossary_path.read_bytes()) == source_bindings['files']['localization/glossary/glossary.json']
            and digest(json.dumps(layer, ensure_ascii=False, separators=(',', ':')).encode())
            == state['sourceBindings']['targetGlossaryLayerSha256'], 'Glossary source or layer changed')
    selectors = list(glossary_selectors(before, after, changed, load(glossary_path), layer))
    for identity, edit in edits.items():
        related = referenced_units(edit['reason'], by_id) - {identity}
        if related:
            selectors.append({'id': 'adjudication-' + identity, 'sourceIds': sorted(related),
                              'reason': edit['reason']})

    revised_cases = []
    split_surfaces = set()
    changed_set = set(changed)
    for case in registry['cases']:
        if changed_set.intersection(case['sourceIds']):
            revised_cases.append(case['id'])
            split_surfaces.update(case['sourceIds'])

    context = {
        special: 'Canonical special-scene membership and split-resource dependencies.',
        SOURCE / 'consumer-coverage.json': 'Recorded text consumer evidence and unresolved boundaries.',
        SOURCE / 'cinematic-structure.json': 'Serialized cinematic caption assembly and alternatives.',
        SOURCE / 'credits-contract.json': 'Credit display spans and preserved framing.',
        SOURCE / 'review/native-source-dispositions-20261101/role-ledger.json':
            'Confirmed native literal identities and recorded consumer boundaries.',
        WORKFLOW: 'Required semantic and correction-closure workflow.',
    }
    context.update({path: 'Pinned locale adaptation for this special text surface.'
                    for path in sorted((LOCALE / 'special-cases').iterdir()) if path.is_file()})
    plan = {
        'cycleCorrectedIds': changed,
        'runtimeIds': [i for i in by_id if i in split_surfaces],
        'standaloneReasons': {i: 'Complete packet membership is supplied by the locale packet resolver.'
                              for i in changed},
        'selectors': selectors,
        'contextFiles': [dict(reference(path), reason=reason) for path, reason in context.items()],
    }
    initial = build_closure(before, after, plan, mandatory['sourceIds'])
    seed_ids = set(initial['closureIds'])
    packet_names = {parent(by_id[i]) for i in seed_ids}
    packets = [{'keyPrefix': name, 'stableIds': [r['id'] for r in rows]}
               for name, rows in complete_groups(after) if name in packet_names]
    plan['contextIds'] = [i for packet in packets for i in packet['stableIds']]
    scope = build_closure(before, after, plan, mandatory['sourceIds'])
    require(set(scope['closureIds']) == set(plan['contextIds']), 'Scope and packet cover differ')
    scope.update({
        'locale': 'sw', 'baseline': state['semanticAudit']['baselineProjection'],
        'candidate': correction['candidateProjection'], 'correctionMap': correction['correctionMap'],
        'validation': correction['validation'], 'sourceBindings': state['sourceBindings'],
        'regressions': reference(REGRESSIONS), 'regressionComponents': mandatory['components'],
        'specialCasesImplicated': revised_cases, 'packets': packets,
        'conceptTriggers': {s['id']: s['triggerIds'] for s in selectors if 'triggerIds' in s},
        'recipe': reference(Path(__file__)),
        'dependencies': [reference(ROOT / 'tools' / name) for name in (
            'ru_editorial_review_sets.py', 'ru_regression_catalog.py',
            'prepare_es419_editorial_closure.py', 'prepare_vi_editorial_closure.py')]
        + [reference(LOCALE / 'review_semantics.py')],
    })
    return scope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--advance', action='store_true')
    args = parser.parse_args()
    state = load(CONTINUATION)
    scope = derive(state)
    raw = data(scope)
    with args.output.open('xb') as stream:
        stream.write(raw)
    if args.advance:
        require(state['correctionClosure']['status'] == 'candidate-verified', 'Scope already attached')
        state['correctionClosure'].update({
            'status': 'closure-review-in-progress', 'dependencyScope': reference(args.output),
            'closureReviewedUnits': 0, 'closurePacketReceipts': [],
        })
        state['nextPacket'] = dict(scope['packets'][0], kind='correction-closure-review')
        replace_state(state)
    print(f"{len(scope['changedIds'])} changed, {len(scope['closureIds'])} in closure, "
          f"{len(scope['packets'])} packets, "
          f"{scope['components']['mandatory-regressions']['count']} mandatory regressions.")
    print(scope['packets'][0])


if __name__ == '__main__':
    main()
