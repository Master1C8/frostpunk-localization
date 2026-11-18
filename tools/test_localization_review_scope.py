import json
from pathlib import Path
import unittest

from localization_review_scope import complete_review_scope, index_review_groups, resolve_review_groups


ROOT = Path(__file__).resolve().parent.parent


class CompleteReviewScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [json.loads(line) for line in (ROOT / 'localization/source/english-occurrences.jsonl').read_text().splitlines()]
        cls.groups = ['Oneliners/Act3', 'Oneliners/Cannibalism', 'Oneliners/CityRuinsFoundSocialComments', 'Oneliners/EndlessMode', 'Oneliners/Events_Morale_ManAssaulted']
        cls.ids = {row['id'] for row in cls.rows if 19460 <= row['ordinal'] <= 19621}

    def test_real_oneliners_and_missing_member(self):
        groups, rows = complete_review_scope(self.rows, self.ids, self.groups)
        self.assertEqual(groups, self.groups)
        self.assertEqual([row['ordinal'] for row in rows], list(range(19460, 19622)))
        with self.assertRaisesRegex(ValueError, 'Incomplete group'):
            complete_review_scope(self.rows, self.ids - {'english.lang:19502'}, self.groups)

    def test_uncovered_field(self):
        with self.assertRaisesRegex(ValueError, 'uncovered authored field'):
            complete_review_scope(self.rows, self.ids | {'english.lang:19622'}, self.groups)

    def test_invalid_group_boundaries(self):
        for groups, reason in [([], 'Empty'), (self.groups + [self.groups[0]], 'duplicate'), (self.groups + ['Oneliners/Act3/END'], 'Overlapping'), (self.groups + ['Oneliners/NoSuchGroup'], 'Unknown'), (['Oneliners/Act3/'], 'Invalid')]:
            with self.subTest(groups=groups), self.assertRaisesRegex(ValueError, reason):
                complete_review_scope(self.rows, self.ids, groups)

    def test_explicit_non_entries_required(self):
        with self.assertRaisesRegex(ValueError, 'require explicit'):
            complete_review_scope(self.rows, self.ids)

    def test_previous_real_dilemmas_regression(self):
        batch = json.loads((ROOT / 'localization/locales/ru/batches/222-winterhome-last-events-mini-demands-and-held-debug.json').read_text())
        groups, rows = complete_review_scope(self.rows, batch['translations'])
        self.assertEqual(len(groups), 28)
        self.assertEqual(len(rows), 234)

    def test_node_own_value_duplicate_keys_and_boundary(self):
        rows = [{'id': 'a', 'key': 'Scene'}, {'id': 'b', 'key': 'Scene/Child'}, {'id': 'c', 'key': 'Scene/Child'}, {'id': 'd', 'key': 'SceneOther'}]
        _, selected = complete_review_scope(rows, ['a', 'b', 'c'], ['Scene'])
        self.assertEqual(selected, rows[:3])
        with self.assertRaisesRegex(ValueError, 'Incomplete group'):
            complete_review_scope(rows, ['b', 'c'], ['Scene'])

    def test_unknown_ids_and_duplicate_occurrence_ids(self):
        with self.assertRaisesRegex(ValueError, 'unknown authored'):
            complete_review_scope(self.rows, {'missing'}, self.groups)
        with self.assertRaisesRegex(ValueError, 'Duplicate occurrence ID'):
            complete_review_scope(self.rows + [self.rows[0]], self.ids, self.groups)

    def test_indexed_resolution_preserves_group_and_occurrence_order(self):
        rows = [{'key': key} for key in ['A', 'B', 'A/Child', 'AA', 'A/Child', 'B/Child']]
        index = index_review_groups(rows)
        groups = ['B', 'A']
        self.assertEqual(resolve_review_groups(rows, groups, index=index),
                         [rows[i] for i in (1, 5, 0, 2, 4)])
        for groups, reason in [(['A', 'A/Child'], 'Overlapping'), (['Absent'], 'Unknown')]:
            with self.subTest(groups=groups), self.assertRaisesRegex(ValueError, reason):
                resolve_review_groups(rows, groups, index=index)


if __name__ == '__main__':
    unittest.main()
