#!/usr/bin/env python3
"""Freeze the Czech correction dependency closure and paired review packets."""
import argparse
from collections import defaultdict
from pathlib import Path
import subprocess

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from frostpunk_subtitles import TRACKS
from prepare_ar_editorial_closure import structured_text_evidence
from prepare_cs_semantic_baseline import fingerprint, pack
from prepare_es419_editorial_closure import has_term, inflected, spellings, words
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
AUDIT_MANUAL = Path.home() / '.codex/instructions/game-localization-audit-workflow.md'

# These lexical matches were checked against the decisions. Their scope is
# the listed parent or referent, with no change to the broader glossary term.
CONTEXTUAL_TERM_MATCHES = {
    'frostpunk-workers': 'Cod liver and bargaining are local scope and actor fixes.',
    'frostpunk-engineers': 'The Care House offer restores the proposed action of sending engineers.',
    'frostpunk-children': 'The Winterhome account corrects the size of an unspecified subset.',
    'frostpunk-scouts': 'The Storm Shelter report distinguishes two roles in its own scene.',
    'frostpunk-guards': 'The edit corrects the action performed in the Security Outpost ability.',
    'frostpunk-shipwreck-camp': 'The quarantine report changes agency and dispatch; the camp name stays intact.',
    'frostpunk-generator': 'The Steam Hub edit makes power supply an explicit condition.',
    'frostpunk-coal': 'One dispute names Coal as the existing referent of three choices.',
    'frostpunk-wood': 'The charcoal, trade and felling edits change the asserted action or material flow.',
    'frostpunk-steel': 'The camp offer distinguishes goodwill from trade.',
    'frostpunk-hope': 'The airship report uses hope in the ordinary sense of chances of rescue.',
    'frostpunk-sick': 'The arrival notices describe the combined group without agreement ambiguity.',
    'frostpunk-dreadnought': 'The corrections change vessel agreement or boarding in two specific contexts.',
    'frostpunk-purpose': 'The Winterhome scene conveys ordinary purpose in narrative prose.',
    'frostpunk-faith': 'Two narrative clauses revise what the Faith stands for and how it motivates.',
    'frostpunk-beacon': 'The expired sighting label changes the action, not the Beacon identity.',
    'frostpunk-temple': 'The paired notice revises the influence predicate and leaves the Temple identity.',
    'frostpunk-cookhouse': 'The production descriptions restore the output of the Cookhouse.',
    'frostpunk-baker': 'The artifact caption retains the inventor and postnominals.',
}


