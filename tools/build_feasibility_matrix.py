#!/usr/bin/env python3
"""Static sample coverage per eligible locale; never claims runtime feasibility."""
from pathlib import Path
import collections
import json
from frostpunk_assets import file_digest, write_json
ROOT=Path(__file__).resolve().parents[1]
BASIC='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
REQUIRED={
'es-419':BASIC+'ÁÉÍÓÚÜÑáéíóúüñ¿¡','zh-TW':'臺灣繁體中文氣鋼鐵蒸汽資源療醫產業劃區學習難度',
'id':BASIC,'nl':BASIC+'éëïöüèêáíóúÉËÏÖÜ','fil':BASIC+'Ññ','sw':BASIC,
'cs':BASIC+'ÁČĎÉĚÍŇÓŘŠŤÚŮÝŽáčďéěíňóřšťúůýž','hu':BASIC+'ÁÉÍÓÖŐÚÜŰáéíóöőúüű',
'ro':BASIC+'ĂÂÎȘȚăâîșț','vi':BASIC+'ĂăÂâĐđÊêÔôƠơƯưẮằẳẵặấầẩẫậếềểễệốồổỗộớờởỡợứừửữự',
'uk':'АБВГҐДЕЄЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯабвгґдеєжзиіїйклмнопрстуфхцчшщьюя',
'bg':'АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЬЮЯабвгдежзийклмнопрстуфхцчшщъьюя',
'sr':'АБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШАБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШ'.lower()+'ЂЈЉЊЋЏ',
'el':'ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩαβγδεζηθικλμνξοπρστυφχψωάέήίόύώϊϋΐΰς',
'ar':'ابتثجحخدذرزسشصضطظعغفقكلمنهويأةإآؤئىَُِّْﻻﻼ',
'fa':'ابتثجحخدذرزسشصضطظعغفقکلمنهویپچژگۀٔ','he':'אבגדהוזחטיכלמנסעפצקרשתךםןףץְָּ',
'hi':'अआइईउऊऋएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहािीुूृेैोौ्ंँः',
'th':'กขคงจฉชซญฎฏฐฑฒณดตถทนบปผฝพฟภมยรลวศษสหอฮะาำิีึืุูเแโใไ่้๊๋์'}
GROUPS={'latin-basic':['es-419','id','nl','fil','sw'],'latin-additions':['cs','hu','ro','vi'],
 'cyrillic':['uk','bg','sr'],'greek':['el'],'traditional-han':['zh-TW'],'arabic-script':['ar','fa'],
 'hebrew':['he'],'devanagari':['hi'],'thai':['th']}

def main():
 font_report=json.loads((ROOT/'localization/discovery/fonts.json').read_text())
 counts={r['font']:len(r['pageHeights']) for r in font_report['fonts']}
 sets=collections.defaultdict(set)
 for line in (ROOT/'localization/discovery/font-glyphs.jsonl').open():
  r=json.loads(line);m=r['metrics']
  if r['page']<counts[r['font']] and m[1]>m[0] and m[3]>m[2]:sets[r['font']].add(r['codepoint'])
 roles=['fonts/robotoslab-regular.ttf.binfont','fonts/robotoslab-bold.ttf.binfont','fonts/playfair.ttf.binfont','fonts/baron.otf.binfont']
 union=set().union(*sets.values());rows=[]
 for group,locales in GROUPS.items():
  for locale in locales:
   required={ord(c) for c in REQUIRED[locale]}
   missing=sorted(required-union)
   rows.append({'locale':locale,'scriptGroup':group,'sample':REQUIRED[locale],'sampleOnlyNotFinalCorpus':True,
     'missingFromEveryShippedFont':[f'U+{c:04X}' for c in missing],
     'fontRoles':{font:{'missingSampleCodepoints':[f'U+{c:04X}' for c in sorted(required-sets[font])]} for font in roles},
     'staticFontStatus':'missing sample glyphs in all fonts' if missing else 'some shipped font has sample glyph ink; role-specific fallback still required',
     'shapingBidi':'not-run','layoutSmallFields':'not-run','gameLoader':'not-run','platform':'macOS 1.6.1 only',
     'overall':'unverified; mass localization gate not passed','next':'verify new language selection, actual font fallback and synthetic sample in the game; repair missing glyphs first if listed'})
 report={'schemaVersion':1,'fontsManifestSha256':file_digest(ROOT/'localization/discovery/fonts.json'),
  'locales':rows,'allLocalesRuntime':'not-run','newLanguageSelection':'native custom-pack fields observed, no custom pack loaded',
  'windows':'not present or tested','caution':'Drawable glyph records still do not prove correct glyph identity, shaping, bidi, readability or clipping.'}
 write_json(ROOT/'localization/probe/feasibility-matrix.json',report)
 for r in rows:print(r['locale'],r['scriptGroup'],'missing from every font',len(r['missingFromEveryShippedFont']))
if __name__=='__main__':main()
