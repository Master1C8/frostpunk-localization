#!/usr/bin/env python3
"""Reproduce the corrected Romanian review corpus and its first diff scope."""
import argparse
from collections import defaultdict
from pathlib import Path
import unicodedata

from adjudicate_ro_semantic import compile_corrections
from build_es419_draft import ROOT, encode, load, sha
from build_ro_draft import LOCALE
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import TRACKS, cues, frame
from prepare_cs_editorial_closure import affected_terms
from prepare_cs_semantic_baseline import fingerprint, pack
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash
from validate_source import validate_target
from verify_id_corpus_fonts import PICKER_PREFIX, alphabet, measure


# These term hits change agreement, scope, or a particular circumstance.
# The complete changed parents are needed and the general glossary entry stays in force.
LOCAL_TERM_TRIGGERS = {
    'frostpunk-frostland': ((8010,), 'The compare-to-Frostland clause changes, with the regional name intact.'),
    'frostpunk-generator': ((3096, 4494, 7080, 16341), 'Construction, arrival and site 107 have specific owners. The Generator name remains in force.'),
    'frostpunk-workers': ((13209, 13210), 'Only direct-object agreement changes in the same repeated modifier.'),
    'frostpunk-children': ((5906, 5911, 5916, 7610, 7722, 8223, 8252, 10764, 10775, 11116),
                          'These changes concern child-directed actions, attribution and agreement within their scenes.'),
    'frostpunk-faith': ((5745,), 'The title names one man finding faith again at the Temple.'),
    'frostpunk-dreadnought': ((11349,), 'Only the suffixed definite form of the vessel name changes.'),
    'frostpunk-lords': ((14140, 14150), 'The two objectives change Romanian direct-object agreement.'),
    'frostpunk-engineers': ((5506, 10487, 10491, 10495, 10625, 11011),
                           'Ownership and action agreement change locally while the class name stays in force.'),
    'frostpunk-cold': ((11712,), 'The tutorial identifies the specific heat level Very Cold.'),
    'frostpunk-scouts': ((10540,), 'The southward order changes direct-object agreement.'),
    'frostpunk-wood': ((6010,), 'The search narrative identifies what the party ransacked and why.'),
    'frostpunk-sick': ((20457,), 'This one anonymous person describes being ill without a gendered adjective.'),
    'frostpunk-overseers': ((12081,), 'The local change distinguishes founding the office from naming its staff.'),
    'frostpunk-freezing': ((11713,), 'The tutorial refers to the specific heat scale label, rather than physical freezing in general.'),
    'frostpunk-starving': ((12676,), 'Hunger is attributed to the inhabitants in one tutorial.'),
    'frostpunk-bridge': ((17137,), 'The syntax of the Automaton keeping one bridge free of snow changes.'),
    'frostpunk-infirmary': ((4742,), 'The scope of the one construction condition changes.'),
    'frostpunk-tent': ((9982, 10003, 10015), 'The three linked notices clarify timed housing requirements.'),
    'frostpunk-workshop': ((5332,), 'The change concerns the concluded Automaton project in one message.'),
    'frostpunk-refugees-scenario': ((9076, 9079, 9189, 9192, 9223, 9226),
                                  'These choices refer to groups of refugees within scenes. The scenario title is independent.'),
}


def matching_dependencies(path, cases, changed):
    graph = load(path.read_bytes())
    scopes = []
    for basket in graph['baskets']:
        for entry in basket['entries']:
            ids = {line['sourceId'] for part in entry['parts'] for line in part['lines']
                   if line['sourceId'] is not None}
            if ids & changed:
                scopes.append({'kind': 'cinematic entry', 'basket': basket['name'],
                               'entry': entry['name'], 'ids': sorted(ids)})
    cases = {case['id']: case for case in cases}
    dynamic = cases.pop('FP-DYNAMIC')
    cases.pop('FP-CINEMATIC')
    cases.pop('FP-COND')
    for name, value in dynamic.items():
        if name.endswith('DependencyGroup') and set(value['sourceIds']) & changed:
            scopes.append({'kind': name, 'ids': value['sourceIds']})
    for name, case in cases.items():
        if set(case['sourceIds']) & changed:
            scopes.append({'kind': name, 'ids': case['sourceIds']})
    return scopes


