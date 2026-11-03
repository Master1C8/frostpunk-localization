#!/usr/bin/env python3
"""Freeze the verified independent-language app as a compact reversible package."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile
from ru_vn_installer import sha

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--signed-app',type=Path,required=True)
    parser.add_argument('--source-app',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();app=args.signed_app.resolve();base=args.source_app.resolve();out=args.output.resolve()
    archive=Path(str(out)+'.zip')
    if out.exists() or archive.exists():raise ValueError('New output paths required')
    subprocess.run(['/usr/bin/codesign','--verify','--ignore-resources',str(app)],check=True)
    native='Contents/Resources/VNLocalizations/Frostpunk.original'
    expected='0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca'
    if sha(app/native)!=expected or sha(base/'Contents/MacOS/Frostpunk')!=expected:raise ValueError('Original executable bytes differ')
    binding=ROOT/'localization/locales/ru/binding-vn-20261101'
    data=json.loads((binding/'independent-guid-v2/build.json').read_text())
    common=json.loads((binding/'independent-guid-v1/build.json').read_text())
    for name,record in data['files'].items():
        if sha(app/'Contents/Resources'/name)!=record['sha256']:raise ValueError('Reviewed localization archive differs: '+name)
    if sha(app/'Contents/Resources/common.dat')!=common['commonDatSha256']:raise ValueError('Reviewed common archive differs')
    if sha(app/'Contents/Resources/common.idx')!=common['files']['common.idx']['sha256']:raise ValueError('Reviewed common index differs')
    guards={};links={}
    # Prepare every byte before creating the output directory.
    payload={};files={}
    for name in ('common.dat','common.idx','localizations.dat','localizations.idx','localizations.str'):
        relative='Contents/Resources/'+name
        source=base/relative;target=app/relative;rule={'source':sha(source),'target':sha(target)}
        if name.endswith('.dat'):
            before=source.stat().st_size
            with source.open('rb') as left,target.open('rb') as right:
                while part:=left.read(4*1024*1024):
                    if part!=right.read(len(part)):raise ValueError('Original DAT prefix changed: '+name)
                tail=right.read()
            path='payload/'+name+'.append';payload[path]=tail
            rule.update(copySource=relative,append=path)
        else:
            path='payload/'+name;payload[path]=target.read_bytes();rule['payload']=path
        files[relative]=rule
    files[native]={'source':None,'target':expected,'copySource':'Contents/MacOS/Frostpunk'}
    for relative,name in (
        ('Contents/MacOS/Frostpunk.vn-engine','Frostpunk.vn-engine'),
        ('Contents/Frameworks/VNFrostpunkLanguages.dylib','VNFrostpunkLanguages.dylib'),
        ('Contents/Resources/VNLocalizations/locales.json','locales.json'),
        ('Contents/MacOS/Frostpunk','FrostpunkVNLauncher'),
        ('Contents/_CodeSignature/CodeResources','CodeResources')):
        path='payload/'+name;payload[path]=(app/relative).read_bytes()
        files[relative]={'source':sha(base/relative) if (base/relative).is_file() else None,
                         'target':sha(app/relative),'payload':path}
    from sign_ru_native_candidate import verify_signer_changes
    engine=app/'Contents/MacOS/Frostpunk.vn-engine'
    verify_signer_changes((base/'Contents/MacOS/Frostpunk').read_bytes(),engine.read_bytes())
    if sha(engine)!='e0998be72b476dcae6c562a90a7fcb2d6b136a7723e41128dbe449b9a3ad1adb':
        raise ValueError('Runtime identity differs from the pinned bridge identity')
    subprocess.run(['/usr/bin/codesign','--verify','--strict',str(engine)],check=True)
    for relative in (native,'Contents/MacOS/Frostpunk.vn-engine','Contents/Frameworks/VNFrostpunkLanguages.dylib','Contents/MacOS/Frostpunk'):
        files[relative]['mode']=(app/relative).stat().st_mode&0o777
    installation=json.loads((ROOT/'localization/discovery/installation.json').read_text())
    original_resources={Path(r['path']).name:r['sha256'] for r in installation['files']}
    for path in sorted(base.rglob('*')):
        relative=str(path.relative_to(base))
        if relative in files or path.name=='.DS_Store':continue
        if path.is_symlink():
            if not (app/relative).is_symlink() or os.readlink(path)!=os.readlink(app/relative):raise ValueError('Original symlink changed: '+relative)
            links[relative]=os.readlink(path)
        elif path.is_file():
            expected_hash=sha(path)
            if relative.startswith('Contents/Resources/custom_localizations.'):
                expected_hash=original_resources[path.name]
            if sha(app/relative)!=expected_hash:raise ValueError('Unrelated source file changed: '+relative)
            guards[relative]=expected_hash
    known=set(guards)|set(links)|set(files)
    extras=[str(p.relative_to(app)) for p in app.rglob('*') if (p.is_file() or p.is_symlink()) and p.name!='.DS_Store' and str(p.relative_to(app)) not in known]
    if extras:raise ValueError('Unexpected app files: '+repr(extras))
    manifest={'schemaVersion':1,'game':'Frostpunk','contentVersion':'1.6.1','platform':'GOG macOS x86_64',
              'displayName':'Русский (VN)','runtimeName':'RussianVN','builtInSlotsReplaced':0,
              'runtimeSha256':sha(engine),'originalExecutableSha256':expected,
              'files':files,'guards':guards,'symlinkGuards':links,
              'payloadHashes':{p:hashlib.sha256(b).hexdigest() for p,b in payload.items()}}
    out.mkdir(parents=True)
    for path,raw in payload.items():p=out/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    shutil.copy2(ROOT/'tools/ru_vn_installer.py',out/'install.py')
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=True,indent=2)+'\n')
    (out/'README.txt').write_text('''Frostpunk: independent Russian (VN)
GOG macOS x86_64 content 1.6.1, exact checked base build. macOS 11 or later.

Close Frostpunk. Python 3.9 or later is required for installation.
Check:   python3 install.py "/path/to/Frostpunk.app"
Install: python3 install.py --apply "/path/to/Frostpunk.app"

Open Frostpunk normally. In Settings, select Русский (VN) and Apply.
The official Russian and every other built-in language remain available.
No built-in language identity is borrowed. The loader supports additional GUID
language packs; adding another locale still requires its text/font/config QA.

The original game executable bytes are retained byte exactly in Resources/VNLocalizations.
The runtime engine differs only in derived local signing metadata, with empty
entitlements; all instructions and other pre-signature bytes remain exact.
The new local ad-hoc signature identifies a mod, not publisher approval.
Video, textures, fonts, voices and saves are not replaced. Font selection rules
reuse the game's existing Russian fonts for the independent RussianVN identity.
Four reviewed compiled text labels switch only with the applied VN language.

Installation retains a checksummed sibling .VN-backup directory. It stages all
files first and rolls back an interrupted write reported by the installer.
Filesystem/process loss can still require recovery from that backup; preserve it.
To restore manually with the game closed, copy backup/original/Contents over the
game Contents, then remove only the new files and symlinks listed with null source in
manifest.json. Keep the original game executable from the backup.

Main-menu switching and persistence were tested; full gameplay/visual QA is not
claimed. No online publication, deployment, or video/texture localization included.
The stock SDL2/hidapi framework layout fails current macOS strict bundle checks.
It is retained byte exactly. Primary-code signature and complete-file integrity
are checked independently; this local ad-hoc mod is not a notarized release.
''',encoding='utf-8')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as target:
        for path in sorted(out.rglob('*')):
            if not path.is_file():continue
            info=zipfile.ZipInfo(str(path.relative_to(out)),date_time=(2026,11,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=(0o755 if path.name in ('FrostpunkVNLauncher','VNFrostpunkLanguages.dylib','Frostpunk.vn-engine') else 0o644)<<16
            target.writestr(info,path.read_bytes())
    archive.with_suffix('.zip.sha256').write_text(sha(archive)+'  '+archive.name+'\n')
    receipt={'package':str(archive.relative_to(ROOT)),'sha256':sha(archive),'bytes':archive.stat().st_size,
             'manifestSha256':sha(out/'manifest.json'),'builtInSlotsReplaced':0,'originalNativeSha256':expected,
             'payloads':manifest['payloadHashes'],'status':'assembled; installation/runtime delivery verification pending'}
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':main()
