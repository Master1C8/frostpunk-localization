import json
from pathlib import Path
import struct
import unittest

from frostpunk_native_strings import decode_macho, extract_strings
from native_string_views import interior_views

ROOT = Path(__file__).resolve().parents[1]


class NativeViewTests(unittest.TestCase):
    def test_real_shared_suffixes_are_context_not_new_translation_rows(self):
        raw = (ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/MacOS/Frostpunk').read_bytes()
        graph = decode_macho(raw)
        rows = extract_strings(raw, graph)
        result = interior_views(raw, graph, rows)
        self.assertEqual(len(result['views']), 9)
        self.assertEqual(len(result['referenceCandidates']), 27)
        self.assertTrue(any(r['value'] == 'Scale' and r['parentValue'] == 'GetScale'
                            for r in result['views']))
        self.assertFalse(any(r['parentSourceId'] == 'native.__ustring:20364992'
                             for r in result['views']))
        for row in result['views']:
            self.assertEqual(row['value'].encode(row['encoding'], 'surrogateescape'),
                             raw[slice(*row['sourceSpan'])])

    def test_matching_pointer_is_required_not_a_raw_substring(self):
        def fixture(destination):
            instruction = b'\x48\x8d\x05'+struct.pack('<i', destination-0x1007)
            raw = instruction+b'GetScale\0'
            graph = {'sections': [{'section': '__text', 'segment': '__TEXT',
                                   'address': 0x1000, 'offset': 0, 'bytes': 7}]}
            rows = [{'id': 'parent', 'address': 0x2000, 'sourceSpan': [7, 15],
                     'encoding': 'utf-8', 'value': 'GetScale'}]
            return interior_views(raw, graph, rows)
        self.assertEqual(fixture(0x2003)['views'][0]['value'], 'Scale')
        self.assertEqual(fixture(0x2000)['views'], [])
        self.assertEqual(fixture(0x3000)['views'], [])

    def test_utf16_alignment_and_duplicate_addresses(self):
        instruction = b'\x48\x8d\x05'+struct.pack('<i', 0x2001-0x1007)
        raw = instruction+'ABC\0'.encode('utf-16le')
        graph = {'sections': [{'section': '__text', 'segment': '__TEXT',
                               'address': 0x1000, 'offset': 0, 'bytes': 7}]}
        rows = [{'id': 'parent', 'address': 0x2000, 'sourceSpan': [7, 13],
                 'encoding': 'utf-16le', 'value': 'ABC'}]
        self.assertEqual(interior_views(raw, graph, rows)['views'], [])
        with self.assertRaisesRegex(ValueError, 'ambiguous native pool addresses'):
            interior_views(raw, graph, rows+rows)


if __name__ == '__main__':
    unittest.main()
