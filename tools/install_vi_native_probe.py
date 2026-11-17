#!/usr/bin/env python3
"""Prepare a separate signed synthetic native-label fixture; never launches the game."""
import io
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from sign_ru_native_candidate import verify_signer_changes

BASE = ROOT / 'dist/vi-synthetic-probe-20261118/Frostpunk.app'
BASE_RECEIPT = ROOT / 'dist/vi-synthetic-probe-20261118/receipt.json'
NATIVE_DIR = ROOT / 'dist/vi-native-label-static-20261118'
PACKAGE = ROOT / 'dist/th-package-final-v2-20261118/frostpunk-th-vn-1.6.1.zip'
OUT = ROOT / 'dist/vi-native-label-probe-20261118'
DESC = 'Contents/Resources/VNLocalizations/locales.json'


def main():
    if not __debug__ or OUT.exists():
        raise ValueError('Use enabled assertions and a fresh output directory')
    base_receipt = json.loads(BASE_RECEIPT.read_bytes())
    native_receipt = json.loads((NATIVE_DIR / 'receipt.json').read_bytes())
    descriptor = (NATIVE_DIR / 'locales.json').read_bytes()
    assert sha(descriptor) == native_receipt['outputDescriptorSha256']
    assert file_sha(BASE / DESC) == native_receipt['baselineDescriptorSha256']
    assert file_sha(PACKAGE) == base_receipt['basePackage']['sha256']
    with ZipFile(io.BytesIO(PACKAGE.read_bytes())) as package:
        manifest = json.loads(package.read('manifest.json'))
    for name, value in base_receipt['changedFiles'].items():
        if name in manifest['guards']:
            manifest['guards'][name] = value
        else:
            manifest['files'][name]['target'] = value
    require_closed(BASE)
    assert state(BASE, manifest) == 'installed'
    verify_signature(BASE)
    original = (BASE / RUNTIME_ORIGINAL).read_bytes()
    engine = (BASE / RUNTIME_ENGINE).read_bytes()
    assert sha(original) == manifest['originalExecutableSha256']
    assert sha(engine) == manifest['runtimeSha256']
    verify_signer_changes(original, engine)
    OUT.mkdir()
    app = OUT / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(BASE), str(app)], check=True)
    require_closed(app)
    (app / DESC).write_bytes(descriptor)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    assert (app / DESC).read_bytes() == descriptor
    assert (app / RUNTIME_ORIGINAL).read_bytes() == original
    assert (app / RUNTIME_ENGINE).read_bytes() == engine
    verify_signature(app)
    changes = {name: file_sha(app / name) for name in
               (DESC, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources')}
    for name, value in changes.items():
        if name in manifest['guards']:
            manifest['guards'][name] = value
        else:
            manifest['files'][name]['target'] = value
    assert state(app, manifest) == 'installed'
    receipt = {
        'status': 'synthetic native-label fixture verified; game not launched',
        'app': str(app.relative_to(ROOT)),
        'baseReceiptSha256': file_sha(BASE_RECEIPT),
        'nativeReceiptSha256': file_sha(NATIVE_DIR / 'receipt.json'),
        'changedFiles': changes,
        'originalExecutableSha256': sha(original),
        'runtimeEngineSha256': sha(engine),
        'checks': ['Complete bundle state matches expected manifest',
                   'Original executable exact; signing-only engine guard passed',
                   'Synthetic descriptor exact; existing base remains untouched'],
        'boundary': 'Static fixture only; native label visibility, glyph shapes and readability are not proved.',
    }
    (OUT / 'receipt.json').write_bytes(encode(receipt))
    print(OUT / 'receipt.json')


if __name__ == '__main__':
    main()
