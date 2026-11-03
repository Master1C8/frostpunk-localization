import os
from pathlib import Path
import tempfile
import unittest
from ru_vn_installer import value,path_in,state,sha

class InstallerGuards(unittest.TestCase):
    def test_existing_owner_file_cannot_masquerade_as_absent_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();p=root/'Contents/new';p.parent.mkdir();p.write_text('owner file')
            m={'guards':{},'files':{'Contents/new':{'source':None,'target':'expected-new-hash'}}}
            with self.assertRaisesRegex(ValueError,'Unsupported or partial game state'):state(root,m)
            self.assertEqual(p.read_text(),'owner file')

    def test_link_cannot_replace_a_regular_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'new';os.symlink('missing',p)
            with self.assertRaisesRegex(ValueError,'Expected a regular bundle file'):value(p,{'source':None,'target':'hash'})

    def test_matching_positive_payload_and_escape_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();(root/'Contents').mkdir();p=root/'Contents/new';p.write_text('new payload')
            m={'guards':{},'files':{'Contents/new':{'source':None,'target':sha(p)}}}
            self.assertEqual(state(root,m),'installed')
            with self.assertRaisesRegex(ValueError,'Unsafe package path'):path_in(root,'Contents/../outside')
            p.unlink();os.symlink('../../outside',p)
            with self.assertRaisesRegex(ValueError,'escapes its bundle'):path_in(root,'Contents/new')

if __name__=='__main__':unittest.main()
