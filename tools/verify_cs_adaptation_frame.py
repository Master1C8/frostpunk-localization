#!/usr/bin/env python3
"""Check the Adaptation law-tree layout before driving the final Czech native-label route."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

SIZE = (2560, 1656)
AREAS = ((1020, 630, 1160, 750), (1200, 894, 1340, 1014))
MINIMUM = 0.80


def signature(path):
    image = Image.open(path).convert('L')
    if image.size != SIZE:
        raise ValueError(f'Expected a frame of {SIZE[0]}×{SIZE[1]} pixels; got {image.size}')
    result = []
    for area in AREAS:
        patch = image.crop(area)
        detail = np.asarray(patch, dtype=float) - np.asarray(patch.filter(ImageFilter.GaussianBlur(2)), dtype=float)
        result.append(detail.ravel())
    return result


def measure(anchor, candidate):
    scores = []
    for original, actual in zip(signature(anchor), signature(candidate)):
        correlation = float(np.corrcoef(original, actual)[0, 1]) if min(original.std(), actual.std()) > 0.5 else 0.0
        scores.append(round(correlation, 6))
    return {'areas': AREAS, 'scores': scores, 'threshold': MINIMUM, 'matched': min(scores) >= MINIMUM}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--reference-sha256', required=True)
    parser.add_argument('frame', type=Path)
    args = parser.parse_args()
    if hashlib.sha256(args.reference.read_bytes()).hexdigest() != args.reference_sha256:
        raise ValueError('Reference frame differs from the pinned input')
    result = measure(args.reference, args.frame)
    print(json.dumps(result))
    return 0 if result['matched'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
