#!/usr/bin/env python3
"""Rebuild and freeze the complete Hindi source-to-target audit input."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import unicodedata

from build_es419_draft import sha
from build_hi_cluster_probe import DEVANAGARI, segments, verify_composition
from build_hi_draft import compile_draft
from frostpunk_assets import build_lang, parse_lang
from frostpunk_subtitles import TRACKS, cues, frame
from prepare_cs_semantic_baseline import fingerprint, pack
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import ids_hash
from validate_source import validate_target
from verify_hi_special_preparation import CHECKPOINT, ROOT, compile_preparation


REGRESSIONS = ROOT / 'localization/locales/ru/audit/regressions-20261101-v3/catalog.json'
INVENTORY = 'localization/source/english-occurrences.jsonl'
NATIVE = 'localization/source/native-string-occurrences.jsonl'


def prepare(rebuild_dir, output):
    inputs = {}

    def read(path, expected=None, *, bind=True):
        path = (ROOT / path).resolve()
        raw = path.read_bytes()
        digest = sha(raw)
        if expected is not None and digest != expected:
            raise ValueError(f'Pinned input differs: {path}')
        if bind:
            name = str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
            assert inputs.setdefault(name, digest) == digest, name
        return raw

    def ref(reference):
        return read(reference['path'], reference['sha256'])

    checkpoint_raw = read(CHECKPOINT, bind=False)
    lane = json.loads(checkpoint_raw)['locales']['hi']
    workflow = json.loads(ref(lane['workflowBinding']))
    source_binding = json.loads(ref(lane['sourceBinding']))
    assert workflow['sourceBinding'] == lane['sourceBinding']
    assert workflow['model'] == {'provider': 'openai', 'name': 'gpt-6.2-sol', 'reasoning': 'medium'}
    verification = json.loads(read(rebuild_dir / 'verification.json'))
    lang_data = read(verification['artifact'], verification['compiledLANGSha256'])
    rebuilt, report = compile_draft(checkpoint_raw=checkpoint_raw)
    assert verification == {**report, 'artifact': verification['artifact']}
    assert lang_data == rebuilt
    translation = lane['ordinaryTranslation']
    assert report['authoredDispositions'] == report['totalRecords'] == 23475
    assert report['compiledLANGSha256'] == translation['compiledLANGSha256']
    assert report['changedRecords'] == translation['compiledChangedRecords']
    assert len(report['ordinaryBatches']) == translation['batches']
    assert report['ordinaryBatches'][-1] == translation['latestBatch']
    for batch in report['ordinaryBatches']:
        ref(batch)
    for path, digest in workflow['processBinding'].items():
        read(path, digest)
    bound = {item['path']: ref(item) for item in source_binding['inputs']}
    gate = json.loads(ref(report['translationEntry']))
    assert gate['status'] == 'passed' and gate['model'] == workflow['model']
    special_state = lane['specialScenePreparation']
    for name, value in special_state.items():
        if isinstance(value, dict) and 'path' in value and 'sha256' in value:
            ref(value)
    special, source, prepared, special_ids, _, _, locks, _ = compile_preparation(checkpoint=checkpoint_raw)
    assert all(item['authored'] == item['registered'] for item in special['caseCoverage'].values())

    glossary = workflow['glossary']
    canonical = json.loads(ref(glossary['canonicalSource']))
    live_layer = json.loads(read(glossary['canonicalTranslationFile'], bind=False))['hi']
    layer = {item['id']: live_layer[item['id']] for item in canonical}
    compact = json.dumps(layer, ensure_ascii=False, separators=(',', ':')).encode()
    assert len(layer) == len(live_layer) == glossary['entryCount'] == 328
    assert sha(compact) == glossary['translationLayerSha256'] and glossary['cleanLayers'] == 2
    for name in ('baseReview', 'extensionReview'):
        ref(glossary[name])

    target = parse_lang(lang_data)
    assert build_lang(target) == lang_data
    validate_target(source, target)
    inventory = [json.loads(line) for line in bound[INVENTORY].splitlines()]
    assert len(source) == len(target) == len(inventory) == 23475
    corpus = []
    for original, actual, row in zip(source, target, inventory, strict=True):
        identity, value = row['id'], actual['value']
        assert identity == f"english.lang:{row['ordinal']}"
        assert (original['ordinal'], original['key'], original['value']) == (
            row['ordinal'], row['key'], row['value'])
        assert (actual['ordinal'], actual['key']) == (row['ordinal'], row['key'])
        if identity in special_ids:
            assert value == prepared[row['ordinal']]['value'], identity
        if identity in locks:
            assert value == locks[identity], identity
        if value != row['value']:
            assert unicodedata.is_normalized('NFC', value), identity
            assert not any(unicodedata.category(char).startswith('C') and char not in '\u200c\u200d'
                           for char in set(value) - set(row['value'])), identity
        corpus.append({
            'id': identity, 'ordinal': row['ordinal'], 'key': row['key'], 'role': row['role'],
            'sourceSpan': row['sourceSpan'], 'source': row['value'], 'target': value,
            'sourceUtf16Sha256': fingerprint(row['value']), 'targetUtf16Sha256': fingerprint(value),
        })

    cue_count = 0
    for index, (scene, count) in TRACKS.items():
        row = corpus[index]
        assert len(cues(row['source'])) == len(cues(row['target'])) == count
        assert frame(row['source']) == frame(row['target'])
        row['consumerContext'] = f'{scene} intro in timed cue order'
        cue_count += count
    assert cue_count == 59
    credits = json.loads(ref(special_state['creditsPreparationReceipt']))
    assert credits['validated']['editableSpans'] == 201
    assert len(credits['headingsBySource']) == credits['validated']['distinctHeadings'] == 139

    native = json.loads(ref(lane['nativeTranslation']))
    assert native['sourceBinding'] == lane['sourceBinding']
    assert native['model'] == workflow['model']
    original_binary = ref(native['originalExecutable'])
    font = ROOT / native['font']['path']
    ref(native['font'])
    ref(native['workHoursVisual'])
    ledger = json.loads(ref(native['roleLedger']))['rows']
    displayed = {r['id']: r for r in ledger if r['category'] == 'confirmed-display-with-authored-adaptation'}
    assert displayed.keys() == native['values'].keys() == set(source_binding['nativeDisplayIds'])
    source_native = [json.loads(line) for line in bound[NATIVE].splitlines()]
    occurrences = {r['id']: r for r in source_native if r['id'] in displayed}
    assert len(occurrences) == len(displayed) == 4
    runs = sorted({m[0] for item in native['values'].values() for m in DEVANAGARI.finditer(item['value'])})
    shaped = verify_composition(font, runs)
    for identity, original in occurrences.items():
        item = native['values'][identity]
        value = item['value']
        start, end = original['sourceSpan']
        assert original['encoding'] == 'utf-16le'
        stored = original_binary[start:end]
        assert stored.decode('utf-16le') == original['value']
        assert sha(stored) == original['valueSha256'] == displayed[identity]['valueSha256'] == item['sourceValueSha256']
        assert original_binary[end:end + 2] == bytes(2)
        assert fingerprint(value) == item['targetLogicalUtf16Sha256']
        assert unicodedata.is_normalized('NFC', value)
        encoded = DEVANAGARI.sub(lambda m: 'x' * len(segments(m[0])), value)
        assert all(g in shaped for m in DEVANAGARI.finditer(value) for g in segments(m[0]))
        units = len(encoded.encode('utf-16le')) // 2
        assert units == item['displayUtf16Units'] <= item['nativeSlotUtf16Units'] == len(stored) // 2
        corpus.append({
            'id': identity, 'ordinal': None, 'key': None, 'role': 'native-display',
            'sourceSpan': original['sourceSpan'], 'source': original['value'], 'target': value,
            'consumerContext': item['reason'], 'sourceUtf16Sha256': fingerprint(original['value']),
            'targetUtf16Sha256': fingerprint(value),
        })

    ids = [row['id'] for row in corpus]
    assert len(ids) == len(set(ids)) == lane['sourceDenominator'] == 23479
    catalog = json.loads(read(REGRESSIONS))
    assert ids_hash(catalog['sourceIds']) == catalog['idsSha256']
    components = {item['id']: item['sourceIds'] for item in catalog['components']}
    assert set(catalog['sourceIds']) == set().union(*map(set, components.values()))
    components['hindi-renderer-and-composed-display'] = [
        *occurrences, *(f'english.lang:{index}' for index in TRACKS),
        *[f'english.lang:{index}' for index in (
            12668, 22032, 22033, 22035, 22036, 22037, 22038, 22041, 22584, 23463, 23464, 23465,
        )],
    ]
    required = set().union(*map(set, components.values()))
    assert required <= set(ids)

    dedicated = {f'english.lang:{i}' for i in TRACKS} | {'english.lang:330', *occurrences}
    groups = defaultdict(list)
    for row in corpus:
        identity = row['id']
        groups[identity if identity in dedicated else parent(row['key'], identity)].append(row)

    def encode(value):
        return (json.dumps(value, ensure_ascii=True, indent=2) + '\n').encode()

    def lines(rows):
        return b''.join((json.dumps(row, ensure_ascii=True) + '\n').encode() for row in rows)

    payloads = {
        'paired-corpus.jsonl': lines(corpus),
        'glossary-hi.json': encode(layer),
        'mandatory-regressions.json': encode({'components': components, 'ids': [i for i in ids if i in required]}),
    }
    seen, packets = [], []
    for number, rows in enumerate(pack(groups, dedicated), 1):
        name = f'packet-{number:03d}.jsonl'
        payloads[name] = lines(rows)
        selected = [row['id'] for row in rows]
        seen.extend(selected)
        packets.append({'path': name, 'sha256': sha(payloads[name]), 'ids': selected})
    assert len(seen) == len(ids) and set(seen) == set(ids)
    payloads['packet-index.json'] = encode(packets)

    for name in (
        Path(__file__).name, 'build_hi_draft.py', 'verify_hi_special_preparation.py',
        'validate_source.py', 'frostpunk_subtitles.py', 'frostpunk_credits.py',
        'build_hi_cluster_probe.py', 'build_hi_probe.py', 'prepare_cs_semantic_baseline.py',
        'localization_review_scope.py', 'read_vi_editorial_packet.py',
    ):
        read(ROOT / 'tools' / name)
    manifest = {
        'locale': 'hi', 'model': workflow['model'], 'status': 'deterministic text preflight passed',
        'sourceUnits': len(ids), 'LANGUnits': len(source), 'nativeDisplayUnits': len(occurrences),
        'creditEditableSpans': 201, 'timedSubtitleCues': cue_count, 'wholeValueLocksChecked': len(locks),
        'imageTextPlans': {'scope': 'Video and texture editing excluded', 'count': 0},
        'packets': len(packets), 'mandatoryRegressionUnits': len(required),
        'compiledLANG': {'path': verification['artifact'], 'sha256': report['compiledLANGSha256']},
        'nativeVerification': lane['nativeTranslation'], 'previousAcceptedHindiBaseline': None,
        'inputs': inputs, 'outputs': {name: sha(data) for name, data in payloads.items()},
        'boundary': 'Ordered logical LANG and native slots passed. Semantic and renderer delivery validation remain pending.',
    }
    payloads['manifest.json'] = encode(manifest)
    output.mkdir()
    for name, content in payloads.items():
        with (output / name).open('xb') as file:
            file.write(content)
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not __debug__ or ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Use enabled assertions and a new directory under dist.')
    manifest = prepare(args.rebuild.resolve(), output)
    print(json.dumps({k: v for k, v in manifest.items() if k not in {'inputs', 'outputs'}}, indent=2))
