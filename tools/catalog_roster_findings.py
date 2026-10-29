#!/usr/bin/env python3
"""Copy completed source-reader cases/findings into a version-bound navigation index.

No identity, gender, semantic classification or acceptance is generated here.
"""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'localization/glossary/readiness/2026-10-29'
progress=json.loads((BASE/'progress.json').read_text())
entries=[]
for receipt in progress['completedAssignments']:
    p=BASE/receipt['receipt'];raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==receipt['sha256']
    data=json.loads(raw)['reviewerEvidence']
    for field in ['cases','speakerCases','sourceFindings','findings','missingIdentityFindings','unresolvedQuestions','unresolved']:
        value=data.get(field)
        if not value:continue
        items=value if isinstance(value,list) else [value]
        for index,item in enumerate(items):
            entries.append({'assignment':receipt['assignment'],'receipt':receipt['receipt'],'receiptSha256':receipt['sha256'],'field':field,'itemIndex':index,'reviewerAuthoredEvidence':item})
(BASE/'case-catalog.jsonl').write_text(''.join(json.dumps(e,ensure_ascii=False,separators=(',',':'))+'\n' for e in entries))
summary={'schemaVersion':1,'completedAssignments':len(progress['completedAssignments']),'reviewedPackets':len(progress['reviewedPackets']),'sourceReadRows':progress['readRowCount'],'catalogItems':len(entries),'scope':'Mechanical aggregation of actual reviewer-authored evidence; not another semantic review, a complete roster or an acceptance decision.','sourceSha256':progress['sourceSha256'],'catalogSha256':hashlib.sha256((BASE/'case-catalog.jsonl').read_bytes()).hexdigest()}
(BASE/'case-catalog-index.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary))
