#!/usr/bin/env python3
"""Reconcile actual reviewer receipts against immutable census inputs.

This checks identity and declared coverage only; it cannot certify semantic reading.
"""
from pathlib import Path
import argparse,hashlib,json,re
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'localization/glossary/readiness/2026-10-29'
sha=lambda b:hashlib.sha256(b).hexdigest()
inventory=json.loads((BASE/'inventory.json').read_text())
assert sha((ROOT/inventory['source']).read_bytes())==inventory['sourceSha256']
assert sha((ROOT/'localization/glossary/glossary.json').read_bytes())=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
progress=json.loads((BASE/'progress.json').read_text())
parser=argparse.ArgumentParser();parser.add_argument('--completed',nargs='*',default=[]);args=parser.parse_args()
# Only final-notified assignments are admitted; an active writer's new file is not completion.
completed={r['assignment'] for r in progress.get('completedAssignments',[])}|set(args.completed)
receipts=[];packets=[];ids=[]
(BASE/'evidence').mkdir(exist_ok=True)
for assignment in sorted(completed):
    f=BASE/'reviews'/(assignment+'.json')
    match=re.fullmatch(r'census_(\d+)_(\d+)',f.stem)
    if not match:raise ValueError(f'Unknown assignment name: {f.name}')
    start,end=map(int,match.groups());expected=[];packet_meta=[]
    assert 1<=start<=end<=inventory['packetCount'] and end-start<8
    for n in range(start,end+1):
        item=inventory['packets'][n-1];raw=(BASE/item['file']).read_bytes();assert sha(raw)==item['sha256']
        p=json.loads(raw);assert p['sourceSha256']==inventory['sourceSha256']
        expected.extend('english.lang:'+str(row[0]) for g in p['groups'] for row in g['rows'])
        packet_meta.append({'number':n,'sha256':item['sha256']})
    report=json.loads(f.read_text());cov=report.get('coverage',{});raw_text=f.read_text()
    if 'actualReadIds' in cov:actual=cov['actualReadIds']
    elif 'orderedIds' in cov:actual=cov['orderedIds']
    elif 'actualReadIdSet' in cov:
        # Historical receipt uses a precise range with a single explicit exclusion.
        m=re.fullmatch(r'english.lang:(\d+) through english.lang:(\d+) inclusive except english.lang:(\d+)',cov['actualReadIdSet']);assert m
        first,last,exclusion=map(int,m.groups());actual=['english.lang:'+str(i) for i in range(first,last+1) if i!=exclusion]
    elif 'reads' in report:actual=[i for read in report['reads'] for i in read['actualReadIds']]
    elif 'completeRead' in report:actual=report['completeRead']['orderedIds']
    else:raise ValueError(f'Unrecognized coverage shape; inspect without granting credit: {f.name}')
    gap_fields=[]
    for obj in [cov,report.get('completeRead',{}),report]:
        for key in ['unreadAssignedRows','truncatedAssignedRows','unreadOrTruncatedAssignedRows','unreadOrTruncatedPacketGaps','unreadOrTruncated','unreadOrTruncatedGapsWithinAssignedPackets','unreadIds']:
            if key in obj:gap_fields.append((key,obj[key]))
    assert gap_fields and all(value==[] for _,value in gap_fields),f'Unresolved read gaps: {f.name}'
    assert len(actual)==len(set(actual)) and set(actual)==set(expected),f'ID coverage mismatch: {f.name}'
    assert inventory['sourceSha256'] in raw_text and all(m['sha256'] in raw_text for m in packet_meta),f'Unbound input: {f.name}'
    assert not set(actual)&set(ids),f'Overlapping credited assignments: {f.name}'
    kept={k:v for k,v in report.items() if k in ['assignment','scope','reviewer','status','source','sourceGlossaryRawSha256','fixedSourceGlossary','cases','speakerCases','sourceFindings','findings','unresolved','unresolvedQuestions','missingIdentityFindings','namedMentions','namedPersonMentions','namedMentionsAndFalseIdentityCandidates','mentionedOnlyPeople','summary','result','limits','globalReadiness','globalCompleteness','representedVersusNew']}
    compact={'schemaVersion':1,'originalReceipt':str(f.relative_to(ROOT)),'originalReceiptSha256':sha(f.read_bytes()),'sourceSha256':inventory['sourceSha256'],'packets':packet_meta,'declaredCompleteReadIds':actual,'declaredCompleteFields':['reconstructed key','original complete value','recorded role'],'mechanicalResult':'Identity/declared coverage verified, not a semantic acceptance algorithm.','reviewerEvidence':kept}
    target=BASE/'evidence'/f.name;target.write_text(json.dumps(compact,ensure_ascii=False,indent=2)+'\n')
    receipts.append({'assignment':f.stem,'packets':[start,end],'readRows':len(actual),'receipt':str(target.relative_to(BASE)),'sha256':sha(target.read_bytes()),'rawReceiptSha256':sha(f.read_bytes())});packets.extend(range(start,end+1));ids.extend(actual)
progress.update(completedAssignments=receipts,reviewedPackets=sorted(packets),readRowCount=len(ids),semanticStatus='partial; global source/roster acceptance requires full coverage and adjudication')
(BASE/'progress.json').write_text(json.dumps(progress,indent=2)+'\n')
print(json.dumps({'assignments':len(receipts),'packets':len(packets),'ofPackets':inventory['packetCount'],'completeReadRowsDeclaredAndBound':len(ids),'ofRows':inventory['includedRows'],'semanticReadiness':'not inferred by this script'}))
