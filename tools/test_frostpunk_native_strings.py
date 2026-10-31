import copy
import hashlib
from pathlib import Path
import struct
import unittest

from frostpunk_native_strings import decode_macho, extract_strings, candidate_references

ROOT = Path(__file__).resolve().parents[1]


class NativeStringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/MacOS/Frostpunk').read_bytes()
        assert hashlib.sha256(cls.raw).hexdigest() == '0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca'
        cls.graph = decode_macho(cls.raw)
        cls.rows = extract_strings(cls.raw, cls.graph)

    def test_real_sections_full_literal_bytes_and_function_bounds(self):
        self.assertEqual(len(self.graph['sections']), 24)
        self.assertEqual(len(self.graph['functionStarts']), 92938)
        for row in self.rows:
            a, b = row['sourceSpan']
            raw = self.raw[a:b]
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row['valueSha256'])
            self.assertEqual(row['value'].encode(row['encoding'], 'surrogateescape'), raw)
            self.assertFalse(any(self.raw[slice(*row['terminatorSpan'])]))
        saved = next(r for r in self.rows if r['value'] == 'Saved game %3d')
        self.assertEqual(saved['sourceSpan'], [20364992, 20365020])
        self.assertEqual(saved['codeUnits'], 14)

    def test_real_saved_game_reference_has_actual_function_bound(self):
        refs = candidate_references(self.raw, self.graph, self.rows)
        row = next(r for r in self.rows if r['value'] == 'Saved game %3d')
        selected = [r for r in refs if r['id'] == row['id']]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]['instructionAddress'], 0x10042d86b)
        self.assertEqual(selected[0]['destinationAddress'], row['address'])
        self.assertEqual(selected[0]['functionStart'], 0x10042d5e0)
        self.assertEqual(selected[0]['functionEnd'], 0x10042d9dc)

    def test_bad_header_and_command_accounting_rejected(self):
        with self.assertRaisesRegex(ValueError, 'short Mach-O header'):
            decode_macho(self.raw[:10])
        raw = bytearray(self.raw)
        raw[0] = 0
        with self.assertRaisesRegex(ValueError, 'unsupported Mach-O magic or CPU'):
            decode_macho(bytes(raw))
        raw = bytearray(self.raw)
        struct.pack_into('<I', raw, 20, len(raw))
        with self.assertRaisesRegex(ValueError, 'Mach-O load-command bounds'):
            decode_macho(bytes(raw))
        raw = bytearray(self.raw)
        struct.pack_into('<I', raw, 36, 4)
        with self.assertRaisesRegex(ValueError, 'Mach-O command size'):
            decode_macho(bytes(raw))

    def test_native_section_and_function_table_bounds_rejected(self):
        raw = bytearray(self.raw)
        pos = 32
        while pos < 32+struct.unpack_from('<I', raw, 20)[0]:
            cmd, size = struct.unpack_from('<II', raw, pos)
            if cmd == 0x19:
                for n in range(struct.unpack_from('<I', raw, pos+64)[0]):
                    off = pos+72+80*n
                    if raw[off:off+16].rstrip(b'\0') == b'__cstring':
                        struct.pack_into('<I', raw, off+48, len(raw))
            pos += size
        with self.assertRaisesRegex(ValueError, 'Mach-O section bounds'):
            decode_macho(bytes(raw))
        # The final signature/symbol bytes are outside this decoder's scope;
        # truncate inside the actual function-start table, not an unrelated tail.
        with self.assertRaisesRegex(ValueError, 'Mach-O function-start bounds'):
            decode_macho(self.raw[:29624704+128656-1])

    def test_missing_utf16_terminator_or_odd_section_rejected(self):
        graph = copy.deepcopy(self.graph)
        section = next(s for s in graph['sections'] if s['section'] == '__ustring')
        section['bytes'] -= 1
        with self.assertRaisesRegex(ValueError, 'unaligned native string section'):
            extract_strings(self.raw, graph)
        raw = bytearray(self.raw)
        section = next(s for s in self.graph['sections'] if s['section'] == '__ustring')
        raw[section['offset']+section['bytes']-2:section['offset']+section['bytes']] = b'A\0'
        with self.assertRaisesRegex(ValueError, 'unterminated native literal section'):
            extract_strings(bytes(raw), self.graph)

    def test_legacy_byte_identity_and_utf16_code_units(self):
        a = b'legacy\x92\0'
        b = 'A\U0001f600\0'.encode('utf-16le')
        graph = {'sections': [
            {'segment': '__TEXT', 'section': '__cstring', 'offset': 0, 'bytes': len(a), 'address': 0x1000},
            {'segment': '__TEXT', 'section': '__ustring', 'offset': len(a), 'bytes': len(b), 'address': 0x2000}]}
        rows = extract_strings(a+b, graph)
        self.assertEqual(rows[0]['value'].encode('utf-8', 'surrogateescape'), a[:-1])
        self.assertEqual(rows[1]['codeUnits'], 3)
        self.assertEqual(len(rows[1]['value']), 2)

    def test_rip_displacement_positive_control(self):
        raw = b'\x48\x8d\x05'+struct.pack('<i', 0x2000-0x1007)
        graph = {'sections': [{'segment': '__TEXT', 'section': '__text', 'offset': 0,
                              'bytes': 7, 'address': 0x1000}], 'functionStarts': [0x1000, 0x1007]}
        row = {'id': 'fixture', 'address': 0x2000}
        result = candidate_references(raw, graph, [row])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['id'], 'fixture')
        self.assertEqual(result[0]['destinationAddress'], 0x2000)
        self.assertEqual(candidate_references(raw, graph, [{'id': 'other', 'address': 0x2001}]), [])


if __name__ == '__main__':
    unittest.main()
