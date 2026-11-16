import unittest
import struct
from pathlib import Path
from frostpunk_assets import build_lang,parse_lang
from frostpunk_custom_locales import RU,check_locale,add_autonyms,custom_project_config


class CustomLocales(unittest.TestCase):
    def test_existing_slots_cannot_be_repurposed(self):
        for name in ('Russian','Portuguese','Ancient','Farsi','Default'):
            with self.assertRaisesRegex(ValueError,'built-in slots'):check_locale(dict(RU,name=name))
        for guid in ('00'*16,(struct.pack('<I',0x0780000b)+bytes(12)).hex()):
            with self.assertRaisesRegex(ValueError,'distinct'):check_locale(dict(RU,guidHex=guid))

    def test_new_autonym_preserves_legacy_order_and_duplicates(self):
        source=build_lang([{'ordinal':0,'key':'Numpad\udc96','value':'One'},
                           {'ordinal':1,'key':'Numpad\udc96','value':'Two'}])
        target=add_autonyms(source,[RU])
        self.assertEqual(target[8:len(source)],source[8:])
        self.assertEqual(parse_lang(target)[-1]['value'],RU['nativeName'])
        with self.assertRaisesRegex(ValueError,'already exists'):add_autonyms(target,[RU])

    def test_real_config_protects_every_original_language_and_font_rule(self):
        p=Path(__file__).resolve().parents[1]/'localization/assets/common/project.configbin'
        if not p.exists():self.skipTest('Owner source config unavailable')
        source=p.read_bytes();target=custom_project_config(source,[RU]);extra=11
        self.assertEqual(target[:35],source[:35])
        self.assertEqual(target[39:146],source[39:146])
        self.assertEqual(target[146:157],b'\1RussianVN\0')
        self.assertEqual(struct.unpack_from('<I',target,159+extra)[0],41)
        self.assertEqual(target[163+extra:3093+extra],source[163:3093])
        self.assertTrue(target.endswith(source[3093:]))
        with self.assertRaisesRegex(ValueError,'Duplicate custom locale'):custom_project_config(source,[RU,RU])

    def test_sixteen_custom_identities_do_not_consume_builtin_slots(self):
        p=Path(__file__).resolve().parents[1]/'localization/assets/common/project.configbin'
        if not p.exists():self.skipTest('Owner source config unavailable')
        locales=[RU]+[dict(RU,name='Probe'+str(i),guidHex=format(0x1000+i,'032x')) for i in range(15)]
        source=p.read_bytes();target=custom_project_config(source,locales)
        self.assertEqual(struct.unpack_from('<I',target,35)[0],28)
        self.assertEqual(target[39:146],source[39:146])
        extra=sum(len(x['name'])+2 for x in locales)
        self.assertEqual(struct.unpack_from('<I',target,159+extra)[0],101)
        self.assertEqual(target[163+extra:3093+extra],source[163:3093])

    def test_custom_face_changes_only_the_requested_custom_font_rule(self):
        p=Path(__file__).resolve().parents[1]/'localization/assets/common/project.configbin'
        if not p.exists():self.skipTest('Owner source config unavailable')
        source=p.read_bytes()
        locale=dict(RU,name='FontProbeVN',guidHex='eb'*16)
        inherited=custom_project_config(source,[RU,locale])
        original=b'\1FontProbeVN\0\1playfair.ttf\0\1playfair.ttf\0'
        replacement=b'\1FontProbeVN\0\1playfair.ttf\0\1ThaiSample.ttf\0'
        self.assertEqual(inherited.count(original),1)
        locale['fontFaceOverrides']={'playfair.ttf':'ThaiSample.ttf'}
        self.assertEqual(custom_project_config(source,[RU,locale]),inherited.replace(original,replacement))
        locale['fontFaceOverrides']={'playfair-typo.ttf':'ThaiSample.ttf'}
        with self.assertRaisesRegex(ValueError,'Unknown font role'):
            custom_project_config(source,[RU,locale])


if __name__=='__main__':unittest.main()
