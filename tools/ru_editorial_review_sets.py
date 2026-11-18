"""Deterministic semantic-audit closure/delta sets; no language verdicts."""
import hashlib
import re


def ids_hash(ids):
    return hashlib.sha256(('\n'.join(ids)+'\n' if ids else '').encode()).hexdigest()


def compare_corpora(baseline, current):
    order = [r['id'] for r in baseline]
    if len(order) != len(set(order)) or [r['id'] for r in current] != order:
        raise ValueError('Full semantic restart: source ID alignment changed')
    for before, after in zip(baseline, current):
        for key in ('source', 'sourceUtf16Sha256', 'role', 'key', 'sourceSpan'):
            if before.get(key) != after.get(key):
                raise ValueError('Full semantic restart: source content/role/context changed')
        for row in (before, after):
            for key in ('source', 'target'):
                actual = hashlib.sha256(row[key].encode('utf-16le', 'surrogatepass')).hexdigest()
                if row[key+'Utf16Sha256'] != actual:
                    raise ValueError('Review-row value fingerprint differs')
    return [a['id'] for a, b in zip(baseline, current) if a['target'] != b['target']]


def build_closure(baseline, current, plan, mandatory):
    changed = compare_corpora(baseline, current)
    order = [r['id'] for r in current]
    by_id = {r['id']: r for r in current}
    before = {r['id']: r for r in baseline}
    known = set(order)
    def checked(values):
        result = set(values)
        if not result <= known:
            raise ValueError('Unknown review dependency ID')
        return result
    components = {'changed': set(changed), 'context': checked(plan.get('contextIds', [])),
                  'repetitions': set(), 'concepts-referents-risk': set(),
                  'runtime-bindings': checked(plan.get('runtimeIds', [])),
                  'mandatory-regressions': checked(mandatory),
                  'current-cycle-corrections': checked(plan.get('cycleCorrectedIds', [])),
                  'explicitly-invalidated': checked(plan.get('invalidatedIds', []))}
    # Entries have a declared complete-parent contract; native/context bindings
    # and non-Entries families require explicit source-bound selectors below.
    groups = set(plan.get('completeGroups', []))
    if len(groups) != len(plan.get('completeGroups', [])):
        raise ValueError('Duplicate explicit complete group')
    for identity in changed:
        key = by_id[identity].get('key')
        if key and '/Entries/' in key:
            base, rest = key.split('/Entries/', 1)
            groups.add(base+'/Entries/'+rest.split('/')[0])
    for group in groups:
        if not group or group.endswith('/') or group.startswith('/'):
            raise ValueError('Invalid complete group')
        if any(other != group and other.startswith(group+'/') for other in groups):
            raise ValueError('Overlapping complete groups')
        matches = {r['id'] for r in current if r.get('key') == group or (r.get('key') or '').startswith(group+'/')}
        if not matches:
            raise ValueError('Unknown complete group')
        components['context'].update(matches)
    sources = {by_id[i]['source'] for i in changed}
    targets = {v for i in changed for v in (before[i]['target'], by_id[i]['target'])}
    for row in current:
        if row['source'] in sources or before[row['id']]['target'] in targets or row['target'] in targets:
            components['repetitions'].add(row['id'])
    names = set()
    selector_results = []
    for selector in plan.get('selectors', []):
        if selector['id'] in names or not selector.get('reason', '').strip():
            raise ValueError('Duplicate or unexplained semantic selector')
        names.add(selector['id'])
        selected = checked(selector.get('sourceIds', []))
        source_patterns = [re.compile(p, re.IGNORECASE) for p in selector.get('sourceRegex', [])]
        target_patterns = [re.compile(p, re.IGNORECASE) for p in selector.get('targetRegex', [])]
        for row in current:
            if (any(p.search(row['source']) for p in source_patterns) or
                    any(p.search(value) for p in target_patterns for value in (before[row['id']]['target'], row['target']))):
                selected.add(row['id'])
        if not selected:
            raise ValueError('Empty semantic selector: '+selector['id'])
        components['concepts-referents-risk'].update(selected)
        selector_results.append({'id': selector['id'], 'reason': selector['reason'],
                                 'ids': [i for i in order if i in selected]})
    files = plan.get('contextFiles', [])
    if (len({r['path'] for r in files}) != len(files) or
            any(not r.get('reason', '').strip() or not re.fullmatch(r'[0-9a-f]{64}', r.get('sha256', '')) for r in files)):
        raise ValueError('Duplicate or unexplained context component')
    for identity in changed:
        key = by_id[identity].get('key')
        if key is None and identity not in plan.get('nativeContext', {}):
            raise ValueError('Changed native unit requires explicit consumer context')
        if key and '/Entries/' not in key and not any(key == g or key.startswith(g+'/') for g in groups):
            if not plan.get('standaloneReasons', {}).get(identity, '').strip():
                raise ValueError('Non-Entries edit requires explicit complete group or standalone evidence')
    for identity, context in plan.get('nativeContext', {}).items():
        checked([identity]); checked(context.get('unitIds', []))
        if not context.get('files') or not set(context['files']) <= {r['path'] for r in files}:
            raise ValueError('Native consumer context file missing')
        components['runtime-bindings'].update(context.get('unitIds', []))
    union = set().union(*components.values())
    ids = [i for i in order if i in union]
    return {'schemaVersion': 1, 'changedIds': changed, 'closureIds': ids,
            'changedIdsSha256': ids_hash(changed), 'closureIdsSha256': ids_hash(ids),
            'components': {name: {'ids': [i for i in order if i in values],
                                  'count': len(values), 'idsSha256': ids_hash([i for i in order if i in values])}
                           for name, values in components.items()},
            'selectors': selector_results, 'completeGroups': sorted(groups),
            'nonUnitContext': files, 'semanticCoverageInferred': False,
            'newlineConvention': 'UTF-8 IDs in canonical corpus order, LF after every ID including final'}


def delta_review(order, previous, current, corrected, invalidated, retired_reasons):
    known = set(order)
    for closure in (previous, current):
        ids = closure['closureIds']
        members = set(ids)
        if (len(ids) != len(members) or not members <= known or
                ids != [i for i in order if i in members] or ids_hash(ids) != closure['closureIdsSha256']):
            raise ValueError('Closure list missing, unknown or fingerprint differs; reconstruct or reread full current closure')
    old, new = set(previous['closureIds']), set(current['closureIds'])
    corrected, invalidated = set(corrected), set(invalidated)
    if not corrected <= new or not invalidated <= new:
        raise ValueError('Corrected/invalidated units must belong to current closure')
    removed = old-new
    if set(retired_reasons) != removed or any(not r.strip() for r in retired_reasons.values()):
        raise ValueError('Every removed dependency requires an exact retirement reason')
    selected = corrected | (new-old) | invalidated
    ids = [i for i in order if i in selected]
    return {'reviewIds': ids, 'reviewIdsSha256': ids_hash(ids),
            'correctedIds': [i for i in order if i in corrected],
            'newClosureIds': [i for i in order if i in new-old],
            'explicitlyInvalidatedIds': [i for i in order if i in invalidated],
            'removedDependencyIds': [i for i in order if i in removed],
            'retirementReasons': retired_reasons, 'fullClosureReread': False}