def structured_context(before, current, credits_sheet, contract, corrections):
    heading_id = contract['sourceId']
    headings = credits_sheet['authoredSpans']
    new_headings = headings | corrections['edits'][heading_id]['wording']
    original = before[heading_id]
    revised = current[heading_id]
    assert apply_authored_headings(original['source'], headings, contract) == original['target']
    assert apply_authored_headings(revised['source'], new_headings, contract) == revised['target']
    source_lines = original['source'].splitlines()
    credits = [
        dict(span, sourceLine=source_lines[span['lineOrdinal']],
             baselineTarget=headings[span['id']], target=new_headings[span['id']])
        for span in contract['editableSpans']]
    tracks = []
    for number, (name, count) in TRACKS.items():
        identity = f'english.lang:{number}'
        revised = current[identity]
        framing = frame(revised['source'])
        assert framing == frame(before[identity]['target']) == frame(revised['target'])
        source, old, target = (cues(value) for value in (
            revised['source'], before[identity]['target'], revised['target']))
        assert len(source) == len(old) == len(target) == count
        track = []
        for a, b, c in zip(source, old, target):
            assert a['index'] == b['index'] == c['index']
            timing = framing[a['index'] - 1].strip().splitlines()[-1].strip()
            assert ' --> ' in timing
            track.append({'index': a['index'], 'timing': timing, 'source': a['text'],
                          'baselineTarget': b['text'], 'target': c['text']})
        tracks.append({'id': identity, 'name': name, 'cues': track})
    return {'credits': credits, 'tracks': tracks, 'runtimeFit': 'pending'}


