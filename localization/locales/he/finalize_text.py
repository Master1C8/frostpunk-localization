"""Assemble or reproduce the verified Hebrew logical text and closure evidence."""
import argparse
import os
from pathlib import Path
import tempfile

from audit_text import pinned
import close_text as closure
import continue_text as checkpoint
import verify_text as base


OUTPUTS = {
    'editableCoverage': 'editable-coverage.json',
    'semanticCoverage': 'semantic-coverage.json',
    'finalArtifact': 'final-logical-text.json',
    'closureReceipt': 'text-closure.json',
}


def verify_frozen(state, draft):
    baseline = pinned(state['baselineProof'])
    coverage = pinned(state['coverageReceipt'])
    assert state['inputs'] == coverage['inputs'] == baseline['inputs']
    assert state['glossary'] == coverage['glossary'] == baseline['glossary']
    assert state['native'] == coverage['native'] == baseline['native']
    assert state['packets'] == coverage['packets']
    assert state['specialSceneTextGate'] == coverage['specialSceneTextGate']
    assert not coverage['pendingVisibleLangIds'] and not coverage['pendingSpecialCases']
    assert state['draftArtifact']['path'] != state['semanticAuditPlan']['path']
    for pin in [*state['inputs'], *state['packets'], coverage['adapter'],
                *state['glossary']['retainedEvidence'], baseline['verificationCode']]:
        assert base.file_sha(base.ROOT / pin['path']) == pin['sha256'], pin['path']
    layer, glossary = base.verify_glossary()
    assert glossary == state['glossary']
    assert base.verify_native() == state['native']

    english, inventory_pin, protection, registry_pin, _ = state['inputs']
    original = (base.ROOT / english['path']).read_bytes()
    source = base.parse_lang(original)
    assert base.build_lang(source) == original
    inventory = [base.load(line) for line in
                 (base.ROOT / inventory_pin['path']).read_bytes().splitlines()]
    manifest = pinned(protection)
    registry = pinned(registry_pin)
    cases, values, _, packets, _, _ = base.verified_packets(
        source, inventory, manifest, registry, layer, glossary)
    _, lang_hash, _, _ = checkpoint.verify_scoped(
        source, inventory, manifest, registry, glossary, values, packets, cases,
        checkpoint.index_groups(inventory))
    assert packets == state['packets']
    assert lang_hash == draft['langReadbackSha256'] == coverage['langReadbackSha256']
    locks = {row['id']: row['value'] for row in manifest['wholeValueLocks']}
    assert len(inventory) == len(source) == len(draft['lang']) == 23475
    assert len(locks) == state['wholeValueLocks'] == 804
    for i, (record, old, frozen) in enumerate(zip(inventory, source, draft['lang'])):
        identity = f'english.lang:{i}'
        assert record['id'] == frozen['id'] == identity
        assert record['key'] == frozen['key'] == old['key']
        assert record['value'] == frozen['source'] == old['value']
        assert frozen['locked'] == (identity in locks)
        assert frozen['target'] == values.get(identity, old['value'])
    editable = [row['id'] for row in inventory if row['id'] not in locks]
    assert editable == coverage['editableCoveredIds']
    assert len(editable) == state['editableLangCovered'] == 22671
    assert set(editable) == values.keys() - locks.keys()
    assert not state['editableLangPending']
    native_ledger = pinned(state['native']['ledger'])
    native_sources = {row['id']: row['value'] for row in native_ledger['rows']}
    native_targets = pinned(state['native'])['translations']
    assert [row['id'] for row in draft['native']] == state['native']['ids']
    assert len(draft['native']) == state['nativeCovered'] == 4
    for row in draft['native']:
        assert row['source'] == native_sources[row['id']]
        assert row['target'] == native_targets[row['id']]
    return source, manifest, cases, editable


def source_equal_reasons(state):
    reasons = {}
    for packet in state['packets']:
        path = base.ROOT / packet['path']
        if path.suffix == '.json':
            for identity, reason in base.read(path).get('intentionalUnchanged', {}).items():
                assert identity not in reasons and reason.strip(), identity
                reasons[identity] = reason
    return reasons


def value_hash(value):
    return base.digest(value.encode('utf-8'))


