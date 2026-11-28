import unittest

from build_windows_locale_probe import rebind
from frostpunk_assets import build_lang, parse_lang


def lang(*values):
    return build_lang([
        {'ordinal': n, 'key': key, 'value': value}
        for n, (key, value) in enumerate(values)
    ])


class WindowsSourceBinding(unittest.TestCase):
    def test_only_exact_ordered_groups_transfer(self):
        mac = lang(('ok', 'Source'), ('dup', 'One'), ('dup', 'Two'), ('mac-only', 'Mac'))
        windows = lang(('win-only', 'Windows'), ('dup', 'Two'), ('ok', 'Source'), ('dup', 'One'))
        target = lang(('ok', 'Target'), ('dup', 'First'), ('dup', 'Second'), ('mac-only', 'Mac target'))
        result, report = rebind(mac, windows, target, {'name': 'ExampleVN', 'nativeName': 'Example (VN)'})
        self.assertEqual([r['value'] for r in parse_lang(result)],
                         ['Windows', 'Two', 'Target', 'One', 'Example (VN)'])
        self.assertEqual(report['exactSourceRowsReused'], 1)
        self.assertEqual([r['ordinal'] for r in report['changedWindowsRows']], [1, 3])
        self.assertEqual(report['windowsOnlyRows'][0]['key'], 'win-only')
        self.assertEqual(report['macOnlyRows'][0]['key'], 'mac-only')

    def test_target_cannot_reorder_or_add_unbound_values(self):
        source = lang(('first', 'First'), ('second', 'Second'))
        locale = {'name': 'ExampleVN', 'nativeName': 'Example (VN)'}
        with self.assertRaisesRegex(ValueError, 'source key order'):
            rebind(source, source, lang(('second', 'Second target'), ('first', 'First target')), locale)
        with self.assertRaisesRegex(ValueError, 'unbound extra'):
            rebind(source, source, lang(('first', 'First'), ('second', 'Second'), ('other', 'Extra')), locale)
