#!/usr/bin/env python3
"""Build/test the x86_64 language bridge into a new immutable output folder."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
a=p.parse_args();out=a.output.resolve();source=Path(__file__).resolve().parent
if out.exists():raise ValueError('New build output required')
names=['runtime_hook.h','runtime_hook.c','locale_bridge.mm','game_launcher.c','test_runtime_hook.c','hook_fixture.s']
raw={n:(source/n).read_bytes() for n in names}
(out/'source').mkdir(parents=True)
for name,data in raw.items():(out/'source'/name).write_bytes(data)
s=out/'source';arch=['-arch','x86_64','-mmacosx-version-min=11.0']
def run(cmd):subprocess.run(cmd,check=True)
run(['clang',*arch,'-O2','-Wall','-Wextra','-Werror','-c',str(s/'runtime_hook.c'),'-o',str(out/'runtime_hook.o')])
run(['clang++',*arch,'-std=c++17','-dynamiclib','-fobjc-arc','-O2','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-framework','Foundation','-Wl,-install_name,@rpath/VNFrostpunkLanguages.dylib',str(s/'locale_bridge.mm'),str(out/'runtime_hook.o'),'-o',str(out/'VNFrostpunkLanguages.dylib')])
run(['clang',*arch,'-O2','-Wall','-Wextra','-Werror','-framework','CoreFoundation',str(s/'game_launcher.c'),'-o',str(out/'FrostpunkVNLauncher')])
run(['clang',*arch,'-O0',str(s/'test_runtime_hook.c'),str(s/'hook_fixture.s'),str(out/'runtime_hook.o'),'-o',str(out/'test_runtime_hook')])
result=subprocess.run([str(out/'test_runtime_hook')],check=True,capture_output=True,text=True)
run(['codesign','--force','--sign','-','--identifier','vn.revival.frostpunk.languages','--timestamp=none',str(out/'VNFrostpunkLanguages.dylib')])
receipt={'sourceSha256':{n:hashlib.sha256(v).hexdigest() for n,v in raw.items()},'test':result.stdout.strip(),
         'compiler':subprocess.check_output(['clang','--version'],text=True).splitlines()[0],
         'artifacts':{n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ['VNFrostpunkLanguages.dylib','FrostpunkVNLauncher','test_runtime_hook']}}
(out/'build.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
