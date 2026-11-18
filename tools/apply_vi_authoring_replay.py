#!/usr/bin/env python3
"""Apply a byte-verified Vietnamese authoring replay after the full independent read."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

import build_es419_draft as builder
from apply_th_semantic_corrections import git
from build_es419_draft import ROOT, encode, load, sha
from build_vi_probe import pinned
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from frostpunk_subtitles import TRACKS, cues, frame
from rebind_source_classification import write_rebind_outputs
from verify_vi_adjudication import verify_adjudication
from verify_vi_independent_review import load_verified_reviewer, reference, validate


def compile_target(output, expected):
    with patch.object(sys, 'argv', [str(builder.__file__), '--output', str(output)]):
        builder.main('vi', 'translation.json')
    receipt = reference(output / 'verification.json')
    build = load(pinned(receipt))
    assert build['compiledLangSha256'] == expected['sha256']
    assert sha((ROOT / build['artifact']).read_bytes()) == expected['sha256']
    assert build['totalRecords'] == 23475 and build['wholeValueLocksChecked'] == 804
    return receipt, build


def changed_special_content(replay, files, frozen, changed, registry_sha):
    old, new = (parse_lang(pinned(replay[key])) for key in ('before', 'after'))
    registry = load(pinned({'path': 'localization/source/special-scenes.json', 'sha256': registry_sha}))
    changed = set(changed)
    cases = {case['id']: [identity for identity in case['sourceIds'] if identity in changed]
             for case in registry['cases']}
    changed_cues = {}
    for i, (_, expected) in TRACKS.items():
        prior, revised = old[i]['value'], new[i]['value']
        assert frame(prior) == frame(revised)
        left, right = cues(prior), cues(revised)
        assert len(left) == len(right) == expected
        edits = [a['index'] for a, b in zip(left, right) if a['text'] != b['text']]
        if edits:
            changed_cues[f'english.lang:{i}'] = edits
    credits = ROOT / 'localization/locales/vi/credits/headings.json'
    spans = []
    if credits in files:
        left = load(frozen[credits])['headingsBySource']
        right = load(files[credits])['headingsBySource']
        assert left.keys() == right.keys()
        contract = load(DEFAULT_CONTRACT.read_bytes())
        spans = [item['id'] for item in contract['editableSpans'] if left[item['source']] != right[item['source']]]
    assert bool(spans) == ('english.lang:330' in changed)
    return {'specialSceneChanges': {key: value for key, value in cases.items() if value},
            'subtitleCueChanges': changed_cues, 'creditSpans': spans}


def main():
    if not __debug__:
        raise RuntimeError('Replay application requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    dist = ROOT / 'dist'
    if output.exists() or output == dist or not output.is_relative_to(dist):
        raise ValueError('Use a fresh output directory under dist/')
    checkpoint = ROOT / 'localization/CHECKPOINT.json'
    checkpoint_raw = checkpoint.read_bytes()
    editorial = load(checkpoint_raw)['vi']['editorial']
    previous = load(pinned(editorial['correctionCycle']))
    cycle = previous['cycle']
    if cycle == 1:
        review = editorial['independentReview']
        replay_ref = review['partialFindingsAdjudication']['contextReferralAuthorPreflight']['authoringReplay']
    else:
        review = editorial['correctionDelta']
        assert review['cycle'] == cycle
        replay_ref = review['partialFindingsAdjudication']['authoringReplay']
    adjudication = verify_adjudication(replay_ref)
    replay = load(pinned(replay_ref))
    assert replay['review'] == review['progress'] and replay['closure'] == editorial['dependencyClosure']['manifest']
    assert previous['newLang'] == replay['before']
    independent = None
    if args.apply:
        if not adjudication['coverageComplete']:
            raise ValueError('Complete independent coverage is required before applying corrections')
        delta_ref = review.get('plan')
        chain_ref = (load(pinned(review['verification']))['reviewerEvidence'] if delta_ref
                     else review['reviewerAuthorizationChain'])
        evidence = load(pinned(chain_ref))
        assert evidence['coverageIndex'] == review['progress']
        scope = replay['closure']
        reviewer = load_verified_reviewer(evidence, scope)
        continuations = [load_verified_reviewer(load(pinned(item)), scope) for item in evidence['continuations']]
        independent = validate(load(pinned(review['progress'])), reviewer, scope, delta_ref,
                               continuations=continuations)
        assert independent['findings'] == adjudication['findings']
        independent.update(reviewIndex=review['progress'], reviewerEvidence=chain_ref, deltaPlan=delta_ref)

    head = git('rev-parse', 'HEAD').decode().strip()
    if args.apply:
        assert git('branch', '--show-current').strip() == b'main'
    authored = ROOT / 'localization/locales/vi'
    frozen = {checkpoint: checkpoint_raw}
    pending = {}
    for file in replay['authoringFiles']:
        path = (ROOT / file['sourcePath']).resolve()
        assert path.is_relative_to(authored) and path.suffix == '.json' and path not in pending
        before = file['beforeSha256']
        if before is None:
            assert not path.exists() and path.parent.is_dir()
        else:
            frozen[path] = path.read_bytes()
            assert sha(frozen[path]) == before
        pending[path] = pinned({'path': file['rehearsalPath'], 'sha256': file['afterSha256']})
        assert pending[path] != frozen.get(path)

    raw_reader = Path.read_bytes

    def overlaid_read(path):
        data = pending.get(path.resolve())
        return data if data is not None else raw_reader(path)

    output.mkdir()
    with patch.object(Path, 'read_bytes', overlaid_read):
        preflight_ref, preflight = compile_target(output / 'preflight', replay['after'])
    rehearsal_build = load(pinned(replay['verification']))
    binding = {key: value for key, value in preflight.items() if key != 'artifact'}
    assert binding == {key: value for key, value in rehearsal_build.items() if key != 'artifact'}
    special = changed_special_content(replay, pending, frozen, adjudication['changedLang'], preflight['registrySha256'])
    assert {key: len(ids) for key, ids in special['specialSceneChanges'].items()} == replay['affectedSpecialCases']
    independent_ref = None
    if independent is not None:
        evidence_path = output / 'independent-verification.json'
        with evidence_path.open('xb') as stream:
            stream.write(encode(independent))
        independent_ref = reference(evidence_path)
    report = {
        'locale': 'vi', 'baseCommit': head, 'replay': replay_ref, 'review': review['progress'],
        'closure': replay['closure'], 'previousTarget': replay['before'], 'target': replay['after'],
        'changedLang': adjudication['changedLang'],
        'authoringFiles': replay['authoringFiles'], 'preflight': preflight_ref,
        'independentVerification': independent_ref, 'applied': args.apply, **special,
    }
    if args.apply:
        assert git('rev-parse', 'HEAD').decode().strip() == head
        assert not git('status', '--porcelain', '--', *(str(path.relative_to(ROOT)) for path in frozen | pending))

        def stage_path(path):
            return path.with_name('.' + path.name + '.vi-review-stage')

        def replace(path, data):
            with stage_path(path).open('xb') as stream:
                stream.write(data)
            if path in frozen:
                assert path.read_bytes() == frozen[path]
            else:
                assert not path.exists()
            stage_path(path).replace(path)

        assert all(not stage_path(path).exists() for path in pending)
        write_rebind_outputs(pending, frozen, output / 'applied.json', encode(report), replace)
        final_ref, final = compile_target(output / 'build', replay['after'])
        assert binding == {key: value for key, value in final.items() if key != 'artifact'}
        assert all(path.read_bytes() == data for path, data in pending.items())
        report['buildVerification'] = final_ref
        report['sourceWrites'] = reference(output / 'applied.json')
        applied = dict(
            previous, **special, cycle=cycle + 1, baseCommit=head, previousClosure=replay['closure'],
            newLang=reference(final['artifact']), buildVerification=final_ref, rebuildVerification=preflight_ref,
            changedLang=adjudication['changedLang'], changedNative=[], sourceWrites=report['sourceWrites'],
            configuration=reference(authored / 'translation.json'),
            independentReview='Previous review verified. Applied correction delta awaiting independent review.',
            previousIndependentVerification=independent_ref,
            runtime='Not run on this corrected artifact.',
        )
        for stale in ('dependencyDecisions', 'explicitInvalidations', 'firstIndependentVerification',
                      'adjudicationVerification'):
            applied.pop(stale, None)
        with (output / 'corrections.json').open('xb') as stream:
            stream.write(encode(applied))
    with (output / 'verification.json').open('xb') as stream:
        stream.write(encode(report))
    print(f"{len(pending)} authoring files, {len(adjudication['changedLang'])} verified LANG changes")


if __name__ == '__main__':
    main()
