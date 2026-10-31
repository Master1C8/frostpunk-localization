#!/usr/bin/env python3
"""Build an owner-approved, ad-hoc-signed native text candidate; no installation.

Intent is saved before copy/signing; completion is last. These are independent
writes, not a transaction. Existing partial outcomes must be reconciled first.
"""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import subprocess

from frostpunk_native_text_patch import patch_literal_data

ROOT = Path(__file__).resolve().parents[1]


def signature_metadata(data):
    count = struct.unpack_from('<I', data, 16)[0]
    pos = 32
    signature = linkedit = None
    for _ in range(count):
        command, size = struct.unpack_from('<II', data, pos)
        if command == 0x1d:
            if size != 16 or signature is not None:
                raise ValueError('signature command differs')
            offset, length = struct.unpack_from('<II', data, pos+8)
            signature = {'command': pos, 'offset': offset, 'bytes': length}
        if command == 0x19 and data[pos+8:pos+24].rstrip(b'\0') == b'__LINKEDIT':
            linkedit = pos
        pos += size
    if signature is None or linkedit is None:
        raise ValueError('missing signature metadata')
    if signature['offset']+signature['bytes'] != len(data):
        raise ValueError('signature does not account for final bytes')
    return signature, linkedit


def verify_signer_changes(unsigned, signed):
    before, old_linkedit = signature_metadata(unsigned)
    after, new_linkedit = signature_metadata(signed)
    if before['offset'] != after['offset'] or before['command'] != after['command'] or old_linkedit != new_linkedit:
        raise ValueError('signer moved signature or load-command layout')
    allowed = [(before['command']+8, before['command']+16),
               (old_linkedit+32, old_linkedit+40),
               (old_linkedit+48, old_linkedit+56)]
    restored = bytearray(signed[:after['offset']])
    for start, end in allowed:
        restored[start:end] = unsigned[start:end]
    if bytes(restored) != unsigned[:before['offset']]:
        raise ValueError('signer changed bytes outside signature metadata')
    return {'signatureOffset': after['offset'], 'oldSignatureBytes': before['bytes'],
            'newSignatureBytes': after['bytes'], 'allowedHeaderSpans': [list(x) for x in allowed],
            'allOtherPreSignatureBytesExact': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approval', required=True, type=Path)
    parser.add_argument('--authored', type=Path, default=ROOT/'localization/locales/ru/native-text/authored.json')
    parser.add_argument('--output-directory', type=Path, default=ROOT/'localization/locales/ru/native-text')
    args = parser.parse_args()
    approval_raw = args.approval.read_bytes()
    approval = json.loads(approval_raw)
    if approval.get('ownerApprovedLocalSignature') is not True or approval.get('removeVendorTeamClaims') is not True:
        raise ValueError('explicit local-signature approval required')
    folder = args.output_directory.resolve()
    authored_path = args.authored.resolve()
    if not folder.is_relative_to(ROOT) or not authored_path.is_relative_to(ROOT):
        raise ValueError('native inputs/outputs must remain in the canonical project')
    authored_raw = authored_path.read_bytes()
    original_path = ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/MacOS/Frostpunk'
    original = original_path.read_bytes()
    unsigned, text_proof = patch_literal_data(original, json.loads(authored_raw))
    target = folder/'Frostpunk.signed-candidate.macho'
    intent_path = folder/'signing-intent.json'
    completed = folder/'signed-candidate.json'
    entitlements_path = folder/'mod-entitlements.plist'
    if any(p.exists() for p in (target, intent_path, completed, entitlements_path)):
        raise ValueError('existing signing outcome requires reconciliation')
    folder.mkdir(parents=True, exist_ok=True)
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    save = lambda p, x: p.write_text(json.dumps(x, indent=2)+'\n')
    intent = {'schemaVersion': 1, 'approvalSha256': sha(approval_raw),
              'authoredSha256': sha(authored_raw), 'sourceSha256': sha(original),
              'unsignedSha256': sha(unsigned), 'target': str(target.relative_to(ROOT)),
              'scope': 'declared text slots and derived signing metadata only; no install/launch',
              'completion': str(completed.relative_to(ROOT))}
    save(intent_path, intent)
    entitlements_path.write_bytes(plistlib.dumps({}))
    with target.open('xb') as handle:
        handle.write(unsigned)
    target.chmod(0o755)
    command = ['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none',
               '--identifier', 'com.11bitstudios.frostpunk', '--entitlements',
               str(entitlements_path), str(target)]
    run = subprocess.run(command, capture_output=True, text=True)
    if run.returncode:
        save(folder/'signing-failure.json', {'intent': intent, 'exitCode': run.returncode,
                                           'stdout': run.stdout, 'stderr': run.stderr})
        raise ValueError('signing failed; preserve and reconcile candidate')
    signed = target.read_bytes()
    proof = verify_signer_changes(unsigned, signed)
    verify = subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '--verbose=2', str(target)], capture_output=True, text=True)
    display = subprocess.run(['/usr/bin/codesign', '-d', '--verbose=2', str(target)], capture_output=True, text=True)
    entitlements = subprocess.run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(target)], capture_output=True)
    if verify.returncode or display.returncode or entitlements.returncode:
        raise ValueError('derived signature inspection failed; reconcile existing candidate')
    metadata = dict(line.split('=', 1) for line in display.stderr.splitlines() if '=' in line)
    if metadata.get('Signature') != 'adhoc' or metadata.get('TeamIdentifier') != 'not set':
        raise ValueError('unexpected derived signing identity')
    if plistlib.loads(entitlements.stdout) != {} or '\nAuthority=' in display.stderr:
        raise ValueError('vendor signing claims retained')
    if original_path.read_bytes() != original or authored_path.read_bytes() != authored_raw or args.approval.read_bytes() != approval_raw:
        raise ValueError('signing inputs changed during operation')
    report = {'schemaVersion': 1, 'status': 'static signed text candidate; editorial/runtime acceptance pending',
              'intent': intent, 'artifact': str(target.relative_to(ROOT)), 'sha256': sha(signed),
              'bytes': len(signed), 'textProof': text_proof, 'signerPreservation': proof,
              'signature': {'kind': 'local ad-hoc mod signature; not the publisher Developer ID',
                            'identifier': metadata.get('Identifier'), 'teamIdentifier': metadata.get('TeamIdentifier'),
                            'entitlements': {}, 'strictVerificationExitCode': verify.returncode},
              'sourceUnchanged': True, 'installed': False, 'runtimeExercised': False,
              'dependencySha256': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in
                                   [Path(__file__).resolve(), ROOT/'tools/frostpunk_native_text_patch.py', ROOT/'tools/frostpunk_native_strings.py']}}
    save(completed, report)
    print(json.dumps({'artifact': report['artifact'], 'sha256': report['sha256'],
                      'signature': 'ad-hoc, strict verification passed', 'sourceUnchanged': True,
                      'otherPreSignatureBytesExact': True, 'runtimeExercised': False}))


if __name__ == '__main__':
    main()
