#!/usr/bin/env python3
"""Freeze the first Hindi editorial closure and its review inputs."""

import argparse
from collections import defaultdict
from itertools import groupby
import json
from pathlib import Path
import re
import unicodedata

from build_es419_draft import encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_subtitles import TRACKS, cues, frame
from prepare_es419_editorial_closure import has_term, source_parent, words
from prepare_es419_review_bundle import json_lines
from prepare_th_editorial_closure import english_variants
from record_hi_semantic_adjudication import read_decisions, review_inputs, utf16_hash
from ru_editorial_review_sets import build_closure
from verify_hi_special_preparation import CHECKPOINT, ROOT


CONTEXT_ONLY = {
    'frostpunk-children': {5807: 'The affected children are a particular family, not a population-class change.'},
    'frostpunk-coal': {22325: 'Coal identifies the scope of an extraction-rate label; the resource name is unchanged.'},
    'frostpunk-cold': {18782: 'The narrator describes cold water rather than an interface temperature level.'},
    'frostpunk-engineers': {3107: 'The changed action names the Engineers targeted by this militia rule.'},
    'frostpunk-factory': {3693: 'A factory fault refers to manufacture rather than the named building.'},
}
ORDER_CONTEXT = re.compile(
    r'\b(?:faith and order|order and (?:faith|discipline)|maintain order|restore order|'
    r'law and order|only order|the order|will order be)\b', re.IGNORECASE
)
OTHER_HOUSES = re.compile(r'\b(?:care house|public house|bath house|house of \w+)\b', re.IGNORECASE)


def parent(row):
    key = row['key']
    if key is None:
        return row['id']
    if key.startswith('Oneliners/') and key.count('/') == 3:
        return key.rsplit('/', 1)[0]
    return source_parent(key)


def hindi_words(value):
    # Keep matras, halant and other marks attached to their lexical strings.
    value = unicodedata.normalize('NFC', value.casefold())
    is_word = lambda char: unicodedata.category(char)[0] in 'LMN' or char in '\u200c\u200d'
    return tuple(''.join(chars) for keep, chars in groupby(value, is_word) if keep)


def hindi_forms(label):
    forms = set()
    for spelling in label.split(' / '):
        form = hindi_words(spelling)
        if not form:
            continue
        forms.add(form)
        # Name compounds can inflect at a constituent immediately before a
        # postposition. Include direct, oblique and plural spellings for lookup.
        for index, word in enumerate(form):
            alternatives = {word + ending for ending in ('ों', 'ें')}
            if word.endswith('ा'):
                alternatives.update(word[:-1] + ending for ending in ('े', 'ों'))
            elif word.endswith('ी'):
                alternatives.update(word[:-1] + ending for ending in ('ियाँ', 'ियों'))
            forms.update(form[:index] + (alternative,) + form[index + 1:] for alternative in alternatives)
    return forms


def glossary_selectors(terms, glossary, before, after, changed):
    fields = {}
    lookup = defaultdict(set)
    for identity, row in after.items():
        groups = (words(row['source']), words((row['key'] or '').rsplit('/', 1)[-1]),
                  hindi_words(before[identity]['target']), hindi_words(row['target']))
        fields[identity] = groups
        for token in set().union(*groups):
            lookup[token].add(identity)

    for term in terms:
        concept = term['id']
        english = english_variants(term)
        hindi = hindi_forms(glossary[concept]['term'])
        if not english or not hindi:
            continue
        collocations = {form for form in hindi if len(form) > 1}
        candidates = set().union(*(lookup[form[0]] for form in english | hindi))
        members, triggers = set(), set()
        for identity in candidates:
            source, leaf, old, new = fields[identity]
            row = after[identity]
            source_match = has_term(source, english) or (len(source) <= 5 and has_term(leaf, english))
            if concept == 'frostpunk-order':
                source_match = source in english or bool(ORDER_CONTEXT.search(row['source']))
            elif concept == 'frostpunk-house':
                source_match = has_term(words(OTHER_HOUSES.sub('', row['source'])), english) or leaf in english
            old_match, new_match = has_term(old, hindi), has_term(new, hindi)
            if identity in changed and (source in english or (source_match and old_match != new_match)):
                if row['ordinal'] not in CONTEXT_ONLY.get(concept, {}):
                    triggers.add(identity)
            if source_match or has_term(old, collocations) or has_term(new, collocations):
                members.add(identity)
        if triggers:
            yield {
                'id': concept,
                'reason': 'An exact display or its use of the reviewed Hindi glossary term changed.',
                'sourceForms': sorted(english),
                'targetForms': sorted(hindi),
                'triggers': [identity for identity in after if identity in triggers],
                'sourceIds': [identity for identity in after if identity in members or identity in triggers],
            }


