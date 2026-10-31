import copy
import json
from pathlib import Path
import unittest

from frostpunk_catalog_metadata import decode_catalog, encode_catalog, bind_metadata

ROOT = Path(__file__).resolve().parents[1]


class CatalogMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT/'localization/assets/localizations/l10n.bin').read_bytes()
        cls.graph = decode_catalog(cls.raw)
        cls.rows = [json.loads(l) for l in
                    (ROOT/'localization/source/english-occurrences.jsonl').read_bytes().splitlines()]

    def test_complete_real_catalog_and_independent_byte_reconstruction(self):
        self.assertEqual(len(self.graph['metadata']), 23820)
        self.assertEqual(self.graph['fileBytes'], 4647239)
        self.assertEqual(encode_catalog(self.graph), self.raw)
        self.assertEqual(self.graph['metadata'][-1]['sourceEnd'], len(self.raw))
        self.assertEqual(sum(r['dateStampText'] is not None for r in self.graph['metadata']), 19473)

    def test_numeric_identity_binds_notes_not_name_table_ordinal(self):
        bound = bind_metadata(self.graph, self.rows)
        self.assertEqual(len(bound), 23820)
        self.assertEqual(sum(r['sourceId'] is None for r in bound), 546)
        self.assertEqual(bound[2084]['key'], 'UI/Format/DaysShort')
        self.assertIn("abbreviation for 'days'", self.graph['metadata'][2084]['stringSlots'][2])
        self.assertNotEqual(self.graph['names'][2084]['key'], bound[2084]['key'])
        self.assertEqual(bound[1436]['key'],
                         'UI/SelectionPanel/Controls/AffectedPlacesDetails/AffectedPlacesDescription')
        self.assertIn('{SafetyLevelBefore}', self.graph['metadata'][1436]['stringSlots'][2])
        self.assertEqual(bound[18691]['key'],
                         'Generated/AgentStatisticsConfig/Hope/Change reasons/[Winterhome] Generator working/Text')

    def test_bounds_trailing_and_noncontiguous_id_rejected(self):
        with self.assertRaisesRegex(ValueError, 'catalog metadata bounds'):
            decode_catalog(self.raw[:-1])
        with self.assertRaisesRegex(ValueError, 'catalog metadata trailing bytes'):
            decode_catalog(self.raw+b'\0')
        graph = copy.deepcopy(self.graph)
        graph['names'][0]['numericId'] = 40000
        with self.assertRaisesRegex(ValueError, 'noncontiguous catalog metadata identities'):
            decode_catalog(encode_catalog(graph))

    def test_bad_date_flag_and_date_shape_rejected(self):
        first = self.graph['metadata'][0]
        flag = first['sourceStart']+20+sum(len(s.encode('utf-8', 'surrogateescape'))+1
                                          for s in first['stringSlots'])
        raw = bytearray(self.raw)
        raw[flag] = 2
        with self.assertRaisesRegex(ValueError, 'catalog metadata date flag'):
            decode_catalog(bytes(raw))
        graph = copy.deepcopy(self.graph)
        row = next(r for r in graph['metadata'] if r['dateStampText'] is not None)
        row['dateStampText'] = 'not a date-shaped field'
        with self.assertRaisesRegex(ValueError, 'catalog metadata date shape'):
            decode_catalog(encode_catalog(graph))

    def test_opaque_bytes_and_legacy_string_bytes_are_preserved(self):
        graph = copy.deepcopy(self.graph)
        row = graph['metadata'][0]
        row['opaquePrefixHex'] = bytes(range(20)).hex()
        row['opaqueSuffixHex'] = bytes(range(34)).hex()
        row['stringSlots'][1] = b'legacy\x92'.decode('utf-8', 'surrogateescape')
        raw = encode_catalog(graph)
        decoded = decode_catalog(raw)
        self.assertEqual(decoded['metadata'][0]['opaquePrefixHex'], row['opaquePrefixHex'])
        self.assertEqual(decoded['metadata'][0]['opaqueSuffixHex'], row['opaqueSuffixHex'])
        self.assertEqual(decoded['metadata'][0]['stringSlots'], row['stringSlots'])
        self.assertEqual(encode_catalog(decoded), raw)

    def test_missing_duplicate_or_ambiguous_binding_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph['names'][0]['numericId'] = graph['names'][1]['numericId']
        with self.assertRaisesRegex(ValueError, 'duplicate catalog numeric identity'):
            bind_metadata(graph, self.rows)
        graph = copy.deepcopy(self.graph)
        graph['metadata'] = graph['metadata'][:-1]
        with self.assertRaisesRegex(ValueError, 'incomplete catalog metadata membership'):
            bind_metadata(graph, self.rows)
        with self.assertRaisesRegex(ValueError, 'ambiguous catalog source key'):
            bind_metadata(self.graph, self.rows+[self.rows[0]])


if __name__ == '__main__':
    unittest.main()
