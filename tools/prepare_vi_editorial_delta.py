#!/usr/bin/env python3
"""Prepare the exact next Vietnamese review set from consecutive closures."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load
from build_vi_probe import pinned
from verify_vi_independent_review import closure_documents, correction_delta, reference


def main():
    if not __debug__:
        raise RuntimeError('Delta preparation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--closure', type=Path, required=True)
    parser.add_argument('--previous-verification', type=Path, required=True)
    parser.add_argument('--invalidations', type=Path, required=True,
                        help='JSON object keyed by prior IDs with a reason and pinned evidence per ID')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

    output = (ROOT / args.output).resolve()
    if output.exists() or not output.is_relative_to(ROOT / 'dist'):
        raise ValueError('Use a new delta plan path under dist/')
    current_ref = reference(args.closure)
    previous_review = reference(args.previous_verification)
    invalidations_ref = reference(args.invalidations)
    scope, closure, _ = closure_documents(current_ref)
    if scope['cycle'] < 2:
        raise ValueError('The first cycle uses the full dependency closure')
    plan = {
        'schemaVersion': 1,
        'locale': 'vi',
        'currentClosure': current_ref,
        'previousClosure': load(pinned(scope['corrections']))['previousClosure'],
        'previousVerification': previous_review,
        'invalidationsInput': invalidations_ref,
        'invalidated': load(pinned(invalidations_ref)),
    }
    exact = correction_delta(current_ref, scope, closure, plan, prepare=True)
    with output.open('xb') as stream:
        stream.write(encode({**plan, **exact}))
    print(f"{len(exact['reviewIds'])} exact review IDs, {len(exact['removedDependencyIds'])} retired")


if __name__ == '__main__':
    main()
