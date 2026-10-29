#!/usr/bin/env python3
"""Bounded, task-owned macOS launch with an already verified copy/home/profile."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import signal
import subprocess
import time
p=argparse.ArgumentParser();p.add_argument('--attempt',type=Path,required=True);p.add_argument('--app',type=Path,required=True);p.add_argument('--deadline',type=int,default=600);args=p.parse_args()
r=args.attempt.resolve();exe=args.app.resolve()/'Contents/MacOS/Frostpunk';profile=r/'game.sb'
assert exe.is_file() and profile.is_file() and (r/'home').is_dir()
assert not (r/'process.json').exists(),'Attempt already submitted; reconcile it rather than resubmitting'
assert r.is_relative_to(Path('/Users/antonkrutov/Desktop/frostpunk/localization/runtime')) if hasattr(r,'is_relative_to') else '/frostpunk/localization/runtime/' in str(r)
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
env=dict(os.environ);env['CFFIXED_USER_HOME']=str(r/'home')
cmd=['/usr/bin/sandbox-exec','-f',str(profile),str(exe),'-novideo','-ultralow']
with (r/'stdout.log').open('wb') as out:
 child=subprocess.Popen(cmd,cwd=exe.parents[1]/'Resources',env=env,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
 receipt={'pid':child.pid,'processGroup':child.pid,'supervisorPid':os.getpid(),'executable':str(exe),'command':cmd,'startedAt':time.time(),
          'homeOverride':env['CFFIXED_USER_HOME'],'profileSha256':sha(profile),'launcherSha256':sha(Path(__file__)),'deadlineSeconds':args.deadline}
 (r/'process.json').write_text(json.dumps(receipt,indent=2)+'\n')
 try:
  while child.poll() is None and not (r/'stop.request').exists() and time.time()-receipt['startedAt']<args.deadline:time.sleep(0.5)
 finally:
  if child.poll() is None:
   os.killpg(child.pid,signal.SIGTERM)
   try:child.wait(timeout=10)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
  receipt.update(exitCode=child.returncode,endedAt=time.time(),cleanup='task-owned process group exited/stopped')
  (r/'process-final.json').write_text(json.dumps(receipt,indent=2)+'\n')