def prepare(verification, rebuild, output):
    frozen = {}

    def read(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def ref(path):
        path = (ROOT / path).resolve()
        shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(shown), 'sha256': sha(read(path))}

    checkpoint_path = ROOT / 'localization/CHECKPOINT.json'
    state = load(read(checkpoint_path))['locales']['ro']
    baseline_ref = state['semanticAuditBaseline']
    baseline = load(read(**baseline_ref))
    folder = (ROOT / baseline_ref['path']).parent

    def baseline_output(name):
        pins = baseline['outputs'][name]
        data = read(folder / name, pins['sha256'])
        assert len(data) == pins['bytes']
        return data

    verification_ref, rebuild_ref = ref(verification), ref(rebuild)
    verified, rebuilt = (load(read(**item)) for item in (verification_ref, rebuild_ref))
    assert {k: v for k, v in verified.items() if k != 'compiledLang'} == {
        k: v for k, v in rebuilt.items() if k != 'compiledLang'}
    target_ref = verified['compiledLang']
    target_raw = read(**target_ref)
    assert target_raw == read(**rebuilt['compiledLang'])
    assert verified['totalRecords'] == verified['authoredDispositions'] == 23475
    assert verified['wholeValueLocksChecked'] == 804
    config_ref = verified['translationConfig']
    config = load(read(**config_ref))
    corrections_ref = config['editorialCorrections']
    assert corrections_ref == verified['editorialCorrections']
    corrections = load(read(**corrections_ref))
    assert corrections == compile_corrections(state)

    original = list(map(load, baseline_output('paired-corpus.jsonl').splitlines()))
    source = parse_lang(read(**baseline['source']))
    target = parse_lang(target_raw)
    assert build_lang(target) == target_raw
    validation = validate_target(source, target)
    order = [row['id'] for row in original]
    assert len(order) == baseline['records'] == 23479 and ids_hash(order) == baseline['canonicalIdsSha256']
    current = {}
    before = {row['id']: row for row in original}
    for row in original:
        ordinal = row['ordinal']
        if ordinal is None:
            current[row['id']] = row.copy()
            continue
        assert (source[ordinal]['key'], source[ordinal]['value']) == (row['key'], row['source'])
        record = target[ordinal]
        assert (record['key'], record['ordinal']) == (row['key'], ordinal)
        current[row['id']] = dict(row, target=record['value'], targetUtf16Sha256=fingerprint(record['value']))
    changed = set(corrections['edits'])
    assert all(before[i]['target'] == current[i]['target'] for i in corrections['retainedIds'])
    assert all('\u015e' not in row['target'] and '\u015f' not in row['target'] and
               '\u0162' not in row['target'] and '\u0163' not in row['target'] for row in current.values())
    assert all(unicodedata.is_normalized('NFC', current[i]['target']) for i in changed)

    groups = defaultdict(list)
    parent_by_id = {}
    for identity, row in current.items():
        group = parent(row.get('key'), identity)
        parent_by_id[identity] = group
        groups[group].append(identity)

    glossary_raw = baseline_output('glossary-ro.json')
    glossary = load(glossary_raw)
    source_glossary = load(read(**config['glossary']['canonicalSource']))
    assert [item['id'] for item in source_glossary] == list(glossary) and len(glossary) == 328
    selectors = []
    local_terms = {}
    for selector in affected_terms(source_glossary, glossary, before, current, changed):
        name = selector['id']
        if name in LOCAL_TERM_TRIGGERS:
            ids, reason = LOCAL_TERM_TRIGGERS[name]
            assert set(selector['triggerIds']) == {f'english.lang:{n}' for n in ids}, name
            local_terms[name] = {'triggerIds': selector['triggerIds'], 'reason': reason}
        else:
            selector['reason'] = ('A named display changed or an edited occurrence changed its use of '
                                  'a pinned Romanian form. Check the source referent in context.')
            selectors.append(selector)
    assert local_terms.keys() == LOCAL_TERM_TRIGGERS.keys()
    narrower = (
        ('rushed-construction', r'\brush(?:ed)? (?:the )?construction\b', (798, 4873, 13327, 22171),
         'Same ability, consequence modifiers and help text.'),
        ('imperial-exploration-company', r'\b(?:IEC|Imperial Exploration Company)\b',
         (4494, 11639, 13215, 15875, 15885, 15893, 22046), 'IEC abbreviation and full institutional name.'),
        ('site-107', r'\b(?:generator|site|construction site)\s*#?\s*107\b',
         (4494, 16341), 'Distinguish the numbered construction site from its Generator.'),
        ('wooden-supports', r'\bWooden Supports\b', (908, 13332, 15443),
         'Exact shared name for the warehouse improvement, ability and modifier.'),
        ('basic-facilities', r'\bBasic Facilities\b', (4451, 11850, 11852, 11854, 11856, 14003, 14008, 14018),
         'Basic Facilities construction stage and its dependent notices.'),
        ('servitude-law', r'\bservitude\b', (11992, 11993, 11994, 11995, 14078, 14918),
         'Approved displayed title and the law outcomes.'),
        ('permanent-hope-bonus', r'\bpermanent hope bonus\b', (15174, 15188),
         'Both implementations of the lasting Hope bonus.'),
        ('temperature-class-tutorial', r'\b(?:very cold|freezing) conditions\b',
         (11712, 11713, 19180, 19410, 19411, 19412, 19413, 19414, 19415),
         'Review the cold and freezing tutorial against the specific heat scale.'),
        ('site-rescue-objectives', r'\b(?:Ice Crevasse|Snow Burrows|Deep Hollow)\b',
         (6075, 13764, 13765, 13766, 13767, 13768, 13769), 'Exact labels and Rescue Survivors objective paths.'),
        ('christmas-story', r'\b(?:A )?Christmas Carol\b', (22073, 22157, 22159, 22160),
         'Seasonal story heading and historical patch notes.'),
        ('detention-ui', r'\bprisoners?\b', (21354, 21355, 22535, 23038, 23210),
         'Prison population states, tab heading and related notifications.'),
    )
    glossary_selector_names = {selector['id'] for selector in selectors}
    selectors.extend(
        {'id': name, 'sourceRegex': [pattern], 'sourceIds': [f'english.lang:{n}' for n in ids],
         'reason': reason} for name, pattern, ids, reason in narrower)
    expedition_names = [
        i for i, row in current.items()
        if '{ExpeditionName}' in row['source'] or
        (row.get('key') or '').startswith('Generated/Templates/GameEntities/WorldMap/Expeditions/')
    ]
    assert 'english.lang:19130' in expedition_names
    selectors.extend([
        {'id': 'expedition-display-interpolation', 'sourceIds': expedition_names,
         'reason': 'Review the expedition display names and the templates that interpolate them.'},
        {'id': 'warehouse-trade-and-upgrades',
         'sourceIds': [f'english.lang:{n}' for n in (8417, 8951, 8984, 12523, 12655, 12656, 13332, 13892, 13896)],
         'reason': 'Review the linked Army Warehouse and its discovery and upgrade references.'},
    ])
    temple_path = LOCALE / 'audit/dependency-temple-coverage.json'
    temple = load(read(temple_path))
    assert temple['semanticAuditBaselineSha256'] == baseline_ref['sha256']
    selectors.append({'id': 'temple-level-clause', 'sourceIds': [*temple['producerIds'], temple['consumerId']],
                      'reason': 'Composed Temple level fragment and its confirmed display candidates.'})

    cinema_path = ROOT / 'localization/source/cinematic-structure.json'
    scenes = load(read(**baseline['specialScenes']))['cases']
    scopes = matching_dependencies(cinema_path, scenes, changed)
    runtime = {i for scope in scopes for i in scope['ids']}
    runtime.update(order[-4:])
    related = {i for selector in selectors if selector['id'] not in glossary_selector_names
               for i in selector['sourceIds']}
    selected_parents = {parent_by_id[i] for i in changed | related | runtime}
    context = {i for group in selected_parents for i in groups[group]}
    regression = load(baseline_output('mandatory-regressions.json'))
    mandatory = regression['ids']
    assert ids_hash(mandatory) == regression['idsSha256'] and len(mandatory) == 4386
    assert set(mandatory) == set().union(*map(set, regression['components'].values()))
    decisions = config['pretranslation']['specialSceneDecisions']
    credit_sheet = load(read(**baseline['credits']))
    contract_ref = credit_sheet['creditsContract']
    contract = load(read(**contract_ref))
    structured = structured_context(before, current, credit_sheet, contract, corrections)
    assets = {
        baseline['inventory']['path']: 'Canonical ordered occurrence and role evidence.',
        baseline['protection']['path']: 'Whole-value locks and protected source framing.',
        baseline['specialScenes']['path']: 'Shared source scene, order and dependency contracts.',
        decisions['path']: 'Romanian locale adaptations before translation.',
        contract_ref['path']: 'Editable credits spans and fixed framing.',
        str(cinema_path): 'Cinematic entry, part and branch order.',
        str(temple_path): 'Romanian Temple grammar and insertion evidence.',
        'localization/source/consumer-coverage.json': 'Confirmed consumer traces and open runtime coverage.',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json': 'Confirmed native display surfaces.',
        config['glossary']['canonicalSource']['path']: 'Approved source glossary and character evidence.',
        str(Path.home() / '.codex/instructions/game-localization-audit-workflow.md'): 'Required independent review protocol.',
    }
    context_files = [dict(ref(path), reason=reason) for path, reason in assets.items()]
    plan = {
        'cycle': 1, 'baseline': baseline_ref, 'target': target_ref,
        'standaloneReasons': {i: 'Complete source parent is in the context component.'
                              for i in order if i in changed},
        'contextIds': [i for i in order if i in context],
        'runtimeIds': [i for i in order if i in runtime],
        'cycleCorrectedIds': [i for i in order if i in changed],
        'selectors': selectors, 'contextFiles': context_files, 'sceneScope': scopes,
        'contextualGlossaryMatches': local_terms,
        'selectedParents': {group: members for group, members in groups.items() if group in selected_parents},
    }
    closure = build_closure(original, list(current.values()), plan, mandatory)
    assert closure['changedIds'] == list(corrections['edits'])
    assert len(closure['components']['mandatory-regressions']['ids']) == 4386
    review = [dict(current[i], baselineTarget=before[i]['target'],
                   baselineTargetUtf16Sha256=before[i]['targetUtf16Sha256'])
              for i in closure['closureIds']]
    review_groups = defaultdict(list)
    for row in review:
        review_groups[parent_by_id[row['id']]].append(row)
    dedicated = {parent_by_id[i] for i in [contract['sourceId'], *(track['id'] for track in structured['tracks'])]}
    payloads = {
        'scope.json': encode(plan, errors='backslashreplace'),
        'closure.json': encode(closure, errors='backslashreplace'),
        'changed-ids.txt': ('\n'.join(closure['changedIds']) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'review-rows.jsonl': json_lines(review), 'corrected-corpus.jsonl': json_lines(current.values()),
        'structured-text.json': encode(structured), 'glossary-ro.json': glossary_raw,
    }
    assert sha(payloads['changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(payloads['closure-ids.txt']) == closure['closureIdsSha256']
    packets = []
    for index, rows in enumerate(pack(review_groups, dedicated), 1):
        filename = f'packet-{index:03}.jsonl'
        data = json_lines(rows)
        payloads[filename] = data
        packets.append({'packet': index, 'path': filename, 'sha256': sha(data), 'ids': [r['id'] for r in rows]})
    seen = [identity for packet in packets for identity in packet['ids']]
    assert len(seen) == len(set(seen)) and set(seen) == set(closure['closureIds'])
    payloads['packet-index.json'] = encode(packets)

    fonts = load(baseline_output('font-preflight.json'))
    characters = {
        'body': alphabet(row['target'] for row in current.values()
                         if row['ordinal'] is not None and not row['key'].startswith((PICKER_PREFIX, 'CREDITS'))),
        'credits': alphabet([current[contract['sourceId']]['target']]),
        'native': alphabet(current[i]['target'] for i in order[-4:]),
        'romanian': set('ĂăÂâÎîȘșȚț'), 'autonym': set(state['runtimeIdentity']['nativeName']),
    }
    metrics = {}
    for name in fonts['faces']:
        font = baseline_output(name)
        assert sha(font) == fonts['faces'][name]['sha256']
        metrics[name] = measure(font, characters)
        assert all(not row['missing'] for row in metrics[name]['coverage'].values()), name
    assert not fonts['picker']['coverage']['autonym']['missing']
    payloads['font-coverage.json'] = encode({'target': target_ref, 'faces': metrics,
                                          'native': baseline['native'], 'picker': fonts['picker']})

    receipt = {
        'schemaVersion': 1, 'locale': 'ro', 'cycle': 1, 'baseline': baseline_ref,
        'source': baseline['source'], 'inventory': baseline['inventory'], 'verification': verification_ref,
        'configuration': config_ref, 'cleanRebuild': rebuild_ref, 'target': target_ref,
        'corrections': corrections_ref, 'native': baseline['native'], 'model': baseline['model'],
        'sourceUnits': len(order), 'changedUnits': len(changed), 'closureUnits': len(review),
        'mandatoryRegressions': len(mandatory), 'reviewPackets': len(packets),
        'changedIdsSha256': closure['changedIdsSha256'], 'closureIdsSha256': closure['closureIdsSha256'],
        'validation': validation, 'videoAndTextureEditing': 'out of scope',
        'independentReview': 'awaiting current owner authorization',
        'outputs': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in payloads.items()},
    }
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in payloads.items()}, frozen,
                         output / 'manifest.json', encode(receipt))
    print(f'{len(changed)} corrected units, {len(review)} closure units, '
          f'{len(mandatory)} mandatory regressions, {len(packets)} review packets.')


def main():
    if not __debug__:
        raise RuntimeError('Closure construction requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verification', type=Path, required=True)
    parser.add_argument('--rebuild', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    prepare(args.verification, args.rebuild, output)


if __name__ == '__main__':
    main()
