#!/usr/bin/env python3
"""Build a detached Vietnamese font/locale probe in a new task-owned app; never launch it."""
import bisect
import argparse
import hashlib
import io
import json
from pathlib import Path
import string
import struct
import subprocess
from zipfile import ZipFile

import numpy as np
from PIL import ImageFont
from build_es419_draft import ROOT, encode, load, sha
from build_th_bitmap_probe import build_bitmap
from build_zh_tw_probe import adapt_archive, pinned
from frostpunk_archive_overlay import append_overrides, engine_gzip, records_from_bytes
from frostpunk_assets import HEADER, RECORD, archive_records, build_lang, names_from_str, parse_lang, read_payload
from frostpunk_custom_locales import custom_project_config, project_font_rules
from frostpunk_language_pack import filename_hash
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL
from sign_ru_native_candidate import verify_signer_changes
from validate_source import validate_target

CONFIG = ROOT/'localization/locales/vi/probe-config.json'
TH = ROOT/'localization/locales/th/config.json'
OUT = ROOT/'dist/vi-synthetic-probe-20261118'
RESOURCE = 'Contents/Resources'
DESC = RESOURCE+'/VNLocalizations/locales.json'
FONT_NAMES = ('NotoSansVNRegular.ttf', 'NotoSansVNBold.ttf')
SAMPLES = {
 7080: ('Generated/DilemmasConfig/Dilemmas/Main Scenario + GAME ENDING EVENTS/Entries/Intro/Description',
        'Ắ Ằ Ẳ Ẵ Ặ Ấ Ầ Ẩ Ẫ Ậ Ế Ề Ể Ễ Ệ Ố Ồ Ổ Ỗ Ộ\n\n'
        'Ớ Ờ Ở Ỡ Ợ Ứ Ừ Ử Ữ Ự Ỳ Ỵ / ắ ặ ấ ậ ế ệ ố ộ ớ ợ ứ ự\n\n'
        'NFC: Ắ ậ / NFD: A\u0306\u0301 a\u0323\u0302 / −40°C 50%'),
 22133: ('UI/Menu/MainPanel/Credits', 'Ắ Ậ Ệ Ộ Ợ Ự'),
 22254: ('UI/Menu/Settings/Resolution', 'Tiếng Việt: Ấ ậ'),
 22539: ('UI/OtherPanels/Population/SpecialistCountTooltip', 'Ắ ậ {Count}/{TotalCount}'),
 22546: ('UI/OtherPanels/Population/WorkerCountTooltip', 'Ớ ợ {Count}/{TotalCount}'),
 22640: ('UI/OtherPanels/Time/DayNumber', 'Ặ {Value}'),
}


def glyphs(path, chars):
    ordered = ''.join(sorted(chars))
    result = load(subprocess.check_output(['hb-shape','--shapers=fallback','--direction=ltr','--no-glyph-names',
                                           '--output-format=json',str(path),ordered]))
    assert len(result)==len(ordered) and [x['cl'] for x in result]==list(range(len(ordered)))
    return {c for c,r in zip(ordered,result) if r['g']}


def verify_bitmap(raw, alphabet):
    _,version,pages,height=struct.unpack_from('<4I',raw)
    assert (version,pages)==(9,1)
    size=4096*height*4
    count,=struct.unpack_from('<I',raw,16+size)
    rows=list(struct.iter_unpack('<7fHBB',raw[20+size:-12]))
    assert count==len(rows)==len(alphabet)
    assert [r[7] for r in rows]==sorted(map(ord,alphabet))
    pixels=np.frombuffer(raw,dtype=np.uint8,count=size,offset=16).reshape(height,4096,4)
    assert not pixels[:,:,3].any()
    for l,r,t,b,advance,dx,dy,code,page,channel in rows:
        assert np.isfinite([advance,dx,dy]).all() and advance>=0 and channel==0
        if code in (32,160):
            assert page==255 and advance>0 and (l,r,t,b)==(0,0,0,0)
        else:
            assert page==0 and 0<=l<r<=4096 and 0<=t<b<=height
            tile=pixels[int(t):int(b),int(l):int(r),:3]
            assert np.all(tile==tile[:,:,:1]) and tile.max()>=128
            assert not (tile[0].any() or tile[-1].any() or tile[:,0].any() or tile[:,-1].any())
    return height