def reconstruct(state, draft, plan, rows):
    source, manifest, cases, editable = verify_frozen(state, draft)
    historical = closure.history(state, rows)
    changes, amended_equal = closure.current(state, plan, rows)
    owner = {identity: p['index'] for p in plan['packets'] for identity in p['ids']}
    assert len(owner) == state['semanticUnitsReviewed'] == len(rows) == 23479
    assert all(index == packet['index'] for index, packet in enumerate(plan['packets']))
    for packet in plan['packets']:
        assert set(packet['ids']).isdisjoint(packet.get('contextIds', []))
        assert set(packet.get('contextIds', [])) <= rows.keys()
    assert all(not rows[identity].get('locked') for identity in changes)
    assert changes.keys() <= set(editable)
    assert all(pinned(pin)['model'] == state['model'] and
               pinned(pin)['reasoning'] == state['reasoning'] for pin in state['semanticReceipts'])

    target = [row.copy() for row in source]
    authored_equal = source_equal_reasons(state)
    equal_reasons = {}
    for row, result in zip(draft['lang'], target):
        identity = row['id']
        value = changes.get(identity, row['target'])
        if identity in changes:
            closure.adjudication.verify_wording(
                rows, value, identity, manifest, amended_equal.get(identity))
        if row['locked']:
            assert value == row['source']
        elif value == row['source']:
            reason = amended_equal.get(identity) or authored_equal.get(identity)
            assert reason and reason.strip(), identity
            equal_reasons[identity] = reason
        result['value'] = value

    assert base.validate_target(source, target)
    encoded = base.build_lang(target)
    parsed = base.parse_lang(encoded)
    assert base.validate_target(source, parsed)
    pairs = [(row['key'], row['value']) for row in target]
    assert pairs == [(row['key'], row['value']) for row in parsed]
    assert base.build_lang(parsed) == encoded
    controls = base.preservation_regressions(source, parsed)

    semantic = [row['id'] for row in draft['lang'] + draft['native']]
    assert len(semantic) == len(set(semantic)) and set(semantic) == owner.keys()
    final = {
        'locale': 'he',
        'lang': [{'id': row['id'], 'key': key, 'value': value}
                 for row, (key, value) in zip(draft['lang'], pairs)],
        'native': [{'id': row['id'], 'value': row['target']} for row in draft['native']],
        'intentionalUnchanged': equal_reasons,
    }
    dependencies = {}
    for case, ids in state['specialSceneTextGate']['cases'].items():
        assert set(ids) == set(cases[case]['sourceIds'])
        dependencies[case] = {
            'reviewedIds': ids,
            'auditPackets': sorted({owner[identity] for identity in ids}),
            'correctedIds': [identity for identity in ids
                             if identity in changes and changes[identity] != rows[identity]['target']],
        }
    decision_packets = [
        {'receipt': pin, **{'record': document['decision']},
         'reviewedIds': document['reviewedIds']}
        for pin in state['dependencyReceipts'] for document in [pinned(pin)]
    ]
    delta = [{'id': identity, 'auditPacket': owner[identity],
              'beforeSha256': value_hash(rows[identity]['target']),
              'afterSha256': value_hash(changes[identity])}
             for identity in semantic if identity in changes and changes[identity] != rows[identity]['target']]
    result = {'editableCoverage': editable, 'semanticCoverage': semantic, 'finalArtifact': final}
    content_hashes = {key: base.digest(checkpoint.encode_evidence(value))
                      for key, value in result.items()}
    result['closureReceipt'] = {
        'locale': 'he',
        'status': 'verified',
        'inputs': state['inputs'],
        'glossary': state['glossary'],
        'baselineProof': state['baselineProof'],
        'draft': state['draftArtifact'],
        'draftCoverage': state['coverageReceipt'],
        'semanticAuditPlan': state['semanticAuditPlan'],
        'semanticReceipts': state['semanticReceipts'],
        'formalCorrectionReceipts': state['correctionReceipts'],
        'dependencyReceipts': decision_packets,
        'historicalFollowups': [pin for pin, _ in historical],
        'specialSceneRegistry': state['specialSceneTextGate']['registry'],
        'specialSceneTextDependencies': dependencies,
        'native': state['native'],
        'rebuildTools': [base.pin(path) for path in (
            Path(__file__).resolve(), Path(closure.__file__).resolve(),
            Path(checkpoint.__file__).resolve(), Path(closure.adjudication.__file__).resolve(),
            Path(base.__file__).resolve())],
        'counts': {'lang': len(source), 'wholeValueLocks': len(source) - len(editable),
                   'editableLang': len(editable), 'editableSourceEqual': len(equal_reasons),
                   'native': len(draft['native']), 'semanticUnits': len(semantic),
                   'semanticPackets': len(plan['packets']),
                   'correctionFindingsAdjudicated': state['correctionFindingsAdjudicated'],
                   'netCorrectionsToFrozenDraft': len(delta)},
        'correctionsToFrozenDraft': delta,
        'finalLangReadbackSha256': base.digest(encoded),
        'fileHashes': content_hashes,
        'staticNegativeControls': controls,
        'independentEditorialReview': 'pending',
        'package': 'not-run', 'runtime': 'not-run', 'visual': 'not-run',
    }
    return result


def reconcile_files(data, verify_only):
    paths = {key: base.LOCALE / name for key, name in OUTPUTS.items()}
    for key, path in paths.items():
        if path.exists() or verify_only:
            assert path.read_bytes() == data[key], path
    for key, path in paths.items():
        if path.exists():
            continue
        with tempfile.NamedTemporaryFile(dir=path.parent, mode='wb', delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(data[key])
                stream.flush()
                os.fsync(stream.fileno())
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
    assert all(path.read_bytes() == data[key] for key, path in paths.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true', help='Rebuild in memory and compare saved bytes')
    args = parser.parse_args()
    assert __debug__
    state, draft, plan, rows = closure.load_state()
    if args.verify:
        assert state['status'] == 'text-complete'
    else:
        assert state['status'] == 'continue' and state['phase'] == 'correction-dependency-closure'
        assert state['nextCompletePacket'] == {'caseId': 'assemble-final-logical-text'}
    result = reconstruct(state, draft, plan, rows)
    data = {key: checkpoint.encode_evidence(value) for key, value in result.items()}
    hashes = {key: base.digest(content) for key, content in data.items()}
    reconcile_files(data, args.verify)
    if args.verify:
        assert {key: state[key] for key in OUTPUTS} == OUTPUTS
        assert state['fileHashes'] == hashes
    else:
        state.update(OUTPUTS, status='text-complete', phase='text-complete',
                     fileHashes=hashes, semanticAudit='complete-with-verified-correction-closure',
                     nextCompletePacket=None, sessionId=os.environ['CODEX_THREAD_ID'])
        checkpoint.update_checkpoint(state)
    print(result['closureReceipt']['counts'])
    print(hashes)


if __name__ == '__main__':
    main()
