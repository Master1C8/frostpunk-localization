#!/usr/bin/env python3
"""Freeze the Arabic dependency closure and review packets for cycle one."""
import argparse
from collections import defaultdict
from pathlib import Path
import subprocess

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import TRACKS, cues, frame
from prepare_ar_semantic_baseline import pack, fingerprint
from prepare_es419_editorial_closure import has_term, inflected, spellings, words
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
DIST = ROOT / 'dist'
SUBTITLE_IDS = {f'english.lang:{i}' for i in TRACKS}


def structured_text_evidence(current, previous, credit_contract, authored_headings):
    """Expose editable credits and timed cue text without duplicating protected context."""
    credit_id = credit_contract['sourceId']
    credit = current[credit_id]
    headings = authored_headings['headingsBySource']
    spans = credit_contract['editableSpans']
    targets = {span['id']: headings[span['source']] for span in spans}
    assert set(headings) == {span['source'] for span in spans}
    assert apply_authored_headings(credit['source'], targets, credit_contract) == credit['target']
    lines = credit['source'].splitlines()
    credit_rows = [
        dict(span, target=targets[span['id']], sourceLine=lines[span['lineOrdinal']])
        for span in spans
    ]
    tracks = []
    for ordinal, (name, count) in TRACKS.items():
        identity = f'english.lang:{ordinal}'
        row = current[identity]
        framing = frame(row['source'])
        assert framing == frame(row['target']) == frame(previous[identity]['target'])
        english, arabic, baseline = (cues(value) for value in (
            row['source'], row['target'], previous[identity]['target'],
        ))
        assert len(english) == len(arabic) == len(baseline) == count
        track = []
        for a, b, old in zip(english, arabic, baseline):
            index = a['index']
            assert index == b['index'] == old['index']
            timing = framing[index - 1].strip().splitlines()[-1].strip()
            assert ' --> ' in timing
            track.append({'index': index, 'timing': timing, 'source': a['text'], 'target': b['text'],
                          'changedSinceBaseline': b['text'] != old['text']})
        tracks.append({'id': identity, 'name': name, 'cues': track})
    return credit_rows, tracks


def arabic_forms(label):
    return {tuple(word.replace('ـ', '') for word in form) for form in spellings(label)}


def glossary_dependencies(terms, glossary, before, after, changed):
    excluded = {
        'frostpunk-workers': 'A Gathering formula uses a numeric worker field; its per-worker grammar is covered by the HUD parent.',
        'frostpunk-citizens': 'The corrected Care House notices inflect the same noun after a preposition.',
        'frostpunk-lords': 'The same chant loses its definite article under Arabic negation; exact repetitions cover both voices.',
        'frostpunk-steam-core': 'The affected reward uses the singular of the same term after reordering its quantity.',
        'frostpunk-sick': 'The compact empty-state controls use a plural form of the same concept.',
        'frostpunk-labour': 'The only trigger is ordinary work required to install Generator upgrades.',
        'frostpunk-purpose': 'The only trigger is ordinary purpose of Guard Stations, outside the Purpose mechanic.',
        'frostpunk-dreadnought': 'The change identifies the third dreadnought; the correction receipts bind that exact referent.',
        'frostpunk-hope': 'The Holiday Gimmick hopes concern ordinary hopes, not a changed Hope mechanic label.',
        'frostpunk-wood': 'The affected notice uses the same resource in a different syntactic position.',
    }
    fields = {}
    word_index = defaultdict(set)
    for row, old in zip(after, before):
        identity = row['id']
        fields[identity] = (
            words(row['source']), words(row.get('key', '')),
            words(old['target'].replace('ـ', '')), words(row['target'].replace('ـ', '')),
        )
        for token in set().union(*fields[identity]):
            word_index[token].add(identity)

    def candidates(forms):
        return set().union(*(word_index[form[0]] for form in forms))

    for term in terms:
        identity = term['id']
        if identity in excluded:
            continue
        source_forms = {v for form in spellings(term['term']) for v in inflected(form, False)}
        if identity == 'frostpunk-technology-tree':
            source_forms.add(words('Tech Tree'))
        target_forms = arabic_forms(glossary[identity]['term'])
        # Arabic conjunctions and prepositions can attach to the first word.
        target_forms |= {(prefix + form[0], *form[1:]) for prefix in ('و', 'ل', 'ب', 'ف', 'ك', 'ول', 'وب')
                         for form in target_forms if not form[0].isascii()}

        def in_source(src, key):
            return has_term(src, source_forms) or (len(src) <= 5 and has_term(key, source_forms))

        possible = candidates(source_forms)
        triggered = set()
        members = set()
        for row_id in possible:
            src, key, old, new = fields[row_id]
            source_match = in_source(src, key)
            old_match = has_term(old, target_forms)
            new_match = has_term(new, target_forms)
            if row_id in changed and (src in source_forms or (source_match and old_match != new_match)):
                triggered.add(row_id)
            if source_match:
                members.add(row_id)
        if triggered:
            yield {
                'id': identity,
                'reason': 'An affected named display or bound Arabic glossary expression changed.',
                'sourceForms': sorted(source_forms), 'targetForms': sorted(target_forms),
                'triggers': [i for i in fields if i in triggered],
                'sourceIds': [i for i in fields if i in members | triggered],
            }


