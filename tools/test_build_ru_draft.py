"""Regress the structural empty-value guard, using the real English/lock inputs.

These tests call the guard directly: they do not replace the full draft build,
ordered delta, preservation validation, or LANG read-back checks.
"""
from pathlib import Path
import hashlib
import json
import re
import unittest

from build_ru_draft import SOURCE_SHA, validate_authored_value
from frostpunk_assets import parse_lang


class AuthoredValueGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        raw = (root / 'localization/assets/localizations/english.lang').read_bytes()
        assert hashlib.sha256(raw).hexdigest() == SOURCE_SHA
        cls.source = {f"english.lang:{x['ordinal']}": x['value']
                      for x in parse_lang(raw)}
        contract = json.loads(
            (root / 'localization/source/preserve-exactly.json').read_bytes())
        cls.empty_locks = {x['id'] for x in contract['wholeValueLocks']
                           if x['value'] == ''}
        assert cls.empty_locks == {k for k, v in cls.source.items() if v == ''}
        assert len(cls.empty_locks) == 30
        cls.identity = 'english.lang:11042'
        cls.reason = {cls.identity: 'Exact protected empty source; no text added.'}

    def rejected(self, identity, value, original, unchanged, locks):
        with self.assertRaisesRegex(
                ValueError, '^Empty/non-text translation: ' + re.escape(identity) + '$'):
            validate_authored_value(identity, value, original, unchanged, locks)

    def test_all_thirty_protected_empty_sources_allow_explicit_exact_holds(self):
        for identity in sorted(self.empty_locks):
            with self.subTest(identity=identity):
                validate_authored_value(identity, '', self.source[identity],
                                        {identity: 'Preserve exact empty source.'},
                                        self.empty_locks)

    def test_nonempty_text_still_passes_without_unchanged_metadata(self):
        identity = 'english.lang:11043'
        validate_authored_value(identity, 'Nonempty target fixture',
                                self.source[identity], None, self.empty_locks)

    def test_empty_hold_requires_a_nonblank_string_reason(self):
        for unchanged in ({}, {self.identity: ''}, {self.identity: ' \t'},
                          {self.identity: None}, {self.identity: 1}, None, []):
            with self.subTest(unchanged=unchanged):
                self.rejected(self.identity, '', '', unchanged, self.empty_locks)

    def test_empty_source_requires_a_matching_protected_lock(self):
        self.rejected(self.identity, '', '', self.reason,
                      self.empty_locks - {self.identity})

    def test_nonempty_source_cannot_be_deleted_even_with_a_forged_lock_and_reason(self):
        identity = 'english.lang:11043'
        assert self.source[identity]
        unchanged = {identity: 'A reason cannot authorize deletion.'}
        locks = self.empty_locks | {identity}
        validate_authored_value(identity, self.source[identity],
                                self.source[identity], unchanged, locks)
        self.rejected(identity, '', self.source[identity], unchanged, locks)

    def test_whitespace_is_not_an_empty_source_hold(self):
        for value in (' ', '\t', '\n', ' \t\n'):
            with self.subTest(value=value):
                self.rejected(self.identity, value, '', self.reason, self.empty_locks)
                self.rejected(self.identity, value, value, self.reason, self.empty_locks)

    def test_nontext_targets_remain_rejected(self):
        for value in (None, 0, False, [], {}):
            with self.subTest(value=value):
                self.rejected(self.identity, value, '', self.reason, self.empty_locks)


if __name__ == '__main__':
    unittest.main()