def affected_terms(terms, glossary, before, current, changed):
    """Select changed named labels and changed occurrences of pinned glossary forms."""
    sources = {}
    word_index = defaultdict(set)
    for identity, row in current.items():
        item = words(row['source']), words(row.get('key', ''))
        sources[identity] = item
        for token in set().union(*item):
            word_index[token].add(identity)
    for term in terms:
        identifier = term['id']
        source_forms = {variant for form in spellings(term['term']) for variant in inflected(form, False)}
        if identifier == 'frostpunk-technology-tree':
            source_forms.update(spellings('Tech Tree'))
        target_forms = spellings(glossary[identifier]['term'])
        if not source_forms or not target_forms:
            continue
        candidates = set().union(*(word_index[form[0]] for form in source_forms))
        members = {i for i in candidates if has_term(sources[i][0], source_forms)
                   or (len(sources[i][0]) <= 5 and has_term(sources[i][1], source_forms))}
        triggers = {i for i in members & changed if sources[i][0] in source_forms or (
            has_term(words(before[i]['target']), target_forms) != has_term(words(current[i]['target']), target_forms))}
        if triggers:
            yield {
                'id': identifier, 'sourceIds': [i for i in current if i in members],
                'reason': 'A named display changed or a revised occurrence changed its use of a pinned Czech glossary form.',
                'sourceForms': sorted(source_forms), 'targetForms': sorted(target_forms),
                'triggerIds': [i for i in current if i in triggers],
            }


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    frozen = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def reference(path):
        path = (ROOT / path).resolve()
        name = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(name), 'sha256': sha(pin(path))}

    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    raw = pin(CHECKPOINT)
    assert raw == subprocess.check_output(['git', 'show', f'{head}:{CHECKPOINT.relative_to(ROOT)}'], cwd=ROOT)
    locale = load(raw)['locales']['cs']
    audit = locale['semanticAudit']
    baseline_ref = audit['baseline']
    application_ref = locale.get('preReviewCorrectionApplication', locale['semanticCorrectionApplication'])['manifest']
    baseline, applied = (load(pin(**ref)) for ref in (baseline_ref, application_ref))
    assert applied['completeAdjudication'] and applied['applied'] and applied['baseline'] == baseline_ref
    assert applied['beforeLang'] == baseline['target'] and applied['afterLang'] == locale['draft']['compiledLang']
    assert applied['native'] == baseline['native'] and applied['adjudicationReceipts'] == audit['adjudication']['receipts']
    assert applied['findingsDecided'] == audit['pendingFindings'] == audit['adjudication']['findingsDecided']
    for key in ('source', 'configuration', 'specialSceneDecisions', 'rebuildVerification', 'sourceWriteReceipt'):
        pin(**applied[key])
    for ref in applied['native'].values():
        pin(**ref)
    base_folder = Path(baseline_ref['path']).parent

    def baseline_output(name):
        record = baseline['outputs'][name]
        data = pin(base_folder / name, record['sha256'])
        assert len(data) == record['bytes']
        return data

    original = [load(line) for line in baseline_output('paired-corpus.jsonl').splitlines()]
    parsed = parse_lang(pin(**applied['afterLang']))
    assert len(parsed) == locale['draft']['completedDispositions'] == 23475
    after = []
    for old in original:
        i = old['ordinal']
        if i is None:
            after.append(old.copy())
        else:
            row = parsed[i]
            assert (row['key'], row['ordinal']) == (old['key'], i)
            after.append(dict(old, target=row['value'], targetUtf16Sha256=fingerprint(row['value'])))
    order = [r['id'] for r in after]
    assert len(order) == audit['records'] == 23479 and ids_hash(order) == baseline['canonicalIdsSha256']
    current = {row['id']: row for row in after}
    before = {row['id']: row for row in original}
    changed = set(applied['changedLang'])
    group_by_id = {r['id']: parent(r.get('key'), r['id']) for r in after}
    groups = defaultdict(list)
    for identity in order:
        groups[group_by_id[identity]].append(identity)

    related, selectors = set(), []
    for ref in applied['adjudicationReceipts']:
        receipt = load(pin(**ref))
        assert receipt['baseline'] == baseline_ref
        for decision in receipt['decisions']:
            identity = decision['id']
            links = decision['dependencies']['relatedIds']
            if identity in changed and links:
                related.update(links)
                selectors.append({'id': identity, 'sourceIds': [identity, *links],
                                  'reason': decision['dependencies']['context']})
    prereview_ids = set()
    if 'prereviewDecisions' in applied:
        prereview = load(pin(**applied['prereviewDecisions']))
        assert prereview['beforeLang'] == load(pin(**applied['previousApplication']))['afterLang']
        assert [r['id'] for r in prereview['changes']] == applied['prereviewChangedLang']
        for item in prereview['changes']:
            identity = item['id']
            assert current[identity]['target'] == item['target']
            assert current[identity]['sourceUtf16Sha256'] == item['sourceUtf16Sha256']
            prereview_ids.add(identity)
            related.update(item['dependencyIds'])
            selectors.append({'id': 'pre-review/' + identity,
                              'sourceIds': [identity, *item['dependencyIds']], 'reason': item['reason']})
    selected_groups = {group_by_id[i] for i in changed | prereview_ids}
    context = related | {i for group in selected_groups for i in groups[group]}
    glossary_raw = baseline_output('glossary-cs.json')
    glossary = load(glossary_raw)
    glossary_ref, = [r for r in baseline['frozenInputs'] if r['path'].endswith('/frostpunk/glossary.json')]
    terms = load(pin(**glossary_ref))
    assert [r['id'] for r in terms] == list(glossary) and len(terms) == 328
    term_candidates = list(affected_terms(terms, glossary, before, current, changed))
    excluded = [dict(id=term['id'], triggerIds=term['triggerIds'], reason=CONTEXTUAL_TERM_MATCHES[term['id']])
                for term in term_candidates if term['id'] in CONTEXTUAL_TERM_MATCHES]
    assert {term['id'] for term in excluded} == set(CONTEXTUAL_TERM_MATCHES)
    assert all(set(term['triggerIds']) <= context for term in excluded)
    term_selectors = [term for term in term_candidates if term['id'] not in CONTEXTUAL_TERM_MATCHES]
    runtime_cases = load(pin(**baseline['specialScenes']))['cases']
    runtime = {i for case in runtime_cases if case['id'] in applied['specialSceneChanges'] for i in case['sourceIds']}
    regression = load(baseline_output('mandatory-regressions.json'))
    mandatory = regression['ids']
    assert ids_hash(mandatory) == regression['idsSha256'] and len(mandatory) == audit['regressionUnits']
    assert set(mandatory) == set().union(*map(set, regression['components'].values()))
    runtime.update(regression['components']['confirmed-native-display'])
    files = {
        baseline['specialScenes']['path']: 'Shared scene and runtime contracts, including asset evidence.',
        baseline['inventory']['path']: 'Exact source identity, physical order and occurrence classes.',
        baseline['protection']['path']: 'Immutable values and format-control identities.',
        'localization/source/cinematic-structure.json': 'Serialized cinematic play order and conditional sequences.',
        'localization/source/credits-contract.json': 'Editable headings and original protected framing.',
        'localization/source/consumer-coverage.json': 'Known consumer coverage and open traces.',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json': 'Confirmed native display roles.',
        'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json': 'Source speaker selection evidence.',
        'localization/glossary/readiness/2026-10-29/source-roster-selection-20261031.json': 'Source voice and scenario context.',
        applied['specialSceneDecisions']['path']: 'Czech wording and adaptation bindings.',
        AUDIT_MANUAL: 'Universal audit workflow and independent acceptance requirements.',
        Path(__file__): 'Exact closure-generation recipe.',
        'tools/ru_editorial_review_sets.py': 'Shared deterministic set comparison and delta algorithm.',
    }
    plan = {
        'schemaVersion': 1, 'cycle': 1,
        'selectedParents': {name: ids for name, ids in groups.items() if name in selected_groups},
        'contextIds': [i for i in order if i in context], 'runtimeIds': [i for i in order if i in runtime],
        'standaloneReasons': {i: 'Complete source-parent membership is recorded in selectedParents.' for i in changed},
        'cycleCorrectedIds': applied['changedLang'], 'selectors': selectors + term_selectors,
        'contextualGlossaryMatches': excluded,
        'contextFiles': [dict(reference(path), reason=reason) for path, reason in files.items()],
    }
    closure = build_closure(original, after, plan, mandatory)
    assert closure['changedIds'] == applied['changedLang'] and set(mandatory) <= set(closure['closureIds'])
    review = [dict(current[i], baselineTarget=before[i]['target'],
                   baselineTargetUtf16Sha256=before[i]['targetUtf16Sha256']) if i in changed
              else current[i] for i in closure['closureIds']]
    build = load(pin(**applied['buildVerification']))
    credit_derivation, = [r['derived'] for r in build['batches'] if 'headingsPath' in r['derived']]
    credit_contract = load(pin(DEFAULT_CONTRACT, credit_derivation['contractSha256']))
    credit_headings = load(pin(credit_derivation['headingsPath'], credit_derivation['headingsSha256']))
    credit_rows, tracks = structured_text_evidence(current, before, credit_contract, credit_headings)
    assert len(credit_rows) == locale['draft']['completeCreditSpans']
    assert sum(len(t['cues']) for t in tracks) == locale['draft']['timedSubtitleCues'] == 59
    payloads = {
        'closure-plan.json': encode(plan), 'closure.json': encode(closure), 'review-rows.jsonl': json_lines(review),
        'glossary-cs.json': glossary_raw, 'mandatory-regressions.json': baseline_output('mandatory-regressions.json'),
        'editable-credit-headings.jsonl': json_lines(credit_rows), 'timed-subtitle-cues.json': encode(tracks),
        'changed-ids.txt': ('\n'.join(closure['changedIds']) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
    }
    for key in ('changed', 'closure'):
        assert sha(payloads[key + '-ids.txt']) == closure[key + 'IdsSha256']
    review_groups = defaultdict(list)
    dedicated = set()
    for row in review:
        identity = row['id']
        grouped_id = identity if row['ordinal'] in TRACKS else group_by_id[identity]
        review_groups[grouped_id].append(row)
        if row['ordinal'] in TRACKS or row['ordinal'] is None or row.get('key') == 'CREDITS':
            dedicated.add(grouped_id)
    packets = []
    mandatory_set = set(mandatory)
    for identifier, page in enumerate(pack(review_groups, dedicated), 1):
        name = f'packet-{identifier:03}.jsonl'
        payloads[name] = json_lines(page)
        ids = [row['id'] for row in page]
        packets.append({'id': identifier, 'path': name, 'sha256': sha(payloads[name]),
                        'ids': ids, 'mandatoryIds': [i for i in ids if i in mandatory_set]})
    seen = [i for packet in packets for i in packet['ids']]
    assert len(seen) == len(set(seen)) == len(review) and set(seen) == set(closure['closureIds'])
    payloads['packet-index.json'] = encode(packets)
    manifest = {
        'schemaVersion': 1, 'locale': 'cs', 'cycle': 1, 'headAtPreparation': head,
        'checkpointAtPreparation': dict(reference(CHECKPOINT), commit=head),
        'baseline': baseline_ref, 'application': application_ref, 'target': applied['afterLang'],
        'currentGlossaryFingerprint': locale['glossary']['localeSha256'],
        'imageTextScope': baseline['imageTextScope'], 'closureUnits': len(review), 'changedUnits': len(changed),
        'mandatoryRegressionUnits': len(mandatory), 'affectedGlossaryConcepts': len(term_selectors),
        'closureIdsSha256': closure['closureIdsSha256'], 'packets': len(packets),
        'structuredText': {'creditHeadingSpans': len(credit_rows), 'timedSubtitleCues': 59},
        'inputs': [dict(reference(p), bytes=len(data)) for p, data in sorted(frozen.items()) if p != CHECKPOINT],
        'outputs': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in payloads.items()},
        'status': 'Corrected target and independent review inputs frozen. Editorial acceptance and runtime pending.',
    }
    output.mkdir()
    write_rebind_outputs({output / name: data for name, data in payloads.items()}, frozen,
                         output / 'manifest.json', encode(manifest))
    print(len(review), 'closure units;', len(mandatory), 'mandatory regressions;', len(packets), 'packets')


if __name__ == '__main__':
    main()
