#!/usr/bin/env python3
"""Exercise the delivered installer on the exact task-owned installed game fixture.

Resets only manifest-owned files to their verified original bytes, then injects a
failure immediately before the final seal write. Never selects an owner install.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from ru_vn_installer import sha,copy,path_in,require_closed


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--package',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();out=args.output.resolve()
    runtime=ROOT/'localization/runtime/2026-11-01-ru-play'
    app=runtime/'FrostpunkRU.app';base=ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app'
    if out.exists():raise ValueError('New evidence output required')
    extracted=runtime/('delivered-'+args.package.stem)
    require_closed(app)
    with zipfile.ZipFile(args.package) as z:
        for name in z.namelist():
            parts=Path(name).parts
            if name.startswith('/') or '..' in parts:raise ValueError('Unsafe ZIP member')
        if extracted.exists():
            members={n for n in z.namelist() if not n.endswith('/')}
            actual={str(p.relative_to(extracted)) for p in extracted.rglob('*') if p.is_file()}
            if members!=actual or any((extracted/n).read_bytes()!=z.read(n) for n in members):
                raise ValueError('Existing extraction differs; preserve it')
        else:z.extractall(extracted)
    spec=importlib.util.spec_from_file_location('delivered_installer',extracted/'install.py')
    installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)
    manifest=json.loads((extracted/'manifest.json').read_text())
    installer.require_closed(app)
    if installer.state(app,manifest)!='installed':raise ValueError('Only the exact installed task fixture may be reset')
    # Preflight every original before the first mutation. The historical source
    # clone's unrelated synthetic custom archive is never copied.
    originals={}
    for relative,rule in manifest['files'].items():
        if rule['source'] is not None:
            source=base/relative
            if not source.is_file() or sha(source)!=rule['source']:raise ValueError('Original differs: '+relative)
            originals[relative]=source
    for relative in manifest['files']:
        if (runtime/('reset-'+Path(relative).name)).exists():raise ValueError('Unexpected fixture reset stage')
    for relative,rule in manifest['files'].items():
        destination=path_in(app,relative)
        if rule['source'] is None:destination.unlink()
        else:
            staged=runtime/('reset-'+destination.name)
            if staged.exists():raise ValueError('Unexpected fixture reset stage')
            copy(originals[relative],staged);os.replace(staged,destination)
    if installer.state(app,manifest)!='original':raise ValueError('Fixture reset differs')
    installer.verify_signature(app)
    count=0;written=[]
    def failure_between_writes(source,target):
        nonlocal count
        count+=1
        if count==len(manifest['files']):raise OSError('VN delivery verification: injected before final seal write')
        os.replace(source,target);written.append(str(Path(target).relative_to(app)))
    try:installer.apply(app,extracted,manifest,replace=failure_between_writes)
    except OSError as error:
        if str(error)!='VN delivery verification: injected before final seal write':raise
    else:raise AssertionError('Expected injected write failure')
    assert len(written)==len(manifest['files'])-1
    assert installer.state(app,manifest)=='original'
    installer.verify_signature(app)
    first=installer.apply(app,extracted,manifest)
    assert first['status']=='installed'
    assert installer.state(app,manifest)=='installed'
    installer.verify_signature(app)
    before={p:installer.value(path_in(app,p),rule) for p,rule in manifest['files'].items()}
    second=installer.apply(app,extracted,manifest)
    assert second['status']=='already installed'
    assert before=={p:installer.value(path_in(app,p),rule) for p,rule in manifest['files'].items()}
    receipt={'package':str(args.package),'packageSha256':sha(args.package),'manifestSha256':sha(extracted/'manifest.json'),
             'deliveredInstallerSha256':sha(extracted/'install.py'),'app':str(app),
             'initialState':'exact delivered installed fixture','resetState':'complete original file/links guards and primary signature passed',
             'faultInjection':{'successfulWritesBeforeFailure':len(written),'totalWrites':len(manifest['files']),
                               'written':written,'boundary':'before final CodeResources write','rollback':'all original bytes/links and primary signature verified'},
             'firstApply':first,'firstPostcondition':'all target bytes, modes, unchanged guards/links and primary signature passed',
             'secondApply':second,'secondPostcondition':'all target file bytes and symlink targets unchanged',
             'signatureBoundary':'primary code only; original stock SDL2/hidapi layout prevents strict whole-bundle verification',
             'mocks':False,'installedFiles':before,'runtime':'subsequent normal-entry launch required'}
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'status':'passed','receipt':str(out),'writesBeforeRollback':len(written),'firstApply':first['status'],'secondApply':second['status']}))


if __name__=='__main__':main()
