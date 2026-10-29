#!/usr/bin/env python3
"""Reproduce an authored glossary-review dependency selector; no semantic claims."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def entries(path):
    raw = path.read_bytes()
    value = json.loads(raw)
    rows = value['entries'] if isinstance(value, dict) else value
    ids = [r['id'] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate entry identity: ' + str(path))
    return raw, rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ('source', 'before', 'after', 'selector', 'output'):
        p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--locale', required=True)
    a = p.parse_args()
    sr, source = entries(a.source)
    br, before = entries(a.before)
    ar, after = entries(a.after)
    selector_raw = a.selector.read_bytes()
    selector = json.loads(selector_raw)
    if a.locale != selector['locale']:
        raise ValueError('Explicit locale differs from selector')
    ids = [x['id'] for x in source]
    if any([x['id'] for x in rows] != ids for rows in (before, after)):
        raise ValueError('Ordered source/before/after IDs differ')
    fields = lambda x: (x['term'], x['meaning'])
    changed = [s['id'] for s, b, c in zip(source, before, after) if fields(b) != fields(c)]
    components = {}
    closure = set(changed)
    for rule in selector['components']:
        selected = set(rule['seedIds'])
        if selected - set(ids):
            raise ValueError('Unknown authored dependency ID')
        pattern = re.compile(rule['pattern'], re.I)
        for s, b, c in zip(source, before, after):
            text = '\n'.join(z[k] for z in (s, b, c) for k in ('term', 'meaning'))
            if pattern.search(text):
                selected.add(s['id'])
        components[rule['name']] = [x for x in ids if x in selected]
        closure.update(selected)
    ordered = [x for x in ids if x in closure]
    listing = lambda rows: ('\n'.join(rows) + ('\n' if rows else '')).encode()
    report = {'schemaVersion': 1, 'locale': a.locale,
              'inputs': {'sourceSha256': sha(sr), 'beforeSha256': sha(br),
                         'afterSha256': sha(ar), 'selectorSha256': sha(selector_raw),
                         'toolSha256': sha(Path(__file__).read_bytes())},
              'changedIds': changed, 'closureIds': ordered, 'components': components,
              'nontranslatableContext': selector['nontranslatableContext'],
              'changedListSha256': sha(listing(changed)),
              'closureListSha256': sha(listing(ordered)),
              'newlineConvention': 'UTF-8 IDs, one per line, LF including final LF',
              'status': 'mechanically selected; actual bilingual and native reads required'}
    a.output.mkdir(parents=True, exist_ok=True)
    outputs = {'closure.json': (json.dumps(report, indent=2) + '\n').encode(),
               'changed-ids.txt': listing(changed), 'closure-ids.txt': listing(ordered)}
    # Preflight all immutable outputs before writing; individual files are the
    # commit boundary. A retry reconciles exact already-written bytes.
    for name, raw in outputs.items():
        path = a.output / name
        if path.exists() and path.read_bytes() != raw:
            raise ValueError('Immutable review output differs: ' + str(path))
    for name, raw in outputs.items():
        path = a.output / name
        if not path.exists():
            path.write_bytes(raw)
    print(f'{len(changed)} changed / {len(ordered)} dependency entries; no semantic acceptance')


if __name__ == '__main__':
    main()
