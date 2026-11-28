"""Replay the Swahili text closure and seal the locale delivery."""
import argparse
import json
from pathlib import Path

from continue_correction_delta import verified_reviews
from correction_scope import CONTINUATION, data, reference, replace_state
from prepare_correction_delta import prepare as prepare_scope
from prepare_corrections import audit_evidence, pinned, prepare as prepare_initial
from reconcile_corrections import reconcile as reconcile_first
from verify_text import LOCALE, digest, load, require


def evidence(ref):
    return json.loads(pinned(ref))


def verify_reconciliation(saved, delta, cumulative, findings):
    for key, value, count_key in (
        ('deltaMap', delta, 'deltaCount'),
        ('correctionMap', cumulative, 'cumulativeCount'),
        ('findings', findings, 'findingsCount'),
    ):
        stored = evidence(saved[key])
        require(stored == value and len(value) == saved[count_key],
                f'Reconciliation differs at {saved[key]["path"]}')
        if key != 'findings':
            require(list(stored) == list(value), f'Reconciliation order differs for {key}')


def replay_delta(cycle, current, findings, baseline):
    saved = cycle['reconciliation']
    decisions = evidence(saved['adjudications'])
    require(decisions.keys() <= findings.keys(), 'Unbound delta decisions')
    for identity, decision in decisions.items():
        require(decision['receipt'] == findings[identity]['receipt'] and decision['reason'].strip()
                and decision.keys() <= {'receipt', 'reason', 'replacement', 'intentionalUnchanged'},
                f'Invalid delta decision for {identity}')
        findings[identity].update(decision)

    cumulative = evidence(cycle['correctionMap'])
    require(list(current) == list(baseline) and cumulative.keys() <= baseline.keys(),
            'Unexpected identities in the delta')
    delta = {}
    for identity, row in current.items():
        base = baseline[identity]['target']
        existing = cumulative.get(identity)
        base_hash = digest(base.encode())
        require(row['target'] == (existing['replacement'] if existing else base)
                and (existing is None or existing['baselineTargetSha256'] == base_hash),
                f'Prior edits do not reproduce {identity}')
        if identity not in findings:
            continue
        finding = findings[identity]
        replacement = finding['replacement']
        if replacement == row['target']:
            require(identity in decisions, f'Ineffective edit for {identity}')
            continue
        require(bool(finding.get('intentionalUnchanged')) == (replacement == row['source']),
                f'Source-equal reason differs for {identity}')
        edit = {key: value for key, value in finding.items() if key != 'currentTargetSha256'}
        delta[identity] = {**edit, 'baselineTargetSha256': finding['currentTargetSha256']}
        if replacement == base:
            cumulative.pop(identity, None)
        else:
            cumulative[identity] = {**edit, 'baselineTargetSha256': base_hash}
    ordered = {identity: cumulative[identity] for identity in current if identity in cumulative}
    verify_reconciliation(saved, delta, ordered, findings)


def replay_reviews(state):
    root = state['correctionClosure']
    audit = state['semanticAudit']
    draft, findings = audit_evidence(state)
    baseline = {row['id']: row for row in draft}
    initial = prepare_initial(state, draft, findings, evidence(root['decisions']))
    require(initial == evidence(root['correctionMap'])
            and list(initial) == list(evidence(root['correctionMap']))
            and not root['pendingFollowUpIds'], 'Initial correction decisions differ')
    root_scope = evidence(root['dependencyScope'])
    require(root_scope['baseline'] == audit['baselineProjection']
            and pinned(root['dependencyScopeReplay']) == pinned(root['dependencyScope']),
            'Initial dependency replay differs from the accepted scope')
    original = root['reconciliation']
    verify_reconciliation(original, *reconcile_first(state, evidence(original['adjudications'])))

    history = [root['deltaReview'], *root['subsequentDeltas']]
    previous = root
    summaries = []
    for cycle in history:
        scope = evidence(cycle['dependencyScope'])
        require(scope['previousScope'] == previous['dependencyScope']
                and scope['baseline'] == previous['candidateProjection']
                and scope['sourceBindings'] == state['sourceBindings']
                and cycle['correctionMap'] == previous['reconciliation']['correctionMap']
                and cycle['deltaMap'] == previous['reconciliation']['deltaMap'],
                'Correction transition is unbound')
        current, cycle_findings = verified_reviews(cycle)
        summaries.append({
            'scope': cycle['dependencyScope'],
            'candidate': cycle['candidateProjection'],
            'lastReceipt': cycle['closurePacketReceipts'][-1] if cycle['closurePacketReceipts'] else None,
            'packets': len(scope['packets']),
            'reviewedUnits': cycle['closureReviewedUnits'],
            'dependencyUnits': len(scope['closureIds']),
            'findings': len(cycle_findings),
        })
        if cycle is history[-1]:
            require(not cycle_findings and 'reconciliation' not in cycle,
                    'Final review still has unresolved findings')
            replayed = prepare_scope({**state, 'correctionClosure': previous},
                                     cycle['candidateProjection'], cycle['validation'])
            require(replayed == scope, 'Final dependency scope does not reproduce')
        else:
            replay_delta(cycle, current, cycle_findings, baseline)
        previous = cycle
    return baseline, history[-1], summaries


