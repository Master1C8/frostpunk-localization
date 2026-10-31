import unittest
from roster_decision_coverage import check_receipts


class RosterCoverage(unittest.TestCase):
    def test_read_count_does_not_cover_missing_decision(self):
        receipt = {'readCatalogIndices': [207, 208, 209],
                   'decisions': [{'indices': [207, 209], 'decision': 'Bounded facts'}]}
        with self.assertRaisesRegex(ValueError, 'decision coverage differs: missing=\[208\]'):
            check_receipts([207, 208, 209], [receipt])
        delta = {'readCatalogIndices': [208],
                 'decisions': [{'indices': [208], 'decision': 'Separate anonymous event voices'}]}
        self.assertEqual(check_receipts([207, 208, 209], [receipt, delta])['decisionIndices'], 3)

    def test_missing_read_unknown_index_and_blank_reason_rejected(self):
        for receipt, reason in [
            ({'readCatalogIndices': [1], 'decisions': [{'indices': [1, 2], 'decision': 'facts'}]}, 'read coverage'),
            ({'readCatalogIndices': [1, 2], 'decisions': [{'indices': [1, 2, 3], 'decision': 'facts'}]}, 'decision coverage'),
            ({'readCatalogIndices': [1, 2], 'decisions': [{'indices': [1, 2], 'decision': '  '}]}, 'blank decision')]:
            with self.assertRaisesRegex(ValueError, reason):
                check_receipts([1, 2], [receipt])


if __name__ == '__main__':
    unittest.main()
