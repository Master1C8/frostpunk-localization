#!/usr/bin/env python3
"""Freeze the Persian correction closure and the source-bound review packets."""
import argparse
from collections import defaultdict
from itertools import product
import json
from pathlib import Path
import re

from build_fa_corrected import ROOT, encode, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import contract_lines, validate_credits
from frostpunk_subtitles import TRACKS
from prepare_ar_editorial_closure import structured_text_evidence
from prepare_cs_semantic_baseline import fingerprint, pack
from prepare_es419_editorial_closure import has_term, spellings, words
from prepare_es419_review_bundle import json_lines
from prepare_th_editorial_closure import english_variants
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import build_closure, ids_hash
from validate_source import conditional_signature


CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
BRANCH = re.compile(
    r'\|#if ([^|]+)\|((?:(?!\|#(?:else|endif)\|).)*?)'
    r'(?:\|#else\|((?:(?!\|#endif\|).)*?))?\|#endif\|', re.DOTALL
)
CONTEXT_ONLY_TRIGGERS = {
    'frostpunk-workers': {2644: 'Accident victims keep their worker identity. The correction changes their treatment.'},
    'frostpunk-children': {7966: 'The title is a play on the mine. It does not change the children population class.'},
    'frostpunk-on-the-edge': {16578: 'This is the physical edge of an ice crevice.'},
    'frostpunk-starving': {
        5446: 'The descriptive state of the runaway girl keeps its local scene context.',
        9552: 'The lord’s condition motivates a plea for food within this exchange.',
    },
    'frostpunk-sick': {10281: 'The scouts describe people who look sick, outside the named health status.'},
    'frostpunk-automaton': {
        5286: 'Test-subject identity comes from this specific experiment.',
        5293: 'Test-subject identity comes from this specific experiment.',
    },
    'frostpunk-cold': {2304: 'This is cold sensation in a line about gin.'},
    'frostpunk-very-cold': {4124: 'The narrator describes the unpowered Generator, outside the heat-level UI.'},
    'frostpunk-freezing': {19082: 'The narrator reports several days of freezing weather.'},
}
FEATURE_SELECTORS = (
    {
        'id': 'transport-and-trade-depots',
        'reason': 'The local shipment facility and the buildable Trade Depot have separate bindings.',
        'sourceRegex': [r'\b(?:trade|trading|transport)[ -]+depots?\b',
                        r'\bsafe[ -]+route\b.{0,60}\b(?:upgrade|depot)\b'],
        'sourceIds': ['english.lang:13985', 'english.lang:13986', 'english.lang:13992',
                      'english.lang:13993', 'english.lang:13999', 'english.lang:14000'],
    },
    {
        'id': 'expedition-and-evacuation-controls',
        'reason': 'Generic dispatch controls, scouting-specific exceptions and passenger transports share the panels.',
        'sourceRegex': [r'\bexpeditions?\b.{0,30}\b(?:dispatch|send|returns?|cancel|cost|details|size|type)\b',
                        r'\b(?:dispatch|send|returns?|cancel|cost|details|size|type)\b.{0,35}\bexpeditions?\b',
                        r'\b(?:evacuation|resource) transports?\b', r'\bsend a new transport\b'],
        'sourceIds': ['english.lang:15779', 'english.lang:18416', 'english.lang:18417',
                      'english.lang:21645', 'english.lang:21647', 'english.lang:22834',
                      'english.lang:23322', 'english.lang:23329'],
    },
    {
        'id': 'economy-inflow',
        'reason': 'Resource gains and the gain sort use the same inflow measure alongside outflow and balance.',
        'sourceRegex': [r'\b(?:coal|steel|wood|raw food|food rations?|daily|sort by) gain\b',
                        r'\{resource\} gain\b', r'\bgain:\s*\{resource\}'],
    },
)