def main():
    if not __debug__:
        raise RuntimeError('Closure preparation requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    assert not output.exists() and DIST in output.parents
    frozen = {}

    def pin(path, digest=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert digest is None or sha(raw) == digest, path
        return raw

    def pinned(ref):
        return pin(ref['path'], ref['sha256'])

    def ref(path):
        path = (ROOT / path).resolve()
        shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(shown), 'sha256': sha(pin(path))}

    raw_checkpoint = pin(CHECKPOINT)
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    assert raw_checkpoint == subprocess.check_output(
        ['git', 'show', f'{head}:{CHECKPOINT.relative_to(ROOT)}'], cwd=ROOT)
    ar = load(raw_checkpoint)['locales']['ar']
    audit = ar['semanticAudit']
    baseline_ref = audit['deterministicPreflight']['baseline']
    application_ref = audit['correctionApplication']['manifest']
    baseline, applied = [load(pinned(item)) for item in (baseline_ref, application_ref)]
    assert applied['baseline'] == baseline_ref and baseline['target'] == applied['beforeLang']
    assert applied['afterLang'] == ar['draft']['compiledLang'] and applied['native'] == baseline['native']
    for item in (applied['source'], applied['configuration'], applied['specialSceneDecisions'],
                 applied['buildVerification'], applied['rebuildVerification'], applied['sourceWriteReceipt'],
                 *applied['native'].values()):
        pinned(item)
    frozen_root = Path(baseline_ref['path']).parent

    def payload(name):
        raw = pin(frozen_root / name, baseline['outputs'][name]['sha256'])
        assert len(raw) == baseline['outputs'][name]['bytes']
        return raw

    before = [load(line) for line in payload('paired-corpus.jsonl').splitlines()]
    rows = parse_lang(pinned(applied['afterLang']))
    assert len(rows) == ar['draft']['langDispositions']
    after = []
    for old in before:
        i = old['ordinal']
        if i is None:
            after.append(old.copy())
        else:
            row = rows[i]
            assert row['key'] == old['key'] and row['ordinal'] == i
            after.append(dict(old, target=row['value'], targetUtf16Sha256=fingerprint(row['value'])))
    order = [row['id'] for row in after]
    assert ids_hash(order) == baseline['canonicalIdsSha256'] and len(order) == audit['coverage']['units']
    current = {row['id']: row for row in after}
    previous = {row['id']: row for row in before}
    changed = set(applied['changedLang'])
    grouped = defaultdict(list)
    for row in after:
        grouped[parent(row.get('key'), row['id'])].append(row['id'])
    context = set()
    standalone = {}
    groups_for_review = {}
    for identity in applied['changedLang']:
        row = current[identity]
        group = parent(row['key'], identity)
        members = grouped[group]
        context.update(members)
        groups_for_review[group] = members
        standalone[identity] = 'Exact source-parent membership is listed in selectedParents, with stable case dependencies.'
    selectors = []
    for item in applied['adjudicationReceipts']:
        receipt = load(pinned(item))
        assert receipt['baseline'] == baseline_ref
        for decision in receipt['decisions']:
            identity = decision['id']
            if identity in changed:
                related = decision['dependencies']['relatedIds']
                if related:
                    selectors.append({'id': identity, 'sourceIds': [identity, *related],
                                      'reason': decision['dependencies']['context']})
    glossary_raw = payload('glossary-ar.json')
    glossary = load(glossary_raw)
    source_glossary, = [item for item in baseline['frozenInputs'] if item['path'].endswith('/frostpunk/glossary.json')]
    terms = load(pinned(source_glossary))
    assert [r['id'] for r in terms] == list(glossary) and len(terms) == 328
    term_selectors = list(glossary_dependencies(terms, glossary, before, after, changed))
    regression = load(payload('mandatory-regressions.json'))
    mandatory = regression['ids']
    assert ids_hash(mandatory) == regression['idsSha256']
    assert len(mandatory) == audit['coverage']['mandatoryRegressions']
    assert set(mandatory) == set().union(*map(set, regression['components'].values()))
    registry = load(pinned(baseline['specialScenes']))['cases']
    runtime = set(regression['components']['confirmed-native-display'])
    for case in registry:
        if case['id'] in applied['specialSceneChanges']:
            runtime.update(case['sourceIds'])
    context_paths = {
        baseline['specialScenes']['path']: 'Shared scene contracts and exact membership.',
        'localization/source/cinematic-structure.json': 'Serialized cinematic and conditional sequence order.',
        'localization/source/credits-contract.json': 'Editable credit spans and protected framing.',
        'localization/source/consumer-coverage.json': 'Known consumers and unresolved runtime coverage.',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json': 'Native label display roles.',
        'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json': 'Source voice and speaker evidence.',
        'localization/glossary/readiness/2026-10-29/source-roster-selection-20261031.json': 'Source voice group selection.',
        'localization/locales/ar/probe/renderer-followup-20261120.json': 'Synthetic shaping evidence and unresolved live renderer boundaries.',
        applied['specialSceneDecisions']['path']: 'Arabic scene-level wording and adaptation bindings.',
    }
    plan = {
        'schemaVersion': 1, 'cycle': 1, 'selectedParents': groups_for_review,
        'contextIds': [i for i in order if i in context],
        'standaloneReasons': standalone, 'cycleCorrectedIds': applied['changedLang'],
        'runtimeIds': [i for i in order if i in runtime],
        'selectors': selectors + term_selectors,
        'contextFiles': [dict(ref(p), reason=reason) for p, reason in context_paths.items()],
    }
    closure = build_closure(before, after, plan, mandatory)
    assert closure['changedIds'] == applied['changedLang']
    assert set(mandatory) <= set(closure['closureIds'])
    assert changed <= set(closure['components']['context']['ids'])
    review = [dict(current[i], baselineTarget=previous[i]['target'],
                   baselineTargetUtf16Sha256=previous[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    build = load(pinned(applied['buildVerification']))
    credit_owner, = [r['derived'] for r in build['batches'] if 'headingsPath' in r['derived']]
    credit_contract = load(pin(DEFAULT_CONTRACT, credit_owner['contractSha256']))
    authored_headings = load(pin(credit_owner['headingsPath'], credit_owner['headingsSha256']))
    credit_rows, tracks = structured_text_evidence(current, previous, credit_contract, authored_headings)
    assert len(credit_rows) == ar['draft']['creditsEditableSpans']
    assert sum(len(track['cues']) for track in tracks) == ar['draft']['timedSubtitleCues']
    payloads = {
        'closure-plan.json': encode(plan), 'closure.json': encode(closure),
        'review-rows.jsonl': json_lines(review), 'glossary-ar.json': glossary_raw,
        'mandatory-regressions.json': payload('mandatory-regressions.json'),
        'editable-credit-headings.jsonl': json_lines(credit_rows), 'timed-subtitle-cues.json': encode(tracks),
        'changed-ids.txt': ('\n'.join(closure['changedIds']) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
    }
    assert sha(payloads['changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(payloads['closure-ids.txt']) == closure['closureIdsSha256']
    packet_groups = defaultdict(list)
    dedicated = set()
    for row in review:
        identity = row['id']
        key = row.get('key')
        grouped_id = identity if identity in SUBTITLE_IDS else parent(key, identity)
        packet_groups[grouped_id].append(row)
        if identity in SUBTITLE_IDS or row['ordinal'] is None or key == 'CREDITS':
            dedicated.add(grouped_id)
    packet_index = []
    mandatory_set = set(mandatory)
    for number, page in enumerate(pack(packet_groups, dedicated), 1):
        filename = f'packet-{number:03}.jsonl'
        # Baseline wording is useful for actual changes; single-copy unchanged text keeps packet reads bounded.
        data = json_lines([row if row['id'] in changed else
                           {k: v for k, v in row.items() if not k.startswith('baselineTarget')} for row in page])
        ids = [row['id'] for row in page]
        payloads[filename] = data
        packet_index.append({'id': number, 'path': filename, 'sha256': sha(data),
                             'ids': ids, 'mandatoryIds': [i for i in ids if i in mandatory_set]})
    seen = [i for packet in packet_index for i in packet['ids']]
    assert len(seen) == len(set(seen)) == len(review) and set(seen) == set(closure['closureIds'])
    assert SUBTITLE_IDS <= {packet['ids'][0] for packet in packet_index if len(packet['ids']) == 1}
    payloads['packet-index.json'] = encode(packet_index)
    for path in (Path(__file__), 'tools/ru_editorial_review_sets.py',
                 '/Users/antonkrutov/.codex/instructions/game-localization-audit-workflow.md'):
        pin(path)
    manifest = {
        'schemaVersion': 1, 'locale': 'ar', 'cycle': 1, 'headAtPreparation': head,
        'checkpointAtPreparation': dict(ref(CHECKPOINT), commit=head),
        'baseline': baseline_ref, 'application': application_ref, 'target': applied['afterLang'],
        'currentGlossaryFingerprint': ar['glossary']['localeCanonicalJsonSha256'],
        'imageTextScope': baseline['imageTextScope'], 'closureUnits': len(review), 'changedUnits': len(changed),
        'mandatoryRegressionUnits': len(mandatory), 'affectedGlossaryConcepts': len(term_selectors),
        'closureIdsSha256': closure['closureIdsSha256'], 'packets': len(packet_index),
        'structuredText': {'creditHeadingSpans': len(credit_rows),
                           'timedSubtitleCues': sum(len(track['cues']) for track in tracks)},
        'inputs': [dict(ref(p), bytes=len(raw)) for p, raw in sorted(frozen.items()) if p != CHECKPOINT],
        'outputs': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in payloads.items()},
        'status': 'Authoring and static validation complete. Independent editorial acceptance pending.',
    }
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in payloads.items()}, frozen,
                         output / 'manifest.json', encode(manifest))
    print(len(review), 'closure units;', len(mandatory), 'mandatory regressions;', len(packet_index), 'packets')


if __name__ == '__main__':
    main()
