import copy,json,struct,unittest
from pathlib import Path
from frostpunk_unlocks import decode_unlocks,encode_unlocks,bind_unlocks

ROOT=Path(__file__).resolve().parents[1]


class UnlockCodecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=(ROOT/'localization/assets/common/configs/frostpunkunlocksconfig.bin').read_bytes()
        cls.graph=decode_unlocks(cls.raw)
        cls.rows=[json.loads(line) for line in (ROOT/'localization/source/english-occurrences.jsonl').read_bytes().splitlines()]

    def test_complete_real_file_roundtrip_and_distinct_identity_fields(self):
        self.assertEqual(len(self.graph['entries']),233)
        self.assertEqual(self.graph['fileBytes'],13056)
        self.assertEqual(encode_unlocks(self.graph),self.raw)
        bindings=bind_unlocks(self.graph,self.rows)
        self.assertEqual(len(bindings),9)
        self.assertEqual({b['sourceId'] for b in bindings},{f'english.lang:{n}' for n in range(18727,18736)})
        self.assertEqual(self.graph['entries'][0]['symbol'],'SociotechButton')
        self.assertEqual(bindings[0]['sourceId'],'english.lang:18729')

    def test_truncation_trailing_bytes_and_wrong_count_rejected(self):
        with self.assertRaisesRegex(ValueError,'unlock bounds'):decode_unlocks(self.raw[:-1])
        with self.assertRaisesRegex(ValueError,'unlock trailing bytes'):decode_unlocks(self.raw+b'\0')
        with self.assertRaisesRegex(ValueError,'unlock trailing bytes'):
            decode_unlocks(struct.pack('<I',232)+self.raw[4:])

    def test_entry_and_string_flags_rejected(self):
        for offset,reason in [(4,'unlock entry flag'),(5,'unlock string flag')]:
            raw=bytearray(self.raw);raw[offset]=2
            with self.assertRaisesRegex(ValueError,reason):decode_unlocks(bytes(raw))

    def test_duplicate_guid_and_foreign_reference_rejected(self):
        graph=copy.deepcopy(self.graph);graph['entries'][1]['guid']=graph['entries'][0]['guid']
        with self.assertRaisesRegex(ValueError,'duplicate unlock GUID'):decode_unlocks(encode_unlocks(graph))
        graph=copy.deepcopy(self.graph);graph['entries'][0]['catalogReference']='@Unrelated/Display name'
        with self.assertRaisesRegex(ValueError,'unlock catalog-reference prefix'):decode_unlocks(encode_unlocks(graph))

    def test_missing_ambiguous_and_wrong_owner_binding_rejected(self):
        with self.assertRaisesRegex(ValueError,'unresolved unlock display reference'):
            bind_unlocks(self.graph,[r for r in self.rows if r['id']!='english.lang:18731'])
        with self.assertRaisesRegex(ValueError,'ambiguous source key'):
            bind_unlocks(self.graph,self.rows+[self.rows[18731]])
        graph=copy.deepcopy(self.graph)
        graph['entries'][0]['catalogReference']=graph['entries'][1]['catalogReference']
        with self.assertRaisesRegex(ValueError,'unlock reference/symbol ownership differs'):
            bind_unlocks(graph,self.rows)


if __name__=='__main__':unittest.main()
