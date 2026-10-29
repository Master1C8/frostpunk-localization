#!/usr/bin/env python3
"""Build an explicit synthetic-only English override for isolated runtime tests."""
from pathlib import Path
import gzip,json,struct,sys,hashlib
from frostpunk_assets import DEFAULT_INSTALL, HEADER, RECORD, archive_records, parse_lang, build_lang, read_payload, write_json
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'localization/runtime/2026-10-29/packages/custom-overlay-v1'
assert not OUT.exists();OUT.mkdir(parents=True)
source=(ROOT/'localization/assets/localizations/english.lang').read_bytes();rows=parse_lang(source)
samples=[
 ('LATIN','Aa Bb Cc XYZ xyz 123 3/28 2026-10-29'),
 ('LATIN-EXT','Čč Řř Ďď Őő Űű Ăă Șș Țț'),
 ('VI','Ăă Ââ Đđ Êê Ôô Ơơ Ưư ắ ệ ự'),
 ('UK-SR-BG','Іі Її Єє Ґґ Ђђ Љљ Њњ Ћћ Џџ Щщ Ъъ'),
 ('EL','Ελληνικά ΑΒΓ αβγ άέήίόύώ'),
 ('ZH-TW','臺灣 繁體中文 氣 鋼 醫 療 資源'),
 ('AR','العربية ABC 123 (3/28) 2026-10-29'),
 ('FA','فارسی ABC 123 (3/28) 2026-10-29'),
 ('HE','עברית ABC 123 (3/28) 2026-10-29'),
 ('HI','हिन्दी कि क्ष त्र ज्ञ 123'),
 ('TH','ภาษาไทย กิ กุ กั เก้า 123')]
block='<HEADER>\nFP-PROBE HEADER\n<NAME>\n'+'\n'.join(k+'   '+v for k,v in samples)+'\n<HEADER>\nFP-PROBE END\n<BR>\n<BR>\n'
changes=[]
for r in rows:
 if r['key']=='UI/Menu/MainPanel/Credits':r['value']='FP-PROBE';changes.append(r['ordinal'])
 if r['key']=='CREDITS':r['value']=block;changes.append(r['ordinal'])
assert set(changes)=={330,22133}
payload=build_lang(rows)
original=parse_lang(source);decoded=parse_lang(payload)
for a,b in zip(original,decoded):
 assert a['key']==b['key']
 if a['ordinal'] not in changes:assert a['value']==b['value']
entry=next(x for x in archive_records(DEFAULT_INSTALL,'localizations') if x['name']=='english.lang')
compressed=gzip.compress(payload,compresslevel=6,mtime=0)[:-8]
h=struct.unpack('<I',bytes.fromhex(entry['hashLE']))[0]
(OUT/'custom_localizations.dat').write_bytes(compressed)
(OUT/'custom_localizations.idx').write_bytes(HEADER+struct.pack('<Q',1)+RECORD.pack(h,len(compressed),len(payload),0,1))
name=b'english.lang';(OUT/'custom_localizations.str').write_bytes(HEADER+struct.pack('<Q',1)+struct.pack('<II',h,len(name))+name)
records=archive_records(OUT,'custom_localizations')
with (OUT/'custom_localizations.dat').open('rb') as f:assert read_payload(f,records[0])==payload
(OUT/'english.lang').write_bytes(payload)
write_json(OUT/'manifest.json',{'schemaVersion':1,'kind':'synthetic technical probe, not a translated language release','runtimeLocale':'English','publishingLocale':None,
 'sourceSha256':hashlib.sha256(source).hexdigest(),'changedIds':['english.lang:'+str(i) for i in changes],
 'expectedButton':'FP-PROBE','creditsSamples':samples,'creditsText':block,'payloadSha256':hashlib.sha256(payload).hexdigest(),
 'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.glob('custom_localizations.*')},'claim':'Tests direct custom archive override if the engine accepts it; does not establish .lngp format support.'})
print(OUT)
