"""Verify primary and derived authored inputs before crediting a compiled build."""
import hashlib
from pathlib import Path


def verify_authored_inputs(root, batches):
    root = Path(root).resolve()
    checked = {}
    for batch in batches:
        for binding in [batch]+batch.get('derivedInputs', []):
            path = (root/binding['path']).resolve()
            if not path.is_relative_to(root):
                raise ValueError('Authored input escapes the canonical project')
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != binding['sha256']:
                raise ValueError('Authored input fingerprint differs: '+binding['path'])
            checked[binding['path']] = digest
    return checked
