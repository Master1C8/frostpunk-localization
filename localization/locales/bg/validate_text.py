"""Verify Bulgarian text inputs and report exact coverage without building a release."""

import json
from pathlib import Path
import re
import sys

ROOT = Path('/Users/antonkrutov/Desktop/frostpunk')
LOCALE = ROOT / 'localization/locales/bg'
SOURCE = ROOT / 'localization/source'
OUTPUT = ROOT / 'dist/cli-parallel-20261125/bg'
sys.path.insert(0, str(ROOT / 'tools'))

from build_es419_draft import apply_values, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_cinematics import build_report
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from localization_special_registry import (
    city_rename_dependencies, date_month_dependencies, prototype_intro_dependencies,
)
from validate_source import must_reject, validate_target


def read(path):
    return load(path.read_bytes())


def pin(path, digest):
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError(f'Shared input fingerprint differs: {path}')
    return data


def main():
    receipt = read(SOURCE / 'preservation-validation.json')
    pins = receipt['inputs']
    binary = pin(ROOT / 'localization/assets/localizations/english.lang', pins['englishLangSha256'])
    rows = parse_lang(binary)
    assert build_lang(rows) == binary
    inventory_raw = pin(SOURCE / 'english-occurrences.jsonl', pins['sourceInventorySha256'])
    inventory = [load(line) for line in inventory_raw.splitlines()]
    protection = load(pin(SOURCE / 'preserve-exactly.json', pins['preserveExactlySha256']))
    pin(SOURCE / 'held-display-adjudication.json', pins['sourceAdjudicationSha256'])
    for name, digest in pins['codeSha256'].items():
        pin(ROOT / 'tools' / name, digest)
    assert len(rows) == len(inventory) == len(protection['orderedKeys']) == 23475
    for n, (row, exported, locked_key) in enumerate(zip(rows, inventory, protection['orderedKeys'])):
        identity = f'english.lang:{n}'
        assert row['ordinal'] == exported['ordinal'] == n
        assert exported['id'] == locked_key['id'] == identity
        assert row['key'] == exported['key'] == locked_key['key']
        assert row['value'] == exported['value']
        start, end = locked_key['sourceKeySpan']
        assert binary[start:end] == row['key'].encode('utf-8', 'surrogateescape')
    locks = {item['id']: item['value'] for item in protection['wholeValueLocks']}
    spans = {item['id']: item['spans'] for item in protection['spans']}
    assert len(locks) == 804 and len(spans) == 2002
    assert {r['id']: r['value'] for r in inventory if r['role'] == 'preserve-exactly'} == locks
    assert {r['id']: r['protectedSpans'] for r in inventory if r['protectedSpans']} == spans

    registry_path = SOURCE / 'special-scenes.json'
    registry = read(registry_path)
    assert registry['sourceInventorySha256'] == sha(inventory_raw)
    assert registry['contentVersion'] == '1.6.1'
    cases = {c['id']: c for c in registry['cases']}
    assert len(cases) == len(registry['cases']) == 11
    extracted = {}
    for name in ('extraction-localizations.json', 'extraction-templates-archives-scenes-sequences.json',
                 'extraction-common-textures-s3-animations-sounds-videos-custom_localizations-voices.json'):
        for resource in read(ROOT / 'localization/assets' / name)['resources']:
            extracted[resource['output']] = resource
    dependencies = {}
    for case in cases.values():
        identities = case['sourceIds']
        assert len(identities) == len(set(identities))
        assert all(inventory[ordinal(identity)]['id'] == identity for identity in identities)
        for dependency in case['nonTextDependencies']:
            path = dependency['resource']
            assert extracted[path]['sha256'] == dependency['decodedSha256']
            if (ROOT / path).is_file():
                pin(ROOT / path, extracted[path].get('storedSha256', extracted[path]['sha256']))
                dependencies[path] = 'local bytes and extraction receipt match'
            else:
                dependencies[path] = 'hash bound to shared extraction receipt; local bytes absent'

    glossary_dir = ROOT.parent / 'SiteForMods/data/games/frostpunk'
    glossary_source = (glossary_dir / 'glossary.json').read_bytes()
    assert glossary_source == (ROOT / 'localization/glossary/glossary.json').read_bytes()
    glossary = read(glossary_dir / 'glossary-translations.json')['bg']
    assert glossary == read(ROOT / 'localization/glossary/glossary-translations.json')['bg']
    assert [r['id'] for r in load(glossary_source)] == list(glossary)
    assert len(glossary) == 328
    compact_glossary = json.dumps(glossary, ensure_ascii=False, separators=(',', ':'))
    glossary_hash = sha(compact_glossary.encode('utf-8'))

    names = ('special-text.json', 'subtitles.json', 'credits.json', 'dynamic-groups.json',
             'conditional-packet.json', 'cinematic-packet.json')
    sheets = [read(LOCALE / name) for name in names]
    wording, subtitles, credits, dynamic, conditional, cinematic = sheets
    for sheet in sheets:
        assert sheet['locale'] == 'bg' and sheet['targetGlossaryLayerSha256'] == glossary_hash
        if 'sourceInventorySha256' in sheet:
            assert sheet['sourceInventorySha256'] == sha(inventory_raw)

    values = {}
    unchanged = {}

    def merge(items):
        overlap = values.keys() & items.keys()
        assert not overlap, sorted(overlap)
        values.update(items)
        for identity, value in items.items():
            if identity in locks and value == locks[identity]:
                unchanged[identity] = 'Exact whole-value source lock.'

    for case_id, group in wording['cases'].items():
        assert set(group) == set(cases[case_id]['sourceIds'])
        merge(group)

    counts = {}
    assert set(subtitles['tracks']) == set(cases['FP-SUBTITLE']['sourceIds'])
    for identity, cues in subtitles['tracks'].items():
        index = ordinal(identity)
        key, count = TRACKS[index]
        assert rows[index]['key'] == 'UI/IntroSubtitles/' + key
        assert len(cues) == count
        merge({identity: apply_authored_cues(rows[index]['value'], cues)})
        counts[identity] = count

    contract = load(pin(SOURCE / 'credits-contract.json', credits['sourceContractSha256']))
    credit_id = credits['sourceId']
    assert credit_id == contract['sourceId'] == 'english.lang:330'
    headings = credits['headings']
    assert set(headings) == {span['source'] for span in contract['editableSpans']}
    assert all(old != new for old, new in headings.items())
    authored_spans = {span['id']: headings[span['source']] for span in contract['editableSpans']}
    merge({credit_id: apply_authored_headings(rows[330]['value'], authored_spans, contract)})

    dynamic_case = cases['FP-DYNAMIC']
    for group, selector in (('dateMonthDependencyGroup', date_month_dependencies),
                            ('prototypeIntroDependencyGroup', prototype_intro_dependencies)):
        assert list(dynamic[group]) == dynamic_case[group]['sourceIds'] == selector(inventory)
        merge(dynamic[group])
    prototype = 'english.lang:4820'
    markers = r'<[^<>\n]+>'
    assert re.findall(markers, values[prototype]) == re.findall(markers, rows[4820]['value'])
    name = dynamic['cityRenameDependencyGroup']
    city_ids = city_rename_dependencies(inventory)
    assert city_ids == dynamic_case['cityRenameDependencyGroup']['sourceIds']
    assert name['expectedNameId'] == 'english.lang:13516' and name['expectedNameId'] in city_ids
    assert all(rows[ordinal(identity)]['value'] == name['sourceValue'] for identity in city_ids)
    assert name['targetValue'] == glossary['frostpunk-new-london']['term']
    merge(dict.fromkeys(city_ids, name['targetValue']))

    conditional_ids = set(cases['FP-COND']['sourceIds'])
    expected = set(conditional['standaloneIds'])
    assert expected <= conditional_ids
    for prefix in conditional['completePrefixes']:
        members = {r['id'] for r in inventory if r['key'].startswith(prefix)}
        assert members & conditional_ids and not members & expected
        expected.update(members)
    assert conditional['translations'].keys() == expected
    merge(conditional['translations'])

    cinematic_graph = load(pin(SOURCE / 'cinematic-structure.json', cinematic['sourceGraphSha256']))
    old_inventory_hash = cinematic_graph['sourceInventorySha256']
    old_inventory_path = SOURCE / 'history' / old_inventory_hash / 'english-occurrences.jsonl'
    old_inventory = [load(line) for line in pin(old_inventory_path, old_inventory_hash).splitlines()]
    fields = ('id', 'key', 'value', 'sourceSpan', 'keySpan', 'valueSpan')
    assert [tuple(r[k] for k in fields) for r in inventory] == [
        tuple(r[k] for k in fields) for r in old_inventory]
    config_path = ROOT / 'localization/assets/common/configs/frostpunkcinematicsconfig.bin'
    graph = build_report(pin(config_path, cinematic_graph['configSha256']), inventory, sha(inventory_raw))
    assert graph == dict(cinematic_graph, sourceInventorySha256=sha(inventory_raw))
    basket_ids = {
        basket['name']: [line['sourceId'] for entry in basket['entries']
                         for part in entry['parts'] for line in part['lines']]
        for basket in cinematic_graph['baskets']
    }
    assert set().union(*map(set, basket_ids.values())) == set(cases['FP-CINEMATIC']['sourceIds'])
    assert len(set(cinematic['baskets'])) == len(cinematic['baskets'])
    cinematic_ids = [identity for basket in cinematic['baskets'] for identity in basket_ids[basket]]
    assert len(set(cinematic_ids)) == len(cinematic_ids)
    source_strings = {identity: rows[ordinal(identity)]['value'] for identity in cinematic_ids}
    assert set(source_strings.values()) == cinematic['wordingBySource'].keys()
    merge({identity: cinematic['wordingBySource'][value] for identity, value in source_strings.items()})

    source_decision = read(SOURCE / 'review/native-source-dispositions-20261101/current-decision.json')
    native_ledger = load(pin(ROOT / source_decision['ledger'], source_decision['ledgerSha256']))
    native = {r['id']: r for r in native_ledger['rows']
              if r['category'] == 'confirmed-display-with-authored-adaptation'}
    assert len(native) == 4 and set(wording['native']) == set(native)
    for identity, text in wording['native'].items():
        original = native[identity]['value']
        assert sha(original.encode('utf-16le')) == native[identity]['valueSha256']
        assert text.strip() and original != text and not any(ord(c) < 32 for c in text)
        assert re.findall(r'\d+', original) == re.findall(r'\d+', text)
    assert wording['native']['native.__ustring:20364802'].endswith(': ')
    assert re.fullmatch(r'\([^()]+\)', wording['native']['native.__ustring:20365682'])

    target = [row.copy() for row in rows]
    apply_values(values, unchanged, rows, target, spans, locks)
    for identity, original in locks.items():
        assert target[ordinal(identity)]['value'] == original
    validate_target(rows, target)
    target_binary = build_lang(target)
    decoded = parse_lang(target_binary)
    validate_target(rows, decoded)
    assert [(r['key'], r['value']) for r in decoded] == [(r['key'], r['value']) for r in target]
    assert sum(a['value'] != b['value'] for a, b in zip(rows, decoded)) == len(values) - len(unchanged)

    bad = [row.copy() for row in decoded]
    bad[22048]['value'] = bad[22048]['value'].replace('00:00:03,000', '00:00:04,000', 1)
    assert bad[22048]['value'] != decoded[22048]['value']
    must_reject(lambda: validate_target(rows, bad), 'subtitle cue/timing changed')

    ordered_ids = [row['id'] for row in inventory]
    report = {
        'scope': 'Partial Bulgarian wordings. Static source, preservation and round-trip checks.',
        'sourceInventorySha256': sha(inventory_raw),
        'sourceLangSha256': sha(binary),
        'sourceGlossaryRawSha256': sha(glossary_source),
        'targetGlossaryLayerSha256': glossary_hash,
        'targetGlossaryHashRepresentation': 'UTF-8 compact JSON in canonical ID order',
        'specialRegistrySha256': sha(registry_path.read_bytes()),
        'cinematicGraph': {
            'retainedGraphSha256': cinematic['sourceGraphSha256'],
            'retainedInventorySha256': old_inventory_hash,
            'currentInventorySha256': sha(inventory_raw),
            'reboundGraphSha256': sha(encode(graph)),
            'currentGraphMatchesRetainedExceptInventorySha256': True,
        },
        'specialSceneDependencies': dependencies,
        'authoredInputs': {name: sha((LOCALE / name).read_bytes()) for name in names},
        'authoredLangIds': [identity for identity in ordered_ids if identity in values],
        'changedLangIds': [identity for identity in ordered_ids if identity in values and identity not in unchanged],
        'wholeValueLocksVerified': len(locks),
        'pendingDisplayLangIds': [identity for identity in ordered_ids if identity not in values and identity not in locks],
        'authoredNativeIds': list(wording['native']),
        'caseCoverage': {case_id: {'covered': len(set(case['sourceIds']) & values.keys()),
                                 'total': len(case['sourceIds']),
                                 'pendingIds': [identity for identity in case['sourceIds'] if identity not in values]}
                         for case_id, case in cases.items()},
        'cueCounts': counts,
        'creditSpanIds': list(authored_spans),
        'partialLangRoundTripSha256': sha(target_binary),
        'checks': ['source byte-exact round trip', 'ordered source keys and values against inventory',
                   'all whole-value locks', 'shared token and branch validation',
                   'all cue frame controls and negative timestamp regression',
                   'protected credit names/styles/spacing/legal text', 'partial LANG read-back'],
    }
    data = encode(report)
    path = OUTPUT / ('text-validation-' + sha(data) + '.json')
    if not path.exists():
        with path.open('xb') as handle:
            handle.write(data)
    assert path.read_bytes() == data
    print(path)
    print('LANG:', len(values), 'authored dispositions,', len(values) - len(unchanged),
          'changed,', len(report['pendingDisplayLangIds']), 'display IDs pending')
    print('Native:', len(native), '| Subtitles:', sum(counts.values()),
          '| Credit spans:', len(authored_spans))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Validation requires assertions enabled')
    main()
