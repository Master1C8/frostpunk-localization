from pathlib import Path
import struct
import unittest

from frostpunk_native_strings import decode_macho
from sign_ru_native_candidate import signature_metadata, verify_signer_changes

ROOT = Path(__file__).resolve().parents[1]


class SignedPreservation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ROOT/'localization/locales/ru/native-text'
        cls.unsigned = (folder/'Frostpunk.unsigned-candidate.macho').read_bytes()
        cls.signed = (folder/'Frostpunk.signed-candidate.macho').read_bytes()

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
