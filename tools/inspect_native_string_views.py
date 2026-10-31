#!/usr/bin/env python3
"""Generate source-context aliases over the existing native pool inventory."""
import hashlib
import json
from pathlib import Path

from frostpunk_native_strings import decode_macho
from native_string_views import interior_views
from rebind_source_classification import write_rebind_outputs

ROOT = Path(__file__).resolve().parents[1]
Q = ROOT/'localization/source/review/native-source-inventory-20261101'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def main():
    receipt = Q/'interior-view-inspection.json'
    output = Q/'interior-views.json'
    if output.exists() or receipt.exists() or receipt.with_name(receipt.stem+'-plan.json').exists():
        raise ValueError('Existing native view outcome requires reconciliation')
    path = ROOT/'localization/source/native-text-inventory.json'
    manifest_raw = path.read_bytes()
    manifest = json.loads(manifest_raw)
    source = ROOT/manifest['source']['path']
    raw = source.read_bytes()
    if sha(raw) != manifest['source']['sha256']:
        raise ValueError('Native view executable source differs')
    units = ROOT/'localization/source/native-string-occurrences.jsonl'
    units_raw = units.read_bytes()
    if sha(units_raw) != manifest['outputs'][str(units.relative_to(ROOT))]['sha256']:
        raise ValueError('Native view pool inventory differs')
    rows = [json.loads(line) for line in units_raw.splitlines()]
    result = interior_views(raw, decode_macho(raw), rows)
    encoded = (json.dumps(result, ensure_ascii=True, indent=2)+'\n').encode()
    report = {'schemaVersion': 1, 'sourceInventory': {'path': str(path.relative_to(ROOT)), 'sha256': sha(manifest_raw)},
              'sourceSha256': sha(raw), 'physicalPoolRows': len(rows),
              'contextViewCount': len(result['views']), 'byteReferenceCandidates': len(result['referenceCandidates']),
              'output': {'path': str(output.relative_to(ROOT)), 'sha256': sha(encoded)},
              'dependencies': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in [
                  Path(__file__).resolve(), ROOT/'tools/native_string_views.py', ROOT/'tools/frostpunk_native_strings.py']},
              'scope': 'Additional shared-byte context, not translation or exhaustive native consumer/visibility coverage.'}
    frozen = {source: raw, units: units_raw, path: manifest_raw}
    write_rebind_outputs({output: encoded}, frozen, receipt,
                         (json.dumps(report, ensure_ascii=True, indent=2)+'\n').encode())
    print(json.dumps({'contextViews': len(result['views']), 'referenceCandidates': len(result['referenceCandidates'])}))


if __name__ == '__main__':
    main()
