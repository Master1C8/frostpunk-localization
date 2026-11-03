from pathlib import Path
import hashlib
import json
import plistlib
import struct
import subprocess
import tempfile
import unittest

from frostpunk_native_strings import decode_macho
from frostpunk_native_text_patch import patch_literal_data
from sign_ru_native_candidate import signature_metadata, verify_signer_changes

ROOT = Path(__file__).resolve().parents[1]


class SignedPreservation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ROOT/'localization/locales/ru/native-text'
        original = (ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/MacOS/Frostpunk').read_bytes()
        cls.unsigned, _ = patch_literal_data(original, json.loads((folder/'authored.json').read_bytes()))
        intent = json.loads((folder/'signing-intent.json').read_bytes())
        if hashlib.sha256(cls.unsigned).hexdigest() != intent['unsignedSha256']:
            raise ValueError('Reconstructed historical unsigned fixture differs')
        # Recreate the actual signing boundary from pinned source, without an
        # undeclared dependency on a retired generated Mach-O or installed game.
        with tempfile.TemporaryDirectory(prefix='frostpunk-signature-fixture-') as work:
            target = Path(work)/'fixture.macho'
            target.write_bytes(cls.unsigned)
            entitlements = Path(work)/'empty.plist'
            entitlements.write_bytes(plistlib.dumps({}))
            subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none',
                            '--identifier', 'com.11bitstudios.frostpunk', '--entitlements',
                            str(entitlements), str(target)], check=True, capture_output=True)
            subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(target)],
                           check=True, capture_output=True)
            cls.signed = target.read_bytes()

    def test_actual_signed_positive_control_and_instruction_change_rejection(self):
        self.assertTrue(verify_signer_changes(self.unsigned, self.signed)['allOtherPreSignatureBytesExact'])
        section = next(r for r in decode_macho(self.signed)['sections'] if r['section'] == '__text')
        changed = bytearray(self.signed)
        changed[section['offset']+16] ^= 1
        with self.assertRaisesRegex(ValueError, 'outside signature metadata'):
            verify_signer_changes(self.unsigned, bytes(changed))

    def test_signature_move_rejected_after_valid_final_byte_accounting(self):
        self.assertTrue(verify_signer_changes(self.unsigned, self.signed)['allOtherPreSignatureBytesExact'])
        metadata, _ = signature_metadata(self.signed)
        changed = bytearray(self.signed)
        struct.pack_into('<II', changed, metadata['command']+8,
                         metadata['offset']+16, metadata['bytes']-16)
        self.assertEqual(sum(struct.unpack_from('<II', changed, metadata['command']+8)), len(changed))
        with self.assertRaisesRegex(ValueError, 'moved signature'):
            verify_signer_changes(self.unsigned, bytes(changed))


if __name__ == '__main__':
    unittest.main()
