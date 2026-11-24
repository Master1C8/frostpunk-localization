#!/usr/bin/env python3
"""Freeze the verified Persian text corpus for the complete semantic audit."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import unicodedata

from build_es419_draft import ROOT, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_native_text_patch import patch_literal_data
from frostpunk_subtitles import TRACKS, cues, frame
from prepare_cs_semantic_baseline import fingerprint, pack
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target
from verify_fa_special_preparation import compact, verify_preparation

LOCALE = Path('localization/locales/fa')
REGRESSIONS = Path('localization/locales/ru/audit/regressions-20261101-v3/catalog.json')


def prepare(rebuild, output):
    source, prepared, special_ids, _, locks, special_verification = verify_preparation()
    inputs = {}

    def read(path, expected=None):
        path = Path(path).resolve()
        display = str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
        data = path.read_bytes()
        digest = sha(data)
        assert expected is None or digest == expected, display
        assert inputs.setdefault(display, digest) == digest, display
        return data

    def read_ref(ref):
        return read(ref['path'], ref['sha256'])

    def document(path):
        return json.loads(read(path))

    state = json.loads(Path('localization/CHECKPOINT.json').read_bytes())['locales']['fa']
    translation = state['translation']
    workflow = document(LOCALE / 'workflow-binding.json')
    binding = json.loads(read_ref(workflow['sourceBinding']))
    refs = {item['path']: item for item in binding['inputs']}
    for ref in refs.values():
        read_ref(ref)
    for path, expected in workflow['processBinding'].items():
        read(path, expected)
    glossary = workflow['glossary']
    glossary_source = json.loads(read_ref(glossary['canonicalSource']))
    layer = json.loads(Path(glossary['canonicalTranslationFile']).read_bytes())['fa']
    layer = {entry['id']: layer[entry['id']] for entry in glossary_source}
    assert len(layer) == glossary['entryCount'] == 328
    assert sha(compact(layer)) == glossary['translationLayerSha256']
    assert glossary['cleanLayers'] == 2
    for name in ('baseReview', 'extensionReview'):
        read_ref(glossary[name])
    entry = workflow['translationEntry']
    assert json.loads(read_ref(entry['specialSceneDecision']))['verification'] == special_verification
    read_ref(entry['rendererFeasibility'])
    for field in ('completedWording', 'partialWording'):
        for ref in special_verification[field]:
            read_ref(ref)

    report = json.loads(read_ref(translation['verification']))
    data = read_ref(translation['currentDraft'])
    assert data == read(rebuild / 'persian-vn.lang')
    assert report == document(rebuild / 'verification.json')
    assert report['compiledLangSha256'] == sha(data)
    assert report['undisposedLangRecords'] == 0
    assert report['ordinaryDispositions'] + report['preparedSpecialDispositions'] == 23475
    assert len(report['batches']) == 233
    for batch in report['batches']:
        read(batch['path'], batch['sha256'])

    target = parse_lang(data)
    assert build_lang(target) == data and validate_target(source, target)
    inventory = [json.loads(line) for line in read_ref(refs['localization/source/english-occurrences.jsonl']).splitlines()]
    assert len(source) == len(target) == len(inventory) == 23475
    corpus = []
    for original, actual, row in zip(source, target, inventory):
        value = actual['value']
        assert (original['ordinal'], original['key'], original['value']) == (row['ordinal'], row['key'], row['value'])
        identity = row['id']
        assert identity == f"english.lang:{row['ordinal']}"
        if identity in special_ids:
            assert value == prepared[row['ordinal']]['value']
        if identity in locks:
            assert value == locks[identity]
        if value != row['value']:
            assert unicodedata.is_normalized('NFC', value), identity
            assert all(unicodedata.category(c)[0] != 'C' or c == '\u200c'
                       for c in set(value) - set(row['value'])), identity
        corpus.append({
            'id': identity, 'ordinal': row['ordinal'], 'key': row['key'], 'role': row['role'],
            'sourceSpan': row['sourceSpan'], 'source': row['value'], 'target': value,
            'sourceUtf16Sha256': fingerprint(row['value']), 'targetUtf16Sha256': fingerprint(value),
        })

    subtitle_count = 0
    for i, (scene, count) in TRACKS.items():
        row = corpus[i]
        assert len(cues(row['source'])) == len(cues(row['target'])) == count
        assert frame(row['source']) == frame(row['target'])
        row['consumerContext'] = scene + ' intro, timed cue order'
        subtitle_count += count
    assert subtitle_count == 59
    credits = document(LOCALE / 'special-cases/credits-preparation.json')
    assert credits['editableSpansCovered'] == len(credits['authoredSpans']) == 201
    assert credits['targetValueSha256'] == sha(corpus[330]['target'].encode())

    native_receipt = json.loads(read_ref(translation['nativeText']))
    authored = json.loads(read_ref(native_receipt['authored']))
    _, native_check = patch_literal_data(read_ref(native_receipt['originalInput']), authored)
    assert native_check == native_receipt['verification']
    ledger = json.loads(read_ref(authored['sourceRoleLedger']))['rows']
    displayed = {r['id']: r for r in ledger if r['category'] == 'confirmed-display-with-authored-adaptation'}
    assert set(displayed) == set(native_check['changedSourceIds']) and len(displayed) == 4
    for edit in authored['edits']:
        source_row = displayed[edit['id']]
        assert (source_row['value'], source_row['sourceSpan']) == (edit['source'], edit['sourceSpan'])
        corpus.append({
            'id': edit['id'], 'ordinal': None, 'key': None, 'role': 'native-display',
            'sourceSpan': edit['sourceSpan'], 'source': edit['source'], 'target': edit['target'],
            'consumerContext': edit['context'], 'sourceUtf16Sha256': fingerprint(edit['source']),
            'targetUtf16Sha256': fingerprint(edit['target']),
        })

    ids = [row['id'] for row in corpus]
    assert len(ids) == len(set(ids)) == state['sourceDenominator'] == 23479
    catalog = document(REGRESSIONS)
    assert ids_hash(catalog['sourceIds']) == catalog['idsSha256']
    components = {item['id']: item['sourceIds'] for item in catalog['components']}
    assert set(catalog['sourceIds']) == set().union(*map(set, components.values()))
    components['persian-native-and-button-labels'] = [*displayed, 'english.lang:12668', 'english.lang:22584']
    required = set().union(*map(set, components.values()))
    assert required <= set(ids)

    dedicated = {f'english.lang:{i}' for i in TRACKS} | {'english.lang:330', *displayed}
    groups = defaultdict(list)
    for row in corpus:
        identity = row['id']
        groups[identity if identity in dedicated else parent(row['key'], identity)].append(row)
    payloads = {}

    def encode(name, value):
        payloads[name] = (json.dumps(value, ensure_ascii=True, indent=2) + '\n').encode()

    def lines(name, rows):
        payloads[name] = b''.join(json.dumps(row, ensure_ascii=True).encode() + b'\n' for row in rows)

    lines('paired-corpus.jsonl', corpus)
    encode('glossary-fa.json', layer)
    encode('mandatory-regressions.json', {'components': components, 'ids': [i for i in ids if i in required]})
    seen = []
    packets = []
    for number, rows in enumerate(pack(groups, dedicated), 1):
        name = f'packet-{number:03d}.jsonl'
        lines(name, rows)
        selected = [row['id'] for row in rows]
        seen.extend(selected)
        packets.append({'path': name, 'sha256': sha(payloads[name]), 'ids': selected})
    assert len(seen) == len(ids) and set(seen) == set(ids)
    encode('packet-index.json', packets)
    for name in ('build_fa_draft.py', 'verify_fa_special_preparation.py', 'validate_source.py',
                 'frostpunk_credits.py', 'frostpunk_subtitles.py', 'frostpunk_native_text_patch.py',
                 'localization_review_scope.py', 'prepare_cs_semantic_baseline.py', Path(__file__).name):
        read(ROOT / 'tools' / name)
    manifest = {
        'locale': 'fa', 'model': workflow['model'], 'status': 'deterministic text preflight passed',
        'sourceUnits': len(ids), 'nativeDisplayUnits': len(displayed), 'creditHeadings': 201,
        'timedSubtitleCues': subtitle_count, 'wholeValueLocksChecked': len(locks),
        'imageTextPlans': {'scope': 'Video and texture editing excluded', 'count': 0},
        'packets': len(packets), 'mandatoryRegressionUnits': len(required),
        'compiledLang': translation['currentDraft'], 'nativeVerification': translation['nativeText'],
        'acceptedPersianBaseline': None, 'inputs': inputs,
        'outputs': {name: sha(data) for name, data in payloads.items()},
        'boundary': 'Text, syntax, ordered resources and native slots verified. Semantic coverage, final renderer glyph fit and package runtime remain pending.',
    }
    encode('manifest.json', manifest)
    output.mkdir()
    for name, content in payloads.items():
        with (output / name).open('xb') as file:
            file.write(content)
    return manifest


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run the Persian preflight with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a new directory under dist.')
    manifest = prepare(args.rebuild.resolve(), output)
    print(json.dumps({k: v for k, v in manifest.items() if k not in {'inputs', 'outputs'}}, indent=2))
