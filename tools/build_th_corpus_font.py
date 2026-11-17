#!/usr/bin/env python3
"""Build a detached Thai bitmap and bind drawable coverage to the corpus."""
import argparse
from collections import defaultdict
from pathlib import Path
import string
import subprocess

from PIL import ImageFont, __version__ as pillow_version, features

from build_es419_draft import ROOT, encode, load, sha
from build_th_bitmap_probe import BASE_RECEIPT, EM, WIDTH, build_bitmap, verify_bitmap
from build_th_probe import CONFIG, pinned
from frostpunk_assets import parse_lang
from frostpunk_custom_locales import project_font_rules
from prepare_source_handoff import TOKEN

SUPPLEMENTARY = 'localization/locales/th/fonts/supplementary-sources.json'
ASCII = string.ascii_letters + string.digits + string.punctuation + ' '


def file_ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def glyphs(path, chars):
    ordered = ''.join(sorted(chars))
    rows = load(subprocess.check_output([
        'hb-shape', '--shapers=fallback', '--no-glyph-names', '--direction=ltr',
        '--output-format=json', str(path), ordered,
    ]))
    assert [row['cl'] for row in rows] == list(range(len(ordered)))
    return {char for char, row in zip(ordered, rows) if row['g']}


def rendered_chars(value):
    return set(TOKEN.sub('', value)) - {'\n'}


def main():
    if not __debug__:
        raise RuntimeError('Font build requires enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    corpus_path, out = ((ROOT / p).resolve() for p in (args.corpus, args.output))
    dist = ROOT / 'dist'
    if out.exists() or any(p == dist or not p.is_relative_to(dist) for p in (corpus_path, out)):
        raise ValueError('Use a pinned corpus and fresh output directory under dist/')

    corpus_ref = file_ref(corpus_path)
    corpus = load(pinned(corpus_ref))
    config = load(CONFIG.read_bytes())
    locale = config['runtimeIdentity']
    probe = config['probe']
    all_locales = probe['previousLocales'] + [locale]
    assert corpus['locale'] == 'th' and corpus['records'] == 23479
    assert corpus['source'] in config['source']['inputs']
    pinned(corpus['source'])
    target = parse_lang(pinned(corpus['target']))
    assert len(target) == 23475
    paired_path = corpus_path.with_name('paired-corpus.jsonl')
    paired_raw = paired_path.read_bytes()
    paired_receipt = corpus['outputs'][paired_path.name]
    assert sha(paired_raw) == paired_receipt['sha256'] and len(paired_raw) == paired_receipt['bytes']
    paired = [load(line) for line in paired_raw.splitlines()]
    assert len(paired) == len(target) + 4
    pinned(corpus['native']['readbackReceipt'])
    native = load(pinned(corpus['native']['authored']))
    edits = {row['id']: row['target'] for row in native['edits']}
    assert len(edits) + len(native['intentionalUnchanged']) == 4
    assert {row['id'] for row in paired[len(target):]} == edits.keys() | native['intentionalUnchanged'].keys()
    for row in paired[len(target):]:
        assert row['target'] == edits.get(row['id'], row['source'])
    usages = defaultdict(set)
    for row, proof in zip(target, paired):
        assert (f"english.lang:{row['ordinal']}", row['key'], row['value']) == (
            proof['id'], proof['key'], proof['target'])
    for row in paired:
        for char in rendered_chars(row['target']):
            usages[char].add(row['id'])
    assert all(ord(c) >= 32 and ord(c) <= 0xFFFF for c in usages)
    names = set(''.join(row['nativeName'] for row in all_locales))
    required = set(usages) | names | set(ASCII)

    primary_ref = probe['referenceFont']
    pinned(primary_ref)
    pinned(probe['license'])
    primary_path = ROOT / primary_ref['path']
    primary = ImageFont.truetype(primary_path, EM, layout_engine=ImageFont.Layout.BASIC)
    missing = required - glyphs(primary_path, required)
    supplement_ref = file_ref(ROOT / SUPPLEMENTARY)
    supplement = load(pinned(supplement_ref))
    faces = {}
    for item in supplement['sources']:
        subset_path = ROOT / item['subset']['path']
        pinned(item['subset'])
        pinned(item['license'])
        assert item['licenseSpdx'] == 'OFL-1.1'
        chars = {chr(int(code.removeprefix('U+'), 16)) for code in item['codepoints']}
        assert chars.isdisjoint(faces) and glyphs(subset_path, chars) == chars
        face = ImageFont.truetype(subset_path, EM, layout_engine=ImageFont.Layout.BASIC)
        faces.update(dict.fromkeys(chars, face))
    assert missing <= faces.keys(), sorted(missing - faces.keys())
    bitmap = build_bitmap(primary, required, {c: faces[c] for c in missing})
    height = verify_bitmap(bitmap, required)
    stock_ref, = (r for r in config['source']['inputs'] if r['path'].endswith('/project.configbin'))
    baseline_rules = project_font_rules(pinned(stock_ref))
    mapped_roles = locale['fontFaceOverrides']
    assert len(mapped_roles) == 4 and set(mapped_roles.values()) == {primary_path.name}
    metrics = {role: suffix[-32:].hex() for (language, role, _), suffix in baseline_rules
               if language == locale['fontReferenceLanguage']}
    assert metrics.keys() == mapped_roles.keys()
    probe_ref = file_ref(BASE_RECEIPT)
    stock_font_receipt = load(pinned(probe_ref))
    resource = stock_font_receipt['candidateBitmapResource']['path']
    assert resource == f'fonts/{primary_path.name.lower()}.binfont', resource

    out.mkdir()
    bitmap_path = out / 'thai-corpus-font.bin'
    bitmap_path.write_bytes(bitmap)
    assert verify_bitmap(bitmap_path.read_bytes(), required) == height
    receipt = {
        'schemaVersion': 1, 'locale': 'th', 'corpus': corpus_ref, 'target': corpus['target'],
        'native': corpus['native']['authored'], 'primaryFace': primary_ref, 'probe': probe_ref,
        'primaryLicense': probe['license'], 'supplementaryFaces': supplement_ref,
        'bitmap': file_ref(bitmap_path), 'bitmapResource': resource,
        'atlas': {'width': WIDTH, 'height': height, 'emPixels': EM,
                  'codepoints': len(required), 'drawable': len(required - {' ', '\N{NO-BREAK SPACE}'})},
        'corpusCodepoints': len(usages), 'customAutonymCodepoints': len(names),
        'supplementaryCodepoints': {f'U+{ord(c):04X}': sorted(usages[c]) for c in sorted(missing)},
        'codepoints': [f'U+{ord(c):04X}' for c in sorted(required)],
        'roleMappings': [{'role': role, 'face': face, 'metricsHex': metrics[role]}
                         for role, face in mapped_roles.items()],
        'dependencies': {'pillow': pillow_version, 'freetype': features.version_module('freetype2'),
                         'harfbuzz': subprocess.check_output(['hb-shape', '--version'], text=True).splitlines()[0]},
        'runtime': 'not-run',
        'boundary': 'Static corpus, drawable atlas and font mapping checks. Atlas inclusion does not verify contextual '
                    'Thai or Arabic shaping, line breaking, defaults before Apply, or live metrics and clipping.',
    }
    (out / 'receipt.json').write_bytes(encode(receipt))
    print(len(required), 'represented codepoints;', len(missing), 'from supplementary faces;', resource)


if __name__ == '__main__':
    main()
