"""Bind a verified Bulgarian packet and its next full parent to the local handoff."""

import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from ordinary_scope import ordinary_prefix

LOCALE = Path(__file__).resolve().parent
ROOT = LOCALE.parents[2]
ATTEMPT = ROOT / 'dist/cli-continue-20261125/bg/attempt-0001'
HISTORICAL = '../../CHECKPOINT.json#/locales/bg'
STANDALONE_CONDITIONAL_KEYS = {
    'Messages/Tutorial/6Roads',
    'UI/OtherPanels/Economy/SteamhubsCountTag',
}


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cinematic_scopes(graph):
    scopes = {}
    for basket in graph['baskets']:
        for entry in basket['entries']:
            scope = f"Generated/CinematicsConfig/Baskets/{basket['name']}/Entries/{entry['name']}/"
            for part in entry['parts']:
                for line in part['lines']:
                    identity = line['sourceId']
                    assert scopes.setdefault(identity, scope) == scope
    return scopes


def select_next(report, rows, graph):
    remaining = set(report['pendingDisplayLangIds'])
    scopes = cinematic_scopes(graph)
    phases = (('FP-COND', 'conditional'), ('FP-DYNAMIC', 'dynamic'),
              ('FP-CINEMATIC', 'cinematic'))
    for case_id, phase in phases:
        trigger_id = next((identity for identity in report['caseCoverage'][case_id]['pendingIds']
                           if identity in remaining), None)
        if trigger_id is None:
            continue
        trigger = rows[int(trigger_id.split(':')[1])]
        key = trigger['key']
        if trigger_id in scopes:
            scope = scopes[trigger_id]
            unit = 'complete serialized cinematic entry'
        elif key in STANDALONE_CONDITIONAL_KEYS:
            scope = key
            unit = f'complete standalone {phase}'
        elif key.startswith('Generated/DilemmasConfig/Dilemmas/') and '/Choices/' in key:
            scope = key.split('/Choices/', 1)[0] + '/'
            unit = 'complete dilemma entry and all choices'
        else:
            scope = key.rsplit('/', 1)[0] + '/'
            unit = f'complete {phase} parent'
        ids = [row['id'] for row in rows if row['id'] in remaining
               and (row['key'] == scope.rstrip('/')
                    or (scope.endswith('/') and row['key'].startswith(scope)))]
        assert trigger_id in ids
        if trigger_id in scopes:
            assert set(ids) == {identity for identity, owner in scopes.items()
                               if owner == scope and identity in remaining}
        return phase, {
            'packetName': f"{int(ids[0].split(':')[1]):06d}",
            'unit': unit, 'caseId': case_id, 'completePrefix': scope,
            'triggerStableId': trigger_id, 'stableIds': ids,
        }
    if any(remaining.intersection(case['pendingIds']) for case in report['caseCoverage'].values()):
        raise ValueError('Unfinished special-scene text has no packet selector')
    if not remaining:
        return 'semantic-audit', None
    trigger = next(row for row in rows if row['id'] in remaining)
    scope = ordinary_prefix(trigger['key'])
    ids = [row['id'] for row in rows if row['id'] in remaining
           and ordinary_prefix(row['key']) == scope]
    return 'ordinary-translation', {
        'packetName': f"{trigger['ordinal']:06d}",
        'unit': 'complete ordinary contextual group',
        'caseId': 'ordinary', 'completePrefix': scope,
        'triggerStableId': trigger['id'], 'stableIds': ids,
    }


def write_checkpoint(data, checkpoint):
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=LOCALE, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(data, handle, ensure_ascii=True, indent=2)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(checkpoint)


