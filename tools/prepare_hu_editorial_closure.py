#!/usr/bin/env python3
"""Freeze the first independent review scope for the corrected Hungarian draft."""

import argparse
from collections import defaultdict
from pathlib import Path
import subprocess

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from frostpunk_subtitles import TRACKS
from prepare_ar_editorial_closure import structured_text_evidence
from prepare_cs_editorial_closure import affected_terms
from prepare_es419_review_bundle import json_lines
from prepare_hu_semantic_baseline import CHECKPOINT, fingerprint, pack
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash


# The source-side selector also detects a Hungarian case ending as a change in
# phrase membership. These triggers have a bounded effect on their parent or
# a narrower named sync rule below. Keep the exact trigger set under review.
LOCAL_TERM_TRIGGERS = {
    'frostpunk-workers': ((13933, 14701), 'The two edits change replacement and leadership, not the job class.'),
    'frostpunk-scouts': ((19284,), 'The edit changes the tutorial instruction syntax, not the unit name.'),
    'frostpunk-faith-keepers': ((14159,), 'The edit specifies which building is staffed for the same group.'),
    'frostpunk-hot-springs': ((17519,), 'The edit matches a repeated description of the settlement.'),
    'frostpunk-shipwreck-camp': ((19072,), 'The edit describes local healthcare access for the same settlement.'),
    'frostpunk-liverpool': ((1288,), 'The ending title changes the agent of omission, not the city name.'),
    'frostpunk-refugees-scenario': ((9383, 12475), 'Both source values describe people, not the scenario title.'),
    'frostpunk-generator': ((12421, 13776, 13777), 'The opening destination and the named third power upgrade have distinct scope.'),
    'frostpunk-steam-core': ((16219,), 'The edit resolves crate quantity and capacity at one discovery site.'),
    'frostpunk-coal': ((22156,), 'The edit clarifies a specific patch-note fix; the material label is unchanged.'),
    'frostpunk-wood': ((13730, 16714, 17978), 'The edits distinguish a supply objective and timber output from trees.'),
    'frostpunk-hope': ((12347, 15188), 'The affected effects concern threshold wording and a permanent bonus.'),
    'frostpunk-efficiency': ((22716, 23306), 'Only the compound for base efficiency changed.'),
    'frostpunk-strike': ((20534,), 'The edit changes what the speaker proposes discussing, not strike terminology.'),
    'frostpunk-overdrive': ((13774, 13775), 'The edits bind one named Overdrive upgrade.'),
    'frostpunk-starving': ((12676,), 'The wording assigns hunger to residents instead of the city in one tutorial.'),
    'frostpunk-sick': ((8582,), 'The edit restores children as the patients in an exact choice pair.'),
    'frostpunk-dreadnought': ((6370,), 'The single candidate changes the fire damage and inflection, not the vessel name.'),
    'frostpunk-purpose': ((4646,), 'This scene uses ordinary purpose, outside the Purpose mechanic.'),
    'frostpunk-order': ((2147,), 'The edit scopes a building to the Order faction rather than policing.'),
    'frostpunk-beacon': ((10225, 22681), 'The two edits specify when the same named Beacon is usable.'),
    'frostpunk-guard-station': ((7403,), 'Only the register of one prerequisite changed.'),
    'frostpunk-medical-post': ((18874,), 'Only the staffing grammar of one settlement improvement changed.'),
    'frostpunk-hothouse': ((4694,), 'Only the unspecified quantity changed in one settlement request.'),
    'frostpunk-factory': ((17340,), 'Only the syntax of the existing Factory plan reference changed.'),
    'frostpunk-foragers-quarters': ((22681,), 'Branch grammar changes operational requirements without redefining the facility.'),
    'frostpunk-emergency-shift': ((4573, 4580), 'Only the paired suspension action changed.'),
    'frostpunk-overseers': ((20564,), 'The complaint changes the number of the actors, not their role label.'),
    'frostpunk-roundups': ((3156,), 'The edits clarify one reversal in the policy, not its name.'),
    'frostpunk-shipment': ((7474,), 'The edit distinguishes the coal shipment from the food in one dispute.'),
}

