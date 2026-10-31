#!/usr/bin/env python3
"""Rebind current Russian inputs after the reviewed legacy classification repair.

The stored English identities, values and spans must be unchanged. Historical
receipts stay bound to their original inventory. This never changes target words.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

from frostpunk_source_adjudication import DECISIONS

ROOT = Path(__file__).resolve().parents[1]
OLD_SHA = '462108912a07339d271aed04b73c223bc42ece2af4c7163c0987e735639356eb'
Q = ROOT / 'localization/source/review/held-display-classification-20261031'
sha = lambda b: hashlib.sha256(b).hexdigest()
read = lambda p: json.loads(Path(p).read_bytes())


def verify_inventory_delta(old_raw, new_raw, entries):
    if sha(old_raw) != OLD_SHA:
        raise ValueError('Previous inventory identity differs')
    old = [json.loads(s) for s in old_raw.splitlines()]
    new = [json.loads(s) for s in new_raw.splitlines()]
    if len(old) != len(new) or len(new) != 23475:
        raise ValueError('Inventory membership differs')
    expected = {e['id']:e for e in entries}
    changed = []
    for a,b in zip(old,new):
        if {k:v for k,v in a.items() if k not in ('role','reason','protectedSpans')} != {
            k:v for k,v in b.items() if k not in ('role','reason','protectedSpans')}:
            raise ValueError('Stored English content or identity changed')
        if a == b:
            if a['id'] in expected:
                raise ValueError('Missing reviewed classification change')
            continue
        e = expected.get(a['id'])
        if e is None or a['role'] != 'held-display' or b['role'] != e['role']:
            raise ValueError('Unexpected classification change')
        added = [{'start':0,'end':len(e['protectedPrefix']),'value':e['protectedPrefix'],
                  'kind':'source-deprecation-prefix'}] if e['protectedPrefix'] else []
        if b['protectedSpans'] != sorted(a['protectedSpans']+added,key=lambda s:s['start']):
            raise ValueError('Unrelated protected spans changed')
        if sha(b['value'].encode()) != e['sourceValueSha256'] or b['key'] != e['key']:
            raise ValueError('Adjudicated source binding differs')
        changed.append(a['id'])
    if set(changed) != set(expected) or len(expected) != 485:
        raise ValueError('Classification closure differs')
    return old,new,changed


def replace_inventory_binding(raw, old_sha, new_sha):
    needle = ('"sourceInventorySha256": "'+old_sha+'"').encode()
    replacement = ('"sourceInventorySha256": "'+new_sha+'"').encode()
    if raw.count(needle) != 1:
        raise ValueError('Expected exactly one current inventory binding')
    after = raw.replace(needle,replacement)
    a,b = json.loads(raw),json.loads(after)
    a['sourceInventorySha256']=new_sha
    if a != b:
        raise ValueError('Unrelated current input changed')
    return after


def write_rebind_outputs(pending, frozen, receipt, encoded, write_file=None):
    """Keep a recovery plan before writes; there is no multi-file rollback.

    On failure, written files may be new or incomplete, later files remain old,
    and the completion receipt is absent. Reconcile each planned hash before
    any recovery; a failed observer is not permission to replay this mutation.
    """
    plan=receipt.with_name(receipt.stem+'-plan.json')
    if receipt.exists() or plan.exists():
        raise ValueError('Existing rebind outcome requires reconciliation')
    for p,raw in frozen.items():
        if p.read_bytes()!=raw:raise ValueError('Current input changed during preflight')
    with plan.open('xb') as f:f.write(encoded)
    write_file=write_file or (lambda p,raw:p.write_bytes(raw))
    for p,raw in pending.items():write_file(p,raw)
    with receipt.open('xb') as f:f.write(encoded)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Apply the fully preflighted current-input bindings')
    args=parser.parse_args()
    old_path=ROOT/'localization/source/history'/OLD_SHA/'english-occurrences.jsonl'
    new_path=ROOT/'localization/source/english-occurrences.jsonl'
    old_raw,new_raw=old_path.read_bytes(),new_path.read_bytes()
    old,new,changed=verify_inventory_delta(old_raw,new_raw,read(DECISIONS)['entries'])
    new_sha=sha(new_raw)
    before=read(Q/'before-draft-manifest.json')
    if before['sourceInventorySha256'] != OLD_SHA:
        raise ValueError('Previous Russian build binding differs')
    pending={};frozen={};deltas=[]
    for item in before['batches']:
        p=ROOT/item['path'];raw=p.read_bytes()
        if sha(raw) != item['sha256']:
            raise ValueError('Current batch changed before rebinding: '+item['path'])
        if json.loads(raw)['sourceInventorySha256'] != OLD_SHA:
            raise ValueError('Unexpected current batch inventory')
        pending[p]=replace_inventory_binding(raw,OLD_SHA,new_sha);frozen[p]=raw
    # Credits use a separate immutable span contract and need no inventory rewrite.
    for relative in ['localization/locales/ru/special-cases/intro-subtitles.json','localization/source/special-scenes.json']:
        p=ROOT/relative;raw=p.read_bytes()
        pending[p]=replace_inventory_binding(raw,OLD_SHA,new_sha);frozen[p]=raw
    before_locks=read(Q/'before-preserve-exactly.json')
    after_locks=read(ROOT/'localization/source/preserve-exactly.json')
    a={v['id']:v for v in before_locks['wholeValueLocks']}
    b={v['id']:v for v in after_locks['wholeValueLocks']}
    editable={e['id'] for e in read(DECISIONS)['entries'] if e['role']!='preserve-exactly'}
    if set(a)-set(b) != editable or set(b)-set(a):
        raise ValueError('Unexpected whole-value lock membership change')
    for identity in b:
        if a[identity]['value']!=b[identity]['value']:
            raise ValueError('Retained locked literal changed')
        if a[identity]['role']!=b[identity]['role'] and identity not in set(changed):
            raise ValueError('Unrelated lock role changed')
    if len(b)!=804 or len(editable)!=245:
        raise ValueError('Unexpected protection counts')
    # Build all write bytes and the receipt before any mutation.
    for p,raw in pending.items():
        deltas.append({'path':str(p.relative_to(ROOT)), 'beforeSha256':sha(frozen[p]), 'afterSha256':sha(raw)})
    result={'schemaVersion':1,'previousInventorySha256':OLD_SHA,'sourceInventorySha256':new_sha,
            'historicalInputVersion':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'sourceRowsCompared':23475,'storedContentIdentityAndSpans':'all exact',
            'changedClassificationIds':changed,'newRoles':dict(Counter(r['role'] for r in new)),
            'currentInputBindings':deltas,'russianBatchCount':len(before['batches']),
            'targetWordingChanges':0,'wholeLocksRetained':len(b),'wholeLocksMadeEditable':len(editable),
            'newExactPrefixSpans':239,'unchangedSpecialCaseObjects':True,
            'reuseBoundary':'Only classification/protection and current input fingerprints change. Original source/glossary facts and unchanged target wording remain reusable through exact row comparison; historical receipts keep their original source fingerprints. No new source/semantic/independent/runtime acceptance.'}
    receipt=Q/'classification-rebind.json'
    if receipt.exists():raise ValueError('Classification rebind already recorded; reconcile instead of replaying')
    if not args.apply:
        print(json.dumps({'sourceInventorySha256':new_sha,'plannedWrites':len(pending),'applied':False}))
        return
    encoded=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    write_rebind_outputs(pending,frozen,receipt,encoded)
    print(json.dumps({'sourceInventorySha256':new_sha,'currentInputBindings':len(pending),'russianBatches':len(before['batches']),'classificationChanges':len(changed),'applied':True}))


if __name__=='__main__':main()
