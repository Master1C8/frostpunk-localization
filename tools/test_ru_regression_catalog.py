import unittest
from ru_regression_catalog import resolve


class RegressionSelectors(unittest.TestCase):
    def setUp(self):
        self.rows = [{'id': str(i), 'key': key} for i, key in enumerate([
            'D/Entries/A', 'D/Entries/A/Title', 'D/Entries/A/Body',
            'D/Entries/B/Title', 'Oneliners/Event/Workers/1',
            'Oneliners/Event/Specialists/1', 'UI/Menu/Save'])]
        self.special = {'cases': [{'id': 'special', 'sourceIds': ['3']}]}

    def spec(self, **selector):
        return {'components': [{'id': 'risk', 'rationale': 'test', **selector}]}

    def test_whole_parent_includes_node_value_and_last_member(self):
        out = resolve(self.rows, self.special, self.spec(completeParentsOf=['1']))
        self.assertEqual(out['sourceIds'], ['0', '1', '2'])

    def test_oneliner_context_retains_distinct_voices(self):
        out = resolve(self.rows, self.special, self.spec(completeParentsOf=['4']))
        self.assertEqual(out['sourceIds'], ['4', '5'])

    def test_union_is_ordered_without_duplicate_coverage(self):
        out = resolve(self.rows, self.special, self.spec(sourceIds=['6', '3'], specialCases=['special']))
        self.assertEqual(out['sourceIds'], ['3', '6'])
        self.assertEqual(out['semanticCoverageCredited'], 0)

    def test_unknown_selector_members_fail_with_valid_positive_control(self):
        self.assertEqual(resolve(self.rows, self.special, self.spec(prefixes=['UI/Menu']))['sourceIds'], ['6'])
        for selector in [{'sourceIds': ['missing']}, {'completeParentsOf': ['missing']},
                         {'prefixes': ['UI/Missing']}, {'specialCases': ['missing']}]:
            with self.assertRaisesRegex(ValueError, 'unknown'):
                resolve(self.rows, self.special, self.spec(**selector))

    def test_unknown_case_member_and_duplicate_occurrence_fail(self):
        with self.assertRaisesRegex(ValueError, 'unknown regression component'):
            resolve(self.rows, {'cases': [{'id': 'bad', 'sourceIds': ['missing']}]}, self.spec(specialCases=['bad']))
        with self.assertRaisesRegex(ValueError, 'duplicate source occurrence'):
            resolve(self.rows+[self.rows[0]], self.special, self.spec(sourceIds=['0']))

    def test_native_units_keep_physical_ids_without_fabricated_lang_keys(self):
        native = {'id': 'native.__ustring:123', 'value': 'Label', 'sourceSpan': [123, 133]}
        out = resolve(self.rows+[native], self.special,
                      self.spec(sourceIds=[native['id']], prefixes=['UI/Menu']))
        self.assertEqual(out['sourceIds'], ['6', native['id']])
        with self.assertRaisesRegex(ValueError, 'source-bound consumer context'):
            resolve(self.rows+[native], self.special, self.spec(completeParentsOf=[native['id']]))

    def test_null_native_key_matches_absent_key_and_rejects_fake_parent(self):
        native = {'id': 'native.__ustring:123', 'key': None, 'value': 'Label'}
        out = resolve(self.rows+[native], self.special,
                      self.spec(sourceIds=[native['id']], completeParentsOf=['1'], prefixes=['UI/Menu']))
        self.assertEqual(out['sourceIds'], ['0', '1', '2', '6', native['id']])
        with self.assertRaisesRegex(ValueError, 'source-bound consumer context'):
            resolve(self.rows+[native], self.special, self.spec(completeParentsOf=[native['id']]))


if __name__ == '__main__':
    unittest.main()