def common_updates(resources, project, fonts):
    idx=bytearray((resources/'common.idx').read_bytes())
    names=names_from_str((resources/'common.str').read_bytes())
    old=archive_records(resources,'common')
    assert list(names)==[filename_hash(r['name']) for r in old]==sorted(names)
    row,=[r for r in old if r['name']=='project.configbin']
    assert row['compressionFlag']==1
    offset=(resources/'common.dat').stat().st_size
    config_tail=engine_gzip(project)
    struct.pack_into('<QQQ',idx,11+row['ordinal']*RECORD.size+4,len(config_tail),len(project),offset)
    tail=bytearray(config_tail)
    records={r['name']:bytes(idx[11+r['ordinal']*RECORD.size:11+(r['ordinal']+1)*RECORD.size]) for r in old}
    for name,data in fonts.items():
        identity=filename_hash(name)
        assert identity not in names
        packed=engine_gzip(data)
        records[name]=RECORD.pack(identity,len(packed),len(data),offset+len(tail),1)
        names[identity]=name
        tail.extend(packed)
    prefix=HEADER+struct.pack('<Q',len(names))
    index=prefix+b''.join(records[name] for _,name in sorted(names.items()))
    strings=prefix+b''.join(struct.pack('<II',key,len(name.encode()))+name.encode() for key,name in sorted(names.items()))
    return old,index,strings,bytes(tail)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUT)
    args = parser.parse_args()
    out = args.output.resolve()
    if not __debug__ or out == ROOT / 'dist' or not out.is_relative_to(ROOT / 'dist') or out.exists():
        raise ValueError('Use enabled assertions and a fresh output directory under dist')
    config=load(CONFIG.read_bytes()); th=load(TH.read_bytes()); locale=config['runtimeIdentity']
    previous=th['probe']['previousLocales']+[th['runtimeIdentity']]
    font_path=ROOT/config['font']['path']; pinned(config['font'])
    assert file_sha(ROOT/config['font']['license'])==config['font']['licenseSha256']
    source={Path(x['path']).name:x for x in th['source']['inputs']}
    english=pinned(source['english.lang']); original_project=pinned(source['project.configbin'])
    base=ROOT/config['baseApp']; require_closed(base)
    with ZipFile(io.BytesIO(pinned(config['basePackage']))) as package:
        manifest=load(package.read('manifest.json')); descriptor=load(package.read('payload/locales.json'))
    assert manifest['runtimeName']=='ThaiVN' and state(base,manifest)=='installed'
    verify_signature(base)
    assert descriptor==load((base/DESC).read_bytes())
    assert list(descriptor['languages'])==[x['name'] for x in previous]
    rows=parse_lang(english); assert len(rows)==23475 and build_lang(rows)==english
    target=[dict(x) for x in rows]
    for i,(key,value) in SAMPLES.items():
        assert rows[i]['key']==key and rows[i]['value'].count('\n')==value.count('\n')
        target[i]['value']=value
    lang=build_lang(target); decoded=parse_lang(lang); validate_target(rows,decoded)
    assert build_lang(decoded)==lang and {a['ordinal'] for a,b in zip(rows,decoded) if a['value']!=b['value']}==SAMPLES.keys()
    archive,pack_hash,preserved=adapt_archive(base/RESOURCE,english,lang,previous,locale)
    assert len(preserved)==23
    before_descriptor=dict(descriptor['languages'])
    descriptor['languages'][locale['name']]={k:locale[k] for k in ('guidHex','referenceLanguage','isoCode')}
    assert all(descriptor['languages'][k]==v for k,v in before_descriptor.items())
    project=custom_project_config(original_project,previous+[locale])
    old_project=custom_project_config(original_project,previous)
    common=archive_records(base/RESOURCE,'common')
    with (base/RESOURCE/'common.dat').open('rb') as stream:
        assert read_payload(stream,next(x for x in common if x['name']=='project.configbin'))==old_project
    expected_roles={r[0][1] for r in project_font_rules(original_project) if r[0][0]=='Russian'}
    assert expected_roles==set(locale['fontFaceOverrides'])
    # Include NFC Vietnamese letters, NFD diagnostic marks, ASCII and prior custom autonyms.
    alphabet=set(string.ascii_letters+string.digits+string.punctuation+' '+''.join(chr(i) for i in range(0x1ea0,0x1efa))+'ĂăÂâĐđÊêÔôƠơƯư')
    autonyms = [row for row in rows if row['key'].startswith('UI/Menu/Settings/LanguageNames/')]
    assert len(autonyms) == 16 and len({row['key'] for row in autonyms}) == 16
    alphabet.update(''.join(row['value'] for row in autonyms))
    alphabet.update(''.join(x['nativeName'] for x in previous+[locale]))
    alphabet.update(''.join(v for _,v in SAMPLES.values()).replace('\n',''))
    primary_coverage=glyphs(font_path,alphabet)
    missing=alphabet-primary_coverage
    supplements=[ROOT/'localization/locales/th/fonts'/name for name in ('NotoSansThaiLooped.ttf','NotoSans-endonyms-subset.ttf','NotoSansArabic-endonyms-subset.ttf','NotoSansKR-endonyms-subset.ttf')]
    sources=load((ROOT/'localization/locales/th/fonts/supplementary-sources.json').read_bytes())
    for item in sources['sources']:
        pinned(item['subset']); pinned(item['license'])
    assert file_sha(supplements[0])==th['probe']['referenceFont']['sha256']
    faces={}
    for path in supplements:
        found=glyphs(path,missing-set(faces))
        face=ImageFont.truetype(str(path),64,layout_engine=ImageFont.Layout.BASIC)
        faces.update({c:face for c in found})
    assert missing<=faces.keys(), sorted(missing-faces.keys())
    fonts={}; heights={}
    for name,weight in zip(FONT_NAMES,(400,700)):
        font=ImageFont.truetype(str(font_path),64,layout_engine=ImageFont.Layout.BASIC)
        font.set_variation_by_axes([weight,100])
        data=build_bitmap(font,alphabet,faces)
        heights[name]=verify_bitmap(data,alphabet)
        fonts['fonts/'+name.lower()+'.binfont']=data
    # Preserve all prior registry names; add two unique sorted names.
    registry=next(r for r in records_from_bytes(archive,'localizations') if r['name']=='fonts.config')
    raw=read_payload(io.BytesIO(archive['localizations.dat']),registry)
    count,=struct.unpack_from('<I',raw); names=raw[4:].split(b'\0'); assert names.pop()==b'' and len(names)==count
    additions=[b'\1'+x.lower().encode() for x in FONT_NAMES]
    assert not set(additions)&set(names) and names==sorted(names)
    updated=struct.pack('<I',count+2)+b'\0'.join(sorted(names+additions))+b'\0'
    archive=append_overrides(archive,'localizations',{'fonts.config':updated})
    rr=next(r for r in records_from_bytes(archive,'localizations') if r['name']=='fonts.config')
    assert read_payload(io.BytesIO(archive['localizations.dat']),rr)==updated
    old,index,strings,tail=common_updates(base/RESOURCE,project,fonts)
    out.mkdir(); app=out/'Frostpunk.app'
    subprocess.run(['/bin/cp','-cRP',str(base),str(app)],check=True);require_closed(app)
    updates={RESOURCE+'/'+name:raw for name,raw in archive.items()}
    updates.update({DESC:encode(descriptor),RESOURCE+'/common.idx':index,RESOURCE+'/common.str':strings})
    for name,raw in updates.items(): (app/name).write_bytes(raw)
    with (app/RESOURCE/'common.dat').open('ab') as f:f.write(tail)
    subprocess.run(['/usr/bin/codesign','--force','--sign','-','--timestamp=none',str(app)],check=True)
    after=archive_records(app/RESOURCE,'common'); by={x['name']:x for x in after}
    assert by.keys()=={x['name'] for x in old}|fonts.keys()
    for row in old:
        if row['name']!='project.configbin':
            assert all(by[row['name']][k]==v for k,v in row.items() if k!='ordinal')
    with (app/RESOURCE/'common.dat').open('rb') as f:
        assert read_payload(f,by['project.configbin'])==project
        for name,data in fonts.items():assert read_payload(f,by[name])==data
    assert all(file_sha(app/name)==sha(raw) for name,raw in updates.items())
    verify_signature(app)
    original=(app/RUNTIME_ORIGINAL).read_bytes(); engine=(app/RUNTIME_ENGINE).read_bytes()
    assert sha(original)==manifest['originalExecutableSha256'] and sha(engine)==manifest['runtimeSha256']
    signer_proof=verify_signer_changes(original,engine)
    with (base/RESOURCE/'common.dat').open('rb') as before, (app/RESOURCE/'common.dat').open('rb') as current:
        for block in iter(lambda:before.read(4*1024*1024),b''):
            assert current.read(len(block))==block
        assert current.read()==tail
    changed_names=[*updates,RESOURCE+'/common.dat','Contents/MacOS/Frostpunk','Contents/_CodeSignature/CodeResources']
    changes={name:file_sha(app/name) for name in changed_names}
    for name,digest in changes.items():
        if name in manifest['guards']: manifest['guards'][name]=digest
        else: manifest['files'][name]['target']=digest
    assert state(app,manifest)=='installed'
    receipt={'status':'static probe assembled; runtime not run','app':str(app.relative_to(ROOT)),
             'configSha256':file_sha(CONFIG),'basePackage':config['basePackage'],'font':config['font'],
             'identity':locale,'langSha256':sha(lang),'packSha256':pack_hash,'changedOrdinals':list(SAMPLES),
             'preservedPayloads':preserved,'previousDescriptors':before_descriptor,'roleMappings':locale['fontFaceOverrides'],
             'atlas':{'codepoints':len(alphabet),'heights':heights,'supplementaryCodepoints':[f'U+{ord(c):04X}' for c in sorted(missing)],
                      'stockAutonymIds':[f"english.lang:{row['ordinal']}" for row in autonyms]},
             'changedFiles':changes,'signerProof':signer_proof,'fullTreeState':'installed',
             'limitations':['Synthetic sample only; not final corpus coverage.','NFD mark placement, runtime mapping and clipping require game observation.',
                            'Stock language-name codepoints are drawable, but Arabic shaping and actual picker behavior remain unverified.',
                            'Native text labels are not translated in this synthetic fixture.','Stock framework strict-signature limitations unchanged.']}
    (out/'receipt.json').write_bytes(encode(receipt))
    print(out/'receipt.json')

if __name__=='__main__': main()
