#!/usr/bin/env python3
"""Apply the coordinator's exact adjudication of the authorized Czech review."""
import argparse
from pathlib import Path

from apply_uk_independent_corrections import apply, git, ref
from build_es419_draft import ROOT, encode, load
from prepare_cs_semantic_baseline import fingerprint
import verify_cs_independent_delta
import verify_cs_independent_review
from verify_cs_semantic_adjudication import pinned

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def preserve_whitespace(identity, previous, value):
    if previous.count('\n') != value.count('\n'):
        raise ValueError(f'Line-break count changed for {identity}')
    if previous[len(previous.rstrip()):] != value[len(value.rstrip()):]:
        raise ValueError(f'Trailing whitespace changed for {identity}')


def verified_decisions(spec, closure, authorization):
    assert spec['locale'] == 'cs' and spec['closureManifest'] == closure
    verification = load(pinned(spec['verification']))
    assert verification['closureManifest'] == closure and verification['authorization'] == authorization
    bindings = {name: verification[name] for name in ('authorization', 'index')}
    checker = (verify_cs_independent_review if load(pinned(closure))['cycle'] == 1
               else verify_cs_independent_delta)
    checked = checker.verify(closure, *(load(pinned(bindings[name])) for name in bindings))
    assert verification == {**checked, **bindings} and not checked['clean']
    _, _, values = checker.preflight(closure)
    findings = {item['id']: item for item in checked['findings'] + checked['contextFindings']}
    decisions = {item['id']: item for item in spec['decisions']}
    assert len(decisions) == len(spec['decisions']) and decisions.keys() == findings.keys()
    edits = {}
    for identity, decision in decisions.items():
        finding = findings[identity]
        action = decision['decision']
        assert action in ('accept', 'revise', 'reject') and decision['reason'].strip()
        assert decision['sourceUtf16Sha256'] == fingerprint(values[identity][0])
        assert decision['reviewedTargetUtf16Sha256'] == finding['reviewedTargetUtf16Sha256']
        if action == 'reject':
            assert 'value' not in decision
            continue
        assert (decision['value'] == finding['suggestedTarget']) == (action == 'accept')
        preserve_whitespace(identity, values[identity][1], decision['value'])
        dependencies = decision['dependencyIds']
        assert len(dependencies) == len(set(dependencies)) and set(dependencies) <= values.keys()
        assert set(finding['dependencyIds']) <= set(dependencies)
        edits[identity] = decision
    reviewed_edits = edits.copy()
    for decision in spec.get('supplementalCorrections', []):
        identity = decision['id']
        assert identity in values and identity not in findings and identity not in edits
        source, target = values[identity]
        assert decision['decision'] == 'revise' and decision['reason'].strip()
        assert decision['sourceUtf16Sha256'] == fingerprint(source)
        assert decision['reviewedTargetUtf16Sha256'] == fingerprint(target)
        assert decision['value'] != target
        preserve_whitespace(identity, target, decision['value'])
        dependencies = set(decision['dependencyIds'])
        assert dependencies <= values.keys() and len(dependencies) == len(decision['dependencyIds'])
        triggers = set(decision['becauseOf'])
        assert triggers and triggers <= reviewed_edits.keys() and triggers <= dependencies
        assert all(identity in reviewed_edits[i]['dependencyIds'] for i in triggers)
        edits[identity] = decision
    return edits


def main():
    if not __debug__:
        raise RuntimeError('Czech correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decisions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    head = git('rev-parse', 'HEAD').decode().strip()
    status = git('status', '--porcelain')
    assert git('branch', '--show-current').strip() == b'main' and not status
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    raw = CHECKPOINT.read_bytes()
    assert raw == git('show', f'{head}:{CHECKPOINT.relative_to(ROOT)}')
    locale = load(raw)['locales']['cs']
    review = locale['independentEditorialReview']
    if review.get('verification') is None:
        raise ValueError('No completed Czech review verification is recorded')
    closure = locale['editorialClosure']['manifest']
    spec_ref = ref(args.decisions.resolve())
    spec = load(pinned(spec_ref))
    assert spec['verification'] == review['verification']
    edits = verified_decisions(spec, closure, review['authorization'])
    assert edits, 'No adjudicated Czech text changes'
    draft = locale['draft']
    bindings = {
        'artifact': draft['compiledLang'], 'verification': draft['verification'],
        'configuration': draft['config'],
        'nativeDisplayDraft': {'authored': draft['nativeAuthored'], 'staticVerification': draft['nativeVerification']},
    }
    result = apply(spec, spec_ref, bindings, closure, edits, output, head, status, preview=args.preview, locale='cs')
    with (output / 'corrections.json').open('xb') as stream:
        stream.write(encode(result))
    print(ref(output / 'corrections.json'))


if __name__ == '__main__':
    main()
