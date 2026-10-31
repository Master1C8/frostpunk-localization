import hashlib
from pathlib import Path
import tempfile
import unittest

from check_ru_package_game import inspect_game


class NativePackageCompatibility(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.game = Path(self.temp.name)/'Frostpunk.app'
        self.contents = self.game/'Contents'
        (self.contents/'Resources').mkdir(parents=True)
        (self.contents/'MacOS').mkdir()
        self.before = {'Resources/localizations.'+ext: ('old-'+ext).encode()
                       for ext in ('dat', 'idx', 'str')}
        self.before['MacOS/Frostpunk'] = b'old native fixture'
        self.after = dict(self.before)
        self.after.update({'Resources/localizations.dat': b'new dat fixture',
                           'Resources/localizations.idx': b'new idx fixture',
                           'MacOS/Frostpunk': b'new native fixture'})
        sha = lambda values: {name: {'sha256': hashlib.sha256(raw).hexdigest()}
                              for name, raw in values.items()}
        self.manifest = {'schemaVersion': 2, 'locale': 'ru', 'runtimeLanguage': 'Russian',
                         'sourceFiles': sha(self.before), 'targetFiles': sha(self.after)}
        self.write(self.before)

    def write(self, values):
        for name, raw in values.items():
            (self.contents/name).write_bytes(raw)
        (self.contents/'MacOS/Frostpunk').chmod(0o755)

    def test_original_installed_and_resources_argument_are_read_only(self):
        for values, state in [(self.before, 'supported-original'), (self.after, 'already-installed')]:
            self.write(values)
            for path in (self.game, self.contents, self.contents/'Resources'):
                result = inspect_game(path, self.manifest)
                self.assertEqual(result['status'], state)
                self.assertEqual(result['checkedFiles'], 4)
                self.assertFalse(result['installationChanged'])
                self.assertFalse(result['runtimeVerified'])
            self.assertEqual({name: (self.contents/name).read_bytes() for name in values}, values)

    def test_three_resources_without_native_replacement_rejected(self):
        self.write(self.after)
        (self.contents/'MacOS/Frostpunk').write_bytes(self.before['MacOS/Frostpunk'])
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['status'], 'unsupported')
        self.assertIn('hashes differ', result['reason'])

    def test_native_without_executable_permission_needs_review_after_hashes_match(self):
        self.assertEqual(inspect_game(self.game, self.manifest)['status'], 'supported-original')
        (self.contents/'MacOS/Frostpunk').chmod(0o644)
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['status'], 'needs-review')
        self.assertEqual(result['reason'], 'native file has no executable permission')

    def test_existing_custom_mod_needs_review(self):
        self.assertEqual(inspect_game(self.game, self.manifest)['status'], 'supported-original')
        custom = self.contents/'Resources/custom_localizations.dat'
        custom.write_bytes(b'other mod')
        self.assertEqual(inspect_game(self.game, self.manifest)['status'], 'needs-review')
        self.assertEqual(custom.read_bytes(), b'other mod')

    def test_unknown_or_missing_binding_rejected(self):
        self.assertEqual(inspect_game(self.game, self.manifest)['status'], 'supported-original')
        self.manifest['sourceFiles']['../other'] = self.manifest['sourceFiles'].pop('MacOS/Frostpunk')
        with self.assertRaisesRegex(ValueError, 'file binding'):
            inspect_game(self.game, self.manifest)

    def test_redirected_native_file_rejected(self):
        native = self.contents/'MacOS/Frostpunk'
        other = Path(self.temp.name)/'other'
        native.rename(other)
        native.symlink_to(other)
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['reason'], 'missing or redirected archive')
        self.assertEqual(result['file'], 'MacOS/Frostpunk')


if __name__ == '__main__':
    unittest.main()
