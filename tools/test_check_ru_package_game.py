"""Compatibility boundaries; these tests never install into a game."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from check_ru_package_game import inspect_game


class CompatibilityCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.game = Path(self.temp.name)/'Frostpunk.app'
        self.resources = self.game/'Contents/Resources'
        self.resources.mkdir(parents=True)
        self.before = {f'localizations.{ext}': ('old-'+ext).encode()
                       for ext in ('dat', 'idx', 'str')}
        self.after = dict(self.before, **{'localizations.dat': b'new-dat',
                                         'localizations.idx': b'new-idx'})
        def fingerprints(values):
            return {name: {'sha256': hashlib.sha256(raw).hexdigest()}
                    for name, raw in values.items()}
        self.manifest = {'locale': 'ru', 'runtimeLanguage': 'Russian',
                         'sourceArchives': fingerprints(self.before),
                         'targetArchives': fingerprints(self.after)}
        self.write(self.before)

    def write(self, values):
        for name, raw in values.items():
            (self.resources/name).write_bytes(raw)

    def test_supported_original_is_read_only(self):
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['status'], 'supported-original')
        self.assertFalse(result['installationChanged'])
        self.assertEqual({p.name: p.read_bytes() for p in self.resources.iterdir()}, self.before)

    def test_already_installed_is_read_only(self):
        self.write(self.after)
        result = inspect_game(self.resources, self.manifest)
        self.assertEqual(result['status'], 'already-installed')
        self.assertFalse(result['installationChanged'])
        self.assertEqual({p.name: p.read_bytes() for p in self.resources.iterdir()}, self.after)

    def test_partial_replacement_rejected(self):
        (self.resources/'localizations.dat').write_bytes(self.after['localizations.dat'])
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['status'], 'unsupported')
        self.assertIn('archive hashes differ', result['reason'])

    def test_existing_custom_archive_needs_review(self):
        custom = self.resources/'custom_localizations.dat'
        custom.write_bytes(b'')
        self.assertEqual(inspect_game(self.game, self.manifest)['status'], 'supported-original')
        custom.write_bytes(b'existing mod')
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['status'], 'needs-review')
        self.assertEqual(result['archiveState'], 'supported-original')
        self.assertEqual(custom.read_bytes(), b'existing mod')

    def test_missing_and_redirected_archives_rejected(self):
        archive = self.resources/'localizations.dat'
        archive.unlink()
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['reason'], 'missing or redirected archive')
        other = Path(self.temp.name)/'other.dat'
        other.write_bytes(self.before['localizations.dat'])
        archive.symlink_to(other)
        result = inspect_game(self.game, self.manifest)
        self.assertEqual(result['reason'], 'missing or redirected archive')

    def test_wrong_locale_rejected_before_archive_checks(self):
        self.manifest['runtimeLanguage'] = 'English'
        with self.assertRaisesRegex(ValueError, 'locale binding'):
            inspect_game(self.game, self.manifest)


if __name__ == '__main__':
    unittest.main()
