#!/usr/bin/env python3
"""Read the exact Vietnamese review scope with complete bilingual parents."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from build_es419_draft import load
from build_vi_probe import pinned
from frostpunk_assets import parse_lang
from prepare_es419_editorial_closure import source_parent
from verify_vi_independent_review import closure_documents, exact_review_scope, reference, scope_output


def parent(key, identity):
    if key is None:
        return identity
    parts = key.split('/')
    if parts[0] == 'Oneliners' and len(parts) == 4:
        return '/'.join(parts[:3])
    return source_parent(key)


def review_groups(rows, offset, limit):
    groups = defaultdict(list)
    for row in rows[offset:]:
        group = parent(row.get('key'), row['id'])
        if group not in groups and len(groups) == limit:
            break
        groups[group].append(row['id'])
    return groups


def bilingual_parents(scope, groups):
    baseline = load(pinned(scope['baseline']))
    binding = load(pinned(baseline['sourceBinding']))
    english, = [item for item in binding['sourceBindings'] if Path(item['path']).name == 'english.lang']
    source = parse_lang(pinned(english))
    target = parse_lang(pinned(scope['target']))
    assert len(source) == len(target) == 23475
    members = defaultdict(list)
    for original, translated in zip(source, target):
        key = original['key']
        ordinal = original['ordinal']
        assert (key, ordinal) == (translated['key'], translated['ordinal'])
        identity = f'english.lang:{ordinal}'
        group = parent(key, identity)
        if group in groups:
            label = key.removeprefix(group + '/') if key != group else key.rsplit('/', 1)[-1]
            members[group].append((identity, label, original['value'], translated['value']))
    return members


def main():
    if not __debug__:
        raise RuntimeError('Review packet preparation requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('offset', type=int)
    parser.add_argument('--closure', type=Path, required=True)
    parser.add_argument('--closure-sha256', required=True)
    parser.add_argument('--delta-plan', type=Path)
    parser.add_argument('--groups', type=int, default=10)
    parser.add_argument('--plan', action='store_true')
    args = parser.parse_args()
    manifest = reference(args.closure)
    if manifest['sha256'] != args.closure_sha256:
        raise ValueError('Review closure differs from the pinned hash')
    delta_ref = reference(args.delta_plan) if args.delta_plan else None
    scope, closure, mandatory = closure_documents(manifest)
    review_ids, _ = exact_review_scope(manifest, scope, closure, delta_ref)
    all_rows = [load(line) for line in scope_output(manifest, scope, 'review-rows.jsonl').splitlines()]
    by_id = {row['id']: row for row in all_rows}
    assert len(all_rows) == len(by_id) and list(by_id) == closure['closureIds']
    review = [by_id[identity] for identity in review_ids]
    if args.groups < 1 or not 0 <= args.offset < len(review):
        raise ValueError('Packet bounds are outside the exact review scope')
    groups = review_groups(review, args.offset, args.groups)
    active = {identity for ids in groups.values() for identity in ids}
    end = args.offset + len(active)
    label = 'Delta' if delta_ref else 'Closure'
    print(f'{label} offsets [{args.offset},{end}), {len(active)} review units, {len(active & mandatory)} mandatory.')
    if args.plan:
        for group, ids in groups.items():
            print(len(ids), ids[0], ids[-1], group)
        return
    parents = bilingual_parents(scope, groups)
    for group, ids in groups.items():
        print('\n' + group)
        members = parents[group]
        if not members:
            assert len(ids) == 1 and ids[0].startswith('native.')
            row = by_id[ids[0]]
            members = [(row['id'], row['role'], row['source'], row['target'])]
        assert set(ids) <= {item[0] for item in members}
        for identity, field, english, vietnamese in members:
            tag = 'R' if identity in active else 'C'
            if tag == 'R':
                row = by_id[identity]
                assert (english, vietnamese) == (row['source'], row['target'])
            print(tag, identity, field, json.dumps(english, ensure_ascii=False),
                  json.dumps(vietnamese, ensure_ascii=False), sep='\t')


if __name__ == '__main__':
    main()
