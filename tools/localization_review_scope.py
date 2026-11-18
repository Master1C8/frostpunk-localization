"""Resolve complete stored-field review scopes without flattening duplicate keys."""

from collections import defaultdict


def index_review_groups(rows):
    """Index each row under its exact key and each slash-delimited ancestor."""
    index = defaultdict(list)
    for row in rows:
        key = row['key']
        index[key].append(row)
        for position, character in enumerate(key):
            if character == '/':
                index[key[:position]].append(row)
    return dict(index)


def complete_review_scope(rows, authored_ids, explicit_groups=None):
    by_id = {row['id']: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError('Duplicate occurrence ID')
    ids = set(authored_ids)
    if not ids or not ids <= by_id.keys():
        raise ValueError('Empty or unknown authored IDs')
    if explicit_groups is None:
        groups = set()
        for identity in ids:
            key = by_id[identity]['key']
            if '/Entries/' not in key:
                raise ValueError('Non-Entries keys require explicit complete groups')
            base, suffix = key.split('/Entries/', 1)
            groups.add(base + '/Entries/' + suffix.split('/')[0])
        groups = sorted(groups)
    else:
        groups = list(explicit_groups)
    covered = resolve_review_groups(rows, groups)
    if {row['id'] for row in covered} != ids:
        raise ValueError('Incomplete group or uncovered authored field')
    # Return occurrences in original order; equal keys remain distinct records.
    return groups, [row for row in rows if row['id'] in ids]


def resolve_review_groups(rows, groups, *, index=None):
    """Return complete stored membership for explicit, disjoint key prefixes."""
    if not groups or len(set(groups)) != len(groups):
        raise ValueError('Empty or duplicate complete groups')
    for group in groups:
        if not isinstance(group, str) or not group or group.startswith('/') or group.endswith('/'):
            raise ValueError('Invalid complete group prefix')
        if any(part in ('', '.', '..') for part in group.split('/')):
            raise ValueError('Invalid complete group prefix')
    if any(a != b and b.startswith(a + '/') for a in groups for b in groups):
        raise ValueError('Overlapping complete groups')
    covered = []
    for group in groups:
        if index is None:
            members = [row for row in rows if row['key'] == group or row['key'].startswith(group + '/')]
        else:
            members = index.get(group)
        if not members:
            raise ValueError('Unknown complete group: ' + group)
        covered.extend(members)
    return covered
