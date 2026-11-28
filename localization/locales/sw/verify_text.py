"""Verify authored Swahili packets and the full ordered text projection in memory."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import sys

LOCALE = Path(__file__).resolve().parent
ROOT = LOCALE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))

from build_ru_draft import unique_object, validate_authored_value
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import apply_authored_headings, validate_credits
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from prepare_source_handoff import TOKEN, classify, spans
from validate_source import validate_target

SOURCE = ROOT / 'localization/source'
SPECIAL = LOCALE / 'special-cases'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_object)


def require(condition, diagnostic):
    if not condition:
        raise ValueError(diagnostic)


def newline_suffix(value):
    return re.search(r'\s*\Z', value).group()


def literal_numbers(value):
    return collections.Counter(re.findall(r'\d+', TOKEN.sub('', value)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-projection', type=Path,
                        help='Write a verified complete ordered source/target projection for editorial review')
    parser.add_argument('--corrections', type=Path,
                        help='Apply human-authored corrections against the accepted draft')
    args = parser.parse_args()
    pins = load(LOCALE / 'input-bindings.json')
    for path, expected in pins['files'].items():
        require(digest((ROOT / path).read_bytes()) == expected, f'Input hash changed: {path}')
    glossary_source = load(ROOT / 'localization/glossary/glossary.json')
    snapshot_path = ROOT / 'localization/glossary/glossary-translations.json'
    master_path = ROOT.parent / 'SiteForMods/data/games/frostpunk/glossary-translations.json'
    layer = load(snapshot_path)['sw']
    require(layer == load(master_path)['sw'] and list(layer) == [row['id'] for row in glossary_source],
            'Kiswahili glossary differs from the canonical ordered layer')
    layer_bytes = json.dumps(layer, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    require(digest(layer_bytes) == pins['glossaryLayerSha256'], 'Kiswahili glossary changed')
    for reference in pins['process']:
        require(digest(Path(reference['path']).read_bytes()) == reference['effectiveSha256'],
                f"Process reference changed: {reference['path']}")
    raw = (ROOT / 'localization/assets/localizations/english.lang').read_bytes()
    original = parse_lang(raw)
    inventory_path = SOURCE / 'english-occurrences.jsonl'
    inventory = [json.loads(line) for line in inventory_path.read_bytes().splitlines()]
    by_id = {record['id']: record for record in inventory}
    protection = load(SOURCE / 'preserve-exactly.json')
    registry = load(SOURCE / 'special-scenes.json')
    cases = {case['id']: case for case in registry['cases']}
    extracted_resources = {}
    for receipt in (ROOT / 'localization/assets').glob('extraction-*.json'):
        extracted_resources.update({row['output']: row for row in load(receipt)['resources']})
    retained_dependency_evidence = set()
    for case in cases.values():
        for dependency in case['nonTextDependencies']:
            relative = dependency['resource']
            require(extracted_resources[relative]['sha256'] == dependency['decodedSha256'],
                    f'Special-scene extraction receipt differs: {relative}')
            path = ROOT / relative
            if not path.is_file():
                retained_dependency_evidence.add(relative)
            elif dependency['storage'] == 'raw':
                require(digest(path.read_bytes()) == dependency['decodedSha256'],
                        f'Special-scene source resource differs: {relative}')
    require(len(original) == len(inventory) == len(by_id) == 23475, 'Source count or identity differs')
    require(build_lang(original) == raw and digest(raw) == protection['sourceSha256'],
            'English LANG does not rebuild to original bytes')
    extracted = ''.join(json.dumps(row, ensure_ascii=True, separators=(',', ':')) + '\n'
                        for row in original).encode('ascii')
    require(digest(extracted) == protection['sourceRowsSha256'], 'Raw extracted rows differ')
    require(digest(inventory_path.read_bytes()) == registry['sourceInventorySha256'],
            'Special-scene inventory binding differs')
    for row, record in zip(original, inventory):
        require(record['id'] == f"english.lang:{row['ordinal']}" and
                all(row[key] == record[key] for key in ('ordinal', 'key', 'value', 'sourceSpan',
                                                         'keySpan', 'valueSpan')) and
                (record['role'], record['reason']) == classify(row) and
                record['protectedSpans'] == spans(row), f"Source inventory differs at {record['id']}")
    locks = {lock['id']: lock['value'] for lock in protection['wholeValueLocks']}
    require(protection['orderedKeys'] == [
        {'id': row['id'], 'key': row['key'], 'sourceKeySpan': row['keySpan']} for row in inventory
    ], 'Ordered protected key ledger differs')
    require(protection['wholeValueLocks'] == [
        {'id': row['id'], 'role': row['role'], 'value': row['value']}
        for row in inventory if row['role'] not in ('display', 'mixed')
    ], 'Whole-value manifest differs')
    require(protection['spans'] == [
        {'id': row['id'], 'spans': row['protectedSpans']} for row in inventory if row['protectedSpans']
    ], 'Protected span manifest differs')

    values = {}
    unchanged = {}
    authored_files = {}
    packet_paths = [SPECIAL / (name + '.json') for name in (
        'literary-and-reactions', 'dynamic-foundations', 'conditional'
    )]
    packet_paths.extend(sorted((LOCALE / 'batches').glob('*.json')))
    for path in packet_paths:
        packet = load(path)
        require(packet['locale'] == 'sw', f'Unexpected locale in {path.name}')
        packet_values = packet['translations']
        if 'reusedExactSourceGroup' in packet:
            reuse = packet['reusedExactSourceGroup']
            ids = cases[reuse['caseId']][reuse['group']]['sourceIds']
            for identity in ids:
                require(identity not in packet_values and by_id[identity]['value'] == reuse['expectedSource'],
                        f'Exact reuse cannot be applied to {identity}')
                packet_values[identity] = reuse['target']
        require(not values.keys() & packet_values.keys(), f'Duplicate authored IDs in {path.name}')
        values.update(packet_values)
        unchanged.update(packet.get('intentionalUnchanged', {}))
        authored_files[str(path.relative_to(LOCALE))] = digest(path.read_bytes())

    subtitle_path = SPECIAL / 'intro-subtitles.json'
    subtitle = load(subtitle_path)
    require(subtitle['locale'] == 'sw' and
            set(subtitle['tracks']) == {f'english.lang:{ordinal}' for ordinal in TRACKS},
            'Subtitle coverage differs')
    cue_count = 0
    for ordinal, (key, count) in TRACKS.items():
        identity = f'english.lang:{ordinal}'
        wording = subtitle['tracks'][identity]
        require(identity not in values and original[ordinal]['key'] == f'UI/IntroSubtitles/{key}' and
                len(wording) == count, f'Subtitle identity/count differs at {identity}')
        values[identity] = apply_authored_cues(original[ordinal]['value'],
                                              {str(i): v for i, v in enumerate(wording, 1)})
        cue_count += count

    credit_path = SPECIAL / 'credits-headings.tsv'
    contract = load(SOURCE / 'credits-contract.json')
    headings = unique_object(line.split('\t') for line in credit_path.read_text().splitlines())
    credit_spans = contract['editableSpans']
    require(set(headings) == {span['source'] for span in credit_spans}, 'Credits heading coverage differs')
    require('english.lang:330' not in values, 'Credits text supplied twice')
    values['english.lang:330'] = apply_authored_headings(
        original[330]['value'], {span['id']: headings[span['source']] for span in credit_spans}, contract)
    for path in (subtitle_path, credit_path):
        authored_files[str(path.relative_to(LOCALE))] = digest(path.read_bytes())

    if args.corrections:
        corrections = load(args.corrections)
        subtitle_ids = {f'english.lang:{ordinal}' for ordinal in TRACKS}
        for identity, correction in corrections.items():
            require(identity in values and identity not in locks,
                    f'Correction requires an editable LANG ID: {identity}')
            require(digest(values[identity].encode('utf-8')) == correction['baselineTargetSha256'],
                    f'Correction baseline changed at {identity}')
            replacement = correction['replacement']
            require(correction['reason'].strip() and replacement != values[identity],
                    f'Missing reason or ineffective correction at {identity}')
            if identity == 'english.lang:330':
                validate_credits(original[330]['value'], replacement, contract)
            if identity in subtitle_ids:
                source_value = by_id[identity]['value']
                wording = {str(cue['index']): cue['text'] for cue in cues(replacement)}
                require(apply_authored_cues(source_value, wording) == replacement,
                        f'Subtitle correction changes source framing at {identity}')
            values[identity] = replacement
            unchanged.pop(identity, None)
            if 'intentionalUnchanged' in correction:
                unchanged[identity] = correction['intentionalUnchanged']

    target = [dict(row) for row in original]
    empty_locks = {identity for identity, value in locks.items() if not value}
    require(unchanged.keys() <= values.keys(), 'Unmatched intentional unchanged reason')
    for identity, value in values.items():
        record = by_id[identity]
        old = record['value']
        validate_authored_value(identity, value, old, unchanged, empty_locks)
        require((value == old) == bool(unchanged.get(identity)), f'Unchanged status differs at {identity}')
        require(old.count('\n') == value.count('\n') and newline_suffix(old) == newline_suffix(value),
                f'Newline or trailing space changed at {identity}')
        if identity != 'english.lang:330':
            require(TOKEN.findall(old) == TOKEN.findall(value), f'Protected tokens differ at {identity}')
            require(literal_numbers(old) == literal_numbers(value), f'Plain numeric tokens differ at {identity}')
        target[record['ordinal']]['value'] = value
    validate_target(original, target)
    for identity, raw_value in locks.items():
        require(target[by_id[identity]['ordinal']]['value'] == raw_value,
                f'Whole-value lock changed at {identity}')
    candidate = build_lang(target)
    decoded = parse_lang(candidate)
    validate_target(original, decoded)
    require(all((a['key'], a['value']) == (b['key'], b['value']) for a, b in zip(target, decoded)),
            'Text projection read-back changed')

    native_path = SPECIAL / 'native-display.json'
    native = load(native_path)
    ledger_path = SOURCE / 'review/native-source-dispositions-20261101/role-ledger.json'
    native_source = {
        row['id']: row for row in load(ledger_path)['rows']
        if row['category'] == 'confirmed-display-with-authored-adaptation'
    }
    require(native['locale'] == 'sw' and digest(ledger_path.read_bytes()) == native['sourceLedgerSha256']
            and native_source.keys() == native['translations'].keys(), 'Native display binding differs')
    for identity, target_value in native['translations'].items():
        value = native_source[identity]['value']
        require(target_value.strip() and newline_suffix(target_value) == newline_suffix(value)
                and literal_numbers(value) == literal_numbers(target_value),
                f'Native text framing changed at {identity}')
    authored_files[str(native_path.relative_to(LOCALE))] = digest(native_path.read_bytes())
    missing = [r['id'] for r in inventory if r['id'] not in locks and r['id'] not in values]
    if args.audit_projection:
        require(not missing, 'The audit projection requires complete editable coverage')
        with args.audit_projection.open('x', encoding='ascii') as stream:
            for source, projected in zip(inventory, decoded):
                row = {
                    'id': source['id'], 'key': projected['key'], 'source': source['value'],
                    'target': projected['value'], 'wholeValueLocked': source['id'] in locks,
                }
                stream.write(json.dumps(row, ensure_ascii=True) + '\n')
            for identity, source in native_source.items():
                row = {'id': identity, 'source': source['value'],
                       'target': native['translations'][identity]}
                stream.write(json.dumps(row, ensure_ascii=True) + '\n')
    print(json.dumps({
        'authoredLangIds': [r['id'] for r in inventory if r['id'] in values],
        'protectedLangIds': [r['id'] for r in inventory if r['id'] in locks],
        'nativeDisplayIds': list(native_source),
        'untranslatedEditableLangIds': missing,
        'sourceLangDispositions': len(inventory),
        'protectedLangDispositions': len(locks),
        'explicitLangDispositions': len(values),
        'changedLangValues': len(values) - len(unchanged),
        'nativeDisplayUnitsAuthored': len(native_source),
        'untranslatedEditableLang': len(missing),
        'firstUntranslatedEditableLang': missing[0] if missing else None,
        'textProjectionSha256': digest(candidate),
        'auditProjectionSha256': (digest(args.audit_projection.read_bytes())
                                  if args.audit_projection else None),
        'authoredFilesSha256': authored_files,
        'specialCaseTextCoverage': {
            case_id: {'authored': sum(identity in values for identity in ids),
                      'locked': sum(identity in locks and identity not in values for identity in ids),
                      'total': len(ids)}
            for case_id, case in cases.items() for ids in [case['sourceIds']]
        },
        'archivedSpecialDependenciesVerifiedByExtractionReceipt': sorted(retained_dependency_evidence),
        'subtitleCues': cue_count,
        'creditsHeadings': len(credit_spans),
        'runtime': 'not-run',
        'boundary': 'In-memory LANG projection and native text metadata only. Untranslated editable rows retain English in the projection.'
    }, indent=2))


if __name__ == '__main__':
    main()
