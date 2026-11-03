#!/usr/bin/env python3
"""Derive a locally signed runtime from exact source; change signing metadata only."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import subprocess
from sign_ru_native_candidate import verify_signer_changes

def sha(b):return hashlib.sha256(b).hexdigest()
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
source=a.source.read_bytes();expected='0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca'
if sha(source)!=expected:raise ValueError('Unsupported source executable')
if a.output.exists():raise ValueError('New output required')
a.output.mkdir(parents=True);engine=a.output/'Frostpunk.vn-engine';engine.write_bytes(source);engine.chmod(0o755)
ent=a.output/'empty-entitlements.plist';ent.write_bytes(plistlib.dumps({}))
subprocess.run(['codesign','--force','--sign','-','--identifier','vn.revival.frostpunk.runtime','--timestamp=none','--entitlements',str(ent),str(engine)],check=True)
signed=engine.read_bytes();proof=verify_signer_changes(source,signed)
subprocess.run(['codesign','--verify','--strict',str(engine)],check=True)
claims=subprocess.check_output(['codesign','--display','--entitlements',':-',str(engine)],stderr=subprocess.DEVNULL)
if plistlib.loads(claims)!={}:raise ValueError('Runtime retained signing claims')
receipt={'originalSha256':expected,'runtimeSha256':sha(signed),'runtimeBytes':len(signed),'entitlements':{},'preservation':proof,'runtime':'not yet launched'}
(a.output/'build.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
