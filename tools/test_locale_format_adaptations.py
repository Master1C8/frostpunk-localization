import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from frostpunk_locale_formats import (
    AUTHORIZATION, ROOT, THAI_WORKFORCE_FORMAT, load_format_adaptations,
)
from validate_source import validate_target
from frostpunk_assets import parse_lang


class LocaleFormatAdaptationTests(unittest.TestCase):
    def setUp(self):
        self.source = [{'ordinal': 23005, 'key': THAI_WORKFORCE_FORMAT['key'],
                        'value': THAI_WORKFORCE_FORMAT['source']}]
        self.target = copy.deepcopy(self.source)
        self.target[0]['value'] = THAI_WORKFORCE_FORMAT['target']
        self.formats = {THAI_WORKFORCE_FORMAT['id']: dict(THAI_WORKFORCE_FORMAT)}
        self.configuration = {
            'siteLocale': 'th', 'sourceLocale': 'en',
            'protectedFormatAdaptation': {
                'path': str(AUTHORIZATION.relative_to(ROOT)),
                'sha256': hashlib.sha256(AUTHORIZATION.read_bytes()).hexdigest(),
            },
        }

    def test_default_validator_keeps_original_lock(self):
        self.assertTrue(validate_target(self.source, copy.deepcopy(self.source)))
        with self.assertRaisesRegex(ValueError, 'locked source value changed'):
            validate_target(self.source, self.target)

    def test_exact_approved_swap_and_legacy_value(self):
        formats = load_format_adaptations(self.configuration)
        self.assertEqual(formats, self.formats)
        self.assertTrue(validate_target(self.source, self.target, formats))
        self.assertTrue(validate_target(self.source, copy.deepcopy(self.source), formats))

    def test_rule_binds_the_actual_shared_english_record(self):
        path = ROOT / 'localization/assets/localizations/english.lang'
        row = parse_lang(path.read_bytes())[23005]
        self.assertEqual((row['key'], row['value']),
                         (THAI_WORKFORCE_FORMAT['key'], THAI_WORKFORCE_FORMAT['source']))
        target = dict(row, value=THAI_WORKFORCE_FORMAT['target'])
        self.assertTrue(validate_target([row], [target], self.formats))

    def test_other_locale_rejects_thai_authorization(self):
        self.assertEqual(load_format_adaptations({'siteLocale': 'zh-TW'}), {})
        configuration = copy.deepcopy(self.configuration)
        configuration['siteLocale'] = 'zh-TW'
        with self.assertRaisesRegex(ValueError, 'authorized only for Thai'):
            load_format_adaptations(configuration)

    def test_stale_authorization_hash_rejects(self):
        configuration = copy.deepcopy(self.configuration)
        configuration['protectedFormatAdaptation']['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'authorization hash differs'):
            load_format_adaptations(configuration)

    def test_unsupported_grant_rejects_after_valid_hash(self):
        document = json.loads(AUTHORIZATION.read_bytes())
        document['adaptations'][0]['target'] = '{SocialClass} {OtherCount}'
        raw = json.dumps(document).encode('utf-8')
        configuration = copy.deepcopy(self.configuration)
        configuration['protectedFormatAdaptation']['sha256'] = hashlib.sha256(raw).hexdigest()
        read_bytes = Path.read_bytes

        def read(path):
            return raw if path == AUTHORIZATION else read_bytes(path)

        with patch.object(Path, 'read_bytes', read):
            with self.assertRaisesRegex(ValueError, 'Unsupported protected format adaptation'):
                load_format_adaptations(configuration)

    def test_wrong_source_identity_rejects(self):
        source = copy.deepcopy(self.source)
        source[0]['key'] += '/Different'
        target = copy.deepcopy(source)
        target[0]['value'] = THAI_WORKFORCE_FORMAT['target']
        with self.assertRaisesRegex(ValueError, 'adaptation source differs'):
            validate_target(source, target, self.formats)

    def test_changed_placeholder_rejects(self):
        target = copy.deepcopy(self.target)
        target[0]['value'] = '{SocialClass} {OtherCount}'
        with self.assertRaisesRegex(ValueError, 'adaptation value differs'):
            validate_target(self.source, target, self.formats)

    def test_unrelated_whole_value_stays_locked(self):
        source = [{'ordinal': 288, 'key': 'UI/LockedFixture', 'value': '123'}]
        target = copy.deepcopy(source)
        target[0]['value'] = '456'
        with self.assertRaisesRegex(ValueError, 'locked source value changed'):
            validate_target(source, target, self.formats)

    def test_direct_unsupported_rule_cannot_bypass_lock(self):
        formats = copy.deepcopy(self.formats)
        formats['english.lang:23005']['target'] = '{SocialClass} {OtherCount}'
        with self.assertRaisesRegex(ValueError, 'Unsupported protected format adaptation'):
            validate_target(self.source, self.target, formats)


if __name__ == '__main__':
    unittest.main()
