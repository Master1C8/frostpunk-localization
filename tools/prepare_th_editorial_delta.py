#!/usr/bin/env python3
"""Freeze the exact next independent review set for corrected Thai text."""
import argparse
from collections import defaultdict
from copy import deepcopy
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from prepare_es419_editorial_closure import source_parent
from prepare_es419_review_bundle import json_lines
from prepare_th_editorial_closure import glossary_dependencies, receipt_members
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, compare_corpora, delta_review, ids_hash


def revision_delta(base, prior, current, plan, old, correction, mandatory, audit_receipts, terms, glossary):
    corrected = compare_corpora(prior, current)
    assert corrected and corrected == correction['changedIds']
    changed_from_baseline = set(compare_corpora(base, current))
    order = [row['id'] for row in current]
    current_by = {r['id']:r for r in current}
    prior_by = {r['id']:r for r in prior}
    corrected_set = set(corrected)
    plan = deepcopy(plan)
    plan['cycle'] += 1
    plan['cycleCorrectedIds'] = corrected
    plan['invalidatedIds'] = correction['invalidatedIds']
    assert set(plan['invalidatedIds']) <= set(old['closureIds'])

    prefix_ids = defaultdict(list)
    for row in current:
        key = row.get('key')
        if key:
            parts = key.split('/')
            for end in range(1, len(parts)+1):
                prefix_ids['/'.join(parts[:end])].append(row['id'])
    selected = {}
    for receipt in audit_receipts:
        for group in receipt.get('completeGroups', ()):
            prefix, members = receipt_members(group['prefix'], prefix_ids, current_by)
            assert len(members)==group['records'] and ids_hash(members)==group['orderedIdsSha256'], prefix
            for identity in corrected_set.intersection(members):
                if identity not in selected or len(prefix) > len(selected[identity][0]):
                    selected[identity] = prefix, members

    groups = set(plan['completeGroups'])
    # Entries parents are added by the shared closure builder, so enumerate any
    # broader parent explicitly when these two contracts would overlap.
    auto = {source_parent(current_by[i]['key']) for i in changed_from_baseline
            if '/Entries/' in (current_by[i].get('key') or '')}
    explicit = plan.setdefault('explicitGroupMembership', {})
    context = set(plan.get('contextIds', ()))
    standalone = plan.setdefault('standaloneReasons', {})
    native_context = plan.setdefault('nativeContext', {})
    native_files = [item['path'] for item in plan['contextFiles'] if item['path'].endswith('/role-ledger.json')]
    assert len(native_files) == 1
    for identity in corrected:
        key = current_by[identity].get('key')
        if not key:
            native_context[identity] = {'unitIds': [], 'files': native_files}
            continue
        parent = selected[identity][0] if identity in selected else source_parent(key)
        members = selected[identity][1] if identity in selected else prefix_ids[parent]
        assert identity in members
        if members != prefix_ids[parent]:
            explicit[parent] = members
            context.update(members)
            standalone[identity] = f'Exact audited parent membership bound in contextIds for {parent}.'
        elif parent not in auto:
            groups.add(parent)
    overlapping = {group for group in groups if any(parent.startswith(group+'/') for parent in auto)}
    for group in overlapping:
        members = prefix_ids[group]
        explicit[group] = members
        context.update(members)
        for identity in changed_from_baseline.intersection(members):
            if '/Entries/' not in current_by[identity]['key']:
                standalone[identity] = f'Complete parent membership bound in contextIds for {group}.'
    groups -= overlapping | auto
    plan['completeGroups'] = sorted(g for g in groups if not any(g.startswith(other+'/') for other in groups | auto))
    plan['contextIds'] = [i for i in order if i in context]
    dependencies = set(correction['dependencyIds'])
    assert dependencies <= current_by.keys()
    if dependencies:
        plan['selectors'].append({'id':f"independent-cycle-{plan['cycle']}-dependencies",
                                  'reason':'Exact dependencies bound by adjudicated findings.',
                                  'sourceIds':[i for i in order if i in dependencies]})
    for selector in glossary_dependencies(terms,glossary,prior_by,current,corrected):
        plan['selectors'].append(dict(selector,id=f"independent-cycle-{plan['cycle']}-{selector['id']}"))

    new = build_closure(base,current,plan,mandatory)
    removed = set(old['closureIds']) - set(new['closureIds'])
    former_components = defaultdict(list)
    for category,group in old['components'].items():
        for identity in removed.intersection(group['ids']):
            former_components[identity].append(category)
    retired = {i:'Recomputed component membership no longer includes this ID. Previous membership: '+', '.join(names)
               for i,names in former_components.items()}
    delta = delta_review(order,old,new,corrected,plan['invalidatedIds'],retired)
    review_rows = [dict(current_by[i],baselineTarget=prior_by[i]['target'],
                        baselineTargetUtf16Sha256=prior_by[i]['targetUtf16Sha256']) for i in delta['reviewIds']]
    return plan,new,delta,review_rows


