"""Resolve explicit editorial regression selectors in canonical occurrence order.

This constructs review sets only. It grants no semantic coverage or acceptance.
"""
import hashlib
import json


def parent_key(key):
    if '/Entries/' in key:
        base, tail = key.split('/Entries/', 1)
        return base+'/Entries/'+tail.split('/')[0]
    if key.startswith('Oneliners/'):
        return key.rsplit('/', 2)[0]
    return key.rsplit('/', 1)[0] if '/' in key else key


def resolve(rows, special, spec):
    by_id = {r['id']: r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError('duplicate source occurrence')
    cases = {c['id']: c for c in special['cases']}
    if len(cases) != len(special['cases']):
        raise ValueError('duplicate special case')
    components = []
    names = set()
    for item in spec['components']:
        if item['id'] in names:
            raise ValueError('duplicate regression component')
        names.add(item['id'])
        selected = set(item.get('sourceIds', []))
        parents = item.get('completeParentsOf', [])
        if not (selected | set(parents)) <= by_id.keys():
            raise ValueError('unknown explicit regression source ID')
        for identity in parents:
            if not isinstance(by_id[identity].get('key'), str):
                raise ValueError('native parent requires source-bound consumer context')
            prefix = parent_key(by_id[identity]['key'])
            selected.update(r['id'] for r in rows if r.get('key') == prefix or (r.get('key') or '').startswith(prefix+'/'))
        for prefix in item.get('prefixes', []):
            matches = [r['id'] for r in rows if r.get('key') == prefix or (r.get('key') or '').startswith(prefix+'/')]
            if not matches:
                raise ValueError('unknown regression prefix: '+prefix)
            selected.update(matches)
        for identity in item.get('specialCases', []):
            if identity not in cases:
                raise ValueError('unknown regression special case')
            selected.update(cases[identity]['sourceIds'])
        if not selected or not selected <= by_id.keys():
            raise ValueError('empty or unknown regression component membership')
        ordered = [r['id'] for r in rows if r['id'] in selected]
        components.append({'id': item['id'], 'rationale': item['rationale'],
                           'sourceIds': ordered, 'count': len(ordered),
                           'idsSha256': hashlib.sha256(('\n'.join(ordered)+'\n').encode()).hexdigest()})
    union = {identity for c in components for identity in c['sourceIds']}
    ids = [r['id'] for r in rows if r['id'] in union]
    return {'components': components, 'sourceIds': ids, 'count': len(ids),
            'idsSha256': hashlib.sha256(('\n'.join(ids)+'\n').encode()).hexdigest(),
            'newlineConvention': 'UTF-8 stable IDs, LF after every ID including final ID',
            'semanticCoverageCredited': 0}


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--spec', required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    spec = json.loads(args.spec.read_bytes())
    inputs = {}
    keys = ['inventory', 'specialScenes']
    if 'nativeInventory' in spec:
        keys.append('nativeInventory')
    for key in keys:
        binding = spec[key]
        raw = (root/binding['path']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != binding['sha256']:
            raise ValueError('regression input fingerprint differs: '+key)
        inputs[key] = raw
    rows = [json.loads(line) for line in inputs['inventory'].splitlines()]
    if 'nativeInventory' in inputs:
        native = [json.loads(line) for line in inputs['nativeInventory'].splitlines()]
        identities = spec['nativeSourceIds']
        if len(identities) != len(set(identities)) or not set(identities) <= {r['id'] for r in native}:
            raise ValueError('duplicate or unknown native regression IDs')
        rows.extend(r for r in native if r['id'] in identities)
    result = resolve(rows, json.loads(inputs['specialScenes']), spec)
    result['inputs'] = {key: spec[key] for key in keys}
    result['specSha256'] = hashlib.sha256(args.spec.read_bytes()).hexdigest()
    print(json.dumps(result, ensure_ascii=True, indent=2))
