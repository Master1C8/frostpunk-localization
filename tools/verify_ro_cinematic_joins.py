#!/usr/bin/env python3
"""Verify the Romanian Faith and Order Basket 6A condition-dependent joins."""
import argparse
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang

GRAPH = ROOT / 'localization/source/cinematic-structure.json'
GRAPH_SHA256 = 'ec5f8980678666f92e089d04803a870e9af94ab1bce50299d89d6c7db5d4c02b'
BASKETS = {
    'Faith': ('9beda4193901a4a0d2403346c4b80258', {0: [1440, 1438], 1: [1439, 1441]}),
    'Order': ('94410907f219d9ade444903d3252ff7f', {0: [1737, 1739], 1: [1738, 1736]}),
}
ASSEMBLED = {
    0: 'Și, în lupta pentru supraviețuire, am întrecut măsura',
    1: 'Totuși... mă tem că noi am mers prea departe',
}


def verify(target):
    raw_graph = GRAPH.read_bytes()
    if sha(raw_graph) != GRAPH_SHA256:
        raise ValueError('The shared cinematic graph changed. Rebind the exact source joins.')
    graph = load(raw_graph)
    rows = parse_lang(target)
    results = {}
    for name, (guid, expected_ids) in BASKETS.items():
        basket, = [b for b in graph['baskets'] if b['name'] == name]
        entry, = [e for e in basket['entries'] if e['name'].startswith('Basket 6A')]
        observed = {0: [], 1: []}
        for part in entry['parts']:
            for line in part['lines']:
                conditions = [c for c in line['conditions'] if c.get('referenceGuid') == guid]
                if conditions:
                    condition, = conditions
                    if condition['type'] != 'FrostpunkSociotechIsActiveExpression':
                        raise ValueError(f'{name} Basket 6A has an unexpected condition type')
                    observed[condition['flag']].append(int(line['sourceId'].split(':', 1)[1]))
        if observed != expected_ids:
            raise ValueError(f'{name} Basket 6A serialized joins differ from the proof')
        results[name] = {}
        for flag, indices in observed.items():
            selected = [rows[index] for index in indices]
            if [r['ordinal'] for r in selected] != indices:
                raise ValueError(f'{name} Basket 6A LANG order differs')
            assembled = ' '.join(row['value'] for row in selected)
            if assembled != ASSEMBLED[flag]:
                raise ValueError(f'{name} Basket 6A flag {flag} joins the wrong Romanian clauses: {assembled!r}')
            results[name][str(flag)] = {'ordinals': indices, 'assembled': assembled}
    return {'targetSha256': sha(target), 'sourceGraphSha256': GRAPH_SHA256, 'joins': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lang', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = verify(args.lang.read_bytes())
    if args.output is not None:
        assert ROOT / 'dist' in args.output.resolve().parents
        with args.output.open('xb') as stream:
            stream.write(encode(result))
    print('Four source-ordered Romanian Faith and Order Basket 6A joins verified.')


if __name__ == '__main__':
    main()
