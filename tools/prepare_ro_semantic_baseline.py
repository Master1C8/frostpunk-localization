#!/usr/bin/env python3
"""Freeze and packetize the complete Romanian semantic audit input."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
import subprocess
import unicodedata

from PIL import ImageFont

from build_th_bitmap_probe import EM, build_bitmap
from build_vi_probe import glyphs
from frostpunk_cs_picker_font import tile

from build_es419_draft import GLOSSARY, ROOT, encode, load, sha
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_native_text_patch import patch_literal_data
from prepare_cs_semantic_baseline import fingerprint, pack
from verify_id_corpus_fonts import PICKER_FONT, PICKER_PREFIX, alphabet, bitmap, measure
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues, frame
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import compare_corpora, ids_hash
from validate_source import validate_target

LOCALIZATION = Path('localization')
ROMANIAN = LOCALIZATION / 'locales/ro'
CHECKPOINT = LOCALIZATION / 'CHECKPOINT.json'
SOURCE = LOCALIZATION / 'source'
REGRESSIONS = LOCALIZATION / 'locales/ru/audit/regressions-20261101-v3/catalog.json'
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

    state = load(pin(CHECKPOINT))['locales']['ro']
    config = read(state['translationConfig'])
    verification_ref = state['draftVerification']
    verified = read(verification_ref)
    rebuild_ref = ref(args.rebuild)
    rebuilt = read(rebuild_ref)
    assert {k: value for k, value in verified.items() if k != 'compiledLang'} == {
        k: value for k, value in rebuilt.items() if k != 'compiledLang'}
    target_ref = verified['compiledLang']
    target_raw = pin(**target_ref)
    assert target_raw == pin(**rebuilt['compiledLang'])
    assert verified['authoredDispositions'] == verified['totalRecords'] == 23475
    assert verified['wholeValueLocksChecked'] == 804
    for batch in verified['batches']:
        pin(batch['path'], batch['sha256'])
    for path, expected in config['processBinding'].items():
        pin(path, expected)
    for name in ('baselineReview', 'extension', 'extensionReview'):
        read(config['glossary'][name])
    assert config['glossary']['cleanSelfReviewLayers'] == 2
    assert read(config['modelSelection'])['model'] == state['activeModel'] == config['model']
    assert config['model'] == {'provider': 'openai', 'model': 'gpt-6.2-sol', 'reasoning': 'medium'}
    decisions = read(config['pretranslation']['specialSceneDecisions'])
    for case in decisions['cases']:
        for sheet in case['wording']:
            pin(**sheet)
    pin(**decisions['caseDependency'])

    source_ref, = [item for item in config['source']['inputs']
                   if Path(item['path']).name == 'english.lang']
    assert source_ref['sha256'] == verified['sourceLangSha256']
    for reference in config['source']['inputs']:
        pin(**reference)
    inventory_ref = ref(SOURCE / 'english-occurrences.jsonl')
    assert inventory_ref in config['source']['inputs']
    special_ref = ref(SOURCE / 'special-scenes.json')
    assert special_ref == decisions['sourceRegistry']
    registry = read(special_ref)
    assert {case['id'] for case in registry['cases']} == set(verified['caseValueHashes'])
    protection = ref(SOURCE / 'preserve-exactly.json')
    assert protection in config['source']['inputs']
    glossary_source = config['glossary']['canonicalSource']
    assert len(read(glossary_source)) == 328
    glossary = load(pin(GLOSSARY / 'glossary-translations.json'))['ro']
    assert list(glossary) == [entry['id'] for entry in read(glossary_source)]
    glossary_raw = encode(glossary)
    assert len(glossary) == 328
    canonical = json.dumps(glossary, ensure_ascii=False, separators=(',', ':')).encode()
    assert sha(canonical) == verified['localeGlossarySha256'] == config['glossary']['roLayerSha256']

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

    subtitle_ref = ref(ROMANIAN / 'special-cases/intro-subtitles.json')
    subtitle_wording = {track['id']: track for track in read(subtitle_ref)['tracks']}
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

    credits_ref = ref(ROMANIAN / 'special-cases/credits.json')
    credits = read(credits_ref)
    assert credits['editableSpansCovered'] == len(credits['authoredSpans']) == 201
    assert sha(corpus[330]['target'].encode()) == credits['targetValueSha256']

    native_ref = config['coverage']['nativeAuthored']
    static_ref = config['coverage']['nativeVerification']
    native = read(native_ref)
    receipt = read(static_ref)
    assert receipt['authored'] == native_ref
    fixture = read(receipt['sourceFixture'])
    resources = Path(fixture['app']) / 'Contents/Resources'
    original = ref(resources / 'VNLocalizations/Frostpunk.original')
    _, static = patch_literal_data(pin(**original), native)
    assert static == receipt['fixedSlotCheck']
    assert static['unchangedBytesOutsideTextSlots'] and static['instructionsAndMachOLayoutExact']
    ledger_rows = read(native['sourceRoleLedger'])['rows']
    native_source = {row['id']: row for row in ledger_rows
                     if row['category'] == 'confirmed-display-with-authored-adaptation'}
    native_edits = {row['id']: row for row in native['edits']}
    assert list(native_edits) == static['changedSourceIds']
    assert list(native['intentionalUnchanged']) == ['native.__ustring:20365152']
    assert set(native_source) == set(native_edits) | set(native['intentionalUnchanged'])
    assert len(native_source) == config['coverage']['nativeDispositions'] == 4
    for identity, recorded in native_source.items():
        source_value = recorded['value']
        if identity in native_edits:
            edit = native_edits[identity]
            assert source_value == edit['source'] and recorded['sourceSpan'] == edit['sourceSpan']
            target_value, context = edit['target'], edit['context']
        else:
            exact = native['intentionalUnchanged'][identity]
            assert source_value == exact['value']
            target_value, context = exact['value'], exact['reason']
        corpus.append({'id': identity, 'ordinal': None, 'sourceSpan': recorded['sourceSpan'],
                       'source': source_value, 'target': target_value, 'role': 'native-display',
                       'consumerContext': context, 'sourceUtf16Sha256': fingerprint(source_value),
                       'targetUtf16Sha256': fingerprint(target_value)})

    order = [row['id'] for row in corpus]
    assert len(order) == state['sourceDenominator'] == 23479
    assert not compare_corpora(corpus, corpus)
    catalog_ref = ref(REGRESSIONS)
    catalog = read(catalog_ref)
    assert ids_hash(catalog['sourceIds']) == catalog['idsSha256']
    exact_ids = verified['unchangedDispositions']
    components = {row['id']: row['sourceIds'] for row in catalog['components']}
    assert set(catalog['sourceIds']) == set().union(*(set(ids) for ids in components.values()))
    locked_ids = {row['id'] for row in read(protection)['wholeValueLocks']}
    components['romanian-unchanged-display'] = [identity for identity in exact_ids if identity not in locked_ids]
    components['romanian-duration-counter-and-resource-fragments'] = [
        *(f'english.lang:{i}' for i in (13416, 19120, 19121, 19122, 19123, 19124, 22034, 22035,
                                        22038, 22039, 22040, 22041, 23447)),
        *native_source.keys(),
    ]
    renderer_ref = config['pretranslation']['narrowHudEvidence']
    renderer = read(renderer_ref)
    assert renderer
    components['romanian-picker-and-graphics'] = [
        *(f'english.lang:{row["ordinal"]}' for row in target
          if row['key'].startswith(PICKER_PREFIX)),
        *(f'english.lang:{i}' for i in (7080, 22133, 22254, 22539, 22546, 22640)),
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
    payloads = {'paired-corpus.jsonl': json_lines(corpus), 'glossary-ro.json': glossary_raw,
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
    for path in ('tools/prepare_cs_semantic_baseline.py', 'tools/build_ro_draft.py',
                 'tools/frostpunk_subtitles.py', 'tools/frostpunk_credits.py',
                 'tools/frostpunk_native_text_patch.py', 'tools/verify_id_corpus_fonts.py',
                 'tools/localization_review_scope.py', 'tools/validate_source.py', __file__):
        pin(Path(path))

    assert not any(set('ŞşŢţ') & set(row['target']) for row in corpus)
    assert not any(not unicodedata.is_normalized('NFC', row['target'])
                   for row in corpus if row['source'] != row['target'])
    assert not any(unicodedata.category(c).startswith('C')
                   for c in alphabet(row['target'] for row in corpus))
    fonts = load(pin(**config['pretranslation']['partialCorpusFontCoverage']))
    groups = {
        'body': alphabet(row['target'] for row in corpus[:-4]
                         if not row['key'].startswith((PICKER_PREFIX, 'CREDITS'))),
        'credits': alphabet([corpus[330]['target']]),
        'native': alphabet(row['target'] for row in corpus[-4:]),
        'romanian': set('ĂăÂâÎîȘșȚț'),
        'autonym': set(state['runtimeIdentity']['nativeName']),
    }
    font_source = fonts['sourceFace']
    pin(**font_source)
    font_inputs = {}
    for path, asset in fonts['faces'].items():
        raw = pin(Path(path), asset['coverage']['sha256'])
        heights, original, metrics = bitmap(raw)
        body = set().union(*groups.values())
        missing = body - set(map(chr, original))
        assert glyphs(ROOT / font_source['path'], missing) == missing
        if missing:
            face = ImageFont.truetype(str(ROOT / font_source['path']), EM, layout_engine=ImageFont.Layout.BASIC)
            face.set_variation_by_axes([asset['weight'], 100])
            completed = build_bitmap(face, set(map(chr, original)) | missing)
        else:
            completed = raw
        completed_heights, completed_rows, completed_metrics = bitmap(completed)
        assert metrics == completed_metrics
        assert completed_rows.keys() == original.keys() | {ord(c) for c in missing}
        for code, before in original.items():
            after = completed_rows[code]
            assert before[4:] == after[4:]
            if before[8] == 255:
                assert before == after
            else:
                assert tile(raw, heights, before) == tile(completed, completed_heights, after)
        result = measure(completed, groups)
        assert all(not group['missing'] for group in result['coverage'].values())
        filename = Path(path).name
        payloads[filename] = completed
        font_inputs[filename] = {'base': ref(Path(path)), 'retainedGlyphs': len(original),
                                  'added': sorted(missing), **result}
    archive = {row['name']: row for row in archive_records(ROOT / resources, 'common')}
    with (ROOT / resources / 'common.dat').open('rb') as stream:
        picker = measure(read_payload(stream, archive[PICKER_FONT]), {'autonym': groups['autonym']})
    assert not picker['coverage']['autonym']['missing']
    payloads['font-preflight.json'] = encode({'target': target_ref, 'faces': font_inputs, 'picker': picker,
        'sourceFace': font_source, 'scope': 'Full static coverage for Romanian body, credits, native and autonym. In-game clipping and wrapping remain open.'})
    frozen_refs = [ref(path) for path in frozen if path != ROOT / CHECKPOINT]
    manifest = {
        'schemaVersion': 1, 'locale': 'ro', 'sourceLocale': 'en',
        'contentVersion': '1.6.1', 'platform': 'GOG macOS x86_64',
        'createdFromHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'model': config['model'], 'source': source_ref, 'inventory': inventory_ref,
        'specialScenes': special_ref, 'credits': credits_ref, 'subtitles': subtitle_ref, 'protection': protection,
        'target': target_ref, 'verification': verification_ref, 'rebuild': rebuild_ref,
        'native': {'authored': native_ref, 'staticVerification': static_ref},
        'records': len(order), 'canonicalIdsSha256': ids_hash(order), 'packets': len(packets),
        'regressionUnits': len(regression_ids), 'timedCues': actual_cues, 'semanticCoverageCredited': 0,
        'previousAcceptedLocaleRelease': None, 'imageTextScope': 'No translated video or texture plans in scope.',
        'staticGlyphCoverage': 'passed',
        'runtimeBoundary': 'Romanian synthetic probe evidence is separate; exact package runtime pending.',
        'frozenInputs': frozen_refs,
        'outputs': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in payloads.items()},
    }
    output.mkdir()
    write_rebind_outputs({output / name: data for name, data in payloads.items()}, frozen,
                         output / 'manifest.json', encode(manifest))
    print(f'{len(order)} units, {len(packets)} packets, {len(regression_ids)} mandatory regressions.')


if __name__ == '__main__':
    main()