def glossary_selectors(terms, glossary, before, after, changed):
    # A lexical hit activates a concept only when a changed name or use warrants it.
    # Persian ezafe marks and the half-space are handled by the shared tokenizer.
    fields = {}
    index = defaultdict(set)
    for old, new in zip(before, after):
        identity = new['id']
        fields[identity] = (words(new['source']), words(new['key'] or ''),
                            words(old['target']), words(new['target']))
        for token in set().union(*fields[identity]):
            index[token].add(identity)

    def candidates(forms):
        return set().union(*(index[form[0]] for form in forms))

    for term in terms:
        identity = term['id']
        english = english_variants(term)
        persian = spellings(glossary[identity]['term'])
        if not english or not persian:
            continue
        collocations = {form for form in persian if len(form) > 1}
        triggers = set()
        members = set()
        hits = candidates(english | persian)
        for row_id in hits:
            source, key, old, new = fields[row_id]
            source_match = has_term(source, english) or (len(source) <= 5 and has_term(key, english))
            old_match, new_match = (has_term(value, persian) for value in (old, new))
            if row_id in changed and (source in english or (source_match and old_match != new_match)):
                if int(row_id.split(':')[1]) not in CONTEXT_ONLY_TRIGGERS.get(identity, {}):
                    triggers.add(row_id)
            # One-word names can be common nouns. A source/key match binds their
            # referent. Longer collocations are also reviewed from target-only hits.
            if source_match or has_term(old, collocations) or has_term(new, collocations):
                members.add(row_id)
        if triggers:
            yield {
                'id': identity, 'reason': 'A named display or its use of the Persian glossary changed.',
                'triggers': sorted(triggers), 'sourceForms': sorted(english), 'targetForms': sorted(persian),
                'sourceIds': sorted(members | triggers),
            }


def detached_branches(row):
    source, target = row['source'], row['target']
    tokens, _, issues = conditional_signature(source)
    assert tokens and not issues, row['id']
    names = tuple(dict.fromkeys(m[1] for m in BRANCH.finditer(source)))
    assert names
    rendered = []
    for choices in product((False, True), repeat=len(names)):
        predicates = dict(zip(names, choices))

        def substitute(value):
            text, count = BRANCH.subn(lambda m: (m[2] if predicates[m[1]] else m[3]) or '', value)
            assert count == tokens.count('|#endif|'), row['id']
            return text

        rendered.append({'predicates': predicates, 'source': substitute(source), 'target': substitute(target)})
    return {'id': row['id'], 'variants': rendered}


def credit_headings(source, target, contract):
    validate_credits(source, target, contract)
    lines, groups = contract_lines(source, contract)
    headings = {}
    target_lines = target.splitlines(keepends=True)
    for line_number, spans in groups.items():
        cursor, pattern = 0, []
        line = lines[line_number]
        for span in spans:
            pattern.extend([re.escape(line[cursor:span['start']]), r'([^<>|{}\r\n]+?)'])
            cursor = span['end']
        pattern.append(re.escape(line[cursor:]))
        values = re.fullmatch(''.join(pattern), target_lines[line_number]).groups()
        for span, value in zip(spans, values):
            assert headings.setdefault(span['source'], value) == value
    return {'headingsBySource': headings}


