#!/usr/bin/env python3
"""Freeze and packetize the complete Arabic semantic audit input."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
import subprocess

from build_es419_draft import GLOSSARY, ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues, frame
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import compare_corpora, ids_hash
from validate_source import validate_target

LOCALIZATION = Path('localization')
ARABIC = LOCALIZATION / 'locales/ar'
CHECKPOINT = LOCALIZATION / 'CHECKPOINT.json'
SOURCE = LOCALIZATION / 'source'
REGRESSIONS = LOCALIZATION / 'locales/ru/audit/regressions-20261101-v3/catalog.json'
ROWS_PER_PACKET = 64
CHARS_PER_PACKET = 16000


def fingerprint(text):
    return sha(text.encode('utf-16le', 'surrogatepass'))


def pack(groups, dedicated):
    current = []
    characters = 0
    for group, rows in groups.items():
        width = sum(len(row['source']) + len(row['target']) for row in rows)
        separate = group in dedicated
        if current and (separate or len(current) + len(rows) > ROWS_PER_PACKET
                        or characters + width > CHARS_PER_PACKET):
            yield current
            current = []
            characters = 0
        if separate:
            yield rows
        else:
            current.extend(rows)
            characters += width
    if current:
        yield current


def main():
    if not __debug__:
        raise RuntimeError('Semantic preflight requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    dist = ROOT / 'dist'
    output = args.output.resolve()
    assert output.is_relative_to(dist) and output != dist and not output.exists()
    frozen = {}

    def pin(path, sha256=None):
        path = (ROOT / path).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        if sha256 is not None and sha(raw) != sha256:
            raise ValueError('Pinned input differs: ' + str(path))
        return raw

    def ref(path):
        path = (ROOT / path).resolve()
        shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        return {'path': str(shown), 'sha256': sha(pin(path))}

    def read(reference):
        return load(pin(**reference))

    ar = load(pin(CHECKPOINT))['locales']['ar']
    draft = ar['draft']
    verified = read(draft['verification'])
    rebuild_ref = ref(args.rebuild)
    rebuilt = read(rebuild_ref)
    assert {k: value for k, value in verified.items() if k != 'artifact'} == {
        k: value for k, value in rebuilt.items() if k != 'artifact'}
    target_raw = pin(**draft['compiledLang'])
    assert target_raw == pin(rebuilt['artifact'], rebuilt['compiledLangSha256'])
    assert verified['authoredDispositions'] == verified['totalRecords'] == 23475
    assert verified['preservationAndReadback'] == 'passed'
    assert verified['wholeValueLocksChecked'] == 804
    for batch in verified['batches']:
        pin(batch['path'], batch['sha256'])
    for path, expected in ar['processBinding'].items():
        pin(path, expected)
    read(ar['configuration'])
    read(draft['specialSceneDecisionGate'])

    source_ref, = [item for item in ar['sourceBinding']['inputs']
                   if Path(item['path']).name == 'english.lang']
    assert source_ref['sha256'] == verified['sourceLangSha256']
    for reference in ar['sourceBinding']['inputs']:
        pin(**reference)
    inventory_ref = ref(SOURCE / 'english-occurrences.jsonl')
    assert inventory_ref['sha256'] == verified['sourceInventorySha256']
    special_ref = ref(SOURCE / 'special-scenes.json')
    assert special_ref['sha256'] == verified['registrySha256']
    registry = read(special_ref)
    assert {case['id'] for case in registry['cases']} == set(verified['completeDraftCases'])
    protection = ref(SOURCE / 'preserve-exactly.json')
    assert protection['sha256'] == verified['protectionSha256']
    glossary_source = ref(GLOSSARY / 'glossary.json')
    assert glossary_source['sha256'] == verified['sourceGlossaryRawSha256']
    glossary = load(pin(GLOSSARY / 'glossary-translations.json'))['ar']
    assert list(glossary) == [entry['id'] for entry in read(glossary_source)]
    glossary_raw = encode(glossary)
    assert len(glossary) == 328
    assert sha(glossary_raw) == verified['targetGlossaryLayerSha256']
    canonical = json.dumps(glossary, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    assert sha(canonical) == ar['glossary']['localeCanonicalJsonSha256']

    source, target = parse_lang(pin(**source_ref)), parse_lang(target_raw)
    inventory = [load(line) for line in pin(**inventory_ref).splitlines()]
    assert len(source) == len(target) == len(inventory) == 23475
    validate_target(source, target)
    corpus = []
    for original, translated, row in zip(source, target, inventory):
        assert original['ordinal'] == translated['ordinal'] == row['ordinal']
        assert original['key'] == translated['key'] == row['key']
        assert original['value'] == row['value']
        corpus.append({
            'id': row['id'], 'ordinal': row['ordinal'], 'key': row['key'],
            'sourceSpan': row['sourceSpan'], 'role': row['role'],
            'source': row['value'], 'target': translated['value'],
            'sourceUtf16Sha256': fingerprint(row['value']),
            'targetUtf16Sha256': fingerprint(translated['value']),
        })
    assert sum(row['source'] != row['target'] for row in corpus) == verified['changedRecords']

    subtitle_ref = ref(ARABIC / 'subtitles/intro-cues.json')
    subtitle_wording = read(subtitle_ref)['tracks']
    subtitle_ids = {f'english.lang:{ordinal}' for ordinal in TRACKS}
    actual_cues = 0
    assert subtitle_ids == subtitle_wording.keys()
    for ordinal, (name, expected_count) in TRACKS.items():
        row = corpus[ordinal]
        assert apply_authored_cues(row['source'], subtitle_wording[row['id']]['cues']) == row['target']
        assert frame(row['source']) == frame(row['target'])
        assert len(cues(row['target'])) == expected_count
        actual_cues += expected_count
        row['consumerContext'] = name + ' intro, timed cue order'
    assert actual_cues == 59

    native_ref = draft['nativeAuthored']
    native = read(native_ref)
    static = read(draft['nativeStaticVerification'])
    assert static['authored'] == native_ref and static['staticReadBack'] == 'passed'
    assert static['protectedGeneratedDataReadback']
    assert sha(pin(**static['original'])) == native['sourceSha256']
    read(native['sourceRoleLedger'])
    assert len(native['edits']) == len(static['changedSourceIds']) == static['dispositions'] == 4
    assert [edit['id'] for edit in native['edits']] == static['changedSourceIds']
    for row in native['edits']:
        corpus.append(dict(row, ordinal=None, role='native-display', consumerContext=row['context'],
                           sourceUtf16Sha256=fingerprint(row['source']),
                           targetUtf16Sha256=fingerprint(row['target'])))

    order = [row['id'] for row in corpus]
    assert len(order) == ar['sourceDenominator'] == 23479
    assert not compare_corpora(corpus, corpus)
    catalog_ref = ref(REGRESSIONS)
    catalog = read(catalog_ref)
    assert ids_hash(catalog['sourceIds']) == catalog['idsSha256']
    exact_ids = verified['unchangedDispositions']
    components = {row['id']: row['sourceIds'] for row in catalog['components']}
    assert set(catalog['sourceIds']) == set().union(*(set(ids) for ids in components.values()))
    locked_ids = {row['id'] for row in read(protection)['wholeValueLocks']}
    components['arabic-unchanged-display'] = [identity for identity in exact_ids if identity not in locked_ids]
    components['arabic-rtl-duration-counter-and-resource-fragments'] = [
        *(f'english.lang:{i}' for i in (13416, 19120, 19121, 19122, 19123, 19124, 22034, 22035,
                                        22038, 22039, 22040, 22041, 23447)),
        'native.__ustring:20364802', 'native.__ustring:20365152',
    ]
    mandatory = set().union(*(set(ids) for ids in components.values()))
    assert mandatory <= set(order) and subtitle_ids <= mandatory
    regression_ids = [identity for identity in order if identity in mandatory]

    groups = defaultdict(list)
    dedicated = set()
    for row in corpus:
        identity = row['id']
        if identity in subtitle_ids or row['ordinal'] is None:
            dedicated.add(identity)
            groups[identity].append(row)
    for row in corpus:
        if row['id'] not in dedicated:
            groups[parent(row['key'], row['id'])].append(row)
    payloads = {'paired-corpus.jsonl': json_lines(corpus), 'glossary-ar.json': glossary_raw,
                'mandatory-regressions.json': encode({
                    'sourceCatalog': catalog_ref, 'components': components,
                    'ids': regression_ids, 'idsSha256': ids_hash(regression_ids),
                })}
    packets = []
    seen = []
    for number, rows in enumerate(pack(groups, dedicated), 1):
        name = f'packet-{number:03d}.jsonl'
        data = json_lines(rows)
        ids = [row['id'] for row in rows]
        seen.extend(ids)
        payloads[name] = data
        packets.append({'id': number, 'path': name, 'sha256': sha(data), 'ids': ids,
                        'mandatoryIds': [identity for identity in ids if identity in mandatory]})
    assert len(seen) == len(order) and set(seen) == set(order)
    payloads['packet-index.json'] = encode(packets)
    pin(Path(__file__).resolve())
    frozen_refs = [ref(path) for path in frozen if path != ROOT / CHECKPOINT]
    manifest = {
        'schemaVersion': 1, 'locale': 'ar', 'sourceLocale': 'en',
        'contentVersion': '1.6.1', 'platform': 'GOG macOS x86_64',
        'createdFromHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'model': ar['modelGate']['approved'], 'source': source_ref, 'inventory': inventory_ref,
        'specialScenes': special_ref, 'subtitles': subtitle_ref, 'protection': protection,
        'target': draft['compiledLang'], 'verification': draft['verification'], 'rebuild': rebuild_ref,
        'native': {'authored': native_ref, 'staticVerification': draft['nativeStaticVerification']},
        'records': len(order), 'canonicalIdsSha256': ids_hash(order), 'packets': len(packets),
        'regressionUnits': len(regression_ids), 'timedCues': actual_cues, 'semanticCoverageCredited': 0,
        'previousAcceptedLocaleRelease': None, 'imageTextScope': 'No translated video or texture plans in scope.',
        'runtimeBoundary': 'Arabic synthetic probe evidence is separate; exact package runtime pending.',
        'frozenInputs': frozen_refs,
        'outputs': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in payloads.items()},
    }
    output.mkdir()
    write_rebind_outputs({output / name: data for name, data in payloads.items()}, frozen,
                         output / 'manifest.json', encode(manifest))
    print(f'{len(order)} units, {len(packets)} packets, {len(regression_ids)} mandatory regressions.')


if __name__ == '__main__':
    main()
