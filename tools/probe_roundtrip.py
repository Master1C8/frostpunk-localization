#!/usr/bin/env python3
"""Build and read back isolated no-op/synthetic archives; never installs them."""
import copy
import gzip
import json
from pathlib import Path
import struct
from frostpunk_assets import DEFAULT_INSTALL, HEADER, RECORD, archive_records, build_lang, digest, file_digest, parse_lang, read_payload, write_json

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'localization/probe'

def build_archive(out, overrides):
 out.mkdir(parents=True,exist_ok=True)
 records=archive_records(DEFAULT_INSTALL,'localizations')
 packed,metadata=bytearray(),{}
 with (DEFAULT_INSTALL/'localizations.dat').open('rb') as src:
  for record in sorted(records,key=lambda x:x['offset']):
   data=overrides.get(record['name'])
   if data is None:data=read_payload(src,record)
   compressed=gzip.compress(data,compresslevel=6,mtime=0)[:-8] if record['compressionFlag'] else data
   metadata[record['name']]=(len(compressed),len(data),len(packed))
   packed.extend(compressed)
 idx=bytearray(HEADER+struct.pack('<Q',len(records)))
 for r in records:
  idx.extend(RECORD.pack(struct.unpack('<I',bytes.fromhex(r['hashLE']))[0],*metadata[r['name']],r['compressionFlag']))
 (out/'localizations.dat').write_bytes(packed)
 (out/'localizations.idx').write_bytes(idx)
 (out/'localizations.str').write_bytes((DEFAULT_INSTALL/'localizations.str').read_bytes())
 with (out/'localizations.dat').open('rb') as output,(DEFAULT_INSTALL/'localizations.dat').open('rb') as original:
  old={r['name']:r for r in records}
  for r in archive_records(out,'localizations'):
   expected=overrides.get(r['name'])
   if expected is None:expected=read_payload(original,old[r['name']])
   assert read_payload(output,r)==expected,r['name']
 return {'decodedResourcesVerified':len(records),'files':{p.name:{'bytes':p.stat().st_size,'sha256':file_digest(p)} for p in out.iterdir()}}

def main():
 source=(ROOT/'localization/assets/localizations/english.lang').read_bytes()
 rows=parse_lang(source);assert build_lang(rows)==source
 no_op=build_archive(OUT/'no-op',{})
 modified=copy.deepcopy(rows)
 selected=next(r for r in modified if r['key']=='UI/Menu/MainPanel/Credits')
 ordinal=selected['ordinal']
 sample='FP-PROBE Aa ắ ő і ї ґ љ џ Ελληνικά العربية فارسی עברית हिन्दी ไทย 臺灣 123'
 selected['value']=sample
 payload=build_lang(modified)
 decoded=parse_lang(payload)
 assert decoded[ordinal]['value']==sample
 for a,b in zip(rows,decoded):
  assert a['key'].encode('utf8','surrogateescape')==b['key'].encode('utf8','surrogateescape')
  if a['ordinal']!=ordinal:assert a['value']==b['value']
 synthetic=build_archive(OUT/'synthetic',{'english.lang':payload})
 report={'schemaVersion':1,'sourceEnglishSha256':digest(source),'noOp':no_op,'synthetic':synthetic,
   'syntheticRecord':{'id':'english.lang:'+str(ordinal),'key':rows[ordinal]['key'],'sample':sample},
   'langByteExactRoundTrip':True,'allKeysPreserved':True,'allOtherValuesPreserved':True,
   'archiveReadback':'passed for all 20 decoded resources in both rebuilt archives',
   'installation':'not modified','runtime':'not-run','rendering':'unverified',
   'boundary':'Exercises local parser, UTF-16 builder, length/offset/deflate writer and independent archive readback. Does not exercise game archive loader or renderer.'}
 write_json(OUT/'roundtrip.json',report)
 print(json.dumps({k:v for k,v in report.items() if k not in ['noOp','synthetic']},ensure_ascii=True,indent=2))

if __name__=='__main__':main()
