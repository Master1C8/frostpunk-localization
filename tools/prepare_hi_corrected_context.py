#!/usr/bin/env python3
"""Generate source-bound Hindi branch and count examples for review."""

import argparse
from itertools import product
from pathlib import Path
import re

from build_es419_draft import encode, load
from record_hi_semantic_adjudication import reference
from validate_source import conditional_signature
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


BRANCH = re.compile(
    r'\|#if ([^|]+)\|((?:(?!\|#(?:if|elif|else|endif)\|).)*?)'
    r'(?:\|#else\|((?:(?!\|#(?:if|elif|else|endif)\|).)*?))?\|#endif\|',
    re.DOTALL,
)
COUNT_FIELDS = {
    9502: ('{count}', '{count1}'),
    9599: ('{count}',),
    9982: ('{count}',),
    9994: ('{count_full}',),
    10077: ('{count}',),
    10966: ('{f_rations}', '{wood}', '{steel}'),
    21510: ('{CitizensBelowMaxLevelCount}', '{CitizensOnLowestLevelCount}'),
    22527: ('{Count}',),
    22560: ('{Gathered}', '{Upkeep}', '{Current}'),
    23410: ('{TimeLeft}',),
}


def branch_examples(row):
    source, target = row['source'], row['target']
    controls, _, issues = conditional_signature(source)
    assert controls and not issues, row['id']
    assert conditional_signature(source) == conditional_signature(target), row['id']
    blocks = list(BRANCH.finditer(source))
    names = list(dict.fromkeys(match[1] for match in blocks))
    assert len(blocks) == controls.count('|#endif|')
    variants = []
    for values in product((False, True), repeat=len(names)):
        predicates = dict(zip(names, values))
        pair = {}
        for field, text in (('source', source), ('target', target)):
            pair[field], count = BRANCH.subn(
                lambda match: (match[2] if predicates[match[1]] else match[3]) or '', text,
            )
            assert count == len(blocks) and not conditional_signature(pair[field])[0], row['id']
        variants.append({'predicates': predicates, **pair})
    return {'id': row['id'], 'variants': variants}


def count_examples(row, fields):
    for field in fields:
        assert row['source'].count(field) == row['target'].count(field) == 1, (row['id'], field)
    examples = []
    for base in (0, 1, 2, 21):
        values = {field: str(base + index) for index, field in enumerate(fields)}
        pair = {}
        for side in ('source', 'target'):
            text = row[side]
            for field, value in values.items():
                text = text.replace(field, value)
            pair[side] = text
        examples.append({'inputs': values, **pair})
    return {'id': row['id'], 'variants': examples}


def prepare():
    state = load(CHECKPOINT.read_bytes())['locales']['hi']['editorial']
    build_ref = state['correctionApplication']['verification']
    build = load(read_pinned(build_ref))
    closure_ref = state['dependencyClosure']['manifest']
    closure = load(read_pinned(closure_ref))
    target = closure['correctedLANG']
    assert target['sha256'] == build['correctedLangSha256']
    rows_ref = {
        'path': Path(closure_ref['path']).with_name('review-rows.jsonl'),
        'sha256': closure['outputs']['review-rows.jsonl'],
    }
    rows = {row['id']: row for line in read_pinned(rows_ref).splitlines() if (row := load(line))}
    branch_ids = build['affectedSpecialCases']['FP-COND']['changedIds']
    branches = [branch_examples(rows[identity]) for identity in branch_ids]
    counts = [count_examples(rows[f'english.lang:{ordinal}'], fields) for ordinal, fields in COUNT_FIELDS.items()]
    return {
        'locale': 'hi', 'cycle': closure['cycle'], 'correctedLANG': target, 'closure': closure_ref,
        'buildVerification': build_ref, 'generator': reference(Path(__file__).resolve()),
        'conditionalRecords': len(branches),
        'conditionalVariants': sum(len(item['variants']) for item in branches),
        'countRecords': len(counts), 'countVariants': sum(len(item['variants']) for item in counts),
        'boundary': 'Symbolic examples for review. Live reachability, formatter output, and visual fit require runtime evidence.',
        'branches': branches, 'counts': counts,
    }


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi context generator with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Use a fresh output file under dist.')
    report = prepare()
    with output.open('xb') as file:
        file.write(encode(report))
    print(f'{report["conditionalVariants"]} branch variants and {report["countVariants"]} quantity examples.')


if __name__ == '__main__':
    main()
