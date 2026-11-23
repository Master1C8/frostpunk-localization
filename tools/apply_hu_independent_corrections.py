#!/usr/bin/env python3
"""Apply Hungarian wording decisions after full independent review."""
import argparse
from pathlib import Path

from apply_cs_independent_corrections import preserve_whitespace
from apply_uk_independent_corrections import apply, git, ref
from apply_zh_tw_editorial_corrections import indexed
from build_es419_draft import ROOT, encode, load
from prepare_hu_semantic_baseline import fingerprint
from record_hu_editorial_packets import historical_reader, verify_review
from verify_cs_independent_delta import preflight as preflight_delta
from verify_cs_independent_review import preflight
from verify_cs_semantic_adjudication import pinned
from verify_hu_independent_delta import verify as verify_delta

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def verified_decisions(spec, closure_ref, verification_ref):
    verification = load(pinned(verification_ref))
    assert spec['locale'] == 'hu' and spec['closureManifest'] == closure_ref == verification['closureManifest']
    assert spec['verification'] == verification_ref
    closure = load(pinned(closure_ref))
    if closure['cycle'] == 1:
        assert verification == verify_review(closure_ref, verification['reviewReceipts'])
        _, _, values = preflight(closure_ref, 'hu', historical_reader(closure['headAtPreparation']))
    else:
        assert verification == verify_delta(closure_ref, verification['reviewReceipts'])
        assert verification['status'] == 'findings'
        _, _, values = preflight_delta(closure_ref, 'hu')
    findings = indexed(verification['findings'])
    decisions = indexed(spec['decisions'])
    assert decisions.keys() == findings.keys()
    edits = {}
    for identity, decision in decisions.items():
        finding = findings[identity]
        source, prior = values[identity]
        assert decision['sourceUtf16Sha256'] == fingerprint(source)
        assert decision['reviewedTargetUtf16Sha256'] == fingerprint(prior)
        assert decision['reason'].strip()
        action = decision['decision']
        assert action in ('accept', 'revise', 'reject')
        if action == 'reject':
            assert 'value' not in decision
            continue
        value = decision['value']
        assert value != prior and (value == finding['suggestedTarget']) == (action == 'accept')
        preserve_whitespace(identity, prior, value)
        dependencies = set(decision['dependencyIds'])
        assert len(dependencies) == len(decision['dependencyIds'])
        assert set(finding['dependencyIds']) <= dependencies <= values.keys()
        edits[identity] = decision
    for identity, decision in indexed(spec.get('supplementalCorrections', [])).items():
        assert identity in values and identity not in findings
        source, prior = values[identity]
        assert decision['decision'] == 'revise' and decision['reason'].strip()
        assert decision['sourceUtf16Sha256'] == fingerprint(source)
        assert decision['reviewedTargetUtf16Sha256'] == fingerprint(prior)
        assert decision['value'] != prior
        preserve_whitespace(identity, prior, decision['value'])
        dependencies = set(decision['dependencyIds'])
        assert dependencies <= values.keys() and len(dependencies) == len(decision['dependencyIds'])
        triggers = set(decision['becauseOf'])
        assert triggers and triggers <= edits.keys() & findings.keys() and triggers <= dependencies
        assert all(identity in edits[i]['dependencyIds'] for i in triggers)
        edits[identity] = decision
    assert spec.get('creditSpanChanges', {}).keys() <= edits.keys()
    return edits


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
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
    hu = load(raw)['locales']['hu']
    review = hu['independentEditorialReview']
    delta = review.get('deltaReview')
    verification_ref = (delta if delta else review).get('verification')
    if verification_ref is None:
        raise ValueError('No completed Hungarian independent review is recorded')
    closure_ref = (delta if delta else hu['independentReviewInput'])['manifest']
    spec_ref = ref(args.decisions.resolve())
    spec = load(pinned(spec_ref))
    edits = verified_decisions(spec, closure_ref, verification_ref)
    assert edits, 'No adjudicated Hungarian wording changes'
    draft = hu['draft']
    bindings = {
        'artifact': draft['compiledLang'], 'verification': draft['compilation'],
        'configuration': hu['configuration'],
        'nativeDisplayDraft': {'authored': draft['nativeAuthored'], 'staticVerification': draft['nativeVerification']},
    }
    result = apply(spec, spec_ref, bindings, closure_ref, edits, output, head, status,
                   preview=args.preview, locale='hu')
    with (output / 'corrections.json').open('xb') as stream:
        stream.write(encode(result))
    print(ref(output / 'corrections.json'))


if __name__ == '__main__':
    main()
