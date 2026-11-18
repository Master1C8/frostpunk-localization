#!/usr/bin/env python3
"""Standalone checked installer; no launch, network access, or translation."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda:stream.read(4*1024*1024),b''):h.update(part)
    return h.hexdigest()


def copy(source,target):
    target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    if sys.platform=='darwin':
        result=subprocess.run(['/bin/cp','-c',str(source),str(target)],capture_output=True)
        if result.returncode==0:return
        if target.exists():target.unlink()  # This destination belongs to our stage/backup.
    shutil.copy2(source,target)


def path_in(root,relative):
    p=PurePosixPath(relative)
    if p.is_absolute() or '..' in p.parts or not p.parts or p.parts[0]!='Contents':
        raise ValueError('Unsafe package path')
    path=root.joinpath(*p.parts)
    if root not in path.resolve().parents:raise ValueError('Game path escapes its bundle')
    return path


def value(path,rule):
    if not path.exists() and not path.is_symlink():return None
    if not path.is_file() or path.is_symlink():raise ValueError('Expected a regular bundle file: '+str(path))
    return sha(path)


def state(app,manifest):
    for relative,target in manifest.get('symlinkGuards',{}).items():
        p=app/relative
        if not p.is_symlink() or os.readlink(p)!=target:raise ValueError('Original bundle link differs: '+relative)
    allowed=set(manifest['guards'])|set(manifest['files'])|set(manifest.get('symlinkGuards',{}))
    extras=[str(p.relative_to(app)) for p in app.rglob('*') if (p.is_file() or p.is_symlink()) and p.name!='.DS_Store' and str(p.relative_to(app)) not in allowed]
    if extras:raise ValueError('Unrecognized game files; preserve other mods: '+', '.join(extras[:8]))
    for relative,expected in manifest['guards'].items():
        p=path_in(app,relative)
        if not p.is_file() or sha(p)!=expected:raise ValueError('Unsupported game metadata: '+relative)
    values={relative:value(path_in(app,relative),rule) for relative,rule in manifest['files'].items()}
    if all(values[p]==r['target'] and ('mode' not in r or (path_in(app,p).stat().st_mode&0o777)==r['mode']) for p,r in manifest['files'].items()):return 'installed'
    if all(values[p]==r['source'] for p,r in manifest['files'].items()):return 'original'
    bad=[p for p,r in manifest['files'].items() if values[p]!=r['source']]
    raise ValueError('Unsupported or partial game state; no files changed: '+', '.join(bad))


def verify_signature(app):
    # Stock SDL2/hidapi bundles fail modern strict layout checks unchanged.
    # Verify primary code here; state() independently hashes the complete tree.
    result=subprocess.run(['/usr/bin/codesign','--verify','--ignore-resources',str(app)],capture_output=True,text=True)
    if result.returncode:raise ValueError('Game bundle signature verification failed: '+result.stderr.strip())
    engine=app/'Contents/MacOS/Frostpunk.vn-engine'
    if engine.exists():
        result=subprocess.run(['/usr/bin/codesign','--verify','--strict',str(engine)],capture_output=True,text=True)
        if result.returncode:raise ValueError('Local runtime signature differs: '+result.stderr.strip())


def require_closed(app):
    result=subprocess.run(['/bin/ps','-axo','pid=,comm='],capture_output=True,text=True,check=True)
    names={str(app/'Contents/MacOS/Frostpunk'),str(app/'Contents/MacOS/Frostpunk.original'),str(app/'Contents/MacOS/Frostpunk.vn-engine'),
           str(app/'Contents/Resources/VNLocalizations/Frostpunk.original'),
           str(app/'Contents/Helpers/FrostpunkOriginal.app/Contents/MacOS/Frostpunk')}
    for line in result.stdout.splitlines():
        parts=line.strip().split(None,1)
        if len(parts)==2 and parts[1] in names:raise ValueError('Close this Frostpunk application first (PID '+parts[0]+')')


def apply(app,package,manifest,replace=os.replace):
    app=Path(app).resolve();package=Path(package).resolve()
    require_closed(app)
    if state(app,manifest)=='installed':return {'status':'already installed'}
    verify_signature(app)
    for name,expected in manifest['payloadHashes'].items():
        p=package/name
        if not p.is_file() or sha(p)!=expected:raise ValueError('Package payload differs: '+name)
    plan_hash=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
    backup=app.with_name(app.name+'.VN-backup-'+plan_hash[:10])
    if not backup.exists():backup.mkdir()
    receipt=backup/'receipt.json'
    if receipt.exists() and json.loads(receipt.read_text())['planSha256']!=plan_hash:raise ValueError('Backup belongs to another package')
    stage=Path(tempfile.mkdtemp(prefix='.frostpunk-vn-stage-',dir=app.parent));applied=[];created=[]
    record={'planSha256':plan_hash,'app':str(app),'status':'preparing','applied':[]}
    try:
        for relative,rule in manifest['files'].items():
            source=path_in(app,relative);saved=backup/'original'/relative
            if rule['source'] is not None:
                if saved.exists():
                    if sha(saved)!=rule['source']:raise ValueError('Backup differs: '+relative)
                else:copy(source,saved)
            target=stage/relative
            if 'copySource' in rule:
                copy(path_in(app,rule['copySource']),target)
                if 'append' in rule:
                    with target.open('ab') as out,(package/rule['append']).open('rb') as part:shutil.copyfileobj(part,out)
                if 'appendPickerFont' in rule:
                    from frostpunk_vi_picker_font import extended_sections, write_stored_atlas

                    picker = rule['appendPickerFont']
                    supplement = (package / picker['supplement']).read_bytes()
                    sections = extended_sections(path_in(app, rule['copySource']),
                                                 picker['sourceOffset'], picker['sourcePackedBytes'], supplement)
                    with target.open('ab') as out:
                        write_stored_atlas(out, sections)
                    del sections
            else:copy(package/rule['payload'],target)
            if 'mode' in rule:target.chmod(rule['mode'])
            if value(target,rule)!=rule['target']:raise ValueError('Staged file differs: '+relative)
        record['status']='prepared';receipt.write_text(json.dumps(record,indent=2)+'\n')
        for relative in manifest['files']:
            destination=path_in(app,relative)
            if not destination.parent.exists():created.append(destination.parent)
            destination.parent.mkdir(parents=True,exist_ok=True)
            replace(stage/relative,destination);applied.append(relative)
            record.update(status='applying',applied=list(applied));receipt.write_text(json.dumps(record,indent=2)+'\n')
        if state(app,manifest)!='installed':raise ValueError('Installed state differs')
        verify_signature(app)
        record['status']='installed';receipt.write_text(json.dumps(record,indent=2)+'\n')
        return {'status':'installed','backup':str(backup)}
    except Exception:
        failures=[]
        for relative in reversed(applied):
            destination=path_in(app,relative)
            try:
                if manifest['files'][relative]['source'] is None:destination.unlink()
                else:
                    restored=stage/'restore'/relative;copy(backup/'original'/relative,restored);os.replace(restored,destination)
            except Exception as error:failures.append({'path':relative,'error':str(error)})
        # Empty task-created folders contain no owner data and are harmless to
        # the original seal; remove only those that are actually empty.
        for directory in reversed(created):
            try:directory.rmdir()
            except OSError:pass
        record.update(status='needs recovery' if failures else 'rolled back',rollbackFailures=failures)
        receipt.write_text(json.dumps(record,indent=2)+'\n')
        if not failures:
            if state(app,manifest)!='original':raise RuntimeError('Rollback state differs; preserve backup '+str(backup))
            verify_signature(app)
        raise
    finally:shutil.rmtree(stage)


def main():
    parser=argparse.ArgumentParser(description='Install the separate Frostpunk VN languages listed in this package.')
    parser.add_argument('app',type=Path);parser.add_argument('--apply',action='store_true')
    args=parser.parse_args();app=args.app.resolve();package=Path(__file__).resolve().parent
    if app.suffix.lower()!='.app':raise ValueError('Select the Frostpunk .app bundle')
    manifest=json.loads((package/'manifest.json').read_text())
    if args.apply:print(json.dumps(apply(app,package,manifest),ensure_ascii=False,indent=2))
    else:print(json.dumps({'state':state(app,manifest),'app':str(app)},indent=2))


if __name__=='__main__':
    try:main()
    except Exception as error:print('ERROR: '+str(error),file=sys.stderr);sys.exit(1)
