#!/usr/bin/env python3
"""Reconstruct and validate the checkpointed Hindi special-scene text."""

import argparse
import json
from pathlib import Path

from build_es419_draft import (
    ROOT, add_credits, apply_values, batch_scope, case_values_sha256, load, ordinal, sha,
)
from frostpunk_assets import build_lang, parse_lang
from frostpunk_cinematics import build_report
from frostpunk_subtitles import apply_authored_cues
from validate_source import validate_target


LOCALE = ROOT / 'localization/locales/hi'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def read_pinned(reference):
    path = ROOT / reference['path']
    raw = path.read_bytes()
    if sha(raw) != reference['sha256']:
        raise ValueError(f'Pinned input differs: {path}')
    return raw


def packet_values(path, packet, source, cases, fingerprints):
    values, unchanged = {}, {}
    if 'cases' in packet:
        for case_id, case_packet in packet['cases'].items():
            expected = set(cases[case_id]['sourceIds'])
            if set(case_packet['values']) != expected or values.keys() & expected:
                raise ValueError(f'Case coverage differs: {path} {case_id}')
            values.update(case_packet['values'])
            unchanged.update(case_packet.get('intentionalUnchanged', {}))
    elif 'tracks' in packet:
        if set(packet['tracks']) != set(cases['FP-SUBTITLE']['sourceIds']):
            raise ValueError(f'Subtitle coverage differs: {path}')
        for identity, track in packet['tracks'].items():
            row = source[ordinal(identity)]
            assert row['key'].startswith('UI/IntroSubtitles/')
            values[identity] = apply_authored_cues(row['value'], track['cues'])
    elif 'headingsBySource' in packet:
        add_credits({'locale': 'hi', 'creditsHeadings': str(path)}, values, source,
                    fingerprints, LOCALE)
    else:
        values.update(packet.get('values', packet.get('wording', {})))
        unchanged.update(packet.get('intentionalUnchanged', {}))
    if not values:
        raise ValueError(f'Empty special-scene packet: {path}')
    return values, unchanged