def main():
    if not __debug__:
        raise RuntimeError('Delta preparation requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--current-corpus', type=Path, required=True)
    parser.add_argument('--corrections', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    dist = ROOT/'dist'
    out = args.output.resolve()
    if out.exists() or out == dist or not out.is_relative_to(dist):
        raise ValueError('Use a fresh project dist directory')
    frozen = {}

    def pin(path, sha256=None):
        path = (ROOT/path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        assert sha256 is None or sha(raw) == sha256, path
        return raw

    def ref(path):
        path = (ROOT/path).resolve()
        return {'path':str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path), 'sha256':sha(pin(path))}

    def paired(ref):
        corpus = load(pin(**ref))
        assert corpus['locale']=='th' and corpus['sourceLocale']=='en'
        folder = Path(ref['path']).parent
        rows = list(map(load,pin(folder/'paired-corpus.jsonl',corpus['outputs']['paired-corpus.jsonl']['sha256']).splitlines()))
        assert len(rows)==corpus['records']==23479
        for other in (corpus['source'],corpus['inventory'],corpus['target']):
            pin(**other)
        return corpus,rows

    previous_ref,current_ref,correction_ref = (ref(p) for p in (args.previous,args.current_corpus,args.corrections))
    previous = load(pin(**previous_ref))
    correction = load(pin(**correction_ref))
    assert previous['locale']==correction['locale']=='th' and not correction['preflightOnly']
    assert correction['previousReviewManifest']==previous_ref
    old_outputs = {Path(r['path']).name:r for r in previous['outputs']}
    old = load(pin(old_outputs['closure.json']['path'],old_outputs['closure.json']['sha256']))
    plan = load(pin(old_outputs['closure-plan.json']['path'],old_outputs['closure-plan.json']['sha256']))
    assert previous['cycle']==plan['cycle']
    for record in plan['contextFiles']:
        pin(record['path'],record['sha256'])
    base_ref = previous['baseline']
    base,base_rows = paired(base_ref)
    prior,prior_rows = paired(previous['corrected'] if previous['cycle']==1 else previous['currentCorpus'])
    current,current_rows = paired(current_ref)
    assert base['source']==prior['source']==current['source']==correction['source']
    assert base['inventory']==prior['inventory']==current['inventory']
    assert base['imageTextScope']==prior['imageTextScope']==current['imageTextScope']
    assert correction['beforeLang']==prior['target']==previous['target'] and correction['afterLang']==current['target']
    assert correction['beforeNative']==prior['native']['authored'] and correction['afterNative']==current['native']['authored']
    pin(**current['native']['authored'])
    pin(**current['native']['readbackReceipt'])
    pin(**correction['reviewReceipt'])

    glossary_ref, = [r for r in base['frozenInputs'] if r['path'].endswith('/frostpunk/glossary.json')]
    terms = load(pin(**glossary_ref))
    layer_name = 'glossary-th.json'
    assert base['outputs'][layer_name]==prior['outputs'][layer_name]==current['outputs'][layer_name]
    folder = Path(current_ref['path']).parent
    glossary = load(pin(folder/layer_name,current['outputs'][layer_name]['sha256']))
    assert [row['id'] for row in terms]==list(glossary) and len(glossary)==328
    regs_path = 'mandatory-regressions.json'
    current_regs = load(pin(folder/regs_path,current['outputs'][regs_path]['sha256']))['ids']
    assert len(current_regs)==len(set(current_regs))==current['mandatoryRegressionUnits']
    mandatory = set(current_regs) | set(old['components']['mandatory-regressions']['ids'])
    cp_path = 'localization/CHECKPOINT.json'
    historical = load((ROOT/cp_path).read_bytes())['locales']['th']['editorial']
    prior_receipts = [load(pin(r['path'],r['sha256'])) for r in historical['reviewReceipts']]
    plan,new,delta,review_rows = revision_delta(base_rows,prior_rows,current_rows,plan,old,correction,
                                               mandatory,prior_receipts,terms,glossary)
    pending = {
        out/'closure-plan.json': encode(plan), out/'closure.json': encode(new), out/'delta.json': encode(delta),
        out/'review-rows.jsonl': json_lines(review_rows),
        out/'review-ids.txt': ('\n'.join(delta['reviewIds'])+'\n').encode(),
        out/'closure-ids.txt': ('\n'.join(new['closureIds'])+'\n').encode()}
    assert sha(pending[out/'review-ids.txt'])==delta['reviewIdsSha256']
    for tool in (__file__,'tools/prepare_th_editorial_closure.py','tools/ru_editorial_review_sets.py'):
        pin(tool)
    manifest = {'schemaVersion':1,'locale':'th','cycle':plan['cycle'],'reviewerModel':previous['reviewerModel'],
                'baseline':base_ref,'previousClosure':previous_ref,'previousTarget':prior['target'],
                'currentCorpus':current_ref,'target':current['target'],'corrections':correction_ref,
                'reviewUnits':len(review_rows),'reviewIdsSha256':delta['reviewIdsSha256'],
                'correctedUnits':len(correction['changedIds']),'newClosureUnits':len(new['closureIds']),
                'newClosureIdsSha256':new['closureIdsSha256'],'retiredUnits':len(delta['removedDependencyIds']),
                'mandatoryRegressionUnits':len(mandatory),'mandatoryInDelta':len(mandatory.intersection(delta['reviewIds'])),
                'inputs':[ref(p) for p in sorted(frozen)],
                'outputs':[{'path':str(p.relative_to(ROOT)),'sha256':sha(raw),'bytes':len(raw)} for p,raw in pending.items()]}
    out.mkdir()
    write_rebind_outputs(pending,frozen,out/'manifest.json',encode(manifest))
    print(f"{manifest['reviewUnits']} exact delta rows, {manifest['correctedUnits']} corrected, {manifest['retiredUnits']} retired")


if __name__=='__main__':
    main()