def prepare(output):
    checkpoint = json.loads(CHECKPOINT.read_bytes())
    fa = checkpoint['locales']['fa']
    editorial = fa['editorial']
    application = editorial['correctionApplication']
    inputs = {}

    def read(path, digest=None):
        path = Path(path)
        raw = path.read_bytes()
        assert digest is None or sha(raw) == digest, path
        assert inputs.setdefault(str(path), sha(raw)) == sha(raw), path
        return raw

    def pinned(ref):
        return read(ref['path'], ref['sha256'])

    baseline_ref = editorial['preflight']
    baseline = json.loads(pinned(baseline_ref))
    for path, digest in baseline['inputs'].items():
        read(path, digest)
    corrected_ref = application['correctedLang']
    draft = parse_lang(pinned(corrected_ref))
    verification = json.loads(pinned(application['verification']))
    assert verification['compiledLangSha256'] == corrected_ref['sha256']
    assert pinned(application['rebuildVerification']) == encode(verification)
    assert application['baselineLang'] == baseline['compiledLang']
    assert application['nativeText'] == baseline['nativeVerification']
    pinned(application['builder'])
    assert application['authoring']['sha256'] == verification['authoredCorrectionsSha256']
    authored = json.loads(pinned(application['authoring']))
    cycle = authored.get('cycle', 1)
    if cycle > 1:
        prior_authoring = json.loads(pinned(authored['previousAuthoring']))
        assert prior_authoring.get('cycle', 1) + 1 == cycle
        assert authored['receipts'] == prior_authoring['receipts']

    def baseline_output(name):
        return read(Path(baseline_ref['path']).parent / name, baseline['outputs'][name])

    before = [json.loads(line) for line in baseline_output('paired-corpus.jsonl').splitlines()]
    after = []
    for old in before:
        ordinal = old['ordinal']
        if ordinal is None:
            after.append(old.copy())
            continue
        row = draft[ordinal]
        assert (row['ordinal'], row['key']) == (ordinal, old['key'])
        after.append(dict(old, target=row['value'], targetUtf16Sha256=fingerprint(row['value'])))
    assert len(draft) == 23475 and len(after) == baseline['sourceUnits'] == 23479
    order = [r['id'] for r in after]
    old_rows, new_rows = ({r['id']: r for r in rows} for rows in (before, after))
    changed = set(verification['changedIds'])
    cycle_changes = changed
    previous_cycle = None
    review_dependencies = set()
    prior_review_context = []
    adjudication_ref = authored.get('independentAdjudication')
    if adjudication_ref:
        adjudication = json.loads(pinned(adjudication_ref))
        previous_lang = parse_lang(pinned(adjudication['previousTarget']))
        assert len(previous_lang) == len(draft)
        previous_cycle = [dict(row, target=previous_lang[row['ordinal']]['value'])
                          if row['ordinal'] is not None else row for row in before]
        cycle_changes = {row['id'] for old, row in zip(previous_cycle, after) if old['target'] != row['target']}
        details = {row['id']: row for row in adjudication['corrections']}
        assert cycle_changes == details.keys()
        for old, new in zip(previous_cycle, after):
            identity = new['id']
            if identity in details:
                assert details[identity]['previousTargetUtf16Sha256'] == fingerprint(old['target'])
                assert details[identity]['correctedTargetUtf16Sha256'] == new['targetUtf16Sha256']
        review_dependencies.update(
            f'english.lang:{i}' for i in adjudication['namedStrikeRiskBinding']['namedUi'])
        if 'previousAdjudication' in adjudication:
            pinned(adjudication['previousAdjudication'])
            prior_ref = adjudication['previousClosure']
            prior_scope = json.loads(pinned(prior_ref))
            prior_ids_path = Path(prior_ref['path']).with_name('closure-ids.txt')
            prior_review_context = read(prior_ids_path, prior_scope['outputs']['closure-ids.txt']).decode().splitlines()
            prior_pass = json.loads(pinned(adjudication['previousVerification']))
            assert prior_pass['complete'] and prior_pass['closure'] == prior_ref
            assert prior_pass['reviewedIdsSha256'] == ids_hash(prior_review_context)
        receipts = {}
        for decision in [*adjudication['findings'], *adjudication['unresolved']]:
            if decision['decision'] == 'withdrawn':
                continue
            evidence = decision['receipt']
            if evidence['path'] not in receipts:
                receipts[evidence['path']] = json.loads(pinned(evidence))
            document = receipts[evidence['path']]
            if 'findingIndex' in decision:
                item = document['findings'][decision['findingIndex']]
            else:
                item = document['unresolved'][decision['unresolvedIndex']]
            assert item['id'] == decision['id']
            review_dependencies.add(decision['id'])
            review_dependencies.update(dep for dep in item.get('dependencies', ()) if dep in new_rows)

    groups = defaultdict(list)
    for row in after:
        groups[parent(row['key'], row['id'])].append(row['id'])
    selected_parents = {parent(new_rows[i]['key'], i) for i in changed | cycle_changes}
    context = set().union(*(groups[p] for p in selected_parents))
    selectors = []
    for ref in authored['receipts']:
        receipt = json.loads(pinned(ref))
        assert receipt['baseline'] == baseline_ref and receipt['model'] == baseline['model']
        for decision in receipt['decisions']:
            identity = decision['id']
            if identity in changed and decision['relatedIds']:
                selectors.append({'id': identity, 'sourceIds': [identity, *decision['relatedIds']],
                                  'reason': decision['reason']})
    for followup in authored['followups']:
        identity = followup['id']
        selectors.append({'id': f'followup:{identity}', 'sourceIds': [identity, *followup['relatedIds']],
                          'reason': followup['reason']})

    workflow = json.loads(pinned(fa['workflowBinding']))
    registry = json.loads(read('localization/source/special-scenes.json',
                               baseline['inputs']['localization/source/special-scenes.json']))
    glossary_raw = baseline_output('glossary-fa.json')
    glossary = json.loads(glossary_raw)
    terms = json.loads(pinned(workflow['glossary']['canonicalSource']))
    assert list(glossary) == [r['id'] for r in terms] and len(glossary) == 328
    terms_affected = list(glossary_selectors(terms, glossary, before, after, changed))
    if previous_cycle is not None:
        by_concept = {term['id']: term for term in terms_affected}
        for term in glossary_selectors(terms, glossary, previous_cycle, after, cycle_changes):
            current = by_concept.setdefault(term['id'], term)
            current['triggers'] = sorted(set(current['triggers']) | set(term['triggers']))
            current['sourceIds'] = sorted(set(current['sourceIds']) | set(term['sourceIds']))
        terms_affected = list(by_concept.values())
        selectors.append({
            'id': 'independent-finding-dependencies',
            'sourceIds': [i for i in order if i in review_dependencies],
            'reason': 'Exact source-unit dependencies from the adjudicated independent review.',
        })
        if prior_review_context:
            selectors.append({
                'id': 'prior-independent-review-context',
                'sourceIds': prior_review_context,
                'reason': 'Preserve already verified dependency context across this correction cycle.',
            })
    selectors.extend(terms_affected)
    selectors.extend(FEATURE_SELECTORS)
    regression_raw = baseline_output('mandatory-regressions.json')
    regression = json.loads(regression_raw)
    mandatory = regression['ids']
    required = set().union(*map(set, regression['components'].values()))
    assert mandatory == [i for i in order if i in required]
    assert len(mandatory) == baseline['mandatoryRegressionUnits']

    runtime = set(regression['components']['confirmed-native-display'])
    scene_context = {}
    cinematic_path = 'localization/source/cinematic-structure.json'
    cinematic = json.loads(read(cinematic_path, baseline['inputs'][cinematic_path]))
    for case in registry['cases']:
        identity = case['id']
        affected = changed.intersection(case['sourceIds'])
        if not affected:
            continue
        assert affected == set(verification['affectedSpecialCases'][identity]['changedIds'])
        scene_context[identity] = [i for i in case['sourceIds'] if i in affected]
        if identity == 'FP-DYNAMIC':
            for group in ('dateMonthDependencyGroup', 'cityRenameDependencyGroup', 'prototypeIntroDependencyGroup'):
                members = case[group]['sourceIds']
                if affected.intersection(members):
                    runtime.update(members)
        elif identity == 'FP-CINEMATIC':
            for basket in cinematic['baskets']:
                for entry in basket['entries']:
                    members = [line['sourceId'] for part in entry['parts'] for line in part['lines']]
                    if affected.intersection(members):
                        runtime.update(members)
        elif identity != 'FP-COND':
            runtime.update(case['sourceIds'])
        runtime.update(affected)

    context_reasons = {
        'localization/source/special-scenes.json': 'Shared special-scene membership and feature dependencies.',
        cinematic_path: 'Serialized cinematic order, sequence grouping and branch data.',
        'localization/source/consumer-coverage.json': 'Candidate serialized consumers and their coverage limits.',
        'localization/source/credits-contract.json': 'Protected credit text and editable heading spans.',
        fa['probe']['feasibility']['path']: 'Isolated Persian probe results and renderer boundaries.',
        fa['specialScenePreparation']['entryDecision']['path']: 'Persian special-scene wording and limitations.',
        fa['translation']['nativeText']['path']: 'Separate static verification of all four native labels.',
    }
    files = [{'path': path, 'sha256': sha(read(path)), 'reason': reason}
             for path, reason in context_reasons.items()]
    plan = {
        'schemaVersion': 1, 'cycle': cycle,
        'contextIds': [i for i in order if i in context],
        'selectedParents': {p: groups[p] for p in groups if p in selected_parents},
        'standaloneReasons': {i: 'See the complete source-parent membership.' for i in order if i in changed},
        'cycleCorrectedIds': [i for i in order if i in cycle_changes], 'runtimeIds': [i for i in order if i in runtime],
        'specialSceneChanges': scene_context, 'selectors': selectors, 'contextFiles': files,
        'contextOnlyGlossaryHits': {
            concept: {f'english.lang:{i}': reason for i, reason in rows.items()}
            for concept, rows in CONTEXT_ONLY_TRIGGERS.items()
        },
    }
    closure = build_closure(before, after, plan, mandatory)
    assert closure['changedIds'] == verification['changedIds']
    assert closure['changedIdsSha256'] == application['changedIdsSha256']
    review = [dict(new_rows[i], baselineTarget=old_rows[i]['target'],
                   baselineTargetUtf16Sha256=old_rows[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    branches = [detached_branches(new_rows[i]) for i in closure['changedIds']
                if conditional_signature(new_rows[i]['source'])[0]]
    credits = json.loads(read('localization/source/credits-contract.json'))
    credit = new_rows[credits['sourceId']]
    heading_rows, subtitle_tracks = structured_text_evidence(
        new_rows, old_rows, credits, credit_headings(credit['source'], credit['target'], credits)
    )
    assert len(heading_rows) == baseline['creditHeadings']
    assert sum(len(t['cues']) for t in subtitle_tracks) == baseline['timedSubtitleCues']

    temple_id = 'english.lang:15861'
    temple = new_rows[temple_id]['target']
    temple_ids = [f'english.lang:{i}' for i in range(12910, 12916)]
    assert set(temple_ids) <= set(closure['closureIds']) and temple.count('{Level}') == 1
    payloads = {
        'closure-plan.json': encode(plan), 'closure.json': encode(closure),
        'review-rows.jsonl': json_lines(review), 'glossary-fa.json': glossary_raw,
        'mandatory-regressions.json': regression_raw,
        'editable-credit-headings.jsonl': json_lines(heading_rows),
        'timed-subtitle-cues.json': encode(subtitle_tracks),
        'detached-conditional-variants.json': encode({
            'boundary': 'Symbolic substitution only. Engine reachability, rendering and width are unverified.',
            'records': branches,
        }),
        'temple-coverage-variants.json': encode({
            'boundary': 'Candidate substitutions. Engine binding and rendering are unverified.',
            'id': temple_id,
            'variants': [{'id': i, 'target': temple.replace('{Level}', new_rows[i]['target'])} for i in temple_ids],
        }),
    }
    for stem, key in (('changed', 'changedIds'), ('closure', 'closureIds')):
        data = ('\n'.join(closure[key]) + '\n').encode()
        assert sha(data) == closure[key + 'Sha256']
        payloads[stem + '-ids.txt'] = data

    dedicated = {f'english.lang:{i}' for i in TRACKS} | {credits['sourceId'], *runtime.intersection(
        regression['components']['confirmed-native-display'])}
    grouped_review = defaultdict(list)
    for row in review:
        identity = row['id']
        group = identity if identity in dedicated else parent(row['key'], identity)
        if identity not in changed:
            row = {k: v for k, v in row.items() if not k.startswith('baselineTarget')}
        grouped_review[group].append(row)
    packets = []
    for number, rows in enumerate(pack(grouped_review, dedicated), 1):
        filename = f'packet-{number:03d}.jsonl'
        data = json_lines(rows)
        payloads[filename] = data
        packets.append({'path': filename, 'sha256': sha(data), 'ids': [r['id'] for r in rows]})
    seen = [i for packet in packets for i in packet['ids']]
    assert len(seen) == len(set(seen)) == len(review) and set(seen) == set(closure['closureIds'])
    payloads['packet-index.json'] = encode(packets)
    for path in ('tools/ru_editorial_review_sets.py', 'tools/prepare_ar_editorial_closure.py',
                 'tools/prepare_th_editorial_closure.py', 'tools/prepare_es419_editorial_closure.py',
                 'tools/read_vi_editorial_packet.py', 'tools/prepare_fa_editorial_closure.py'):
        read(path)
    manifest = {
        'schemaVersion': 1, 'siteLocale': 'fa', 'cycle': cycle,
        'baseline': baseline_ref, 'correctedLang': corrected_ref, 'nativeText': application['nativeText'],
        'currentGlossaryFingerprint': workflow['glossary']['translationLayerSha256'],
        'imageTextPlans': baseline['imageTextPlans'],
        'closureUnits': len(review), 'changedUnits': len(changed), 'mandatoryRegressionUnits': len(mandatory),
        'affectedGlossaryConcepts': len(terms_affected), 'closureIdsSha256': closure['closureIdsSha256'],
        'changedIdsSha256': closure['changedIdsSha256'], 'packets': len(packets),
        'detachedConditionalRecords': len(branches),
        'detachedConditionalVariants': sum(len(r['variants']) for r in branches),
        'inputs': dict(sorted(inputs.items())), 'outputs': {name: sha(raw) for name, raw in payloads.items()},
        'status': 'Prepared for independent review. Independent decisions and runtime acceptance are pending.',
    }
    output.mkdir()
    for path, content in payloads.items():
        with (output / path).open('xb') as file:
            file.write(content)
    with (output / 'manifest.json').open('xb') as file:
        file.write(encode(manifest))
    return manifest


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Closure verification requires enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists() or Path.cwd() != ROOT:
        parser.error('From the project root, choose a fresh output directory under dist.')
    manifest = prepare(output)
    print(json.dumps({k: v for k, v in manifest.items() if k not in {'inputs', 'outputs'}}, indent=2))
