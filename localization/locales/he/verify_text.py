"""Verify the Hebrew authored text against the shared GOG 1.6.1 input contracts."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

LOCALE = Path(__file__).resolve().parent
ROOT = LOCALE.parents[2]
OUTPUT = ROOT / 'dist/cli-parallel-20261125/he'
SOURCE = ROOT / 'localization/source'
SPECIAL = LOCALE / 'special-cases'
SITE = ROOT.parent / 'SiteForMods/data/games/frostpunk'
sys.path.insert(0, str(ROOT / 'tools'))

from build_es419_draft import add_subtitles, apply_values, encode, load, ordinal
from frostpunk_assets import build_lang, parse_lang
from frostpunk_cinematics import build_report
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import TRACKS
from prepare_source_handoff import classify, spans
from validate_source import must_reject, validate_target


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    return digest(path.read_bytes())


def read(path):
    return load(path.read_bytes())


def pin(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': file_sha(path)}


def verify_source():
    source_file = ROOT / 'localization/assets/localizations/english.lang'
    inventory_file = SOURCE / 'english-occurrences.jsonl'
    protection_file = SOURCE / 'preserve-exactly.json'
    registry_file = SOURCE / 'special-scenes.json'
    manifest = read(protection_file)
    registry = read(registry_file)
    receipt = read(SOURCE / 'preservation-validation.json')
    original = source_file.read_bytes()
    source = parse_lang(original)
    inventory = [load(line) for line in inventory_file.read_bytes().splitlines()]
    assert len(source) == len(inventory) == 23475
    assert build_lang(source) == original
    assert digest(original) == manifest['sourceSha256'] == receipt['inputs']['englishLangSha256']
    assert file_sha(inventory_file) == registry['sourceInventorySha256'] == receipt['inputs']['sourceInventorySha256']
    assert file_sha(protection_file) == receipt['inputs']['preserveExactlySha256']
    raw_rows = ''.join(json.dumps(row, ensure_ascii=True, separators=(',', ':')) + '\n'
                       for row in source).encode()
    assert digest(raw_rows) == manifest['sourceRowsSha256']
    fields = ('ordinal', 'key', 'value', 'sourceSpan', 'keySpan', 'valueSpan')
    for i, (left, right) in enumerate(zip(inventory, source)):
        assert left['id'] == f'english.lang:{i}'
        assert all(left[field] == right[field] for field in fields), left['id']
        assert left['role'] == classify(right)[0], left['id']
        assert left['protectedSpans'] == spans(right), left['id']
    assert manifest['orderedKeys'] == [
        {'id': row['id'], 'key': row['key'], 'sourceKeySpan': row['keySpan']}
        for row in inventory
    ]
    assert manifest['wholeValueLocks'] == [
        {'id': row['id'], 'role': row['role'], 'value': row['value']}
        for row in inventory if row['role'] == 'preserve-exactly'
    ]
    assert manifest['spans'] == [
        {'id': row['id'], 'spans': row['protectedSpans']}
        for row in inventory if row['protectedSpans']
    ]
    for binding in (manifest['sourceAdjudication'], manifest['creditsContract']):
        assert file_sha(ROOT / binding['path']) == binding['sha256']
    for name, sha in receipt['inputs']['codeSha256'].items():
        assert file_sha(ROOT / 'tools' / name) == sha, name
    for case in registry['cases']:
        ids = case['sourceIds']
        assert len(set(ids)) == len(ids)
        assert all(inventory[ordinal(identity)]['id'] == identity for identity in ids)

    paths = [source_file, inventory_file, protection_file, registry_file,
             SOURCE / 'preservation-validation.json']
    return source, inventory, manifest, registry, [pin(path) for path in paths]


def verify_special_dependencies(registry):
    assets = ROOT / 'localization/assets'
    manifests = [assets / f'extraction-{stem}.json' for stem in (
        'localizations', 'templates-archives-scenes-sequences',
        'common-textures-s3-animations-sounds-videos-custom_localizations-voices')]
    relevant_paths = {dependency['resource'] for case in registry['cases']
                      for dependency in case['nonTextDependencies']}
    by_path = {path: set() for path in relevant_paths}
    for path in manifests:
        for row in read(path)['resources']:
            if row['output'] in by_path:
                by_path[row['output']].add((row['sha256'], row.get('storedSha256', row['sha256'])))
    results = {}
    for case in registry['cases']:
        for dependency in case['nonTextDependencies']:
            name = dependency['resource']
            expected = dependency['decodedSha256']
            asset = ROOT / name
            stored_hashes = {stored for decoded, stored in by_path[name] if decoded == expected}
            assert stored_hashes, name
            if asset.is_file():
                assert file_sha(asset) in stored_hashes, name
            results[name] = {'sha256': expected,
                             'evidence': 'local bytes and extraction receipt' if asset.is_file() else 'extraction receipt only'}
    return {'manifests': [pin(path) for path in manifests], 'resources': results}


def verify_glossary():
    source_path = SITE / 'glossary.json'
    site_layer = read(SITE / 'glossary-translations.json')['he']
    glossary = ROOT / 'localization/glossary'
    snapshot = glossary / 'glossary.json'
    checkpoint = read(ROOT / 'localization/CHECKPOINT.json')['glossary']
    assert file_sha(source_path) == file_sha(snapshot) == checkpoint['rawSha256']
    assert [row['id'] for row in read(source_path)] == list(site_layer)
    base_path = glossary / 'locales/he/candidate.json'
    base_reference = base_path.parent / 'review/final-coverage.json'
    baseline = read(base_path)
    baseline_review = read(base_reference)
    assert file_sha(base_path) == baseline_review['candidate']['sha256']
    assert baseline_review['status'] == 'complete-clean-current'
    assert baseline_review['currentCoveragePerLayer'] == {'fidelity': 316, 'native': 316}
    ext_dir = glossary / 'readiness/2026-10-29/ru-source-proposal/locale-extensions'
    ext_path = ext_dir / 'he.json'
    ext_reference = ext_dir / 'reviews/he.json'
    ext_review = read(ext_reference)
    assert ext_review['readyForMerge'] and len(ext_review['layers']) == 2
    assert file_sha(ext_path) == ext_review['targetExtensionRawSha256']
    assert ext_review['sourceRawSha256'] == file_sha(source_path)
    merged = {r['id']: {'term': r['term'], 'meaning': r['meaning']} for r in baseline['entries']}
    extension = read(ext_path)
    assert not merged.keys() & extension.keys()
    merged.update(extension)
    assert merged == site_layer and len(merged) == 328
    return site_layer, {
        'entries': 328, 'sourceRawSha256': file_sha(source_path),
        'sourceParsedFingerprint': checkpoint['cliParsedSourceFingerprint'],
        'layerSha256': digest(encode(site_layer)),
        'retainedEvidence': [pin(path) for path in (base_path, base_reference, ext_path, ext_reference)],
    }


def verified_packets(source, inventory, manifest, registry, layer, glossary_receipt):
    locks = {item['id']: item['value'] for item in manifest['wholeValueLocks']}
    protected = {item['id']: item['spans'] for item in manifest['spans']}
    fingerprints = {
        'sourceLangSha256': manifest['sourceSha256'],
        'sourceInventorySha256': registry['sourceInventorySha256'],
        'sourceGlossaryRawSha256': glossary_receipt['sourceRawSha256'],
        'targetGlossaryLayerSha256': glossary_receipt['layerSha256'],
    }
    cases = {case['id']: case for case in registry['cases']}
    values, unchanged, packets = {}, {}, []

    def collect(path, wording, equal, expected, **evidence):
        assert set(wording) == set(expected), (path, sorted(set(expected) ^ set(wording)))
        assert not values.keys() & wording.keys(), path
        values.update(wording)
        unchanged.update(equal)
        packets.append({**pin(path), 'ids': sorted(wording, key=ordinal), **evidence})

    literary = SPECIAL / 'literary-and-allusions.json'
    doc = read(literary)
    assert doc['locale'] == 'he' and doc['sourceLocale'] == 'en'
    assert all(doc[key] == value for key, value in fingerprints.items() if key != 'sourceLangSha256')
    assert set(doc['glossaryIds']) <= layer.keys()
    covered = [identity for key in doc['caseIds'] for identity in cases[key]['sourceIds']]
    collect(literary, doc['translations'], doc['intentionalUnchanged'], covered)

    subs = SPECIAL / 'intro-subtitles.json'
    wording = {}
    sub_meta = add_subtitles({'locale': 'he', 'subtitleCues': str(subs.relative_to(ROOT))},
                             wording, source, fingerprints, LOCALE)
    collect(subs, wording, {}, cases['FP-SUBTITLE']['sourceIds'], cues=sub_meta['cues'])
    assert sub_meta['cues'] == sum(count for _, count in TRACKS.values()) == 59

    credits = SPECIAL / 'credits-headings.tsv'
    contract = read(SOURCE / 'credits-contract.json')
    pairs = [line.split('\t') for line in credits.read_text().splitlines()]
    headings = dict(pairs)
    assert len(headings) == len(pairs) and set(headings) == {r['source'] for r in contract['editableSpans']}
    captions = {row['id']: headings[row['source']] for row in contract['editableSpans']}
    credit_id = contract['sourceId']
    credit_value = apply_authored_headings(source[ordinal(credit_id)]['value'], captions, contract)
    collect(credits, {credit_id: credit_value}, {}, cases['FP-CREDITS']['sourceIds'],
            captions=len(captions), distinctHeadings=len(headings))

    dynamic = SPECIAL / 'dynamic-companions.json'
    doc = read(dynamic)
    assert doc['locale'] == 'he' and doc['sourceLocale'] == 'en'
    assert all(doc[key] == value for key, value in fingerprints.items() if key != 'sourceLangSha256')
    case = cases[doc['caseId']]
    city_ids = case['cityRenameDependencyGroup']['sourceIds']
    city_value = doc['cityRenameDependencyGroupTarget']
    assert city_value == layer['frostpunk-new-london']['term']
    assert set(city_ids) == {row['id'] for row in inventory if row['value'] == 'New London'}
    month_ids = case['dateMonthDependencyGroup']['sourceIds']
    prototype_ids = case['prototypeIntroDependencyGroup']['sourceIds']
    assert len(city_ids) == 40 and len(month_ids) == 26 and len(prototype_ids) == 3
    assert not set(doc['translations']) & set(city_ids)
    collect(dynamic, {**doc['translations'], **dict.fromkeys(city_ids, city_value)},
            doc['intentionalUnchanged'], city_ids + month_ids + prototype_ids)

    conditional = SPECIAL / 'conditional.json'
    doc = read(conditional)
    assert doc['locale'] == 'he' and doc['sourceLocale'] == 'en'
    assert all(doc[key] == value for key, value in fingerprints.items() if key != 'sourceLangSha256')
    assert doc['caseId'] == 'FP-COND'
    collect(conditional, doc['translations'], doc['intentionalUnchanged'],
            cases['FP-COND']['sourceIds'])

    cinema = SPECIAL / 'cinematic-on-the-edge.json'
    doc = read(cinema)
    assert doc['locale'] == 'he' and doc['sourceLocale'] == 'en'
    assert all(doc[key] == value for key, value in fingerprints.items() if key != 'sourceLangSha256')
    graph_path = SOURCE / 'cinematic-structure.json'
    graph_receipt = read(SOURCE / 'cinematic-structure-validation.json')
    assert file_sha(graph_path) == doc['graphSha256'] == graph_receipt['graph']['sha256']
    retained_graph = read(graph_path)
    dependency, = cases['FP-CINEMATIC']['nonTextDependencies']
    config_bytes = (ROOT / dependency['resource']).read_bytes()
    assert digest(config_bytes) == dependency['decodedSha256'] == retained_graph['configSha256']
    current_inventory_sha = fingerprints['sourceInventorySha256']
    prior_inventory_sha = retained_graph['sourceInventorySha256']
    graph = build_report(config_bytes, inventory, current_inventory_sha)
    assert graph == {**retained_graph, 'sourceInventorySha256': current_inventory_sha}
    basket, = (item for item in graph['baskets'] if item['name'] == doc['basket'] == 'DLC3')
    groups = [[line['sourceId'] for line in part['lines']]
              for entry in basket['entries'] for part in entry['parts']]
    assert ['english.lang:1379', 'english.lang:1378', 'english.lang:1377'] in groups
    cinema_ids = {key for group in groups for key in group}
    assert len(cinema_ids) == sum(map(len, groups)) == 105
    assert cinema_ids <= set(cases['FP-CINEMATIC']['sourceIds'])
    collect(cinema, doc['translations'], doc['intentionalUnchanged'], cinema_ids - locks.keys(),
            graph=pin(graph_path), registeredGroups=len(groups),
            priorGraphInventorySha256=prior_inventory_sha,
            currentGraphInventorySha256=current_inventory_sha,
            lockedYears=sorted(cinema_ids & locks.keys(), key=ordinal))

    for packet in sorted(SPECIAL.glob('dynamic-*.json')):
        if packet == dynamic:
            continue
        doc = read(packet)
        assert doc['locale'] == 'he' and doc['sourceLocale'] == 'en'
        assert all(doc[key] == value for key, value in fingerprints.items() if key != 'sourceLangSha256')
        assert doc['caseId'] == 'FP-DYNAMIC'
        packet_ids = {identity for identity in cases[doc['caseId']]['sourceIds']
                      if inventory[ordinal(identity)]['family'] in doc['families']}
        collect(packet, doc['translations'], doc['intentionalUnchanged'],
                packet_ids - values.keys() - locks.keys(), families=doc['families'])

    target = [row.copy() for row in source]
    # Credit numerals inside editorial spans are prose, e.g. “3D” becomes
    # “תלת־ממד”. The dedicated credit adapter verifies every protected span.
    apply_values({key: val for key, val in values.items() if key != credit_id},
                 unchanged, source, target, protected, locks)
    target[ordinal(credit_id)]['value'] = credit_value
    assert validate_target(source, target)
    decoded = parse_lang(build_lang(target))
    assert validate_target(source, decoded)
    assert [(r['key'], r['value']) for r in decoded] == [(r['key'], r['value']) for r in target]
    for identity, value in locks.items():
        assert decoded[ordinal(identity)]['value'] == value
    changed = [f'english.lang:{a["ordinal"]}' for a, b in zip(source, decoded) if a['value'] != b['value']]
    assert set(changed) == values.keys() - unchanged.keys()
    assert not any(re.search(r'[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]', values[key])
                   for key in changed)
    return cases, values, changed, packets, digest(build_lang(decoded)), preservation_regressions(source, decoded)


def preservation_regressions(source, target):
    def altered(ordinal, before, after, expected):
        probe = target.copy()
        value = target[ordinal]['value']
        assert before in value and before != after
        probe[ordinal] = {**target[ordinal], 'value': value.replace(before, after, 1)}
        must_reject(lambda: validate_target(source, probe), expected)

    altered(26, 'ScenarioReconquest', 'ScenarioBuilders', 'protected token changed')
    altered(347, '[NOT USED] ', '[USED] ', 'prefix')
    altered(330, 'Łukasz Juszczyk', 'FP-PROBE', 'credit protected line changed')
    altered(22048, '00:00:03,000', '00:00:04,000', 'subtitle cue/timing changed')
    altered(688, '{Day} ', '', 'locked source value changed')
    return ['scenario predicate', 'status prefix', 'protected credit name',
            'subtitle timestamp', 'protected date template']


def verify_native():
    plan_path = SPECIAL / 'native-text.json'
    doc = read(plan_path)
    role_path = SOURCE / 'review/native-source-dispositions-20261101/role-ledger.json'
    role = read(role_path)
    decision = read(role_path.parent / 'current-decision.json')
    assert file_sha(role_path) == doc['sourceLedgerSha256'] == decision['ledgerSha256']
    assert file_sha(ROOT / role['source']['path']) == role['source']['sha256']
    native_source = read(SOURCE / 'native-text-inventory.json')['source']
    raw = (ROOT / native_source['path']).read_bytes()
    assert len(raw) == native_source['bytes']
    assert digest(raw) == doc['sourceExecutableSha256'] == native_source['sha256']
    selected = {row['id']: row for row in role['rows']
                if row['category'] == 'confirmed-display-with-authored-adaptation'}
    assert doc['locale'] == 'he' and doc['sourceLocale'] == 'en'
    assert doc['targetGlossaryLayerSha256'] == GLOSSARY_SHA
    assert selected.keys() == doc['translations'].keys() and len(selected) == 4
    for identity, row in selected.items():
        start, end = row['sourceSpan']
        assert int(identity.rsplit(':', 1)[1]) == start
        original = raw[start:end]
        assert original.decode('utf-16-le') == row['value']
        target = doc['translations'][identity]
        assert target and re.search(r'[א-ת]', target)
        assert Counter(re.findall(r'\d+', target)) == Counter(re.findall(r'\d+', row['value']))
        assert re.search(r'\s*\Z', target)[0] == re.search(r'\s*\Z', row['value'])[0]
        assert not any(ord(c) < 32 for c in target)
    return {**pin(plan_path), 'ledger': pin(role_path), 'ids': list(selected),
            'sourceExecutableSha256': digest(raw)}


def main():
    source, inventory, manifest, registry, inputs = verify_source()
    layer, glossary_receipt = verify_glossary()
    cases, values, changed, packets, partial_sha, regressions = verified_packets(
        source, inventory, manifest, registry, layer, glossary_receipt)
    native = verify_native()
    locks = {row['id'] for row in manifest['wholeValueLocks']}
    universe = {row['id'] for row in inventory}
    coverage = set(values) | locks
    complete = {key for key, case in cases.items() if set(case['sourceIds']) <= coverage}
    receipt = {
        'locale': 'he', 'sourceLocale': 'en', 'build': 'GOG macOS x86_64 1.6.1',
        'scope': 'Partial authored wording and extracted static preservation read-back',
        'inputs': inputs, 'glossary': glossary_receipt, 'native': native, 'packets': packets,
        'verificationCode': pin(Path(__file__).resolve()),
        'specialDependencies': verify_special_dependencies(registry),
        'staticNegativeControls': regressions,
        'sourceLangCount': len(inventory), 'sourceNativeCount': 4, 'exactWholeValueLocks': len(locks),
        'authoredDispositionIds': sorted(values, key=ordinal),
        'changedLangIds': changed,
        'pendingVisibleLangIds': sorted(universe - coverage, key=ordinal),
        'completedCaseIds': [key for key in cases if key in complete],
        'pendingCaseCounts': {key: len(set(case['sourceIds']) - coverage)
                              for key, case in cases.items() if key not in complete},
        'inMemoryPartialLangSha256': partial_sha,
        'coordinatorFullSemanticAudit': 'pending complete authored corpus',
        'independentReview': 'pending',
        'runtimeVisual': 'deferred by owner',
    }
    data = encode(receipt)
    destination = OUTPUT / f'verification-{digest(data)[:16]}.json'
    if destination.exists():
        assert destination.read_bytes() == data
    else:
        with destination.open('xb') as f:
            f.write(data)
    summary = {'path': str(destination), 'sha256': digest(data),
               'authoredLangDispositions': len(values), 'changedLang': len(changed),
               'native': len(native['ids']), 'lockedLang': len(locks),
               'pendingVisibleLang': len(receipt['pendingVisibleLangIds']),
               'completeCases': receipt['completedCaseIds'],
               'pendingCaseCounts': receipt['pendingCaseCounts']}
    print(json.dumps(summary, indent=2))


GLOSSARY_SHA = 'ad32d8004e1efb8e96c5d8ddad3cd46f75a3d35ab5e0eaac6133daca558d1eac'

if __name__ == '__main__':
    main()
