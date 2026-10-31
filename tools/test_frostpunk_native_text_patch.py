import copy
import hashlib
from pathlib import Path
import unittest

from frostpunk_native_text_patch import patch_literal_data

ROOT = Path(__file__).resolve().parents[1]


class NativeTextPatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/MacOS/Frostpunk').read_bytes()
        cls.map = {'sourceSha256': hashlib.sha256(cls.raw).hexdigest(), 'edits': [
            {'id': 'native.__ustring:20365028', 'source': 'FEEDBACK',
             'sourceSpan': [20365028, 20365044], 'target': 'TEST'},
            {'id': 'native.__ustring:20365152', 'source': '24h',
             'sourceSpan': [20365152, 20365158], 'target': '24H'}]}

    def test_real_fixed_slots_and_every_other_byte_preserved(self):
        target, proof = patch_literal_data(self.raw, self.map)
        self.assertNotEqual(target, self.raw)
        self.assertEqual(len(target), len(self.raw))
        self.assertEqual(target[20365028:20365044], 'TEST'.encode('utf-16le')+b'\0'*8)
        self.assertEqual(target[20365044:20365046], b'\0\0')
        self.assertTrue(proof['instructionsAndMachOLayoutExact'])
        self.assertFalse(proof['signed'])
        self.assertEqual(proof['physicalStringIdentitiesPreserved'], 27099)

    def test_wrong_source_rejected(self):
        with self.assertRaisesRegex(ValueError, 'fingerprint differs'):
            patch_literal_data(b'wrong', self.map)

    def test_too_long_nul_unknown_or_rebound_slot_rejected(self):
        patch_literal_data(self.raw, self.map)
        for field, value, message in [('target', 'A'*9, 'exceeds'),
                                      ('target', 'A\0B', 'without NUL'),
                                      ('id', 'native.missing:0', 'unknown'),
                                      ('sourceSpan', [20365030, 20365044], 'span differs'),
                                      ('source', 'OTHER', 'text/encoding differs')]:
            changed = copy.deepcopy(self.map)
            changed['edits'][0][field] = value
            with self.assertRaisesRegex(ValueError, message):
                patch_literal_data(self.raw, changed)


if __name__ == '__main__':
    unittest.main()
