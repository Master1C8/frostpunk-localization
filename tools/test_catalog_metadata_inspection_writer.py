"""Exercise only report publication; codec/source parsing is tested separately."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import inspect_catalog_metadata as inspection


class InspectionWriterTests(unittest.TestCase):
    def files(self):
        report = {'metadataRecords': 1, 'completeEof': True,
                  'fullReconstruction': 'synthetic writer fixture',
                  'customAnnotationRecords': 0, 'catalogOnlyEntries': 0,
                  'catalogOnlyWithCustomAnnotations': 0, 'dateShapedFields': 0}
        return {'annotations.json': b'[]\n', 'catalog-only-metadata.json': b'[]\n',
                'scan.json': (json.dumps(report)+'\n').encode()}

    def test_positive_writer_control_uses_all_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            output = root/'localization/source/review/fixture'
            files = self.files()
            with patch.object(inspection, 'ROOT', root), \
                    patch.object(inspection, 'inspect', return_value=files), \
                    patch('sys.argv', ['inspect', '--output', str(output)]), \
                    contextlib.redirect_stdout(io.StringIO()):
                inspection.main()
            self.assertEqual({p.name: p.read_bytes() for p in output.iterdir()}, files)

    def test_failure_between_writes_leaves_partial_output_and_refuses_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            output = root/'localization/source/review/fixture'
            original_open = Path.open
            def fail_second(path, *args, **kwargs):
                if path == output/'catalog-only-metadata.json':
                    raise OSError('injected failure between report writes')
                return original_open(path, *args, **kwargs)
            with patch.object(inspection, 'ROOT', root), \
                    patch.object(inspection, 'inspect', return_value=self.files()), \
                    patch('sys.argv', ['inspect', '--output', str(output)]):
                with patch.object(Path, 'open', fail_second):
                    with self.assertRaisesRegex(OSError, 'injected failure between report writes'):
                        inspection.main()
                self.assertEqual((output/'annotations.json').read_bytes(), b'[]\n')
                self.assertFalse((output/'catalog-only-metadata.json').exists())
                self.assertFalse((output/'scan.json').exists())
                with self.assertRaisesRegex(ValueError, 'existing immutable inspection outcome'):
                    inspection.main()
                self.assertEqual((output/'annotations.json').read_bytes(), b'[]\n')


if __name__ == '__main__':
    unittest.main()
