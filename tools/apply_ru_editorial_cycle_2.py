"""Preflight and apply the seven directly authored second-cycle corrections once."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from frostpunk_assets import parse_lang
from localization_input_fingerprints import verify_authored_inputs
from validate_source import validate_target

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'localization/locales/ru/review/editorial-cycle-2-20261101'


def main():
    sha=lambda raw:hashlib.sha256(raw).hexdigest()
    encode=lambda value:(json.dumps(value,ensure_ascii=True,indent=2)+'\n').encode()
    completed=ROOT/'localization/locales/ru/review/editorial-cycle-1-20261101/evidence/03-independent-diff/completion.json'
    if not completed.is_file():
        raise ValueError('First independent review must complete before frozen inputs change')
    manifest_path=ROOT/'localization/locales/ru/build/draft-manifest.json'
    raw=manifest_path.read_bytes();manifest=json.loads(raw)
    if subprocess.check_output(['git','show','HEAD:'+str(manifest_path.relative_to(ROOT))],cwd=ROOT)!=raw:
        raise ValueError('Current build manifest differs from HEAD before correction')
    inputs=verify_authored_inputs(ROOT,manifest['batches'])
    proposal=json.loads((OUT/'authored-corrections.json').read_bytes())
    if manifest['artifactSha256']!=proposal['baselineLangSha256']:
        raise ValueError('Correction baseline differs')
    source=parse_lang((ROOT/'localization/assets/localizations/english.lang').read_bytes())
    target_raw=(ROOT/manifest['artifact']).read_bytes()
    if sha(target_raw)!=proposal['baselineLangSha256']:
        raise ValueError('Current LANG fingerprint differs')
    target=parse_lang(target_raw)
    documents={};before={};owners={}
    for record in manifest['batches']:
        p=ROOT/record['path'];before[p]=p.read_bytes();documents[p]=json.loads(before[p])
        for identity in documents[p]['translations']:
            if identity in owners:raise ValueError('Duplicate authored ownership')
            owners[identity]=p
    replacements=proposal['translations']
    if len(replacements)!=7:raise ValueError('Correction scope differs')
    outputs={};changes=[]
    suffix=lambda v:[re.search(r'[ \t\r]*$',line).group() for line in v.split('\n')]
    for identity,value in replacements.items():
        ordinal=int(identity.split(':')[1]);p=owners[identity];old=target[ordinal]['value']
        if old!=documents[p]['translations'][identity] or value==old:
            raise ValueError('Authored baseline differs')
        if source[ordinal]['value'].count('\n')!=value.count('\n') or suffix(source[ordinal]['value'])!=suffix(value):
            raise ValueError('Whitespace contract differs')
        text=outputs.get(p,before[p]).decode()
        prefix=json.dumps(identity)+': '
        a=prefix+json.dumps(old,ensure_ascii=False)
        b=prefix+json.dumps(value,ensure_ascii=False)
        if text.count(a)!=1:raise ValueError('Original authored value not uniquely serialized')
        outputs[p]=text.replace(a,b,1).encode()
        documents[p]['translations'][identity]=value
        target[ordinal]['value']=value
        changes.append({'id':identity,'owner':str(p.relative_to(ROOT)),'before':old,'after':value})
    validate_target(source,target)
    for p,value in outputs.items():
        if json.loads(value)!=documents[p] or sha(before[p])!=inputs[str(p.relative_to(ROOT))] or p.read_bytes()!=before[p]:
            raise ValueError('Output or preflight bytes differ')
    backup=OUT/'before-inputs';plan=OUT/'application-plan.json';receipt=OUT/'application-completed.json'
    if any(p.exists() for p in (backup,plan,receipt)):raise ValueError('Existing application outcome requires hash reconciliation')
    evidence={'schemaVersion':1,'changes':changes,'independentCompletionSha256':sha(completed.read_bytes()),
              'files':[{'path':str(p.relative_to(ROOT)),'beforeSha256':sha(before[p]),'afterSha256':sha(value)} for p,value in sorted(outputs.items())],
              'writeBoundary':'All inputs and outputs preflighted; backup/plan first, independent writes, completion last. Not a transaction.'}
    backup.mkdir()
    for p in outputs:(backup/p.name).write_bytes(before[p])
    plan.write_bytes(encode(evidence))
    for p,value in outputs.items():p.write_bytes(value)
    if any(p.read_bytes()!=value for p,value in outputs.items()):raise ValueError('Written batch differs')
    receipt.write_bytes(encode({'status':'applied','langCorrections':7,'batchFiles':len(outputs),'planSha256':sha(plan.read_bytes()),'nativeChanged':False,'rebuild':'pending'}))
    print(json.dumps({'status':'applied','langCorrections':7,'batchFiles':len(outputs),'nativeChanged':False}))


if __name__=='__main__':main()
