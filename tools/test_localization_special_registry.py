"""Real-inventory calendar coverage and reviewed-decision preservation controls."""
import copy
import json
from pathlib import Path
import unittest

from localization_special_registry import (date_month_dependencies,
    city_rename_dependencies, prototype_intro_dependencies,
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
        self.assertEqual(len(dynamic), 1351)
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
        previous = copy.deepcopy(self.registry)
        # The live registry is now reviewed. Model the unreviewed prerequisite
        # only inside this fixture; never clear real editorial decisions.
        next(c for c in previous['cases'] if c['id'] == 'FP-DYNAMIC')['localeDecisions'] = {}
        generated = copy.deepcopy(previous)
        case = next(c for c in generated['cases'] if c['id'] == 'FP-DYNAMIC')
        case['sourceIds'] = [r['id'] for r in self.rows if is_dynamic_source(r)]
        case['dateMonthDependencyGroup'] = {'sourceIds': date_month_dependencies(self.rows)}
        original = copy.deepcopy(self.registry)
        refreshed = refresh_unreviewed_case(previous, generated, 'FP-DYNAMIC')
        self.assertEqual(self.registry, original)
        for old, new in zip(self.registry['cases'], refreshed['cases']):
            if old['id'] != 'FP-DYNAMIC':
                self.assertEqual(old, new)
        self.assertTrue(any(c['localeDecisions'] for c in refreshed['cases']))
        self.assertEqual(next(c for c in refreshed['cases'] if c['id'] == 'FP-DYNAMIC'), case)

    def test_selected_reviewed_case_requires_reconciliation(self):
        previous = copy.deepcopy(self.registry)
        next(c for c in previous['cases'] if c['id'] == 'FP-DYNAMIC')['localeDecisions'] = {}
        refresh_unreviewed_case(previous, self.registry, 'FP-DYNAMIC')
        next(c for c in previous['cases'] if c['id'] == 'FP-DYNAMIC')['localeDecisions'] = {'ru': {'status': 'reviewed'}}
        with self.assertRaisesRegex(ValueError, 'Selected case has locale decisions'):
            refresh_unreviewed_case(previous, self.registry, 'FP-DYNAMIC')

    def test_changed_source_binding_is_rejected(self):
        changed = copy.deepcopy(self.registry)
        changed['sourceInventorySha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Source binding changed'):
            refresh_unreviewed_case(self.registry, changed, 'FP-DYNAMIC')

    def test_real_rename_and_complete_prototype_dependencies(self):
        rename = city_rename_dependencies(self.rows)
        self.assertEqual(len(rename),40)
        self.assertIn('english.lang:13516',rename)
        self.assertEqual(prototype_intro_dependencies(self.rows),
                         ['english.lang:4819','english.lang:4820','english.lang:4821'])
        dynamic = {r['id'] for r in self.rows if is_dynamic_source(r)}
        self.assertTrue(set(rename).issubset(dynamic))
        self.assertTrue(set(prototype_intro_dependencies(self.rows)).issubset(dynamic))

    def test_wrong_rename_operand_or_missing_label_is_rejected(self):
        changed = copy.deepcopy(self.rows)
        next(r for r in changed if r['id']=='english.lang:13516')['value']='Changed name'
        with self.assertRaisesRegex(ValueError,'Unsupported city-rename source operand'):
            city_rename_dependencies(changed)
        with self.assertRaisesRegex(ValueError,'Incomplete or ambiguous city-name dependency family'):
            city_rename_dependencies([r for r in self.rows if r['id']!='english.lang:1515'])

    def test_missing_prototype_neighbor_or_changed_annotation_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'Incomplete or ambiguous prototype-intro family'):
            prototype_intro_dependencies([r for r in self.rows if r['id']!='english.lang:4821'])
        changed=copy.deepcopy(self.rows)
        row=next(r for r in changed if r['id']=='english.lang:4820')
        row['value']=row['value'].replace('<goal>','<different>')
        with self.assertRaisesRegex(ValueError,'Prototype-intro annotation contract differs'):
            prototype_intro_dependencies(changed)


if __name__ == '__main__':
    unittest.main()
