#!/usr/bin/env python3
"""Read bounded, complete census case records without generating audit decisions.

Only technical key paths with an accompanying exact occurrence ID are omitted.
Contiguous occurrence-ID arrays are rendered as exact inclusive ordinal ranges.
All reviewer-authored conclusions, source quotations and variants remain intact.
Output/counts establish a representation, never a semantic reading or acceptance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'localization/glossary/readiness/2026-10-29/case-catalog.jsonl'
CATALOG_SHA = '9e959bf9bb5d1dad57f9e4dbda973ccbc160be0e62363b74d7acd1222f71436d'


def compact(value):
    if isinstance(value, dict):
        return {key: compact(item) for key, item in value.items()
                if not (key == 'key' and 'id' in value)}
    if isinstance(value, list):
        if len(value) > 3 and all(isinstance(item, str) and
                re.fullmatch(r'english\.lang:\d+', item) for item in value):
            ordinals = [int(item.split(':')[1]) for item in value]
            ranges = []
            start = end = ordinals[0]
            for ordinal in ordinals[1:]:
                if ordinal == end + 1:
                    end = ordinal
                else:
                    ranges.append([start, end])
                    start = end = ordinal
            ranges.append([start, end])
            return {'exactEnglishOrdinalRanges': ranges, 'count': len(value)}
        return [compact(item) for item in value]
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--after', type=int, default=-1, help='exclusive catalog index')
    parser.add_argument('--limit', type=int, default=12)
    parser.add_argument('--max-chars', type=int, default=12000)
    args = parser.parse_args()
    if args.limit < 1 or args.max_chars < 1:
        parser.error('positive limit and max-chars required')
    raw = CATALOG.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA:
        raise ValueError('catalog input differs from accepted census evidence')
    rows = [json.loads(line) for line in raw.splitlines()]
    printed = []
    size = 0
    for index, row in enumerate(rows):
        if index <= args.after or row['field'] not in ('cases', 'speakerCases'):
            continue
        text = json.dumps({'index': index, 'assignment': row['assignment'],
                           'field': row['field'],
                           'case': compact(row['reviewerAuthoredEvidence'])},
                          ensure_ascii=False, separators=(',', ':'))
        if size + len(text) > args.max_chars:
            if not printed:
                raise ValueError(f'Case {index} needs {len(text)} characters; increase bounded budget or inspect its fields separately')
            break
        print(text)
        printed.append(index)
        size += len(text)
        if len(printed) == args.limit:
            break
    print(json.dumps({'representedIndices': printed, 'characters': size,
                      'catalogSha256': CATALOG_SHA,
                      'nextAfter': printed[-1] if printed else args.after,
                      'semanticReviewClaim': False}))


if __name__ == '__main__':
    main()
