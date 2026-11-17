import unittest

from build_es419_draft import batch_scope


class ConditionalBatchScopeTests(unittest.TestCase):
    def setUp(self):
        self.source = [
            {'ordinal': 0, 'key': 'Event/First/Description'},
            {'ordinal': 1, 'key': 'Event/First/Nested/Description'},
            {'ordinal': 2, 'key': 'Event/Second/Description'},
            {'ordinal': 3, 'key': 'Event/First/Unregistered'},
        ]
        self.cases = {'FP-COND': {'sourceIds': ['english.lang:0', 'english.lang:1', 'english.lang:2']}}

    def test_complete_registered_prefix_and_disjoint_groups(self):
        scope, ids = batch_scope({'conditionalPrefixes': ['Event/First/', 'Event/Second/']},
                                 self.cases, None, self.source)
        self.assertEqual(scope, {'FP-COND': ['Event/First/', 'Event/Second/']})
        self.assertEqual(ids, {'english.lang:0', 'english.lang:1', 'english.lang:2'})
        self.assertNotIn('english.lang:3', ids)

    def test_rejects_empty_duplicate_unknown_and_overlapping_prefixes(self):
        for prefixes, message in [
            ([], 'distinct complete prefixes'),
            (['Event/First/', 'Event/First/'], 'distinct complete prefixes'),
            (['Event/First'], 'complete key prefix'),
            (['Event/Missing/'], 'Empty conditional group'),
            (['Event/First/', 'Event/First/Nested/'], 'Overlapping conditional group'),
        ]:
            with self.subTest(prefixes=prefixes), self.assertRaisesRegex(ValueError, message):
                batch_scope({'conditionalPrefixes': prefixes}, self.cases, None, self.source)

    def test_rejects_multiple_scope_mechanisms(self):
        with self.assertRaisesRegex(ValueError, 'one source scope'):
            batch_scope({'conditionalPrefixes': ['Event/First/'], 'caseId': 'FP-COND'},
                        self.cases, None, self.source)


if __name__ == '__main__':
    unittest.main()
