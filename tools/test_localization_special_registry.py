"""Real-inventory calendar coverage and reviewed-decision preservation controls."""
import copy
import json
from pathlib import Path
import unittest

from localization_special_registry import (date_month_dependencies,
    is_dynamic_source, refresh_unreviewed_case)

ROOT = Path(__file__).resolve().parents[1]


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [json.loads(line) for line in
                    (ROOT/'localization/source/english-occurrences.jsonl').read_text().splitlines()]
        cls.registry = json.loads((ROOT/'localization/source/special-scenes.json').read_text())

    def test_real_calendar_and_dynamic_inventory(self):
        ids = date_month_dependencies(self.rows)
        expected = [f'english.lang:{n}' for n in [688, *range(689, 701), 705, *range(706, 718)]]
        self.assertEqual(ids, expected)
        dynamic = [row['id'] for row in self.rows if is_dynamic_source(row)]
        self.assertEqual(len(dynamic), 1308)
        self.assertTrue(set(ids).issubset(dynamic))

    def test_missing_october_is_rejected(self):
        self.assertEqual(len(date_month_dependencies(self.rows)), 26)
        with self.assertRaisesRegex(ValueError, 'Incomplete or ambiguous date/month'):
            date_month_dependencies([r for r in self.rows if r['id'] != 'english.lang:699'])

    def test_duplicate_calendar_occurrence_is_rejected(self):
        october = next(r for r in self.rows if r['id'] == 'english.lang:699')
        extra = dict(october, id='synthetic:duplicate-october')
        with self.assertRaisesRegex(ValueError, 'Incomplete or ambiguous date/month'):
            date_month_dependencies(self.rows + [extra])

    def test_unrelated_reviewed_cases_survive_refresh(self):
        generated = copy.deepcopy(self.registry)
        case = next(c for c in generated['cases'] if c['id'] == 'FP-DYNAMIC')
        case['sourceIds'] = [r['id'] for r in self.rows if is_dynamic_source(r)]
        case['dateMonthDependencyGroup'] = {'sourceIds': date_month_dependencies(self.rows)}
        original = copy.deepcopy(self.registry)
        refreshed = refresh_unreviewed_case(self.registry, generated, 'FP-DYNAMIC')
        self.assertEqual(self.registry, original)
        for old, new in zip(self.registry['cases'], refreshed['cases']):
            if old['id'] != 'FP-DYNAMIC':
                self.assertEqual(old, new)
        self.assertTrue(any(c['localeDecisions'] for c in refreshed['cases']))
        self.assertEqual(next(c for c in refreshed['cases'] if c['id'] == 'FP-DYNAMIC'), case)

    def test_selected_reviewed_case_requires_reconciliation(self):
        previous = copy.deepcopy(self.registry)
        refresh_unreviewed_case(previous, self.registry, 'FP-DYNAMIC')
        next(c for c in previous['cases'] if c['id'] == 'FP-DYNAMIC')['localeDecisions'] = {'ru': {'status': 'reviewed'}}
        with self.assertRaisesRegex(ValueError, 'Selected case has locale decisions'):
            refresh_unreviewed_case(previous, self.registry, 'FP-DYNAMIC')

    def test_changed_source_binding_is_rejected(self):
        changed = copy.deepcopy(self.registry)
        changed['sourceInventorySha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Source binding changed'):
            refresh_unreviewed_case(self.registry, changed, 'FP-DYNAMIC')


if __name__ == '__main__':
    unittest.main()
