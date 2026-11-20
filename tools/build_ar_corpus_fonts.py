#!/usr/bin/env python3
"""Build detached Arabic font assets and verify coverage for the exact corpus."""
import argparse
from collections import defaultdict
from pathlib import Path
import subprocess
import unicodedata

from PIL import ImageFont, __version__ as pillow_version, features

from build_ar_probe import PICKER, PICKER_CONTROL, replace_picker_ink
from build_es419_draft import ROOT, encode, load
from build_th_bitmap_probe import EM, build_bitmap
from build_th_corpus_font import ASCII, SUPPLEMENTARY, file_ref
from build_vi_probe import glyphs, verify_bitmap
from build_zh_tw_probe import pinned
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import project_font_rules
from verify_id_corpus_fonts import codes, measure

CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'


def face(path, axes):
    result = ImageFont.truetype(str(path), EM, layout_engine=ImageFont.Layout.BASIC)
    result.set_variation_by_axes(axes)
    return result


def main():
    if not __debug__:
        raise RuntimeError('Font checks require enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    assert not output.exists() and ROOT / 'dist' in output.parents
    locale = load(CHECKPOINT.read_bytes())['locales']['ar']
    translation = load(pinned(locale['configuration']))
    identity = translation['runtimeIdentity']
    assert identity['name'] == locale['runtimeLanguageId'] == 'ArabicVN'
    assert identity['guidHex'] == locale['runtimeGuidHex'] and identity['nativeName'] == locale['autonym']
    draft = locale['draft']
    target = draft['compiledLang']
    compiled = parse_lang(pinned(target))
    native_ref = draft['nativeAuthored']
    native = load(pinned(native_ref))
    assert len(compiled) == draft['langDispositions'] == 23475
    native_values = {row['id']: row['target'] for row in native['edits']}
    assert len(native_values) == draft['nativeDisplayDispositions'] == 4
    usage = defaultdict(list)
    all_values = {f'english.lang:{r["ordinal"]}': r['value'] for r in compiled}
    all_values.update(native_values, picker=identity['nativeName'])
    for row_id, value in all_values.items():
        for char in set(value) - {'\n', '\r', '\t'}:
            usage[char].append(row_id)
    assert all(32 <= ord(c) <= 0xffff and unicodedata.category(c) != 'Cf' for c in usage)

    probe = locale['probe']
    primary_ref = probe['fontCandidate']
    license_ref = probe['fontLicense']
    pinned(primary_ref)
    pinned(license_ref)
    primary_path = ROOT / primary_ref['path']
    supplementary = file_ref(ROOT / SUPPLEMENTARY)
    fonts = load(pinned(supplementary))
    supplemental = {}
    for entry in fonts['sources']:
        if entry['family'] == 'NotoSansArabic':
            continue
        assert entry['licenseSpdx'] == 'OFL-1.1'
        pinned(entry['subset'])
        pinned(entry['license'])
        path = ROOT / entry['subset']['path']
        chars = {chr(int(c[2:], 16)) for c in entry['codepoints']}
        assert glyphs(path, chars) == chars and supplemental.keys().isdisjoint(chars)
        supplemental.update(dict.fromkeys(chars, entry))

    # The two built-in Arabic-script names contain Farsi yeh, whose contextual
    # forms belong to Presentation Forms-A rather than the main Arabic block.
    farsi_yeh_forms = {chr(i) for i in range(0xfbfc, 0xfc00)}
    forms = glyphs(primary_path, {chr(i) for i in range(0xfe70, 0xfefd)} | farsi_yeh_forms)
    assert set(PICKER_CONTROL[5:]) <= forms
    assert farsi_yeh_forms <= forms
    required = set(usage) | set(ASCII) | {'\N{NO-BREAK SPACE}'} | forms
    missing = required - glyphs(primary_path, required)
    assert missing <= supplemental.keys(), codes(missing - supplemental.keys())
    maps = identity['fontFaceOverrides']
    source_project, = (r for r in translation['source']['inputs'] if r['path'].endswith('/project.configbin'))
    metrics = {role: suffix[-32:].hex() for (language, role, _), suffix in project_font_rules(pinned(source_project))
               if language == identity['fontReferenceLanguage']}
    assert metrics.keys() == maps.keys()
    weights = {'NotoSansARRegular.ttf': 400, 'NotoSansARBold.ttf': 700}
    assert set(weights) == set(maps.values())
    measurements = {
        'completeLANGAndNative': set(usage), 'ArabicPresentationForms': forms,
        'ASCII': set(ASCII), 'ArabicPicker': set(identity['nativeName']),
    }
    body_fonts = {}
    for name, weight in weights.items():
        subsets = {}
        for char in missing:
            entry = supplemental[char]
            family = entry['family']
            if family not in subsets:
                path = ROOT / entry['subset']['path']
                subsets[family] = ImageFont.truetype(str(path), EM, layout_engine=ImageFont.Layout.BASIC)
        replacements = {c: subsets[supplemental[c]['family']] for c in missing}
        raw = build_bitmap(face(primary_path, [weight, 100]), required, replacements)
        height = verify_bitmap(raw, required)
        coverage = measure(raw, measurements)
        assert all(not group['missing'] for group in coverage['coverage'].values())
        body_fonts[name] = (raw, height, coverage)

    base = load(pinned(probe['baseInstallationReadBack']))
    resources = ROOT / base['app'] / 'Contents/Resources'
    stock_entry, = [r for r in archive_records(resources, 'common') if r['name'] == PICKER]
    with (resources / 'common.dat').open('rb') as stream:
        stock = read_payload(stream, stock_entry)
    picker_chars = set(identity['nativeName']) | set(PICKER_CONTROL)
    picker = replace_picker_ink(stock, str(primary_path), {ord(c) for c in picker_chars if ord(c) >= 0x600})
    picker_coverage = measure(picker, {
        'ArabicLogicalLabel': set(identity['nativeName']), 'EnglishFallbackVisualOrder': set(PICKER_CONTROL)})
    assert all(not group['missing'] for group in picker_coverage['coverage'].values())

    output.mkdir()
    assets = {}
    for name, (raw, height, coverage) in body_fonts.items():
        archive_path = f'fonts/{name.lower()}.binfont'
        path = output / Path(archive_path).name
        path.write_bytes(raw)
        assert verify_bitmap(path.read_bytes(), required) == height
        assets[archive_path] = {'asset': file_ref(path), 'height': height, **coverage}
    path = output / Path(PICKER).name
    path.write_bytes(picker)
    assert measure(path.read_bytes(), {'ArabicLogicalLabel': set(identity['nativeName'])})['sha256'] == picker_coverage['sha256']
    receipt = {
        'schemaVersion': 1, 'locale': 'ar', 'target': target, 'native': native_ref,
        'runtimeIdentity': identity, 'rows': len(all_values) - 1,
        'fontSource': primary_ref, 'fontLicense': license_ref, 'supplementarySource': supplementary,
        'codepoints': codes(required), 'authoredCodepoints': codes(usage),
        'supplementaryCodepoints': {codes([c])[0]: {'family': supplemental[c]['family'], 'usedBy': usage.get(c, [])}
                                    for c in sorted(missing)},
        'roleMappings': [{'role': role, 'face': name, 'metricsHex': metrics[role]} for role, name in maps.items()],
        'assets': assets, 'picker': {'asset': file_ref(path), 'archivePath': PICKER, **picker_coverage},
        'dependencies': {'pillow': pillow_version, 'freetype': features.version_module('freetype2'),
                         'harfbuzz': subprocess.check_output(['hb-shape', '--version'], text=True).splitlines()[0]},
        'boundary': 'Static coverage of the current logical corpus. Joining, mixed-direction layout, wrapping and metrics require in-game verification.',
    }
    out = output / 'receipt.json'
    out.write_bytes(encode(receipt))
    print(len(required), 'codepoints; all atlas payloads verified;', len(missing), 'supplemented;', file_ref(out))


if __name__ == '__main__':
    main()