def subtitle_evidence(before, after):
    tracks = []
    for ordinal, (name, count) in TRACKS.items():
        identity = f'english.lang:{ordinal}'
        row = after[identity]
        framing = frame(row['source'])
        assert framing == frame(row['target']) == frame(before[identity]['target'])
        source, target = cues(row['source']), cues(row['target'])
        assert len(source) == len(target) == count
        entries = []
        for old, new in zip(source, target, strict=True):
            index = old['index']
            assert index == new['index']
            entries.append({
                'index': index, 'timing': framing[index - 1].strip().splitlines()[-1].strip(),
                'source': old['text'], 'target': new['text'],
            })
        tracks.append({'id': identity, 'name': name, 'cues': entries})
    return tracks


def prepare(output):
    lane = load(CHECKPOINT.read_bytes())['locales']['hi']
    application = lane['editorial']['correctionApplication']
    inputs = {}

    def read(path, expected=None):
        raw = (ROOT / path).read_bytes()
        digest = sha(raw)
        assert expected is None or expected == digest, path
        assert inputs.setdefault(str(path), digest) == digest, path
        return raw

    def pin(ref):
        return read(ref['path'], ref['sha256'])

    binding, before, proposals = review_inputs()
    assert binding['baseline'] == lane['editorial']['preflight']
    manifest = load(pin(binding['baseline']))
    for path, digest in manifest['inputs'].items():
        read(path, digest)
    verification = load(pin(application['verification']))
    assert pin(application['rebuildVerification']) == encode(verification)
    assert verification['auditBinding'] == binding
    assert verification['baselineLANG'] == manifest['compiledLANG']
    assert verification['nativeVerification'] == manifest['nativeVerification']
    assert verification['correctedLangSha256'] == application['correctedLANG']['sha256']
    for ref in (*verification['authoringReceipts'], application['builder'], binding['coverage'],
                application['latestReceipt'], manifest['nativeVerification']):
        pin(ref)
    decisions, paths = read_decisions(binding, before, proposals)
    assert decisions.keys() == proposals.keys()
    assert [str(path.relative_to(ROOT)) for path in paths] == [
        ref['path'] for ref in verification['authoringReceipts']
    ]
    compiled = parse_lang(pin(application['correctedLANG']))
    assert len(compiled) == manifest['LANGUnits']
    after = {}
    for identity, row in before.items():
        ordinal = row['ordinal']
        if ordinal is None:
            after[identity] = row
        else:
            actual = compiled[ordinal]
            assert (actual['ordinal'], actual['key']) == (ordinal, row['key'])
            value = actual['value']
            assert value == (decisions[identity]['target'] if identity in decisions else row['target'])
            after[identity] = dict(row, target=value, targetUtf16Sha256=utf16_hash(value))

    changed = set(verification['changedIds'])
    references = {other for identity in changed for other in decisions[identity]['relatedIds']}
    groups = defaultdict(list)
    for identity, row in after.items():
        groups[parent(row)].append(identity)
    selected = {parent(after[identity]) for identity in changed}
    context = references | set().union(*(groups[group] for group in selected))
    selectors = [
        {'id': identity, 'reason': decisions[identity]['reason'],
         'sourceIds': [identity, *decisions[identity]['relatedIds']]}
        for identity in after if identity in changed and decisions[identity]['relatedIds']
    ]

    def baseline_artifact(name):
        path = Path(binding['baseline']['path']).with_name(name)
        return read(path, manifest['outputs'][name])

    glossary_raw = baseline_artifact('glossary-hi.json')
    glossary = load(glossary_raw)
    workflow = load(pin(lane['workflowBinding']))
    glossary_binding = workflow['glossary']
    terms = load(pin(glossary_binding['canonicalSource']))
    assert list(glossary) == [row['id'] for row in terms]
    compact_glossary = json.dumps(glossary, separators=(',', ':'), ensure_ascii=False).encode()
    assert sha(compact_glossary) == glossary_binding['translationLayerSha256']
    glossary_dependencies = list(glossary_selectors(terms, glossary, before, after, changed))
    selectors.extend(glossary_dependencies)

    regression_raw = baseline_artifact('mandatory-regressions.json')
    regressions = load(regression_raw)
    required = set().union(*map(set, regressions['components'].values()))
    assert regressions['ids'] == [identity for identity in after if identity in required]
    assert len(required) == manifest['mandatoryRegressionUnits']
    runtime = set(regressions['components']['confirmed-native-display'])
    cinematic_path = 'localization/source/cinematic-structure.json'
    cinematic = load(read(cinematic_path, manifest['inputs'][cinematic_path]))
    registry_ref = verification['sharedSpecialScenes']
    registry = load(pin(registry_ref))
    special = {}
    context_files = {}

    def add_context(path, digest, reason):
        read(path, digest)
        context_file = context_files.setdefault(path, {'path': path, 'sha256': digest, 'reasons': []})
        assert context_file['sha256'] == digest
        if reason not in context_file['reasons']:
            context_file['reasons'].append(reason)

    for case in registry['cases']:
        case_id = case['id']
        affected = [identity for identity in case['sourceIds'] if identity in changed]
        if not affected:
            continue
        assert affected == verification['affectedSpecialCases'][case_id]['changedIds']
        runtime.update(affected)
        special[case_id] = affected
        if case_id == 'FP-DYNAMIC':
            for key in ('dateMonthDependencyGroup', 'cityRenameDependencyGroup', 'prototypeIntroDependencyGroup'):
                members = case[key]['sourceIds']
                if changed.intersection(members):
                    runtime.update(members)
        elif case_id == 'FP-CINEMATIC':
            for basket in cinematic['baskets']:
                for entry in basket['entries']:
                    members = [line['sourceId'] for part in entry['parts'] for line in part['lines']]
                    if changed.intersection(members):
                        runtime.update(members)
        elif case_id != 'FP-COND':
            runtime.update(case['sourceIds'])
        for dep in case['nonTextDependencies']:
            add_context(dep['resource'], dep['decodedSha256'], dep['locator'])

    assert special.keys() == verification['affectedSpecialCases'].keys()
    for ref, reason in (
        (registry_ref, 'Shared special-scene membership and preserved source dependencies.'),
        ({'path': cinematic_path, 'sha256': inputs[cinematic_path]}, 'Serialized cinematic order and branch groupings.'),
        (lane['probe']['feasibility'], 'Isolated Hindi renderer checks and scope limits.'),
        (lane['specialScenePreparation']['ordinaryEntry'], 'Hindi special-scene wording and recorded boundaries.'),
        (manifest['nativeVerification'], 'Resolved native text slots and separate static verification.'),
    ):
        add_context(ref['path'], ref['sha256'], reason)

    plan = {
        'schemaVersion': 1,
        'cycle': 1,
        'contextIds': [identity for identity in after if identity in context],
        'selectedParents': {key: groups[key] for key in groups if key in selected},
        'standaloneReasons': {
            identity: 'Complete source-parent membership is recorded in selectedParents.'
            for identity in after if identity in changed
        },
        'selectors': selectors,
        'contextOnlyGlossaryHits': CONTEXT_ONLY,
        'runtimeIds': [identity for identity in after if identity in runtime],
        'specialSceneChanges': special,
        'contextFiles': [
            {'path': item['path'], 'sha256': item['sha256'], 'reason': ' '.join(item['reasons'])}
            for item in context_files.values()
        ],
    }
    closure = build_closure(list(before.values()), list(after.values()), plan, regressions['ids'])
    assert closure['changedIds'] == verification['changedIds']
    assert closure['changedIdsSha256'] == verification['orderedChangedIdsSha256']
    review = [
        dict(after[identity], baselineTarget=before[identity]['target'],
             baselineTargetUtf16Sha256=before[identity]['targetUtf16Sha256'])
        for identity in closure['closureIds']
    ]
    tracks = subtitle_evidence(before, after)
    assert sum(len(track['cues']) for track in tracks) == manifest['timedSubtitleCues']
    payloads = {
        'closure-plan.json': encode(plan),
        'closure.json': encode(closure),
        'review-rows.jsonl': json_lines(review),
        'glossary-hi.json': glossary_raw,
        'mandatory-regressions.json': regression_raw,
        'timed-subtitle-cues.json': encode(tracks),
    }
    for stem in ('changed', 'closure'):
        ids = closure[stem + 'Ids']
        raw = ('\n'.join(ids) + '\n').encode()
        assert sha(raw) == closure[stem + 'IdsSha256']
        payloads[stem + '-ids.txt'] = raw
    for tool in (Path(__file__).name, 'ru_editorial_review_sets.py', 'record_hi_semantic_adjudication.py',
                 'prepare_es419_editorial_closure.py', 'prepare_es419_review_bundle.py',
                 'prepare_th_editorial_closure.py'):
        read(f'tools/{tool}')
    report = {
        'schemaVersion': 1,
        'locale': 'hi',
        'cycle': 1,
        'auditBinding': binding,
        'correctedLANG': application['correctedLANG'],
        'nativeVerification': manifest['nativeVerification'],
        'imageTextPlans': manifest['imageTextPlans'],
        'glossaryLayerSha256': glossary_binding['translationLayerSha256'],
        'affectedGlossaryConcepts': len(glossary_dependencies),
        'closureUnits': len(review),
        'changedUnits': len(changed),
        'mandatoryRegressionUnits': len(required),
        'closureIdsSha256': closure['closureIdsSha256'],
        'changedIdsSha256': closure['changedIdsSha256'],
        'inputs': dict(sorted(inputs.items())),
        'outputs': {name: sha(raw) for name, raw in payloads.items()},
    }
    output.mkdir()
    for name, raw in payloads.items():
        with (output / name).open('xb') as file:
            file.write(raw)
    with (output / 'manifest.json').open('xb') as file:
        file.write(encode(report))
    return report


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi closure generator with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist.')
    report = prepare(output)
    print(json.dumps({key: value for key, value in report.items() if key not in {'inputs', 'outputs'}},
                     indent=2))


if __name__ == '__main__':
    main()
