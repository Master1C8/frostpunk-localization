"""Reconcile a sealed correction review into ordered, replayable edit maps."""
import argparse
import json
from pathlib import Path

from correction_scope import CONTINUATION, data, reference, replace_state
from prepare_corrections import pinned
from verify_text import LOCALE, digest, load, require


def verified_findings(closure):
    scope_ref = closure['dependencyScope']
    scope = json.loads(pinned(scope_ref))
    require(scope['candidate'] == closure['candidateProjection']
            and scope['validation'] == closure['validation']
            and scope['correctionMap'] == closure['correctionMap'], 'Closure candidate differs')
    before, candidate = (
        {row['id']: row for row in map(json.loads, pinned(scope[field]).splitlines())}
        for field in ('baseline', 'candidate')
    )
    require(list(before) == list(candidate), 'Reviewed corpus identity differs')
    refs = closure['closurePacketReceipts']
    require(len(refs) == len(scope['packets']), 'Missing correction closure packets')
    findings, covered, previous = {}, [], None
    for ref, packet in zip(refs, scope['packets']):
        receipt = json.loads(pinned(ref))
        ids = packet['stableIds']
        require(receipt['dependencyScope'] == scope_ref and receipt['candidate'] == scope['candidate']
                and receipt['locale'] == 'sw' and receipt['previousReceipt'] == previous
                and all(receipt[field] == packet[field] for field in ('keyPrefix', 'stableIds'))
                and receipt['pairsSha256'] == digest(data([[before[i], candidate[i]] for i in ids]))
                and receipt['reviewNotes'].strip(), f"Receipt differs at {ref['path']}")
        covered.extend(ids)
        previous = ref
        for identity, finding in receipt['findings'].items():
            require(identity in ids and identity not in findings and identity.startswith('english.lang:')
                    and not candidate[identity]['wholeValueLocked']
                    and finding['reason'].strip() and finding['replacement'] != candidate[identity]['target']
                    and finding['currentTargetSha256'] == digest(candidate[identity]['target'].encode()),
                    f'Unbound correction finding at {identity}')
            findings[identity] = {**finding, 'receipt': ref}
    require(len(covered) == len(set(covered)) == closure['closureReviewedUnits']
            and set(covered) == set(scope['closureIds']) and len(findings) == closure['closureFindings'],
            'Reviewed correction closure coverage differs')
    return candidate, findings


def reconcile(state, adjudications):
    closure = state['correctionClosure']
    candidate, findings = verified_findings(closure)
    cumulative = json.loads(pinned(closure['correctionMap']))
    baseline = {r['id']: r for r in map(json.loads, pinned(state['semanticAudit']['baselineProjection']).splitlines())}
    require(list(baseline) == list(candidate), 'Original baseline and reviewed candidate differ')
    require(set(adjudications) == set(closure.get('reconciliationNotes', {})) <= set(findings),
            'Missing or unexpected manual adjudications')
    for identity, decision in adjudications.items():
        require(decision['receipt'] == findings[identity]['receipt']
                == closure['reconciliationNotes'][identity]['receipt']
                and decision['reason'].strip(), f'Adjudication is unbound at {identity}')
        findings[identity].update(decision)

    delta = {}
    for identity in candidate:
        if identity not in findings:
            continue
        finding = findings[identity]
        replacement = finding['replacement']
        if replacement == candidate[identity]['target']:
            require(identity in adjudications, f'Ineffective edit at {identity}')
            continue
        editable_source_equal = replacement == candidate[identity]['source']
        require(bool(finding.get('intentionalUnchanged')) == editable_source_equal,
                f'Unjustified source-equal replacement at {identity}')
        change = {k: v for k, v in finding.items() if k != 'currentTargetSha256'}
        delta[identity] = {**change, 'baselineTargetSha256': finding['currentTargetSha256']}
        base = baseline[identity]['target']
        if replacement == base:
            cumulative.pop(identity, None)
        else:
            cumulative[identity] = {**change, 'baselineTargetSha256': digest(base.encode())}
    return delta, {i: cumulative[i] for i in candidate if i in cumulative}, findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('adjudications', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    state = load(CONTINUATION)
    require(state['nextPacket'] == {'kind': 'reconcile-correction-closure-findings'},
            'Closure reconciliation is inactive')
    delta, cumulative, findings = reconcile(state, load(args.adjudications))
    outputs = {
        'deltaMap': ('review-delta-map.json', delta),
        'correctionMap': ('review-cumulative-map.json', cumulative),
        'findings': ('review-reconciled-findings.json', findings),
    }
    refs = {}
    for field, (name, document) in outputs.items():
        path = args.output / name
        raw = data(document)
        if path.exists():
            require(path.read_bytes() == raw, f'Interrupted write differs: {path}')
        else:
            with path.open('xb') as stream:
                stream.write(raw)
        refs[field] = reference(path)
    state['correctionClosure']['reconciliation'] = {
        **refs, 'recipe': reference(Path(__file__)), 'adjudications': reference(args.adjudications),
        'findingsCount': len(findings), 'deltaCount': len(delta), 'cumulativeCount': len(cumulative),
    }
    state['nextPacket'] = {'kind': 'verify-reconciled-candidate'}
    replace_state(state)
    print(f'{len(findings)} findings, {len(delta)} new edits, {len(cumulative)} cumulative edits.')


if __name__ == '__main__':
    main()