def main():
    packet_name, *correction = sys.argv[1:]
    packet_path = f'packets/{packet_name}.json'
    receipt_dir = packet_name + '-correction' if correction else packet_name
    receipt, = (ATTEMPT / receipt_dir).glob('text-validation-*.json')
    report = read(receipt)
    digest = sha(receipt)
    assert receipt.stem == 'text-validation-' + digest
    authored = report['authoredInputs']
    assert packet_path in authored
    assert all(sha(LOCALE / name) == expected for name, expected in authored.items())
    checkpoint = LOCALE / 'continuation.json'
    corrections = []
    last_packet = packet_name
    if checkpoint.exists():
        previous = read(checkpoint)
        corrections = previous.get('packetCorrections', [])
        previous_inputs = previous['authoredInputs']
        if correction:
            (reason,) = correction
            assert reason.strip()
            last_packet = previous['lastVerifiedPacket']
            assert previous_inputs.keys() == authored.keys()
            assert previous_inputs[packet_path] != authored[packet_path]
            prior_verification = previous['verification']
            prior_receipt = LOCALE / prior_verification['path']
            assert sha(prior_receipt) == prior_verification['sha256']
            prior_report = read(prior_receipt)
            for field in ('authoredLangIds', 'editableLangIds', 'pendingDisplayLangIds',
                          'authoredNativeIds', 'caseCoverage', 'wholeValueLocksVerified'):
                assert report[field] == prior_report[field]
            backup = ATTEMPT / receipt_dir / 'packet-before-correction.json'
            assert sha(backup) == previous_inputs[packet_path]
            before, after = read(backup), read(LOCALE / packet_path)
            assert before['translations'].keys() == after['translations'].keys()
            changed = [identity for identity in before['translations']
                       if before['translations'][identity] != after['translations'][identity]]
            assert changed
            corrections.append({'path': packet_path, 'reason': reason,
                                'stableIds': changed, 'priorInput': os.path.relpath(backup, LOCALE),
                                'previousSha256': previous_inputs[packet_path],
                                'previousVerification': prior_verification})
            previous_inputs = {key: value for key, value in previous_inputs.items()
                               if key != packet_path}
        else:
            assert previous['nextPacket']['packetName'] == packet_name
            assert previous['nextPacket']['stableIds'] == list(read(LOCALE / packet_path)['translations'])
        assert all(authored[key] == value for key, value in previous_inputs.items())
    source = ROOT / 'localization/source/english-occurrences.jsonl'
    assert sha(source) == report['sourceInventorySha256']
    rows = [json.loads(line) for line in source.read_bytes().splitlines()]
    remaining = set(report['pendingDisplayLangIds'])
    graph_path = source.with_name('cinematic-structure.json')
    assert sha(graph_path) == read(LOCALE / 'cinematic-packet.json')['sourceGraphSha256']
    phase, next_packet = select_next(report, rows, read(graph_path))
    ordinary_phase = phase in {'ordinary-translation', 'semantic-audit'}

    data = {
        'status': 'continue',
        'locale': 'bg',
        'phase': phase if ordinary_phase else 'special-scenes/' + phase,
        'baseCheckpoint': HISTORICAL,
        'historicalHandoff': {'path': 'HANDOFF.md', 'sha256': sha(LOCALE / 'HANDOFF.md')},
        'baselineVerification': {
            'path': str(Path('../../../dist/partial-text-recheck-20261125/bg') /
                        'text-validation-17f77058c4905f0a175cb165064374aeb59decab8218d31543ab3b58066bf4a7.json'),
            'sha256': '17f77058c4905f0a175cb165064374aeb59decab8218d31543ab3b58066bf4a7',
        },
        'model': {'provider': 'openai', 'name': 'gpt-6.2-sol', 'reasoning': 'medium',
                  'session': os.environ['CODEX_SESSION_ID']},
        'pins': {key: report[key] for key in ('sourceLangSha256', 'sourceInventorySha256',
                   'sourceGlossaryRawSha256', 'targetGlossaryLayerSha256', 'specialRegistrySha256')},
        'additionalPins': {
            str(path): sha(LOCALE / path)
            for path in (Path('../../source/preserve-exactly.json'),
                         Path('../../source/cinematic-structure.json'))
        },
        'authoredInputs': authored,
        'lastVerifiedPacket': last_packet,
        'packetCorrections': corrections,
        'verification': {
            'path': os.path.relpath(receipt, LOCALE),
            'sha256': digest,
            'verifierSha256': sha(LOCALE / 'validate_text.py'),
            'editableStableIdsPointer': '/editableLangIds',
            'pendingEditableStableIdsPointer': '/pendingDisplayLangIds',
            'nativeStableIdsPointer': '/authoredNativeIds',
            'specialSceneCoveragePointer': '/caseCoverage',
            'editableLangVerified': len(report['editableLangIds']),
            'editableLangPending': len(remaining),
            'wholeValueLocksVerified': report['wholeValueLocksVerified'],
            'nativeAuthored': len(report['authoredNativeIds']),
        },
        'semanticAudit': 'pending full target freeze',
        'independentEditorialReview': 'pending',
        'runtimeVisualAndPackaging': 'deferred',
        'nextPacket': next_packet,
    }
    if ordinary_phase:
        path = 'special-scene-decisions.json'
        data['specialSceneDecisions'] = {'path': path, 'sha256': authored[path]}
    if previous_queue := previous.get('preparedOrdinaryQueue') if checkpoint.exists() else None:
        queue_path = LOCALE / previous_queue['path']
        runner_path = LOCALE / previous_queue['runner']
        assert sha(queue_path) == previous_queue['sha256']
        assert sha(runner_path) == previous_queue['runnerSha256']
        data['preparedOrdinaryQueue'] = previous_queue
    write_checkpoint(data, checkpoint)
    print(f"Saved {checkpoint.name} after {packet_name}: {data['verification']['editableLangVerified']} editable IDs.")


if __name__ == '__main__':
    main()
