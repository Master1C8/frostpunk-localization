import unittest
from frostpunk_assets import build_lang
from frostpunk_language_pack import build_pack,parse_pack,VN_GUID,VN_NATIVE_NAME,filename_hash,add_pack_to_localizations
from frostpunk_assets import HEADER,RECORD,read_payload
from frostpunk_archive_overlay import records_from_bytes
import struct,io


class NativePack(unittest.TestCase):
    def setUp(self):
        self.lang=build_lang([{'ordinal':0,'key':'Choice/It\udc92s','value':'Text \U0001d11e'},
                              {'ordinal':1,'key':'Choice/It\udc92s','value':'Duplicate occurrence'}])

    def test_header_identity_and_opaque_lang_roundtrip(self):
        value=build_pack(self.lang);decoded=parse_pack(value)
        self.assertEqual(decoded['guid'],VN_GUID.hex())
        self.assertEqual(decoded['nativeName'],VN_NATIVE_NAME)
        self.assertEqual(decoded['lang'],self.lang)
        self.assertEqual(decoded['records'],2)

    def test_bad_identity_and_terminated_strings_rejected(self):
        for kwargs in ({'guid':bytes(16)},{'name':'bad\0name'},{'native_name':'bad\0name'}):
            with self.assertRaises(ValueError):build_pack(self.lang,**kwargs)
        with self.assertRaises(ValueError):parse_pack(build_pack(self.lang)[:50])

    def test_tail_font_and_lang_bounds_rejected(self):
        value=build_pack(self.lang)
        for bad in (value+b'x',value[:-1],value[:-2]+b'\1\0'):
            with self.assertRaises(ValueError):parse_pack(bad)

    def test_known_archive_identity(self):
        self.assertEqual(filename_hash('english.lang'),0x781880b4)

    def test_append_preserves_existing_russian_and_opaque_archive_bytes(self):
        name=b'russian.lang';identity=filename_hash(name.decode())
        prefix=HEADER+struct.pack('<Q',1)
        files={'localizations.dat':b'gap'+self.lang+b'tail',
               'localizations.idx':prefix+RECORD.pack(identity,len(self.lang),len(self.lang),3,0),
               'localizations.str':prefix+struct.pack('<II',identity,len(name))+name}
        result=add_pack_to_localizations(files,build_pack(self.lang))
        self.assertTrue(result['localizations.dat'].startswith(files['localizations.dat']))
        rows=records_from_bytes(result,'localizations')
        self.assertEqual([r['identity'] for r in rows],sorted(r['identity'] for r in rows))
        russian=next(r for r in rows if r['name']=='russian.lang')
        pos=11+russian['ordinal']*RECORD.size
        self.assertEqual(result['localizations.idx'][pos:pos+RECORD.size],files['localizations.idx'][11:])
        self.assertIn(files['localizations.str'][11:],result['localizations.str'][11:])
        self.assertEqual(read_payload(io.BytesIO(result['localizations.dat']),russian),self.lang)
        with self.assertRaisesRegex(ValueError,'already present'):
            add_pack_to_localizations(result,build_pack(self.lang))


if __name__=='__main__':unittest.main()
