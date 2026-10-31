#!/usr/bin/env python3
"""Read bounded, complete census case records without generating audit decisions.

Only technical key paths with an accompanying exact occurrence ID are omitted.
Contiguous occurrence-ID arrays are rendered as exact inclusive ordinal ranges.
All reviewer-authored conclusions, source quotations and variants remain intact.
Output/counts establish a representation, never a semantic reading or acceptance.
Kinds select historical field names only: some findings contain concrete voice
cases. The495/154 partition is neither a cast count nor a semantic classification.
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
        occurrence = any(isinstance(value.get(field), str) and
                         re.fullmatch(r'english\.lang:\d+', value[field])
                         for field in ('id', 'sourceId'))
        return {key: compact(item) for key, item in value.items()
                if not (key == 'key' and occurrence)}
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
    parser.add_argument('--kind', choices=('cases', 'conclusions'), default='cases',
                        help='Read case mappings or all non-case findings/questions')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.limit < 1 or args.max_chars < 1:
        parser.error('positive limit and max-chars required')
    raw = CATALOG.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA:
        raise ValueError('catalog input differs from accepted census evidence')
    rows = [json.loads(line) for line in raw.splitlines()]
    if args.self_test:
        # A case-level id is not an occurrence ID: preserve its meaningful key.
        finding = rows[521]['reviewerAuthoredEvidence']
        assert finding['id'] == 'malfunction-ui-first-person'
        assert compact(finding)['key'] == finding['key']
        occurrence = {'sourceId': 'english.lang:5899', 'key': 'Generated/path',
                      'role': 'display', 'quote': 'Example'}
        assert compact(occurrence) == {k: v for k, v in occurrence.items() if k != 'key'}
        assert compact(['english.lang:1', 'english.lang:2', 'english.lang:4',
                        'english.lang:3']) == {
                            'exactEnglishOrdinalRanges': [[1, 2], [4, 4], [3, 3]],
                            'count': 4}
        cases = {i for i, row in enumerate(rows)
                 if row['field'] in ('cases', 'speakerCases')}
        conclusions = set(range(len(rows))) - cases
        assert len(cases) == 495 and len(conclusions) == 154
        assert not cases & conclusions and cases | conclusions == set(range(649))
        assert rows[13]['reviewerAuthoredEvidence']['findingId'] == 'outro-narrator-policy-scope'
        assert compact(rows[13]['reviewerAuthoredEvidence'])['proposedAction'] == rows[13]['reviewerAuthoredEvidence']['proposedAction']
        assert rows[452]['field'] == 'findings' and 452 in conclusions
        assert rows[452]['reviewerAuthoredEvidence']['speaker'] == 'Unnamed scouting party'
        print('PASS: actual case-level key retained; occurrence technical path omitted; ID order preserved;495 cases/154 full findings/questions partition the pinned catalog')
        return
    printed = []
    size = 0
    for index, row in enumerate(rows):
        is_case = row['field'] in ('cases', 'speakerCases')
        wanted = is_case if args.kind == 'cases' else not is_case
        if index <= args.after or not wanted:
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
