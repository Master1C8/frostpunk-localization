"""Read the actual compiled RU corpus for a correction cycle; never author text."""
import copy
import hashlib
import json
from pathlib import Path

from frostpunk_assets import build_lang, parse_lang
from frostpunk_native_strings import decode_macho, extract_strings
from frostpunk_native_text_patch import patch_literal_data
from sign_ru_native_candidate import verify_signer_changes
from localization_input_fingerprints import verify_authored_inputs
from ru_editorial_review_sets import compare_corpora
from validate_source import validate_target


def collect_current(root, baseline_manifest, baseline_rows):
    root = Path(root).resolve()
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    checkpoint_path = root/'localization/CHECKPOINT.json'
    frozen = {checkpoint_path: checkpoint_path.read_bytes()}
    cp = json.loads(frozen[checkpoint_path])['ruDraft']
    manifest_path = root/cp['manifest']
    frozen[manifest_path] = manifest_path.read_bytes()
    manifest = json.loads(frozen[manifest_path])
    for key, expected in [('sourceLangSha256', baseline_manifest['source']['sha256']),
                          ('sourceInventorySha256', baseline_manifest['inventory']['sha256'])]:
        if manifest[key] != expected:
            raise ValueError('Source binding changed; evaluate full semantic restart')
    for reference in baseline_manifest['frozenContext']:
        if reference['path'] in ('localization/glossary/glossary.json', 'localization/glossary/locales/ru/draft.json'):
            path = root/reference['path']
            frozen[path] = path.read_bytes()
            if sha(frozen[path]) != reference['sha256']:
                raise ValueError('Glossary bytes changed; reconcile meaning/fingerprint before semantic evidence reuse')
    for relative, digest in verify_authored_inputs(root, manifest['batches']).items():
        path = root/relative
        frozen[path] = path.read_bytes()
        if sha(frozen[path]) != digest:
            raise ValueError('Authored inputs changed during read')
    source_path = root/baseline_manifest['source']['path']
    target_path = root/manifest['artifact']
    inventory_path = root/baseline_manifest['inventory']['path']
    for path in (source_path, target_path, inventory_path):
        frozen[path] = path.read_bytes()
    if sha(frozen[source_path]) != manifest['sourceLangSha256'] or sha(frozen[target_path]) != manifest['artifactSha256'] or sha(frozen[inventory_path]) != manifest['sourceInventorySha256']:
        raise ValueError('Current compiled source/target inventory differs')
    source, target = parse_lang(frozen[source_path]), parse_lang(frozen[target_path])
    validate_target(source, target)
    if build_lang(target) != frozen[target_path] or not (len(source) == len(target) == 23475):
        raise ValueError('Current LANG reconstruction differs')
    owners, reasons = {}, {}
    for record in manifest['batches']:
        batch = json.loads(frozen[root/record['path']])
        ids = list(batch['translations'])
        if 'creditsHeadings' in batch:
            ids.append('english.lang:330')
        if 'subtitleCues' in batch:
            ids.extend(json.loads(frozen[root/batch['subtitleCues']])['tracks'])
        if len(ids) != record['strings'] or any(i in owners for i in ids):
            raise ValueError('Current authored ID ownership differs')
        owners.update({i: record['path'] for i in ids})
        reasons.update(batch.get('intentionalUnchanged', {}))
    if len(owners) != 23475:
        raise ValueError('Current authored ID coverage incomplete')
    current = copy.deepcopy(baseline_rows)
    lang = [r for r in current if r['id'].startswith('english.lang:')]
    if len(lang) != 23475:
        raise ValueError('Baseline LANG inventory differs')
    for row, src, dst in zip(lang, source, target):
        if row['id'] != 'english.lang:'+str(src['ordinal']) or row['key'] != src['key'] or row['source'] != src['value']:
            raise ValueError('Source alignment changed; full semantic restart required')
        row.update(target=dst['value'], targetUtf16Sha256=sha(dst['value'].encode('utf-16le', 'surrogatepass')),
                   owner=owners[row['id']], intentionalUnchanged=reasons.get(row['id']))
        if row['role'] in ('display', 'mixed') and row['target'] == row['source'] and not row['intentionalUnchanged']:
            raise ValueError('Unexplained unchanged display text')
    authored_path = root/cp['nativeTextAdaptation']['authored']
    receipt_path = root/cp['nativeTextAdaptation']['receipt']
    for path in (authored_path, receipt_path):
        frozen[path] = path.read_bytes()
    authored, receipt = json.loads(frozen[authored_path]), json.loads(frozen[receipt_path])
    original_path = root/baseline_manifest['native']['source']['path']
    native_path = root/receipt['artifact']
    frozen[original_path], frozen[native_path] = original_path.read_bytes(), native_path.read_bytes()
    if sha(frozen[original_path]) != baseline_manifest['native']['source']['sha256'] or sha(frozen[native_path]) != receipt['sha256']:
        raise ValueError('Native source/target identity differs')
    unsigned, _ = patch_literal_data(frozen[original_path], authored)
    verify_signer_changes(unsigned, frozen[native_path])
    parsed = {r['id']: r for r in extract_strings(frozen[native_path], decode_macho(frozen[native_path]))}
    edits = {r['id']: r for r in authored['edits']}
    native_rows = [r for r in current if not r['id'].startswith('english.lang:')]
    if set(edits) != {r['id'] for r in native_rows}:
        raise ValueError('Native source unit scope changed; evaluate full semantic restart')
    for row in native_rows:
        edit = edits[row['id']]
        if edit['source'] != row['source'] or edit['sourceSpan'] != row['sourceSpan'] or parsed[row['id']]['value'] != edit['target']:
            raise ValueError('Native source/span/target alignment differs')
        row.update(target=edit['target'], targetUtf16Sha256=sha(edit['target'].encode('utf-16le')),
                   owner=str(authored_path.relative_to(root)), consumerContext=edit['context'], adaptation=edit['adaptation'])
    changed = compare_corpora(baseline_rows, current)
    return current, {'langSha256': manifest['artifactSha256'], 'nativeSha256': receipt['sha256'],
                     'units': len(current), 'changedIds': changed,
                     'manifest': str(manifest_path.relative_to(root)),
                     'nativeReceipt': str(receipt_path.relative_to(root)),
                     'semanticCoverageInferred': False}, frozen
