import hashlib
import io
from pathlib import Path
import struct
import unittest

from frostpunk_archive_overlay import append_overrides, records_from_bytes, engine_gzip
from frostpunk_assets import HEADER, RECORD, read_payload

ROOT = Path(__file__).resolve().parents[1]


class ArchiveOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/Resources'
        cls.files = {f'localizations{ext}': (cls.base/f'localizations{ext}').read_bytes()
                     for ext in ('.dat', '.idx', '.str')}

    def test_real_no_override_is_byte_exact(self):
        self.assertEqual(append_overrides(self.files, 'localizations', {}), self.files)

    def test_real_russian_identity_only_changes_three_fields_and_appended_bytes(self):
        payload = (ROOT/'localization/assets/localizations/english.lang').read_bytes()
        out = append_overrides(self.files, 'localizations', {'russian.lang': payload})
        self.assertEqual(out['localizations.str'], self.files['localizations.str'])
        self.assertEqual(out['localizations.dat'][:len(self.files['localizations.dat'])], self.files['localizations.dat'])
        before = records_from_bytes(self.files, 'localizations')
        after = records_from_bytes(out, 'localizations')
        self.assertEqual(len(after), 20)
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(changed, [17])
        offset = 11+17*RECORD.size
        self.assertEqual(out['localizations.idx'][:offset+4], self.files['localizations.idx'][:offset+4])
        self.assertEqual(out['localizations.idx'][offset+28:], self.files['localizations.idx'][offset+28:])
        self.assertEqual(after[17]['name'], 'russian.lang')
        with io.BytesIO(out['localizations.dat']) as handle:
            self.assertEqual(read_payload(handle, after[17]), payload)

    def test_repeat_build_is_deterministic_from_same_base(self):
        payload = b'candidate text payload'
        a = append_overrides(self.files, 'localizations', {'russian.lang': payload})
        b = append_overrides(self.files, 'localizations', {'russian.lang': payload})
        self.assertEqual(a, b)

    def test_unknown_identity_or_incomplete_triplet_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unknown archive override identity'):
            append_overrides(self.files, 'localizations', {'missing.lang': b'text'})
        with self.assertRaisesRegex(ValueError, 'explicit archive triplet required'):
            append_overrides({'localizations.dat': b''}, 'localizations', {})

    def test_real_bad_index_rejected_before_append(self):
        bad = dict(self.files)
        idx = bytearray(bad['localizations.idx'])
        struct.pack_into('<Q', idx, 11+4+8+8, len(bad['localizations.dat'])+1)
        bad['localizations.idx'] = bytes(idx)
        with self.assertRaisesRegex(ValueError, 'invalid overlay source record'):
            append_overrides(bad, 'localizations', {'russian.lang': b'text'})

    def test_gaps_flags_and_record_order_preserved_on_small_fixture(self):
        a = b'first'; b = engine_gzip(b'second')
        dat = b'opaque-prefix'+a+b'unrelated-gap'+b+b'opaque-tail'
        offset_a = len(b'opaque-prefix'); offset_b = offset_a+len(a)+len(b'unrelated-gap')
        idx = HEADER+struct.pack('<Q', 2)+RECORD.pack(7, len(b), 6, offset_b, 1)+RECORD.pack(9, len(a), 5, offset_a, 0)
        names = HEADER+struct.pack('<Q', 2)+struct.pack('<II', 7, 1)+b'B'+struct.pack('<II', 9, 1)+b'A'
        source = {'x.dat': dat, 'x.idx': idx, 'x.str': names}
        result = append_overrides(source, 'x', {'A': b'replaced'})
        self.assertEqual(result['x.dat'][:len(dat)], dat)
        old, new = records_from_bytes(source, 'x'), records_from_bytes(result, 'x')
        self.assertEqual(old[0], new[0])
        self.assertEqual([r['name'] for r in new], ['B', 'A'])
        self.assertEqual(new[1]['compressionFlag'], 0)


if __name__ == '__main__':
    unittest.main()
