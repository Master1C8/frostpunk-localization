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
    review = editorial['independentReview']
    replay_ref = review['partialFindingsAdjudication']['contextReferralAuthorPreflight']['authoringReplay']
    adjudication = verify_adjudication(replay_ref)
    replay = load(pinned(replay_ref))
    assert replay['review'] == review['progress'] and replay['closure'] == editorial['dependencyClosure']['manifest']
    independent = None
    if args.apply:
        if not adjudication['coverageComplete']:
            raise ValueError('Complete independent coverage is required before applying corrections')
        chain_ref = review['reviewerAuthorizationChain']
        evidence = load(pinned(chain_ref))
        assert evidence['coverageIndex'] == review['progress']
        scope = replay['closure']
        reviewer = load_verified_reviewer(evidence, scope)
        continuations = [load_verified_reviewer(load(pinned(item)), scope) for item in evidence['continuations']]
        independent = validate(load(pinned(review['progress'])), reviewer, scope, continuations=continuations)
        assert independent['findings'] == adjudication['findings']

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
    report = {
        'locale': 'vi', 'baseCommit': head, 'replay': replay_ref, 'review': review['progress'],
        'closure': replay['closure'], 'previousTarget': replay['before'], 'target': replay['after'],
        'changedLang': adjudication['changedLang'],
        'authoringFiles': replay['authoringFiles'], 'preflight': preflight_ref,
        'independentVerification': independent, 'applied': args.apply,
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
    with (output / 'verification.json').open('xb') as stream:
        stream.write(encode(report))
    print(f"{len(pending)} authoring files, {len(adjudication['changedLang'])} verified LANG changes")


if __name__ == '__main__':
    main()
