#!/usr/bin/env python3
"""Export the pinned native literal inventory and reconcile missing catalog keys.

One-use source inspection. Existing output refuses replay; the shared recovery
plan precedes all writes and the completion manifest is written last.
"""
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess

from frostpunk_native_strings import decode_macho, extract_strings, candidate_references
from frostpunk_assets import parse_lang
from rebind_source_classification import write_rebind_outputs

ROOT = Path(__file__).resolve().parents[1]
Q = ROOT/'localization/source/review/native-source-inventory-20261101'
SOURCE = ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/MacOS/Frostpunk'
EXPECTED = '0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca'
UNITS = ROOT/'localization/source/native-string-occurrences.jsonl'
REFS = ROOT/'localization/source/native-string-reference-candidates.jsonl'
MANIFEST = ROOT/'localization/source/native-text-inventory.json'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda p: json.loads(Path(p).read_bytes())
encode = lambda d: (json.dumps(d, ensure_ascii=True, indent=2)+'\n').encode()
jsonl = lambda rows: b''.join((json.dumps(r, ensure_ascii=True, separators=(',', ':'))+'\n').encode() for r in rows)


def prepare():
    raw = SOURCE.read_bytes()
    if sha(raw) != EXPECTED:
        raise ValueError('unsupported native game source')
    provenance_path = ROOT/'localization/probe/runtime-control-20261029/clone-preflight.json'
    provenance = read(provenance_path)
    binding = [r for r in provenance['files'] if r['path'] == 'Contents/MacOS/Frostpunk']
    if len(binding) != 1 or binding[0]['sha256'] != EXPECTED:
        raise ValueError('native source provenance differs')
    graph = decode_macho(raw)
    rows = extract_strings(raw, graph)
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('ambiguous native literal identities')
    references = candidate_references(raw, graph, rows)
    by_id = {r['id']: r for r in rows}
    by_value = collections.defaultdict(list)
    for row in rows:
        by_value[row['value']].append(row)
    inventory_path = ROOT/'localization/source/english-occurrences.jsonl'
    inventory_raw = inventory_path.read_bytes()
    inventory = [json.loads(line) for line in inventory_raw.splitlines()]
    if len({r['key'] for r in inventory}) != len(inventory):
        raise ValueError('ambiguous stored English key identities')
    english = {r['key']: r for r in inventory}
    audit_path = ROOT/'localization/source/catalog-audit.json'
    audit = read(audit_path)
    gaps_path = audit_path.parent/audit['gapLedger']
    gaps_raw = gaps_path.read_bytes()
    if sha(gaps_raw) != audit['gapLedgerSha256']:
        raise ValueError('catalog gap ledger differs')
    missing = read(gaps_path)['catalogKeysAbsentFromEnglish']
    if len(missing) != 546 or any(r['key'] in english for r in missing):
        raise ValueError('catalog-only membership differs')
    selected_keys = {r['key'] for r in missing}
    ledger_path = ROOT/'localization/source/consumer-references.jsonl'
    ledger_raw = ledger_path.read_bytes()
    if sha(ledger_raw) != audit['consumerReferenceSha256']:
        raise ValueError('serialized reference ledger differs')
    matched = collections.defaultdict(list)
    for line in ledger_raw.splitlines():
        row = json.loads(line)
        if row['key'] in selected_keys:
            matched[row['key']].append(row)
    resources = {}
    for group in matched.values():
        for row in group:
            name = row['resource']
            if name not in resources:
                data = (ROOT/name).read_bytes()
                if sha(data) != row['resourceSha256']:
                    raise ValueError('referenced source resource differs')
                resources[name] = data
            expected = b'\x01@'+row['key'].encode('utf-8', 'surrogateescape')+b'\0'
            if resources[name][slice(*row['sourceSpan'])] != expected:
                raise ValueError('serialized reference span differs')
    foreign = {}
    foreign_sets = {}
    for locale in ['french', 'german']:
        path = ROOT/f'localization/assets/localizations/{locale}.lang'
        data = path.read_bytes()
        keys = {r['key'] for r in parse_lang(data)}
        foreign_sets[locale] = keys
        foreign[locale] = {'path': str(path.relative_to(ROOT)), 'sha256': sha(data),
                           'missingEnglishKeysPresent': sorted(selected_keys & keys),
                           'wordingEmittedOrUsedAsSource': False}
    dispositions = []
    for row in missing:
        occurrences = matched[row['key']]
        live = [r for r in occurrences if not r['resource'].startswith('localization/assets/archives/')]
        native = [dict(id=r['id'], sourceSpan=r['sourceSpan']) for r in by_value.get(row['key'], [])]
        dispositions.append(dict(row, sourceValueAvailable=False,
            disposition='Catalog identity has no stored original English LANG value; preserve references, never invent or import a foreign translation.',
            serializedReferences=occurrences, currentResourceReferenceCount=len(live),
            historicalResourceReferenceCount=len(occurrences)-len(live), nativeExactLiteralMatches=native,
            nonRussianKeyMembership={locale: row['key'] in keys for locale, keys in foreign_sets.items()},
            visibility='unresolved; absence or a key/reference match does not prove runtime reachability or emptiness'))
    section_strings = [r for r in rows if r['section'] == '__ustring']
    cf_section = next(r for r in graph['sections'] if (r['segment'], r['section']) == ('__DATA', '__cfstring'))
    import struct
    cf_objects = []
    for index in range(0, cf_section['bytes'], 32):
        a, flags, pointer, length = struct.unpack_from('<4Q', raw, cf_section['offset']+index)
        target = [r for r in rows if r['address'] == pointer]
        if len(target) != 1 or len(target[0]['value']) != length:
            raise ValueError('unsupported CF string object binding')
        cf_objects.append({'sourceSpan': [cf_section['offset']+index, cf_section['offset']+index+32],
                           'rawWords': [a, flags, pointer, length], 'literalId': target[0]['id'],
                           'value': target[0]['value'], 'runtimeVisibility': 'not established'})
    native_missing = [r for r in dispositions if r['nativeExactLiteralMatches']]
    car_path = ROOT/'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/Resources/Assets.car'
    car_raw = car_path.read_bytes()
    result = subprocess.run(['assetutil', '--info', str(car_path)], capture_output=True, check=True)
    car = json.loads(result.stdout)
    pending = {UNITS: jsonl(rows), REFS: jsonl(references),
               Q/'utf16-literals.json': encode(section_strings),
               Q/'catalog-only-dispositions.json': encode(dispositions),
               Q/'clone-assets-car-info.json': result.stdout}
    report = {'schemaVersion': 1, 'status': 'native source inventory discovered; final classification/acceptance pending',
        'game': 'Frostpunk', 'contentVersion': '1.6.1', 'platform': 'GOG macOS x86_64',
        'source': {'path': str(SOURCE.relative_to(ROOT)), 'sha256': sha(raw), 'bytes': len(raw)},
        'originalExecutableProvenance': {'path': str(provenance_path.relative_to(ROOT)), 'sha256': sha(provenance_path.read_bytes())},
        'storedEnglishInventory': {'path': str(inventory_path.relative_to(ROOT)), 'sha256': sha(inventory_raw), 'rows': len(inventory)},
        'catalogAudit': {'path': str(audit_path.relative_to(ROOT)), 'sha256': sha(audit_path.read_bytes())},
        'catalogGapLedger': {'path': str(gaps_path.relative_to(ROOT)), 'sha256': sha(gaps_raw)},
        'serializedReferenceLedger': {'path': str(ledger_path.relative_to(ROOT)), 'sha256': sha(ledger_raw)},
        'sections': graph['sections'], 'functionStartCount': len(graph['functionStarts']),
        'literalCounts': dict(collections.Counter(r['section'] for r in rows)),
        'literalByteReconstruction': 'Every nonempty string span re-encoded exactly; terminators preserved. Other executable bytes are not interpreted or rebuilt.',
        'referenceCandidates': len(references), 'referenceBoundary': 'RIP-relative LEA byte patterns only; instruction alignment/caller/visibility need independent disassembly. Function bounds use LC_FUNCTION_STARTS, not nearest retained symbols.',
        'nativeLiteralExamples': [r for r in section_strings if r['value'] in ['Saved game %3d', 'FEEDBACK', 'st', 'nd', 'rd', 'th', '24h']],
        'cfStringObjects': cf_objects, 'catalogOnlyDispositions': len(dispositions),
        'catalogOnlySerializedOccurrencesVerified': sum(len(r['serializedReferences']) for r in dispositions),
        'catalogOnlyReferenceResourcesVerified': len(resources),
        'catalogOnlyNoSerializedReference': sum(not r['serializedReferences'] for r in dispositions),
        'catalogOnlyHistoricalReferencesOnly': sum(bool(r['serializedReferences']) and not r['currentResourceReferenceCount'] for r in dispositions),
        'catalogOnlyCurrentResourceReferences': sum(bool(r['currentResourceReferenceCount']) for r in dispositions),
        'catalogOnlyNativeLiteralMatches': [{'numericId': r['numericId'], 'key': r['key'], 'matches': r['nativeExactLiteralMatches']} for r in native_missing],
        'nonRussianMembershipEvidence': foreign,
        'cloneCar': {'path': str(car_path.relative_to(ROOT)), 'sha256': sha(car_raw),
                     'renditionTypes': dict(collections.Counter(r.get('AssetType', 'metadata') for r in car)),
                     'provenance': 'Task-clone resource only; the earlier clone-preflight does not fingerprint this file. No original-source equivalence claimed.',
                     'scope': 'Image metadata inspected without emitting images. Pixel/text review remains outside the current text-only request.'},
        'sourceEffect': 'The23475 English LANG records/roles/bytes remain unchanged. Native literal metadata is a newly explicit companion source; do not certify complete text coverage from LANG alone. No target text or binary patch authored.',
        'translationState': 'Ordinary translation paused at source gate while new native text is classified; existing Russian draft preserved.',
        'scopeLimits': ['No exhaustive native visibility/consumer claim.', 'No implicit English fallback derived from catalog keys.', 'No original asset/save or clone executable changed.', 'No official Russian wording read.', 'No game launch, texture, font, video or installation work.'],
        'outputs': {str(p.relative_to(ROOT)): {'sha256': sha(data), 'bytes': len(data)} for p, data in pending.items()},
        'dependencies': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in [Path(__file__).resolve(), ROOT/'tools/frostpunk_native_strings.py', ROOT/'tools/rebind_source_classification.py']}}
    frozen = {SOURCE: raw, inventory_path: inventory_raw, ledger_path: ledger_raw,
              provenance_path: provenance_path.read_bytes(), audit_path: audit_path.read_bytes(), gaps_path: gaps_raw}
    return pending, frozen, report


def main():
    if MANIFEST.exists() or MANIFEST.with_name(MANIFEST.stem+'-plan.json').exists() or UNITS.exists() or REFS.exists() or Q.exists():
        raise ValueError('Existing native inventory outcome requires reconciliation before any replay')
    pending, frozen, report = prepare()
    Q.mkdir(parents=True)
    write_rebind_outputs(pending, frozen, MANIFEST, encode(report))
    print(json.dumps({k: report[k] for k in ['literalCounts', 'functionStartCount', 'referenceCandidates',
        'catalogOnlyDispositions', 'catalogOnlySerializedOccurrencesVerified', 'catalogOnlyReferenceResourcesVerified',
        'catalogOnlyNoSerializedReference', 'catalogOnlyHistoricalReferencesOnly', 'catalogOnlyCurrentResourceReferences',
        'catalogOnlyNativeLiteralMatches']}))


if __name__ == '__main__':
    main()
