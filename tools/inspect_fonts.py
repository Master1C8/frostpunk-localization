#!/usr/bin/env python3
"""Inspect, without altering, the actual version-9 bitmap font records."""
from pathlib import Path
import collections
import json
import struct
from frostpunk_assets import Zstd, digest, write_json

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT/'localization/assets/common/fonts'
SAMPLES = {
 'latin': 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyzáéíóúñç',
 'latin_extended': 'ĄąĆćČčĎďĐđĚěĞğİıŁłĹĺŇňŐőŘřŞşȘșȚțŤťŮůŰűŽž',
 'vietnamese': 'ĂăÂâĐđÊêÔôƠơƯưẮằẳẵặấầẩẫậếềểễệốồổỗộớờởỡợứừửữự',
 'cyrillic': 'АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯІіЇїЄєҐґЂђЈјЉљЊњЋћЏџ',
 'greek': 'ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩάέήίόύώϊϋΐΰ',
 'arabic': 'ابتثجحخدذرزسشصضطظعغفقكلمنهويأةإآؤئىَُِّْﻻﻼ',
 'persian': 'پچژگکیهٔ‌',
 'hebrew': 'אבגדהוזחטיכלמנסעפצקרשתךםןףץְָּ',
 'devanagari': 'अआइईउऊऋएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहािीुूृेैोौ्ंँः',
 'thai': 'กขคงจฉชซญฎฏฐฑฒณดตถทนบปผฝพฟภมยรลวศษสหอฮะาำิีึืุูเแโใไ่้๊๋์',
 'traditional_chinese': '臺灣繁體中文氣鋼鐵蒸汽資源療醫產業劃區學習難度',
}

def main():
 codec=Zstd(); inventory=[json.loads(x) for x in (ROOT/'localization/discovery/resources.jsonl').open()]
 selected=[x for x in inventory if x['archive']=='common' and x['name'].endswith('.binfont')]
 report=[]; glyph_path=ROOT/'localization/discovery/font-glyphs.jsonl'
 with glyph_path.open('w') as out:
  for resource in selected:
   path=ROOT/'localization/assets/common'/resource['name']
   if path.exists(): data=path.read_bytes()
   else:
    path=path.with_suffix(path.suffix+'.zst');data=codec.decompress(path.read_bytes(),resource['uncompressedBytes'])
   magic,version,pages=struct.unpack_from('<III',data)
   if version!=9 or pages>256: raise ValueError('Unexpected bitmap font format')
   heights=struct.unpack_from('<'+'I'*pages,data,12)
   pos=12+4*pages+sum(4096*h*4 for h in heights)
   count,=struct.unpack_from('<I',data,pos);pos+=4
   if pos+32*count+12!=len(data): raise ValueError('Unknown font tail: '+resource['name'])
   glyphs=[]; drawable=[]; sentinel_count=0
   for i in range(count):
    values=struct.unpack_from('<7fHBB',data,pos+32*i)
    glyphs.append(values[7])
    if values[8] == 255:
     sentinel_count += 1
    elif values[8] < pages and values[1] > values[0] and values[3] > values[2]:
     drawable.append(values[7])
    out.write(json.dumps({'font':resource['name'],'ordinal':i,'codepoint':values[7],
      'metrics':list(values[:7]),'page':values[8],'channel':values[9]},separators=(',',':'))+'\n')
   codes=set(drawable)
   tests={group:{'tested':len(set(sample)),'missing':[f'U+{ord(c):04X}' for c in sorted(set(sample)) if ord(c) not in codes]} for group,sample in SAMPLES.items()}
   row={'font':resource['name'],'sha256':digest(data),'version':version,'atlasWidth':4096,'pageHeights':list(heights),
        'glyphRecordOffset':pos,'glyphCount':count,'uniqueCodepointRecords':len(set(glyphs)),'drawableCodepoints':len(codes),'page255Sentinels':sentinel_count,'duplicateCodepoints':count-len(set(glyphs)),
        'tailFloats':list(struct.unpack_from('<3f',data,len(data)-12)), 'exactStructureValidated':True,'sampleCoverage':tests}
   report.append(row)
   print(resource['name'],count,{k:len(v['missing']) for k,v in tests.items()},flush=True)
 write_json(ROOT/'localization/discovery/fonts.json',{'schemaVersion':1,'formatStatus':'all bytes accounted for; runtime interpretation unverified',
   'coverageRule':'Requires page < pageCount and nonempty ink rectangle; page 255 is a non-rendering sentinel. Zero-width controls need formatter tests rather than glyph ink.','sampleSets':SAMPLES,'fonts':report,'glyphsSha256':digest(glyph_path.read_bytes())})

if __name__=='__main__':main()