def seal_file(path, raw):
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(raw)
    require(path.read_bytes() == raw, f'Delivery file differs at {path}')
    return reference(path)


def complete(state, output, proof_path):
    baseline, cycle, rounds = replay_reviews(state)
    corpus_path = proof_path.with_name('text.jsonl')
    raw = corpus_path.read_bytes()
    proof = load(proof_path)
    require(proof == evidence(cycle['validation']) and raw == pinned(cycle['candidateProjection'])
            and digest(raw) == proof['auditProjectionSha256'],
            'Rebuilt text or verification proof differs from the final reviewed candidate')
    draft_proof = evidence(state['verification'])
    for key in ('authoredFilesSha256', 'authoredLangIds', 'protectedLangIds', 'nativeDisplayIds',
                'specialCaseTextCoverage', 'subtitleCues', 'creditsHeadings'):
        require(proof[key] == draft_proof[key], f'Accepted draft proof differs for {key}')
    require(not proof['untranslatedEditableLangIds'] and proof['subtitleCues'] == 59,
            'Text or subtitles are incomplete')

    rows = list(map(json.loads, raw.splitlines()))
    semantic = [row['id'] for row in rows]
    editable = [row['id'] for row in rows if row.get('wholeValueLocked') is False]
    locked = [row['id'] for row in rows if row.get('wholeValueLocked') is True]
    require(semantic == list(baseline) and len(set(semantic)) == 23479
            and locked == proof['protectedLangIds'] and len(locked) == 804
            and editable == [i for i in proof['authoredLangIds'] if i not in set(locked)]
            and len(set(editable)) == 22671, 'Final coverage differs from draft and semantic coverage')
    correction_raw = pinned(cycle['correctionMap'])
    corrections = evidence(cycle['correctionMap'])
    for row in rows:
        identity = row['id']
        old = baseline[identity]
        edit = corrections.get(identity)
        expected = old['target'] if edit is None else edit['replacement']
        require(row['target'] == expected and row == {**old, 'target': expected}
                and (not row.get('wholeValueLocked') or row['target'] == row['source'])
                and (edit is None or edit['baselineTargetSha256'] == digest(old['target'].encode())),
                f'Final corpus does not match the reviewed row at {identity}')

    output.mkdir(exist_ok=True)
    refs = {
        'editableCoverage': seal_file(output / 'editable-coverage.json', data(editable)),
        'semanticCoverage': seal_file(output / 'semantic-coverage.json', data(semantic)),
        'finalArtifact': seal_file(output / 'text.jsonl', raw),
    }
    map_ref = seal_file(output / 'corrections.json', correction_raw)
    proof_ref = seal_file(output / 'verification.json', proof_path.read_bytes())
    acceptance = {**state['acceptance'], 'coordinatorSemanticAudit': 'complete'}
    closure = {
        'locale': 'sw',
        'sourceBindings': state['sourceBindings'],
        'baselineDraft': state['verification'],
        'baselineSemanticAudit': state['semanticAudit'],
        'initialClosureScope': state['correctionClosure']['dependencyScope'],
        'initialClosureScopeReplay': state['correctionClosure']['dependencyScopeReplay'],
        'initialClosureReceipts': len(state['correctionClosure']['closurePacketReceipts']),
        'correctionRounds': rounds,
        'cumulativeEdits': len(corrections),
        'corrections': map_ref,
        'verification': proof_ref,
        'completionRecipe': reference(Path(__file__)),
        'rebuildRecipe': reference(LOCALE / 'verify_text.py'),
        'outputs': dict(refs),
        'counts': {'lang': 23475, 'lockedLang': len(locked), 'editableLang': len(editable),
                   'native': len(proof['nativeDisplayIds']), 'semantic': len(semantic),
                   'subtitleCues': proof['subtitleCues'], 'creditHeadings': proof['creditsHeadings'],
                   'finalDependencyUnits': rounds[-1]['dependencyUnits'],
                   'finalReviewUnits': rounds[-1]['reviewedUnits'],
                   'finalReviewFindings': rounds[-1]['findings']},
        'acceptance': acceptance,
    }
    refs['closureReceipt'] = seal_file(output / 'closure-receipt.json', data(closure))
    for ref in refs.values():
        pinned(ref)
    updated = {**state, 'status': 'text-complete', 'phase': 'text-complete', 'nextPacket': None,
               'acceptance': acceptance, 'finalVerification': proof_ref,
               **{key: ref['path'] for key, ref in refs.items()},
               'fileHashes': {key: ref['sha256'] for key, ref in refs.items()}}
    if state['status'] == 'text-complete':
        require(state == updated, 'Saved completion differs from replay')
    else:
        require(load(CONTINUATION) == state, 'Continuation changed during verification')
        replace_state(updated)
    require(load(CONTINUATION) == updated, 'Published completion differs on reread')
    print(json.dumps(closure['counts']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('proof', type=Path, help='Fresh verify_text.py proof, beside its text.jsonl')
    args = parser.parse_args()
    state = load(CONTINUATION)
    require(state['status'] == 'text-complete'
            or state['nextPacket'] == {'kind': 'rebuild-and-verify-final-logical-text'},
            'Final closure is not ready')
    complete(state, LOCALE / 'final', args.proof)


if __name__ == '__main__':
    main()