NARROW_CONCEPTS = (
    ('generator-power-third-upgrade', (r'\bGenerator Power Upgrade III\b',),
     (13776, 13777, 21809, 21810, 21811), 'The same third power upgrade is referenced by its actual research title.'),
    ('overdrive-couplings', (r'\bOverdrive Couplings\b',),
     (13774, 13775, 21795, 21796, 21797), 'The objective uses the displayed upgrade label, including its effect.'),
    ('victoria-vessel-class', (r'\bVictoria[- ]class\b',),
     (4914, 17764), 'All occurrences of the same class include both spaced and hyphenated English labels.'),
    ('hope-threshold-and-permanent-bonus', (r'\b(?:high|low) hope\b|\bpermanent hope bonus\b',),
     (12345, 12347, 15174, 15188), 'Compare paired Hope thresholds and the two permanent bonus sources.'),
    ('base-efficiency', (r'\bbase efficiency\b',),
     (22716, 23306), 'The changed compound applies to the base-efficiency label.'),
)


def main():
    if not __debug__:
        raise RuntimeError('Closure preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--font-receipt', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    frozen = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        data = frozen[path]
        assert sha256 is None or sha(data) == sha256, path
        return data

    def ref(path):
        path = (ROOT / path).resolve()
        return {'path': str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
                'sha256': sha(pin(path))}

    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    checkpoint_raw = pin(CHECKPOINT)
    assert checkpoint_raw == subprocess.check_output(['git', 'show', f'{head}:{CHECKPOINT}'], cwd=ROOT)
    locale = load(checkpoint_raw)['locales']['hu']
    audit = locale['semanticAudit']
    baseline_ref = audit['baseline']
    application_ref = locale['semanticCorrectionApplication']['manifest']
    baseline, applied = (load(pin(**reference)) for reference in (baseline_ref, application_ref))
    assert applied['applied'] and applied['completeAdjudication'] and applied['baseline'] == baseline_ref
    assert applied['beforeLang'] == baseline['target'] and applied['afterLang'] == locale['draft']['compiledLang']
    assert applied['adjudicationReceipts'] == audit['adjudication']['receipts']
    assert applied['findingsDecided'] == audit['adjudication']['decisions']
    assert baseline['native'] == applied['native']
    for name in ('source', 'configuration', 'specialSceneDecisions', 'rebuildVerification', 'sourceWriteReceipt'):
        pin(**applied[name])
    for reference in applied['native'].values():
        pin(**reference)
    font_ref = ref(args.font_receipt)
    font = load(pin(**font_ref))
    assert font['target'] == applied['afterLang'] and font['native'] == applied['native']['authored']
    assert font['langUnits'] == 23475 and font['nativeUnits'] == 4

    folder = Path(baseline_ref['path']).parent

    def baseline_output(name):
        item = baseline['outputs'][name]
        data = pin(folder / name, item['sha256'])
        assert len(data) == item['bytes']
        return data

    original = [load(line) for line in baseline_output('paired-corpus.jsonl').splitlines()]
    parsed = parse_lang(pin(**applied['afterLang']))
    assert len(parsed) == locale['draft']['dispositions'] == 23475
    current_rows = []
    for row in original:
        index = row['ordinal']
        if index is None:
            current_rows.append(row.copy())
            continue
        record = parsed[index]
        assert (record['key'], record['ordinal']) == (row['key'], index)
        current_rows.append(dict(row, target=record['value'], targetUtf16Sha256=fingerprint(record['value'])))
    order = [row['id'] for row in current_rows]
    assert len(order) == audit['sourceUnits'] == 23479 and ids_hash(order) == baseline['canonicalIdsSha256']
    current = {row['id']: row for row in current_rows}
    before = {row['id']: row for row in original}
    changed = set(applied['changedLang'])
    parent_by_id = {identity: parent(row.get('key'), identity) for identity, row in current.items()}
    parents = defaultdict(list)
    for identity in order:
        parents[parent_by_id[identity]].append(identity)

    supplement = applied['dependentWording']
    assert supplement == audit['adjudication']['dependentWording']
    wording = load(pin(supplement['path'], supplement['sha256']))['wording']
    selectors = []
    for identity, entry in wording.items():
        assert identity in changed and current[identity]['target'] == entry['wording']
        selectors.append({'id': 'authored/' + identity, 'sourceIds': [identity, *entry['relatedIds']],
                          'reason': entry['reason']})
    related = {identity for item in selectors for identity in item['sourceIds']}
    selected_parents = {parent_by_id[identity] for identity in changed | related}
    context = {identity for group in selected_parents for identity in parents[group]}
    glossary_raw = baseline_output('glossary-hu.json')
    glossary = load(glossary_raw)
    glossary_ref, = (item for item in baseline['frozenInputs']
                     if item['path'].endswith('/frostpunk/glossary.json'))
    terms = load(pin(**glossary_ref))
    assert [item['id'] for item in terms] == list(glossary) and len(terms) == 328
    term_selectors = []
    contextual_term_matches = []
    for item in affected_terms(terms, glossary, before, current, changed):
        if item['id'] in LOCAL_TERM_TRIGGERS:
            expected, reason = LOCAL_TERM_TRIGGERS[item['id']]
            assert set(item['triggerIds']) == {f'english.lang:{i}' for i in expected}, item['id']
            assert set(item['triggerIds']) <= context
            contextual_term_matches.append({
                'id': item['id'], 'triggerIds': item['triggerIds'], 'reason': reason,
            })
        else:
            item['reason'] = ('The displayed label changed or the edit changed use of a pinned Hungarian form '
                              'in a source occurrence of the same concept.')
            term_selectors.append(item)
    assert {item['id'] for item in contextual_term_matches} == LOCAL_TERM_TRIGGERS.keys()
    selectors.extend(term_selectors)
    for identity, patterns, ids, reason in NARROW_CONCEPTS:
        selectors.append({'id': identity, 'sourceRegex': list(patterns),
                          'sourceIds': [f'english.lang:{i}' for i in ids], 'reason': reason})

    scenes = load(pin(**baseline['specialScenes']))['cases']
    runtime = {identity for case in scenes if case['id'] in applied['specialSceneChanges']
               for identity in case['sourceIds']}
    regression = load(baseline_output('mandatory-regressions.json'))
    mandatory = regression['ids']
    assert ids_hash(mandatory) == regression['idsSha256'] and len(mandatory) == audit['mandatoryRegressions']
    assert set(mandatory) == set().union(*map(set, regression['components'].values()))
    runtime.update(regression['components']['hungarian-native-display'])
    files = {
        baseline['specialScenes']['path']: 'Shared scene, format and asset dependency contracts.',
        baseline['inventory']['path']: 'Ordered source context and occurrence classifications.',
        baseline['protection']['path']: 'Exact format and value protection contracts.',
        'localization/source/cinematic-structure.json': 'Serialized order and branch ownership for assembled captions.',
        'localization/source/credits-contract.json': 'Editable headings and exact protected framing.',
        'localization/source/consumer-coverage.json': 'Known consumer paths and untraced behavior.',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json': 'Confirmed native labels.',
        'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json': 'Source speaker evidence.',
        Path.home() / '.codex/instructions/game-localization-audit-workflow.md': 'Independent scope and acceptance rules.',
        applied['specialSceneDecisions']['path']: 'Corrected Hungarian special-scene wording bindings.',
        font_ref['path']: 'Static glyph coverage for the corrected review target.',
        Path(__file__): 'Exact dependency selection and packaging recipe.',
        'tools/prepare_cs_editorial_closure.py': 'Shared source-side glossary referent selector.',
        'tools/ru_editorial_review_sets.py': 'Deterministic closure union and delta algorithm.',
    }
    plan = {
        'schemaVersion': 1, 'cycle': 1,
        'selectedParents': {group: ids for group, ids in parents.items() if group in selected_parents},
        'contextIds': [identity for identity in order if identity in context],
        'runtimeIds': [identity for identity in order if identity in runtime],
        'standaloneReasons': {identity: 'The complete source parent is recorded in selectedParents.'
                              for identity in applied['changedLang']},
        'cycleCorrectedIds': applied['changedLang'], 'selectors': selectors,
        'contextualGlossaryMatches': contextual_term_matches,
        'contextFiles': [dict(ref(path), reason=reason) for path, reason in files.items()],
    }
    closure = build_closure(original, current_rows, plan, mandatory)
    assert closure['changedIds'] == applied['changedLang'] and set(mandatory) <= set(closure['closureIds'])
    review = [dict(current[i], baselineTarget=before[i]['target'],
                   baselineTargetUtf16Sha256=before[i]['targetUtf16Sha256']) if i in changed
              else current[i] for i in closure['closureIds']]
    build = load(pin(**applied['buildVerification']))
    credit_derivation, = (entry['derived'] for entry in build['batches'] if 'headingsPath' in entry['derived'])
    contract = load(pin(DEFAULT_CONTRACT, credit_derivation['contractSha256']))
    headings = load(pin(credit_derivation['headingsPath'], credit_derivation['headingsSha256']))
    credit_rows, tracks = structured_text_evidence(current, before, contract, headings)
    assert len(credit_rows) == locale['draft']['creditSpans'] == 201
    assert sum(len(track['cues']) for track in tracks) == baseline['timedCues'] == 59
    payloads = {
        'closure-plan.json': encode(plan, errors='backslashreplace'), 'closure.json': encode(closure),
        'review-rows.jsonl': json_lines(review), 'glossary-hu.json': glossary_raw,
        'mandatory-regressions.json': baseline_output('mandatory-regressions.json'),
        'editable-credit-headings.jsonl': json_lines(credit_rows), 'timed-subtitle-cues.json': encode(tracks),
        'changed-ids.txt': ('\n'.join(closure['changedIds']) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
    }
    for kind in ('changed', 'closure'):
        assert sha(payloads[kind + '-ids.txt']) == closure[kind + 'IdsSha256']
    review_groups = defaultdict(list)
    dedicated = set()
    for row in review:
        identity = row['id']
        own_packet = row['ordinal'] in TRACKS or row['ordinal'] is None or row.get('key') == 'CREDITS'
        group = identity if own_packet else parent_by_id[identity]
        review_groups[group].append(row)
        if own_packet:
            dedicated.add(group)
    packets = []
    mandatory_set = set(mandatory)
    for number, page in enumerate(pack(review_groups, dedicated), 1):
        name = f'packet-{number:03}.jsonl'
        payloads[name] = json_lines(page)
        ids = [row['id'] for row in page]
        packets.append({'id': number, 'path': name, 'sha256': sha(payloads[name]),
                        'ids': ids, 'mandatoryIds': [i for i in ids if i in mandatory_set]})
    seen = [i for packet in packets for i in packet['ids']]
    assert len(seen) == len(set(seen)) == len(review) and set(seen) == set(closure['closureIds'])
    payloads['packet-index.json'] = encode(packets)
    manifest = {
        'schemaVersion': 1, 'locale': 'hu', 'cycle': 1, 'headAtPreparation': head,
        'checkpointAtPreparation': dict(ref(CHECKPOINT), commit=head),
        'baseline': baseline_ref, 'application': application_ref, 'target': applied['afterLang'],
        'model': baseline['model'], 'currentGlossaryFingerprint': locale['glossary']['localeSha256'],
        'imageTextScope': baseline['imageTextScope'], 'closureUnits': len(review), 'changedUnits': len(changed),
        'mandatoryRegressionUnits': len(mandatory), 'affectedGlossaryConcepts': len(term_selectors),
        'changedIdsSha256': closure['changedIdsSha256'], 'closureIdsSha256': closure['closureIdsSha256'],
        'packets': len(packets), 'structuredText': {'creditHeadingSpans': len(credit_rows), 'timedSubtitleCues': 59},
        'inputs': [dict(ref(path), bytes=len(data)) for path, data in sorted(frozen.items())
                   if path != ROOT / CHECKPOINT],
        'outputs': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in payloads.items()},
        'status': 'Corrected review inputs frozen. Independent acceptance and runtime verification pending.',
    }
    output.mkdir()
    write_rebind_outputs({output / name: data for name, data in payloads.items()}, frozen,
                         output / 'manifest.json', encode(manifest))
    print(len(review), 'closure units;', len(mandatory), 'mandatory regressions;', len(packets), 'packets')


if __name__ == '__main__':
    main()
