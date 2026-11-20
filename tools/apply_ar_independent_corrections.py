#!/usr/bin/env python3
"""Apply exact, adjudicated findings from the authorized Arabic review."""
import argparse
from pathlib import Path

from apply_uk_independent_corrections import apply, git, ref
from build_es419_draft import ROOT, encode, load
from build_zh_tw_probe import pinned
from verify_ar_independent_review import verify

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def verified_decisions(spec, closure_ref, auth_ref):
    verified = load(pinned(spec['verification']))
    assert spec['locale'] == 'ar' and spec['closureManifest'] == verified['closureManifest'] == closure_ref
    assert verified['authorization'] == auth_ref
    bindings = {k: verified[k] for k in ('authorization', 'index')}
    replay = verify(closure_ref, *(load(pinned(bindings[k])) for k in ('authorization', 'index')))
    assert verified == {**replay, **bindings} and not replay['clean']
    findings = {r['id']: r for r in replay['findings'] + replay['contextFindings']}
    decisions = {r['id']: r for r in spec['decisions']}
    assert len(decisions) == len(spec['decisions']) and decisions.keys() == findings.keys()
    for identity, decision in decisions.items():
        finding = findings[identity]
        action = decision['decision']
        assert action in ('accept', 'revise', 'reject') and decision['reason'].strip()
        assert decision['reviewedTargetUtf16Sha256'] == finding['reviewedTargetUtf16Sha256']
        assert (action == 'reject') == ('value' not in decision)
        if action != 'reject':
            assert (decision['value'] == finding['suggestedTarget']) == (action == 'accept')
    return {identity: item for identity, item in decisions.items() if item['decision'] != 'reject'}


def draft_bindings(ar):
    draft = ar['draft']
    return {
        'artifact': draft['compiledLang'], 'verification': draft['verification'],
        'configuration': ar['configuration'],
        'nativeDisplayDraft': {'authored': draft['nativeAuthored'], 'staticVerification': draft['nativeStaticVerification']},
    }


def main():
    if not __debug__:
        raise RuntimeError('Correction application requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decisions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    assert ROOT / 'dist' in output.parents and not output.exists()
    head = git('rev-parse', 'HEAD').decode().strip()
    status = git('status', '--porcelain')
    assert git('branch', '--show-current').strip() == b'main'
    assert all(line == b'?? tools/apply_ar_independent_corrections.py' for line in status.splitlines())
    checkpoint = CHECKPOINT.read_bytes()
    assert git('show', f'{head}:{CHECKPOINT.relative_to(ROOT)}') == checkpoint
    ar = load(checkpoint)['locales']['ar']
    closure_ref = ar['semanticAudit']['correctionClosure']['manifest']
    auth_ref = ar['independentEditorialReview']['authorization']
    spec_ref = ref(args.decisions.resolve())
    spec = load(pinned(spec_ref))
    edits = verified_decisions(spec, closure_ref, auth_ref)
    assert edits, 'No adjudicated wording changes to apply'
    report = apply(spec, spec_ref, draft_bindings(ar), closure_ref, edits, output, head, status,
                   preview=args.preview, locale='ar')
    with (output / 'corrections.json').open('xb') as stream:
        stream.write(encode(report))
    print(ref(output / 'corrections.json'))


if __name__ == '__main__':
    main()
