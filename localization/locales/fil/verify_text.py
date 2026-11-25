"""Verify the Filipino special-scene preparation against the shared source."""
import argparse
from pathlib import Path
import json
import sys

LOCALE = Path(__file__).resolve().parent
ROOT = LOCALE.parents[2]
SOURCE = ROOT / 'localization/source'
OUTPUT = ROOT / 'dist/cli-parallel-20261125/fil'
sys.path.insert(0, str(ROOT / 'tools'))

from build_es419_draft import apply_values, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_cinematics import build_report
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from validate_source import validate_target


def read(path):
    return load(path.read_bytes())


def fingerprint(path):
    return sha(path.read_bytes())


def verify():
    lang = ROOT / 'localization/assets/localizations/english.lang'
    inventory = SOURCE / 'english-occurrences.jsonl'
    protection = SOURCE / 'preserve-exactly.json'
    registry = SOURCE / 'special-scenes.json'
    credits = SOURCE / 'credits-contract.json'
    pin = read(SOURCE / 'preservation-validation.json')['inputs']
    for path, field in [
        (lang, 'englishLangSha256'), (inventory, 'sourceInventorySha256'),
        (protection, 'preserveExactlySha256'), (credits, 'creditsContractSha256'),
        (SOURCE / 'held-display-adjudication.json', 'sourceAdjudicationSha256')
    ]:
        assert fingerprint(path) == pin[field], path
    for name, expected in pin['codeSha256'].items():
        assert fingerprint(ROOT / 'tools' / name) == expected, name

    raw = lang.read_bytes()
    source = parse_lang(raw)
    ordered = [load(line) for line in inventory.read_bytes().splitlines()]
    manifest = read(protection)
    assert len(source) == len(ordered) == len(manifest['orderedKeys']) == 23475
    assert build_lang(source) == raw
    for index, (parsed, item, key) in enumerate(zip(source, ordered, manifest['orderedKeys'])):
        assert parsed['ordinal'] == item['ordinal'] == index
        assert item['id'] == key['id'] == f'english.lang:{index}'
        assert parsed['key'] == item['key'] == key['key']
        assert parsed['value'] == item['value']
        assert item['keySpan'] == key['sourceKeySpan']

    locks = {row['id']: row['value'] for row in manifest['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in manifest['spans']}
    assert locks == {row['id']: row['value'] for row in ordered if row['role'] == 'preserve-exactly'}
    assert spans == {row['id']: row['protectedSpans'] for row in ordered if row['protectedSpans']}

    scene_data = read(registry)
    assert scene_data['sourceInventorySha256'] == fingerprint(inventory)
    cases = {item['id']: item for item in scene_data['cases']}
    assert len(cases) == len(scene_data['cases']) == 11
    resources = {dependency['resource']: dependency
                 for case in cases.values() for dependency in case['nonTextDependencies']}
    assets = ROOT / 'localization/assets'
    receipts = [assets / name for name in (
        'extraction-localizations.json',
        'extraction-templates-archives-scenes-sequences.json',
        'extraction-common-textures-s3-animations-sounds-videos-custom_localizations-voices.json',
    )]
    extracted = {}
    for receipt in receipts:
        for record in read(receipt)['resources']:
            if record['output'] in resources:
                assert record['output'] not in extracted
                extracted[record['output']] = record
    assert extracted.keys() == resources.keys()
    dependency_checks = {}
    for name, dependency in resources.items():
        path = ROOT / name
        record = extracted[name]
        assert dependency['decodedSha256'] == record['sha256'], name
        status = 'archived; decoded extraction receipt checked'
        if path.is_file():
            assert fingerprint(path) == record.get('storedSha256', record['sha256']), name
            status = 'local bytes checked'
        dependency_checks[name] = {
            'status': status,
            'decodedSha256': record['sha256'],
            'storedSha256': record.get('storedSha256', record['sha256']),
        }

    glossary = ROOT / 'localization/glossary'
    site = ROOT.parent / 'SiteForMods/data/games/frostpunk'
    english = glossary / 'glossary.json'
    target_terms = read(glossary / 'glossary-translations.json')['fil']
    assert english.read_bytes() == (site / 'glossary.json').read_bytes()
    assert list(target_terms) == [entry['id'] for entry in read(english)]
    assert target_terms == read(site / 'glossary-translations.json')['fil']
    base = glossary / 'locales/fil'
    extension = glossary / 'readiness/2026-10-29/ru-source-proposal/locale-extensions'
    candidate = read(base / 'candidate.json')
    baseline_review = read(base / 'review/final-coverage.json')
    extension_review = read(extension / 'reviews/fil.json')
    assert fingerprint(base / 'candidate.json') == baseline_review['targetRawSha256']
    assert candidate['sourceRawSha256'] == baseline_review['sourceRawSha256']
    assert all(item['status'] == 'clean-current' for item in baseline_review['layers'].values())
    assert fingerprint(english) == extension_review['sourceRawSha256']
    assert fingerprint(extension / 'fil.json') == extension_review['targetExtensionRawSha256']
    assert all(item['status'] == 'clean' for item in extension_review['layers'])
    baseline = {item['id']: {'term': item['term'], 'meaning': item['meaning']} for item in candidate['entries']}
    additions = read(extension / 'fil.json')
    assert len(baseline) == 316 and len(additions) == 12 and not baseline.keys() & additions.keys()
    assert baseline | additions == target_terms

    authored = LOCALE / 'text'
    literary = read(authored / 'special-literary.json')
    literary_cases = ('FP-FOLIO', 'FP-TRAIN', 'FP-AUNT-BERTHA', 'FP-PLACEHOLDER-VERSE',
                      'FP-REACTION-ALLUSIONS', 'FP-CN-GREETINGS')
    assert literary.keys() == {identity for case in literary_cases for identity in cases[case]['sourceIds']}
    targets = dict(literary)
    dynamic = read(authored / 'special-dynamic.json')
    dynamic_case = cases['FP-DYNAMIC']
    for group, key in [('calendar', 'dateMonthDependencyGroup'), ('prototypeIntro', 'prototypeIntroDependencyGroup')]:
        assert dynamic[group].keys() == set(dynamic_case[key]['sourceIds'])
        targets.update(dynamic[group])
    city = dynamic['cityRename']
    assert city == target_terms['frostpunk-new-london']['term']
    for identity in dynamic_case['cityRenameDependencyGroup']['sourceIds']:
        assert ordered[ordinal(identity)]['value'] == 'New London'
        targets[identity] = city

    conditional = read(authored / 'conditional-interface.json')
    conditional_ids = set(cases['FP-COND']['sourceIds'])
    interface_ids = {identity for identity in conditional_ids
                     if ordered[ordinal(identity)]['key'].startswith(('Buildings/', 'Errors/', 'UI/'))}
    assert conditional.keys() == interface_ids
    assert not conditional.keys() & targets.keys()
    targets.update(conditional)
    protests = read(authored / 'conditional-protests.json')
    protest_key = 'Generated/DilemmasConfig/Dilemmas/Builders - Simple Version Snops/Entries/'
    protest_ids = {identity for identity in conditional_ids
                   if ordered[ordinal(identity)]['key'].startswith(protest_key)}
    assert protests.keys() == protest_ids
    assert not protests.keys() & targets.keys()
    targets.update(protests)

    cinematic_registry = cases['FP-CINEMATIC']
    dependency, = cinematic_registry['nonTextDependencies']
    cinematic_binary = (ROOT / dependency['resource']).read_bytes()
    assert sha(cinematic_binary) == dependency['decodedSha256']
    cinematic_source = SOURCE / 'cinematic-structure.json'
    graph = read(cinematic_source)
    current_graph = build_report(cinematic_binary, ordered, fingerprint(inventory))
    assert {**current_graph, 'sourceInventorySha256': graph['sourceInventorySha256']} == graph
    techhaven, = (basket for basket in graph['baskets'] if basket['name'] == 'TechHaven')
    cinematic = read(authored / 'cinematic-techhaven.json')
    techhaven_ids = {line['sourceId'] for entry in techhaven['entries']
                    for part in entry['parts'] for line in part['lines']}
    assert cinematic.keys() == techhaven_ids <= set(cinematic_registry['sourceIds'])
    assert not cinematic.keys() & targets.keys()
    targets.update(cinematic)

    subtitle_cues = read(authored / 'subtitle-cues.json')
    assert subtitle_cues.keys() == set(cases['FP-SUBTITLE']['sourceIds'])
    for identity, wording in subtitle_cues.items():
        index = ordinal(identity)
        key, count = TRACKS[index]
        assert source[index]['key'] == 'UI/IntroSubtitles/' + key and len(wording) == count
        cue_map = {str(number): line for number, line in enumerate(wording, start=1)}
        targets[identity] = apply_authored_cues(source[index]['value'], cue_map)

    contract = read(credits)
    authored_headings = [line.split('\t') for line in (authored / 'credit-headings.tsv').read_text().splitlines()]
    headings = dict(authored_headings)
    assert len(headings) == len(authored_headings)
    assert headings.keys() == {span['source'] for span in contract['editableSpans']}
    assert all(original != target for original, target in headings.items())
    credit_id = contract['sourceId']
    credit_values = {span['id']: headings[span['source']] for span in contract['editableSpans']}
    targets[credit_id] = apply_authored_headings(source[ordinal(credit_id)]['value'], credit_values, contract)

    exact = {
        'english.lang:3569': 'The entire field is the dynamic site-name token.',
        'english.lang:688': 'Preserve the locked compact day-month-year format.',
        'english.lang:705': 'Preserve the locked compact day-month-year format.',
        'english.lang:713': 'Mar is also the Filipino short form of Marso.',
        'english.lang:714': 'May is the chosen three-letter short form of Mayo.',
    }
    target = [row.copy() for row in source]
    apply_values(targets, exact, source, target, spans, locks)
    assert all(target[ordinal(identity)]['value'] == original for identity, original in locks.items())
    validate_target(source, target)
    built = build_lang(target)
    rebuilt = parse_lang(built)
    assert [(r['key'], r['value']) for r in rebuilt] == [(r['key'], r['value']) for r in target]

    native = read(authored / 'native-display.json')
    native_inventory = SOURCE / 'native-string-occurrences.jsonl'
    native_manifest = read(SOURCE / 'native-text-inventory.json')
    assert fingerprint(native_inventory) == native_manifest['outputs'][str(native_inventory.relative_to(ROOT))]['sha256']
    native_source = {row['id']: row for row in map(load, native_inventory.read_bytes().splitlines()) if row['section'] == '__ustring'}
    expected = {
        'native.__ustring:20364802': 'Revealed sites: ',
        'native.__ustring:20365028': 'FEEDBACK',
        'native.__ustring:20365152': '24h',
        'native.__ustring:20365682': '(Invalid)',
    }
    assert native.keys() == expected.keys()
    for identity, value in expected.items():
        assert native_source[identity]['encoding'] == 'utf-16le'
        assert native_source[identity]['value'] == value
        assert sha(value.encode('utf-16le')) == native_source[identity]['valueSha256']
        assert native[identity] and (native[identity][-1].isspace() == value[-1].isspace())
    assert native['native.__ustring:20365152'] == '24h'
    role_ledger = SOURCE / 'review/native-source-dispositions-20261101/role-ledger.json'
    confirmed = {row['id'] for row in read(role_ledger)['rows']
                 if row['category'] == 'confirmed-display-with-authored-adaptation'}
    assert native.keys() == confirmed
    pinned_binary = ROOT / 'dist/vi-synthetic-probe-20261118/Frostpunk.app/Contents/Resources/VNLocalizations/Frostpunk.original'
    with pinned_binary.open('rb') as stream:
        for identity, value in expected.items():
            start, stop = native_source[identity]['sourceSpan']
            stream.seek(start)
            assert stream.read(stop - start + 2) == value.encode('utf-16le') + b'\x00\x00'
    assert fingerprint(pinned_binary) == native_manifest['source']['sha256']



    prepared = {
        identity: targets[identity] for identity in sorted(targets, key=ordinal)
    }
    coverage = {}
    for case_id, case in cases.items():
        registered = set(case['sourceIds'])
        coverage[case_id] = {
            'prepared': len(registered & targets.keys()),
            'total': len(registered),
        }
    return prepared, {
        'sourcePins': pin,
        'registrySha256': fingerprint(registry),
        'specialCaseDependencies': dependency_checks,
        'extractionReceiptSha256': {str(path.relative_to(ROOT)): fingerprint(path) for path in receipts},
        'nativeSourceRoleLedgerSha256': fingerprint(role_ledger),
        'nativeSourceBinarySha256': native_manifest['source']['sha256'],
        'glossaryReviewEvidence': {
            str(path.relative_to(ROOT)): fingerprint(path) for path in [
                base / 'candidate.json', base / 'review/final-coverage.json',
                extension / 'fil.json', extension / 'reviews/fil.json',
            ]
        },
        'cinematicStructureSha256': fingerprint(cinematic_source),
        'nativeInventorySha256': fingerprint(native_inventory),
        'glossarySourceRawSha256': fingerprint(english),
        'glossaryFilCompactJsonSha256': sha(json.dumps(target_terms, ensure_ascii=False, separators=(',', ':')).encode()),
        'authoredFiles': {str(path.relative_to(LOCALE)): fingerprint(path) for path in sorted(authored.iterdir()) if path.is_file()},
        'checkedOverlayLangSha256': sha(built),
        'coverageByRegisteredCase': coverage,
        'sourceRecords': len(source),
        'preparedLangIds': list(prepared),
        'changedLangCount': len(prepared) - len(exact),
        'intentionalUnchangedLang': exact,
        'preparedNativeIds': list(native),
        'intentionalUnchangedNative': {'native.__ustring:20365152': 'Compact fixed hour notation, retained exactly.'},
        'subtitleCues': sum(len(wording) for wording in subtitle_cues.values()),
        'creditSpans': len(credit_values),
        'preservedWholeValueLocks': len(locks),
        'scope': 'Partial text overlay, assembled in memory for exact structural validation and never written as a game resource.',
    }


def main():
    if not __debug__:
        raise RuntimeError('Run with validation assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.parent != OUTPUT or output.exists():
        parser.error('Use a new direct child of the assigned Filipino output directory')
    prepared, report = verify()
    output.mkdir()
    for name, obj in [('prepared-values.json', prepared), ('validation.json', report)]:
        with (output / name).open('x', encoding='utf-8') as stream:
            json.dump(obj, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    print(f"Verified {len(prepared)} LANG dispositions and {len(report['preparedNativeIds'])} native wording decisions")


if __name__ == '__main__':
    main()
