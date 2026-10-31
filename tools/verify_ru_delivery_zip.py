"""Exercise the delivered checker against exact archive bytes in disposable fixtures."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents'


def verify(path, output):
    sha = lambda raw:hashlib.sha256(raw).hexdigest()
    zipped = path.read_bytes()
    checksum = path.with_suffix('.zip.sha256').read_text().split()
    if checksum != [sha(zipped), path.name] or output.exists():
        raise ValueError('Checksum differs or evidence already exists')
    with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
        if archive.testzip() is not None:
            raise ValueError('ZIP CRC differs')
        entries = {name:archive.read(name) for name in archive.namelist()}
        modes = {info.filename:info.external_attr for info in archive.infolist()}
    expected = {'Contents/Resources/localizations.'+ext for ext in ('dat','idx','str')} | {'Contents/MacOS/Frostpunk','manifest.json','README.ru.txt','check_game.py'}
    if set(entries)!=expected or modes['Contents/MacOS/Frostpunk']>>16 & 0o777 != 0o755:
        raise ValueError('Member/mode contract differs')
    manifest = json.loads(entries['manifest.json'])
    old = {name:(ORIGINAL/name).read_bytes() for name in manifest['sourceFiles']}
    new = {name:entries['Contents/'+name] for name in manifest['targetFiles']}
    for values, records in [(old,manifest['sourceFiles']),(new,manifest['targetFiles'])]:
        if any(sha(raw)!=records[name]['sha256'] or len(raw)!=records[name]['bytes'] for name,raw in values.items()):
            raise ValueError('Delivered/original file identity differs')
    results = []
    with tempfile.TemporaryDirectory(prefix='delivery-fixture-',dir=ROOT/'localization/locales/ru/package') as temp:
        base=Path(temp); (base/'manifest.json').write_bytes(entries['manifest.json'])
        (base/'check_game.py').write_bytes(entries['check_game.py'])
        contents=base/'Fixture.app/Contents'
        for name in new:
            (contents/name).parent.mkdir(parents=True,exist_ok=True)
        def write(values):
            for name,raw in values.items():
                (contents/name).write_bytes(raw)
            (contents/'MacOS/Frostpunk').chmod(0o755)
        def check(label,status,reason=None):
            before={name:sha((contents/name).read_bytes()) for name in new if (contents/name).exists()}
            process=subprocess.run([sys.executable,'-B',str(base/'check_game.py'),'--game',str(contents.parent)],capture_output=True,text=True)
            result=json.loads(process.stdout)
            after={name:sha((contents/name).read_bytes()) for name in new if (contents/name).exists()}
            if result['status']!=status or before!=after or process.returncode!=(0 if status in ('supported-original','already-installed') else 2):
                raise ValueError('Delivered checker fixture failed: '+label)
            if reason and result.get('reason')!=reason:
                raise ValueError('Negative fixture failed at wrong boundary')
            results.append({'case':label,'status':status,'reason':result.get('reason'),'exitCode':process.returncode,'exactFourFileHashesUnchanged':True})
        write(old);check('exact original four files','supported-original')
        write(new);check('exact installed four files','already-installed')
        original_native=old['MacOS/Frostpunk'];(contents/'MacOS/Frostpunk').write_bytes(original_native)
        check('mixed original native and localized resources','unsupported','archive hashes differ; preserve this installation and other mods')
        write(new);(contents/'MacOS/Frostpunk').unlink()
        check('missing native file','unsupported','missing or redirected archive')
        write(new);custom=contents/'Resources/custom_localizations.dat';custom.write_bytes(b'task-owned conflict fixture')
        check('nonempty custom localization conflict','needs-review','existing custom localization archive may override the package')
        if custom.read_bytes()!=b'task-owned conflict fixture':raise ValueError('Conflict file changed')
        custom.unlink();(contents/'MacOS/Frostpunk').chmod(0o644)
        check('matching bytes without execute permission','needs-review','native file has no executable permission')
        (contents/'MacOS/Frostpunk').chmod(0o755)
        signature=subprocess.run(['/usr/bin/codesign','--verify','--strict',str(contents/'MacOS/Frostpunk')],capture_output=True)
        if signature.returncode:raise ValueError('Delivered native signature failed')
    # Recreate compression/order/permissions from delivered bytes, without changing source.
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as archive:
        for name in sorted(entries):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.create_system=3;info.external_attr=modes[name]
            archive.writestr(info,entries[name],compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    if buffer.getvalue()!=zipped:raise ValueError('Deterministic ZIP reconstruction differs')
    report={'schemaVersion':1,'status':'passed','package':str(path.relative_to(ROOT)),'sha256':sha(zipped),'bytes':len(zipped),
            'members':len(entries),'checksumExact':True,'zipReconstructionByteExact':True,'shippedCheckerFixtures':results,
            'deliveredNativeStrictCodesignExit':0,'nativeMode':'0755',
            'boundary':'Real delivered checker subprocesses and resource bytes in disposable fixtures; no game loader or original installation is executed.',
            'runtimeVerified':False,'installed':False,'sourceOrSavesModified':False,
            'verifierSha256':sha(Path(__file__).read_bytes())}
    output.write_text(json.dumps(report,ensure_ascii=True,indent=2)+'\n')
    print(json.dumps({'status':'passed','fixtures':len(results),'signature':'strict passed','zipReconstruction':'byte exact','runtime':False}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package',type=Path);parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();verify(args.package.resolve(),args.output.resolve())
