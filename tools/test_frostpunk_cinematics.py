"""Real-config controls for cinematic structure, reference binding and preservation."""
from pathlib import Path
import copy
import hashlib
import json
import unittest

from frostpunk_cinematics import (
    bind_inventory, build_report, decode_cinematics, encode_cinematics, iter_parts,
)

ROOT = Path(__file__).resolve().parents[1]


class CinematicStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = (ROOT / 'localization/assets/common/configs/frostpunkcinematicsconfig.bin').read_bytes()
        raw = (ROOT / 'localization/source/english-occurrences.jsonl').read_bytes()
        cls.rows = [json.loads(line) for line in raw.splitlines()]
        cls.graph = build_report(cls.data, cls.rows, hashlib.sha256(raw).hexdigest())

    def test_real_complete_workload_and_exact_binary_round_trip(self):
        self.assertEqual(hashlib.sha256(self.data).hexdigest(),
                         'd823f326e91148ea66cd7389f1cbd5ad78ac77032fd4b9dfc4ccc05bafb4b935')
        self.assertEqual(self.graph['verification'], {
            'exactEof': True, 'binaryRoundTrip': 'byte-exact', 'baskets': 19,
            'basketEntries': 95, 'parts': 212, 'catalogOccurrences': 840,
            'cinematicGroups': 10, 'cinematicEntries': 69,
            'basketSlotReferences': 219, 'textParameters': 9,
        })
        self.assertEqual(encode_cinematics(self.graph), self.data)
        ids = [line['sourceId'] for _, _, part in iter_parts(self.graph)
               for line in part['lines']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), {row['id'] for row in self.rows
                                   if row['family'] == 'Generated/CinematicsConfig'})
        self.assertEqual(self.graph['types']['FrostpunkPredefinedBooleanExpressionExpression'], 62)
        self.assertEqual(self.graph['types']['FrostpunkAgentIsLostExpression'], 3)

    def test_serialized_order_differs_from_language_table_order(self):
        part = next(part for basket, entry, part in iter_parts(self.graph)
                    if basket['name'] == 'DLC3' and entry['name'] == 'Basket 7 - DLC3')
        ids = [line['sourceId'] for line in part['lines']]
        self.assertEqual(ids, ['english.lang:1379', 'english.lang:1378', 'english.lang:1377'])
        self.assertNotEqual(ids, sorted(ids))
        self.assertEqual([line['floatFields'] for line in part['lines']],
                         [[0.0, 10.0], [3.0, 8.0], [6.0, 6.0]])
        slots = [slot for slot in self.graph['bindings']['basketSlots']
                 if slot['target'] == {'basket': 'DLC3', 'entry': 'Basket 7 - DLC3'}]
        self.assertTrue(slots)

    def test_nondefault_curve_null_subtitles_and_three_lost_flags(self):
        headers = [part['sequenceHeader'] for _, _, part in iter_parts(self.graph)]
        curves = [header for header in headers if len(header['pairs']) == 4]
        self.assertTrue(curves)
        self.assertTrue(all(header['sourceEnd'] - header['sourceStart'] == 53
                            for header in curves))
        videos = [element for group in self.graph['cinematics'] for entry in group['entries']
                  for element in entry['elements']
                  if element['type'] == 'FrostpunkCinematicVideoElement']
        self.assertEqual(len(videos), 5)
        self.assertTrue(any(video['subtitleKey'] is None for video in videos))
        lost = []

        def walk(value):
            if isinstance(value, dict):
                if value.get('type') == 'FrostpunkAgentIsLostExpression':
                    lost.append(value['flags'])
                for child in value.values():
                    walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)

        walk(self.graph['parameters'])
        self.assertEqual(lost, [[0, 1, 1]] * 3)
        self.assertEqual(encode_cinematics(self.graph), self.data)

    def test_unknown_boolean_type_is_rejected_at_type_boundary(self):
        data = bytearray(self.data)
        position = data.index(b'\x01BooleanOperationExpression\0') + 1
        data[position] = ord('X')
        with self.assertRaisesRegex(ValueError, 'unknown bool type'):
            decode_cinematics(bytes(data))

    def test_unknown_catalog_key_passes_structure_then_fails_binding(self):
        graph = copy.deepcopy(self.graph)
        line = next(iter_parts(graph))[2]['lines'][0]
        line['catalogReference'] = line['catalogReference'][:-1] + 'X'
        decoded = decode_cinematics(encode_cinematics(graph))
        with self.assertRaisesRegex(ValueError, 'unknown cinematic catalog key'):
            bind_inventory(decoded, self.rows)

    def test_duplicate_same_entry_reference_fails_complete_membership(self):
        graph = copy.deepcopy(self.graph)
        lines = next(iter_parts(graph))[2]['lines']
        self.assertGreaterEqual(len(lines), 2)
        lines[1]['catalogReference'] = lines[0]['catalogReference']
        decoded = decode_cinematics(encode_cinematics(graph))
        with self.assertRaisesRegex(ValueError, 'incomplete or duplicate cinematic catalog membership'):
            bind_inventory(decoded, self.rows)

    def test_unknown_preset_fails_before_accepting_line(self):
        graph = copy.deepcopy(self.graph)
        next(iter_parts(graph))[2]['lines'][0]['presetGuid'] = '00' * 16
        with self.assertRaisesRegex(ValueError, 'unknown text preset'):
            decode_cinematics(encode_cinematics(graph))

    def test_marker_inside_opaque_appearance_is_not_a_catalog_leaf(self):
        graph = copy.deepcopy(self.graph)
        slide = next(element for group in graph['cinematics'] for entry in group['entries']
                     for element in entry['elements']
                     if element['type'] == 'FrostpunkCinematicSlideElement')
        payload = bytearray.fromhex(slide['opaqueFields'])
        marker = b'\x01@not-a-catalog-key\0'
        payload[:len(marker)] = marker
        slide['opaqueFields'] = payload.hex()
        changed = encode_cinematics(graph)
        self.assertNotEqual(changed, self.data)
        decoded = bind_inventory(decode_cinematics(changed), self.rows)
        self.assertEqual(decoded['bindings']['catalogOccurrences'], 840)
        self.assertEqual(decoded['bindings']['slideReferencesAbsentFromEnglishInventory'],
                         self.graph['bindings']['slideReferencesAbsentFromEnglishInventory'])
        self.assertEqual(encode_cinematics(decoded), changed)

    def test_trailing_bytes_and_truncated_final_field_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'trailing bytes'):
            decode_cinematics(self.data + b'\0')
        with self.assertRaisesRegex(ValueError, 'bounds'):
            decode_cinematics(self.data[:-1])

    def test_unknown_slot_passes_catalog_binding_then_fails_target_binding(self):
        graph = copy.deepcopy(self.graph)
        slot = next(element for group in graph['cinematics'] for entry in group['entries']
                    for element in entry['elements']
                    if element['type'] == 'FrostpunkCinematicBasketSlotElement')
        slot['referenceGuid'] = '00' * 16
        decoded = decode_cinematics(encode_cinematics(graph))
        with self.assertRaisesRegex(ValueError, 'unknown basket-slot target'):
            bind_inventory(decoded, self.rows)

    def test_unknown_dynamic_parameter_fails_parameter_binding(self):
        rows = copy.deepcopy(self.rows)
        row = next(row for row in rows if row['id'] == 'english.lang:1279')
        row['value'] = '{unregisteredParameter} dead workers'
        with self.assertRaisesRegex(ValueError, 'unbound cinematic text parameter'):
            bind_inventory(decode_cinematics(self.data), rows)


if __name__ == '__main__':
    unittest.main()
