"""Verify the two-field neutral-past/Technology Tree repair against its immutable pre-repair build."""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / 'tools'))
from frostpunk_assets import parse_lang, build_lang
from validate_source import validate_target

Q = Path(__file__).resolve().parent
read = lambda p: json.loads(Path(p).read_text())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
before = read(Q / 'before-manifest.json')
manifest_path = ROOT / 'localization/locales/ru/build/draft-manifest.json'
after = read(manifest_path)
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip() == '0755e4657e91a34bdb6eb2149a516d42a0e129d2'
assert (Q / 'before-manifest.json').read_bytes() == subprocess.check_output(['git', 'show', 'HEAD:localization/locales/ru/build/draft-manifest.json'], cwd=ROOT)
changed_ids = read(Q / 'changed-ids.json')
assert changed_ids == ['english.lang:4657', 'english.lang:11773']
owned_batches = {
    'localization/locales/ru/batches/148-care-children-moonshine-and-amputation-consequences.json': 'english.lang:4657',
    'localization/locales/ru/batches/048-generated-status-errors-controls-and-settings.json': 'english.lang:11773',
}
assert [b['path'] for b in before['batches']] == [b['path'] for b in after['batches']]
actual_batch_changes = []
targets = {}
for old, new in zip(before['batches'], after['batches']):
    p = ROOT / new['path']
    assert sha(p) == new['sha256']
    if old != new:
        assert old['strings'] == new['strings'] and new['path'] in owned_batches
        snapshot = Q / ('before-' + p.name)
        assert sha(snapshot) == old['sha256']
        a, b = read(snapshot), read(p)
        expected_id = owned_batches[new['path']]
        assert set(a['translations']) == set(b['translations'])
        assert [k for k in a['translations'] if a['translations'][k] != b['translations'][k]] == [expected_id]
        old_values = a.pop('translations')
        new_values = b.pop('translations')
        assert a == b
        targets[expected_id] = (old_values[expected_id], new_values[expected_id])
        actual_batch_changes.append(new['path'])
    else:
        assert old['sha256'] == new['sha256']
assert set(actual_batch_changes) == set(owned_batches)
for field in ['authoredStrings', 'changedStrings', 'totalRecords', 'sourceLangSha256', 'sourceInventorySha256', 'sourceGlossaryRawSha256', 'validationDependencies']:
    assert before[field] == after[field]
for p, expected in after['validationDependencies'].items():
    assert sha(ROOT / p) == expected
assert sha(ROOT / 'localization/source/english-occurrences.jsonl') == after['sourceInventorySha256']
assert sha(ROOT / 'localization/glossary/glossary.json') == after['sourceGlossaryRawSha256']
source_path = ROOT / 'localization/assets/localizations/english.lang'
assert sha(source_path) == after['sourceLangSha256']
old_path, new_path = ROOT / before['artifact'], ROOT / after['artifact']
assert sha(old_path) == before['artifactSha256'] and sha(new_path) == after['artifactSha256']
source_raw, old_raw, new_raw = source_path.read_bytes(), old_path.read_bytes(), new_path.read_bytes()
source, old_rows, new_rows = map(parse_lang, [source_raw, old_raw, new_raw])
assert len(source) == len(old_rows) == len(new_rows) == 23475
# The first uint32 is the byte size minus four, not an opaque version field.
# Regression: shortening a translated value must update size but preserve count.
assert source_raw[4:8] == old_raw[4:8] == new_raw[4:8]
for raw, records in [(source_raw, source), (old_raw, old_rows), (new_raw, new_rows)]:
    assert struct.unpack_from('<II', raw) == (len(raw) - 4, 23475)
    assert build_lang(records) == raw
token = re.compile(r'\{[^{}\n]+\}|\|[^|\n]*\||<[^<>\n]+>')
tails = lambda s: [re.search(r'[ \t]*$', v).group() for v in s.split('\n')]
delta = []
for s, a, b in zip(source, old_rows, new_rows):
    assert s['ordinal'] == a['ordinal'] == b['ordinal']
    assert s['key'] == a['key'] == b['key']
    assert source_raw[s['keySpan'][0]:s['keySpan'][1]] == old_raw[a['keySpan'][0]:a['keySpan'][1]] == new_raw[b['keySpan'][0]:b['keySpan'][1]]
    if a['value'] != b['value']:
        k = f"english.lang:{s['ordinal']}"
        assert k in targets and (a['value'], b['value']) == targets[k]
        assert token.findall(s['value']) == token.findall(b['value']) == []
        assert tails(s['value']) == tails(b['value'])
        assert s['value'].count('\n') == b['value'].count('\n')
        assert re.findall(r'\d+', s['value']) == re.findall(r'\d+', b['value']) == []
        delta.append(k)
    else:
        assert old_raw[a['sourceSpan'][0]:a['sourceSpan'][1]] == new_raw[b['sourceSpan'][0]:b['sourceSpan'][1]]
assert delta == changed_ids
validate_target(source, new_rows)
for row in read(Q / 'review-rows.json'):
    ordinal = int(row['id'].split(':')[1])
    assert row['source'] == source[ordinal]['value'] and row['key'] == source[ordinal]['key']
    assert row['beforeTarget'] == old_rows[ordinal]['value'] and row['target'] == new_rows[ordinal]['value']
assert after['binaryReadBack'] == 'passed' and after['protectionValidation'] == 'passed across every record'
result = {
    'schemaVersion': 1, 'verifierSha256': sha(Path(__file__)),
    'beforeArtifactSha256': before['artifactSha256'], 'artifactSha256': after['artifactSha256'],
    'changedIds': delta, 'exactOrderedValueChanges': 2, 'unrelatedValueChanges': 0,
    'recordCount': 23475, 'rawKeysAndOrder': 'exact against English and prior LANG',
    'authoredAndChangedCounts': 'unchanged', 'onlyAuthoredBatchChanges': actual_batch_changes,
    'reviewRowBindings': 'passed for all eight closure rows',
    'protectionValidation': after['protectionValidation'], 'binaryReadBack': after['binaryReadBack'],
    'sourceAndDependencies': 'exact unchanged hashes',
    'scope': 'Technical two-field repair verification only; not semantic, independent or runtime acceptance',
}
output = Q / 'mechanical-verification.json'
assert not output.exists()
output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(result, ensure_ascii=False, indent=2))
