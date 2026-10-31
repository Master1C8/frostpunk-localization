import hashlib
from pathlib import Path
import tempfile
import unittest

from localization_input_fingerprints import verify_authored_inputs


class AuthoredFingerprintTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'batch.json').write_bytes(b'primary map reference')
        (self.root/'derived.json').write_bytes(b'authored captions')
        binding = lambda name: {'path': name, 'sha256': hashlib.sha256((self.root/name).read_bytes()).hexdigest()}
        self.batches = [{**binding('batch.json'), 'derivedInputs': [binding('derived.json')]}]

    def test_all_primary_and_derived_bytes_verified(self):
        checked = verify_authored_inputs(self.root, self.batches)
        self.assertEqual(set(checked), {'batch.json', 'derived.json'})

    def test_stale_derived_map_rejected_while_primary_stays_exact(self):
        verify_authored_inputs(self.root, self.batches)
        (self.root/'derived.json').write_bytes(b'changed but not recompiled')
        with self.assertRaisesRegex(ValueError, 'fingerprint differs: derived.json'):
            verify_authored_inputs(self.root, self.batches)
        self.assertEqual((self.root/'batch.json').read_bytes(), b'primary map reference')

    def test_missing_derived_input_rejected_while_primary_stays_exact(self):
        verify_authored_inputs(self.root, self.batches)
        (self.root/'derived.json').unlink()
        with self.assertRaises(FileNotFoundError):
            verify_authored_inputs(self.root, self.batches)


if __name__ == '__main__':
    unittest.main()