def compile_preparation(candidate=None, *, checkpoint=None):
    if not __debug__:
        raise RuntimeError('Enabled validation assertions are required')
    checkpoint = load(CHECKPOINT.read_bytes() if checkpoint is None else checkpoint)
    lane = checkpoint['locales']['hi']
    state = lane['specialScenePreparation']
    workflow = load(read_pinned(lane['workflowBinding']))
    binding = load(read_pinned(lane['sourceBinding']))
    original = {ref['path']: read_pinned(ref) for ref in binding['inputs']}
    registry = load(original['localization/source/special-scenes.json'])
    cases = {case['id']: case for case in registry['cases']}
    original_lang = original['localization/assets/localizations/english.lang']
    source = parse_lang(original_lang)
    assert len(source) == binding['orderedLangCount'] == 23475
    assert build_lang(source) == original_lang
    protection = load(original['localization/source/preserve-exactly.json'])
    locks = {item['id']: item['value'] for item in protection['wholeValueLocks']}
    spans = {item['id']: item['spans'] for item in protection['spans']}
    glossary_binding = workflow['glossary']
    glossary_source = read_pinned(glossary_binding['canonicalSource'])
    glossary = load(Path(glossary_binding['canonicalTranslationFile']).read_bytes())['hi']
    assert list(glossary) == [entry['id'] for entry in load(glossary_source)]
    glossary_sha = sha(json.dumps(glossary, ensure_ascii=False, separators=(',', ':')).encode())
    assert glossary_sha == glossary_binding['translationLayerSha256']
    fingerprints = {
        'siteLocale': 'hi',
        'sourceLangSha256': sha(original_lang),
        'sourceInventorySha256': registry['sourceInventorySha256'],
        'targetGlossaryLayerSha256': glossary_sha,
    }
    target = [row.copy() for row in source]
    authored, exact = set(), set()
    previous = sha(original_lang)
    references = [ref for ref in state.values()
                  if isinstance(ref, dict) and 'path' in ref and 'sha256' in ref
                  and (ROOT / ref['path']).parent == LOCALE / 'special-cases']
    packets = [(ROOT / ref['path'], load(read_pinned(ref))) for ref in references]
    if candidate is not None:
        candidate = candidate.resolve()
        if candidate.parent != LOCALE / 'special-cases':
            raise ValueError('Candidate must be under the Hindi special-cases directory')
        packets.append((candidate, load(candidate.read_bytes())))
    candidate_summary = None
    cinematic_graph = None
    for path, packet in packets:
        assert packet.get('locale', packet.get('siteLocale')) == 'hi', path
        assert packet.get('targetGlossaryLayerSha256', packet.get('glossaryLayerSha256')) == glossary_sha, path
        assert packet.get('model', workflow['model']) == workflow['model'], path
        source_binding = packet.get('sourceBindingSha256', packet.get('source', {}).get('sha256'))
        if source_binding is not None:
            assert source_binding == lane['sourceBinding']['sha256'], path
        values, unchanged = packet_values(path, packet, source, cases, fingerprints)
        if values.keys() & authored:
            raise ValueError(f'Occurrence already authored: {path}')
        prefixes = packet.get('scopePrefixes')
        if 'scopePrefix' in packet:
            assert prefixes is None, path
            prefixes = [packet['scopePrefix']]
        if prefixes:
            assert packet['caseId'] == 'FP-DYNAMIC', path
            _, expected = batch_scope({'dynamicPrefixes': prefixes}, cases, None, source)
            if values.keys() | (expected & authored) != expected:
                raise ValueError(f'Prefix coverage differs: {path}')
        elif 'cinematicBaskets' in packet:
            assert packet['caseId'] == 'FP-CINEMATIC', path
            if cinematic_graph is None:
                dependency, = cases['FP-CINEMATIC']['nonTextDependencies']
                binary = read_pinned({'path': dependency['resource'], 'sha256': dependency['decodedSha256']})
                inventory = original['localization/source/english-occurrences.jsonl']
                cinematic_graph = build_report(binary, [load(line) for line in inventory.splitlines()], sha(inventory))
                pinned = load(original['localization/source/cinematic-structure.json'])
                # The historical checkpoint binds the older inventory receipt. The
                # complete typed graph and every re-bound source occurrence must match.
                assert {**cinematic_graph, 'sourceInventorySha256': pinned['sourceInventorySha256']} == pinned
            _, expected = batch_scope({'cinematicBaskets': packet['cinematicBaskets']},
                                      cases, cinematic_graph, source)
            if values.keys() | (expected & authored) != expected:
                raise ValueError(f'Cinematic basket coverage differs: {path}')
        elif 'caseId' in packet:
            if set(values) - set(cases[packet['caseId']]['sourceIds']):
                raise ValueError(f'Occurrence outside the registered case: {path}')
        checks = packet.get('validated', {})
        assert checks.get('priorOverlaySha256', previous) == previous, path
        apply_values(values, unchanged, source, target, spans, locks)
        authored.update(values)
        exact.update(unchanged)
        current = sha(build_lang(target))
        assert checks.get('combinedProbeLANGSha256', current) == current, path
        if path == candidate:
            candidate_summary = {'priorOverlaySha256': previous,
                                 'combinedProbeLANGSha256': current,
                                 'dispositions': len(values), 'changed': len(values) - len(unchanged)}
        previous = current
    if candidate is None:
        assert previous == state['combinedProbeLANGSha256']
        assert len(authored) - len(exact) == state['translatedAndImmediatelyEditedRecords']
        assert len(exact) == state['unchangedProtectedRecords']
    else:
        assert candidate_summary['priorOverlaySha256'] == state['combinedProbeLANGSha256']
    validate_target(source, target)
    compiled = build_lang(target)
    decoded = parse_lang(compiled)
    assert build_lang(decoded) == compiled
    changed = {f'english.lang:{a["ordinal"]}' for a, b in zip(source, decoded) if a['value'] != b['value']}
    assert changed == authored - exact
    assert all(decoded[ordinal(identity)]['value'] == value for identity, value in locks.items())
    held = state.get('conditionalHeldSourceId')
    if held:
        assert held not in changed
        assert held not in authored or held in exact
        assert decoded[ordinal(held)]['value'] == source[ordinal(held)]['value']
    for case_id in state['casesCompleted']:
        expected = set(cases[case_id]['sourceIds'])
        assert expected <= authored | ({held} if case_id == 'FP-COND' else set()), case_id
    coverage = {}
    for case_id, case in cases.items():
        identities = set(case['sourceIds'])
        coverage[case_id] = {'authored': len(identities & authored), 'registered': len(identities)}
        if identities <= authored:
            coverage[case_id]['targetValuesSha256'] = case_values_sha256(case, decoded)
    receipt = {'combinedProbeLANGSha256': sha(compiled), 'changedRecords': len(changed),
               'exactAuthoredDispositions': len(exact), 'wholeValueLocksExact': len(locks),
               'packets': len(packets), 'caseCoverage': coverage, 'candidate': candidate_summary}
    return receipt, source, decoded, authored, exact, spans, locks, glossary


def verify(candidate=None, *, checkpoint=None):
    return compile_preparation(candidate, checkpoint=checkpoint)[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.candidate), indent=2))
