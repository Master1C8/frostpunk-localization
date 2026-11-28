#!/usr/bin/env python3
"""Validate authored Greek preparatory text with the shared LANG checks."""
import json
from pathlib import Path
import sys
import unicodedata

LOCALE = Path(__file__).resolve().parent
ROOT = LOCALE.parents[2]
SOURCE = ROOT / 'localization/source'
OUTPUT = ROOT / 'dist/cli-parallel-20261125/el'
MASTER = ROOT.parent / 'SiteForMods/data/games/frostpunk'
sys.path.insert(0, str(ROOT / 'tools'))

from build_es419_draft import apply_values, batch_scope, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_cinematics import build_report
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues, frame
from localization_review_scope import index_review_groups
from prepare_source_handoff import classify, spans
from validate_source import must_reject, validate_target


def main(*, capture_draft=False):
    if not __debug__:
        raise RuntimeError('Validation assertions must be enabled')
    assert sys.argv[1:] == ['--locale', 'el']
    config = load((LOCALE / 'source-binding.json').read_bytes())
    assert config['siteLocale'] == 'el'
    for path, digest in config['inputs'].items():
        assert sha((ROOT / path).read_bytes()) == digest, path

    lang = (ROOT / 'localization/assets/localizations/english.lang').read_bytes()
    source = parse_lang(lang)
    assert len(source) == 23475 and build_lang(source) == lang
    inventory_raw = (SOURCE / 'english-occurrences.jsonl').read_bytes()
    inventory = [load(line) for line in inventory_raw.splitlines()]
    assert len(inventory) == len(source)
    for index, (stored, row) in enumerate(zip(inventory, source)):
        assert stored['id'] == f'english.lang:{index}'
        for field in ('ordinal', 'key', 'value', 'sourceSpan', 'keySpan', 'valueSpan'):
            assert stored[field] == row[field], (index, field)
        assert classify(row)[0] == stored['role'], stored['id']
        assert spans(row) == stored['protectedSpans'], stored['id']

    protection = load((SOURCE / 'preserve-exactly.json').read_bytes())
    assert protection['sourceSha256'] == sha(lang)
    for key in ('creditsContract', 'sourceAdjudication'):
        item = protection[key]
        assert sha((ROOT / item['path']).read_bytes()) == item['sha256'], key
    assert protection['orderedKeys'] == [
        {'id': row['id'], 'key': row['key'], 'sourceKeySpan': row['keySpan']}
        for row in inventory
    ]
    assert protection['wholeValueLocks'] == [
        {key: row[key] for key in ('id', 'role', 'value')}
        for row in inventory if row['role'] not in ('mixed', 'display')
    ]
    assert protection['spans'] == [
        {'id': row['id'], 'spans': row['protectedSpans']}
        for row in inventory if row['protectedSpans']
    ]
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    protected = {row['id']: row['spans'] for row in protection['spans']}

    registry = load((SOURCE / 'special-scenes.json').read_bytes())
    assert registry['sourceInventorySha256'] == sha(inventory_raw)
    cases = {case['id']: case for case in registry['cases']}
    assert len(cases) == len(registry['cases']) == 11
    registered = set()
    for case in cases.values():
        ids = case['sourceIds']
        assert len(ids) == len(set(ids))
        assert all(inventory[ordinal(identity)]['id'] == identity for identity in ids)
        registered.update(ids)

    graph = load((SOURCE / 'cinematic-structure.json').read_bytes())
    cinematic_dependency, = cases['FP-CINEMATIC']['nonTextDependencies']
    historic_graph_inventory = graph['sourceInventorySha256']
    assert graph['configSha256'] == cinematic_dependency['decodedSha256']
    cinematic_bytes = (ROOT / cinematic_dependency['resource']).read_bytes()
    assert sha(cinematic_bytes) == graph['configSha256']
    graph = {**graph, 'sourceInventorySha256': sha(inventory_raw)}
    assert build_report(cinematic_bytes, inventory, sha(inventory_raw)) == graph

    canonical_glossary = (MASTER / 'glossary.json').read_bytes()
    glossary = load((MASTER / 'glossary-translations.json').read_bytes())['el']
    assert sha(canonical_glossary) == config['glossary']['sourceRawSha256']
    assert len(glossary) == 328 and list(glossary) == [
        entry['id'] for entry in load(canonical_glossary)
    ]
    assert sha(encode(glossary)) == config['glossary']['layerSha256']

    target = [row.copy() for row in source]
    authored = {}
    inputs = {}

    def apply_packet(path, values, expected, unchanged):
        assert values.keys() == expected, path
        assert not values.keys() & authored.keys(), path
        assert all(unicodedata.is_normalized('NFC', value) for value in values.values()), path
        apply_values(values, unchanged, source, target, protected, locks)
        authored.update(values)
        inputs[str(path.relative_to(LOCALE))] = sha(path.read_bytes())

    review_group_index = index_review_groups(source)
    for path in sorted((LOCALE / 'batches').glob('*.json')):
        batch = load(path.read_bytes())
        assert (batch['locale'], batch['sourceLocale']) == ('el', 'en'), path
        _, expected = batch_scope(batch, cases, graph, source, review_group_index=review_group_index)
        values = batch['translations']
        unchanged = batch['intentionalUnchanged']
        required = expected - authored.keys() - locks.keys()
        assert required <= values.keys() <= expected, path
        assert (values.keys() & locks.keys()) <= unchanged.keys(), path
        apply_packet(path, values, required | (values.keys() & locks.keys()), unchanged)

    city_ids = cases['FP-DYNAMIC']['cityRenameDependencyGroup']['sourceIds']
    assert set(city_ids) == {r['id'] for r in inventory if r['value'] == 'New London'}
    assert all(authored[identity] == glossary['frostpunk-new-london']['term'] for identity in city_ids)

    cue_path = LOCALE / 'special-cases/intro-cue-wording.json'
    cue_text = load(cue_path.read_bytes())
    assert cue_text.keys() == {f'english.lang:{i}' for i in TRACKS}
    subtitle_values = {}
    for identity, wording in cue_text.items():
        i = ordinal(identity)
        track, count = TRACKS[i]
        assert source[i]['key'] == f'UI/IntroSubtitles/{track}' and len(wording) == count
        subtitle_values[identity] = apply_authored_cues(
            source[i]['value'], {str(j): line for j, line in enumerate(wording, 1)},
        )
    apply_packet(cue_path, subtitle_values, set(cases['FP-SUBTITLE']['sourceIds']), {})

    heading_path = LOCALE / 'special-cases/credits-headings.tsv'
    headings = {}
    for record in heading_path.read_text().splitlines():
        english, greek = record.split('\t')
        assert english not in headings and greek.strip() == greek and greek != english
        headings[english] = greek
    contract = load((SOURCE / 'credits-contract.json').read_bytes())
    assert headings.keys() == {span['source'] for span in contract['editableSpans']}
    credit_id = contract['sourceId']
    credits = apply_authored_headings(source[ordinal(credit_id)]['value'], {
        span['id']: headings[span['source']] for span in contract['editableSpans']
    }, contract)
    apply_packet(heading_path, {credit_id: credits}, set(cases['FP-CREDITS']['sourceIds']), {})

    compiled = build_lang(target)
    decoded = parse_lang(compiled)
    validate_target(source, decoded)
    assert [(row['key'], row['value']) for row in decoded] == [
        (row['key'], row['value']) for row in target
    ]
    assert all(decoded[ordinal(identity)]['value'] == value for identity, value in locks.items())
    cue_row = decoded[22048]
    original_cue_row = source[22048]
    assert frame(original_cue_row['value']) == frame(cue_row['value'])
    mistimed = {**cue_row, 'value': cue_row['value'].replace('00:00:03,000', '00:00:04,000', 1)}
    must_reject(lambda: validate_target([original_cue_row], [mistimed]), 'subtitle cue/timing changed')
    credit_row = decoded[ordinal(credit_id)]
    original_credit_row = source[ordinal(credit_id)]
    assert 'Łukasz Juszczyk' in credit_row['value']
    altered = {**credit_row, 'value': credit_row['value'].replace('Łukasz Juszczyk', 'FP-PROBE', 1)}
    must_reject(lambda: validate_target([original_credit_row], [altered]), 'credit protected line changed')
    differences = [r['id'] for r, b in zip(inventory, decoded) if r['value'] != b['value']]
    assert set(differences) == {
        identity for identity, wording in authored.items()
        if wording != source[ordinal(identity)]['value']
    }

    native_path = LOCALE / 'native-text/wording.json'
    native = load(native_path.read_bytes())
    native_inventory = load((SOURCE / 'native-text-inventory.json').read_bytes())
    occurrences_path = 'localization/source/native-string-occurrences.jsonl'
    occurrence_raw = (ROOT / occurrences_path).read_bytes()
    assert sha(occurrence_raw) == native_inventory['outputs'][occurrences_path]['sha256']
    native_occurrences = {
        row['id']: row for row in (load(line) for line in occurrence_raw.splitlines())
        if row['id'] in native
    }
    native_decision = load((SOURCE / 'review/native-source-dispositions-20261101/current-decision.json').read_bytes())
    role_path = ROOT / native_decision['ledger']
    assert sha(role_path.read_bytes()) == native_decision['ledgerSha256']
    roles = {
        row['id']: row for row in load(role_path.read_bytes())['rows']
        if row['category'] == 'confirmed-display-with-authored-adaptation'
    }
    assert len(native) == 4 and native.keys() == roles.keys() == native_occurrences.keys()
    for identity, wording in native.items():
        original = native_occurrences[identity]
        assert original['value'] == roles[identity]['value']
        assert original['encoding'] == 'utf-16le'
        assert sha(original['value'].encode('utf-16le')) == roles[identity]['valueSha256']
        assert wording.strip() and '\0' not in wording and unicodedata.is_normalized('NFC', wording)
    assert native['native.__ustring:20364802'].endswith(': ')
    assert native['native.__ustring:20365682'].startswith('(') and native['native.__ustring:20365682'].endswith(')')
    inputs[str(native_path.relative_to(LOCALE))] = sha(native_path.read_bytes())

    settled = authored.keys() | locks.keys()
    report = {
        'siteLocale': 'el',
        'scope': 'Preparatory text validation and in-memory LANG round trip',
        'status': 'passed',
        'sourceBindingSha256': sha((LOCALE / 'source-binding.json').read_bytes()),
        'verifierSha256': sha(Path(__file__).read_bytes()),
        'sharedValidatorSha256': {
            name: sha((ROOT / 'tools' / name).read_bytes())
            for name in ('build_es419_draft.py', 'frostpunk_assets.py', 'frostpunk_cinematics.py', 'frostpunk_credits.py',
                         'frostpunk_subtitles.py', 'localization_review_scope.py',
                         'prepare_source_handoff.py', 'validate_source.py')
        },
        'authoredInputs': inputs,
        'orderedLangRecords': len(source),
        'wholeValueLocksExact': len(locks),
        'sourceRecordsWithProtectedSpans': len(protected),
        'authoredLangIds': [row['id'] for row in inventory if row['id'] in authored],
        'changedLangIds': differences,
        'pendingDisplayLangIds': [row['id'] for row in inventory
                                  if row['id'] not in locks and row['id'] not in authored],
        'nativeDisplayIds': list(native),
        'registeredSpecialLangIds': len(registered),
        'cinematicGraphHistoricalInventorySha256': historic_graph_inventory,
        'cinematicGraphCurrentInventorySha256': graph['sourceInventorySha256'],
        'cinematicGraphExactAfterInventoryRebinding': True,
        'pendingSpecialLangIds': [row['id'] for row in inventory
                                  if row['id'] in registered and row['id'] not in settled],
        'completeSpecialTextCases': [
            identity for identity, case in cases.items() if set(case['sourceIds']) <= settled
        ],
        'subtitleCues': sum(count for _, count in TRACKS.values()),
        'creditSpans': len(contract['editableSpans']),
        'negativeControls': ['changed subtitle timestamp', 'changed protected credit name'],
        'inMemoryLangSha256': sha(compiled),
    }
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / 'text-verification.json').write_bytes(encode(report))
    print(json.dumps({key: len(value) if isinstance(value, list) else value
                      for key, value in report.items() if key not in ('authoredInputs', 'sharedValidatorSha256')},
                     ensure_ascii=False, indent=2))
    if capture_draft:
        assert not report['pendingDisplayLangIds'] and not report['pendingSpecialLangIds']
        return {
            'siteLocale': 'el',
            'lang': [{'id': source['id'], 'key': target['key'], 'value': target['value']}
                     for source, target in zip(inventory, decoded, strict=True)],
            'nativeText': native,
        }


if __name__ == '__main__':
    main()
