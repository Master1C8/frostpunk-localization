#!/usr/bin/env python3
"""Assemble model-authored glossary fields and collect literal evidence candidates.

Matches are a navigation index, never proof of identity, gender, completeness or review.
"""
from pathlib import Path
import csv, hashlib, json, re
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'localization/glossary'
fields=['id','priority','category','term','meaning']
entries=[]
for row in csv.reader((OUT/'entries.tsv').open(),delimiter='\t'):
    if not row or row[0].startswith('#'):continue
    if len(row)!=len(fields):raise ValueError(f'Malformed glossary row: {row[0]}')
    entries.append(dict(zip(fields,row)))
assert len({x['id'] for x in entries})==len(entries)
source=ROOT/'localization/source/english-occurrences.jsonl'
rows=[json.loads(line) for line in source.open()]
evidence=[]
for e in entries:
    variants=e['term'].split(' / ')
    patterns=[re.compile(r'(?<!\w)'+re.escape(v)+r'(?!\w)',re.I) for v in variants]
    hits=[x for x in rows if x['family']!='CREDITS' and any(p.search(x['value']) for p in patterns)]
    labels=[x for x in hits if any(x['value'].strip().casefold()==v.casefold() for v in variants)]
    ranked=sorted(labels,key=lambda x:(x['role'].startswith('held'),x['ordinal']))
    primary=ranked[0] if ranked else (hits[0] if hits else None)
    related=[]
    if primary:
        prefix=primary['key'].rsplit('/',1)[0]+'/'
        related=[x['id'] for x in rows if x['key'] in (prefix+'Desc',prefix+'Description',prefix+'description')]
    evidence.append({'id':e['id'],'primaryCandidate':primary['id'] if primary else None,'relatedCandidates':related,
        'literalOccurrences':[x['id'] for x in hits], 'entrySha256':hashlib.sha256(json.dumps(e,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()})
(OUT/'glossary.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n')
(OUT/'evidence-candidates.json').write_text(json.dumps({'sourceSha256':hashlib.sha256(source.read_bytes()).hexdigest(),
    'scope':'Literal candidate index; not semantic review or a complete speaker inventory.','entries':evidence},indent=2)+'\n')
print(json.dumps({'entries':len(entries),'withoutLiteralMatch':[x['id'] for x in evidence if x['primaryCandidate'] is None]},indent=2))
