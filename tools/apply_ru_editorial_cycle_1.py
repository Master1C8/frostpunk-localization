"""Apply the coordinator-authored consolidated correction file once, with preflight."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from frostpunk_assets import parse_lang
from localization_input_fingerprints import verify_authored_inputs

ROOT = Path(__file__).resolve().parents[1]
CYCLE = ROOT/'localization/locales/ru/review/editorial-cycle-1-20261101'


def main():
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    encode = lambda value: (json.dumps(value, ensure_ascii=True, indent=2)+'\n').encode()
    manifest_path = ROOT/'localization/locales/ru/build/draft-manifest.json'
    manifest_raw = manifest_path.read_bytes()
    if subprocess.check_output(['git', 'show', 'HEAD:'+str(manifest_path.relative_to(ROOT))], cwd=ROOT) != manifest_raw:
        raise ValueError('Build manifest must match verified HEAD before correction')
    manifest = json.loads(manifest_raw)
    inputs = verify_authored_inputs(ROOT, manifest['batches'])
    proposal = json.loads((CYCLE/'authored-corrections.json').read_bytes())
    if proposal['baselineLangSha256'] != manifest['artifactSha256']:
        raise ValueError('Correction baseline differs')
    source = parse_lang((ROOT/'localization/assets/localizations/english.lang').read_bytes())
    target_raw = (ROOT/manifest['artifact']).read_bytes()
    if sha(target_raw) != proposal['baselineLangSha256']:
        raise ValueError('Target baseline differs')
    target = parse_lang(target_raw)
    replacements = dict(proposal['translations'])
    if len(replacements) != 71:
        raise ValueError('Unexpected authored correction count')
    whitespace = json.loads((ROOT/'localization/locales/ru/audit/semantic-20261101/evidence/02-semantic-review/whitespace-deltas.json').read_bytes())
    if whitespace['newlineCountMismatches'] or len(whitespace['values']) != 40:
        raise ValueError('Unexpected whitespace finding scope')
    for row in whitespace['values']:
        identity = row['id']; ordinal = int(identity.split(':')[1])
        if identity in replacements:
            raise ValueError('Overlapping semantic and whitespace corrections')
        src_lines = source[ordinal]['value'].split('\n')
        dst_lines = target[ordinal]['value'].split('\n')
        if len(src_lines) != len(dst_lines):
            raise ValueError('Whitespace line alignment differs')
        for change in row['changes']:
            index = change['line']-1
            old = re.search(r'[ \t\r]*$', dst_lines[index]).group()
            expected = re.search(r'[ \t\r]*$', src_lines[index]).group()
            if old != change['targetTrailingWhitespace'] or expected != change['sourceTrailingWhitespace']:
                raise ValueError('Whitespace baseline differs')
            dst_lines[index] = dst_lines[index][:len(dst_lines[index])-len(old)] if old else dst_lines[index]
            dst_lines[index] += expected
        replacements[identity] = '\n'.join(dst_lines)
    owners = {}; documents = {}; before = {}
    for batch in manifest['batches']:
        path = ROOT/batch['path']; before[path] = path.read_bytes()
        document = json.loads(before[path]); documents[path] = document
        for identity in document['translations']:
            if identity in owners:
                raise ValueError('Duplicate authored ownership')
            owners[identity] = path
    changes = []
    for identity, replacement in replacements.items():
        ordinal = int(identity.split(':')[1]); path = owners[identity]
        if documents[path]['translations'][identity] != target[ordinal]['value'] or replacement == target[ordinal]['value']:
            raise ValueError('Authored baseline/replacement differs')
        original = source[ordinal]['value']
        if original.count('\n') != replacement.count('\n'):
            raise ValueError('Newline preservation differs: '+identity)
        if [re.search(r'[ \t\r]*$', v).group() for v in original.split('\n')] != [re.search(r'[ \t\r]*$', v).group() for v in replacement.split('\n')]:
            raise ValueError('Line suffix preservation differs: '+identity)
        changes.append({'id': identity, 'owner': str(path.relative_to(ROOT)), 'before': target[ordinal]['value'], 'after': replacement})
        documents[path]['translations'][identity] = replacement
    outputs = {path: encode(documents[path]) for path in {owners[i] for i in replacements}}
    native_path = ROOT/'localization/locales/ru/native-text/authored-v3.json'
    native = json.loads((ROOT/'localization/locales/ru/native-text/authored-v2.json').read_bytes())
    if len(native['edits']) != 4 or native['edits'][1]['target'] != '\u041e\u0422\u0417\u042b\u0412':
        raise ValueError('Native baseline differs')
    native['edits'][1]['target'] = proposal['nativeFeedbackReplacement']
    native['edits'][1]['adaptation'] = 'Six UTF-16 units and zero padding inside the original eight-unit slot; terminator unchanged. Generic response rather than evaluative review.'
    native['status'] = 'Consolidated semantic-review correction candidate; independent diff/runtime acceptance pending'
    plan_path = CYCLE/'application-plan.json'
    receipt_path = CYCLE/'application-completed.json'
    backup_dir = CYCLE/'before-inputs'
    if any(p.exists() for p in (native_path, plan_path, receipt_path, backup_dir)):
        raise ValueError('Existing cycle output requires reconciliation, never replay')
    for path in outputs:
        if path.read_bytes() != before[path] or sha(before[path]) != inputs[str(path.relative_to(ROOT))]:
            raise ValueError('Input changed during preflight')
    plan = {'schemaVersion': 1, 'kind': 'Coordinator adjudicated consolidated semantic corrections',
            'baselineLangSha256': proposal['baselineLangSha256'], 'changes': sorted(changes, key=lambda r:int(r['id'].split(':')[1])),
            'writeBoundary': 'Preflight all outputs; backups and plan precede independent writes. Not a transaction. Reconcile exact per-file hashes after interruption.',
            'files': [{'path':str(p.relative_to(ROOT)), 'beforeSha256':sha(before[p]), 'afterSha256':sha(raw)} for p,raw in sorted(outputs.items())],
            'native': {'path':str(native_path.relative_to(ROOT)), 'sha256':sha(encode(native))}}
    backup_dir.mkdir()
    for path in outputs:
        (backup_dir/path.name).write_bytes(before[path])
    plan_path.write_bytes(encode(plan))
    for path, raw in outputs.items():
        path.write_bytes(raw)
    native_path.write_bytes(encode(native))
    for path, raw in outputs.items():
        if path.read_bytes() != raw:
            raise ValueError('Written batch differs')
    receipt_path.write_bytes(encode({'status':'applied', 'langCorrections':len(changes), 'batchFiles':len(outputs), 'planSha256':sha(plan_path.read_bytes()), 'nativeAuthoredSha256':sha(native_path.read_bytes()), 'translationAuthorship':'coordinator', 'rebuild':'pending'}))
    print(json.dumps({'status':'applied', 'langCorrections':len(changes), 'batchFiles':len(outputs), 'nativeRevision':3}))


if __name__ == '__main__':
    main()
