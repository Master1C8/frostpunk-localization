#!/usr/bin/env python3
"""Build Ukrainian renderer assets for the current pinned text and native slots."""
import argparse
from pathlib import Path
import string
import unicodedata

from PIL import ImageFont, __version__ as pillow_version, features

from build_es419_draft import ROOT, encode, load, sha
from build_th_bitmap_probe import EM, build_bitmap
from build_uk_probe import CONFIG, LETTERS, NFD, extend_picker
from build_vi_probe import glyphs, verify_bitmap
from build_zh_tw_probe import pinned
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import project_font_rules
from rebind_source_classification import write_rebind_outputs
from verify_id_corpus_fonts import PICKER_FONT, PICKER_PREFIX, alphabet, measure


def face(path):
    return ImageFont.truetype(str(path), EM, layout_engine=ImageFont.Layout.BASIC)


def ref(path, raw):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(raw)}


def main():
    if not __debug__:
        raise RuntimeError('Font generation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    assert output.is_relative_to(ROOT / 'dist') and output != ROOT / 'dist' and not output.exists()

    checkpoint_path = ROOT / 'localization/CHECKPOINT.json'
    checkpoint = checkpoint_path.read_bytes()
    draft = load(checkpoint)['locales']['uk']['draft']
    target = draft['artifact']
    native_ref = draft['nativeDisplayDraft']['authored']
    closure = load(pinned(draft['semanticAudit']['dependencyClosure']['manifest']))
    assert closure['target'] == target and closure['native'] == native_ref
    rows = parse_lang(pinned(target))
    assert len(rows) == 23475
    native = load(pinned(native_ref))
    native_values = [r['target'] for r in native['edits']]
    native_values.extend(r['value'] for r in native['intentionalUnchanged'].values())
    assert len(native_values) == 4

    configuration_raw = CONFIG.read_bytes()
    config = load(configuration_raw)
    locale = config['runtimeIdentity']
    translation = load(pinned(draft['configuration']))
    assert locale == translation['runtimeIdentity'] and locale['isoCode'] == 'uk'
    project, = [r for r in translation['source']['inputs'] if r['path'].endswith('/project.configbin')]
    roles = locale['fontFaceOverrides']
    metrics = {role: suffix[-32:].hex() for (language, role, _), suffix in project_font_rules(pinned(project))
               if language == locale['fontReferenceLanguage']}
    assert metrics.keys() == roles.keys()

    resources = ROOT / config['baseApp'] / 'Contents/Resources'
    common = {r['name']: r for r in archive_records(resources, 'common')}
    english_row, = [r for r in archive_records(resources, 'localizations') if r['name'] == 'english.lang']
    with (resources / 'localizations.dat').open('rb') as stream:
        english = parse_lang(read_payload(stream, english_row))
    prior = english[len(rows):]
    assert len(prior) == 6 and all(r['key'].startswith(PICKER_PREFIX) for r in prior)
    built_in_autonyms = [r['value'] for r in rows if r['key'].startswith(PICKER_PREFIX)]
    assert len(built_in_autonyms) == 16
    autonyms = alphabet([*built_in_autonyms, *(r['value'] for r in prior)])
    groups = {
        'fullLANG': alphabet(r['value'] for r in rows),
        'gameText': alphabet(r['value'] for r in rows if not r['key'].startswith((PICKER_PREFIX, 'CREDITS'))),
        'credits': alphabet(r['value'] for r in rows if r['key'].startswith('CREDITS')),
        'native': alphabet(native_values), 'existingAutonyms': autonyms,
        'ukrainianPickerLabel': alphabet([locale['nativeName']]),
        'ukrainianNFC': set(LETTERS + LETTERS.lower() + '’ʼ'),
        'decomposedDiagnostic': set(NFD),
    }
    characters = set.union(*groups.values()) | set(string.ascii_letters + string.digits + string.punctuation)
    characters.update((' ', '\u00a0'))
    assert all(32 <= ord(c) <= 0xFFFF and not unicodedata.category(c).startswith('C') for c in characters)
    primary = config['font']
    path = ROOT / primary['path']
    pinned(primary)
    assert primary['spdx'] == 'OFL-1.1'
    license_ref = {'path': primary['license'], 'sha256': primary['licenseSha256']}
    pinned(license_ref)
    licenses = [license_ref]

    missing = characters - glyphs(path, characters)
    assert missing <= autonyms
    supplement_path = ROOT / 'localization/locales/th/fonts/supplementary-sources.json'
    supplement_raw = supplement_path.read_bytes()
    supplements = {}
    sources = {}
    for resource in load(supplement_raw)['sources']:
        subset = ROOT / resource['subset']['path']
        pinned(resource['subset'])
        provided = glyphs(subset, missing - supplements.keys())
        if not provided:
            continue
        assert resource['licenseSpdx'] == 'OFL-1.1'
        pinned(resource['license'])
        if resource['license'] not in licenses:
            licenses.append(resource['license'])
        supplement = face(subset)
        supplements.update(dict.fromkeys(provided, supplement))
        sources.update(dict.fromkeys(provided, resource['subset']))
    thai_config = ROOT / 'localization/locales/th/config.json'
    thai_raw = thai_config.read_bytes()
    thai_font = load(thai_raw)['probe']
    thai_path = ROOT / thai_font['referenceFont']['path']
    pinned(thai_font['referenceFont'])
    provided = glyphs(thai_path, missing - supplements.keys())
    if provided:
        pinned(thai_font['license'])
        licenses.append(thai_font['license'])
        supplements.update(dict.fromkeys(provided, face(thai_path)))
        sources.update(dict.fromkeys(provided, thai_font['referenceFont']))
    assert missing == supplements.keys(), sorted(missing - supplements.keys())

    names = list(dict.fromkeys(roles.values()))
    assert names == ['NotoSansUKRegular.ttf', 'NotoSansUKBold.ttf']
    outputs = {}
    faces = {}
    for filename, weight in zip(names, (400, 700)):
        font = face(path)
        font.set_variation_by_axes([weight, 100])
        raw = build_bitmap(font, characters, supplements)
        assert verify_bitmap(raw, characters)
        proof = measure(raw, groups)
        assert all(not result['missing'] for result in proof['coverage'].values())
        name = filename.lower() + '.binfont'
        asset = output / name
        outputs[asset] = raw
        faces[filename] = {'asset': ref(asset, raw), 'archivePath': 'fonts/' + name, 'weight': weight, **proof}

    with (resources / 'common.dat').open('rb') as stream:
        old_picker = read_payload(stream, common[PICKER_FONT])
    picker, added = extend_picker(old_picker, groups['ukrainianPickerLabel'] | {'Ї'})
    picker_groups = {k: groups[k] for k in ('ukrainianPickerLabel', 'existingAutonyms')}
    before_picker, after_picker = [measure(raw, picker_groups) for raw in (old_picker, picker)]
    assert not after_picker['coverage']['ukrainianPickerLabel']['missing']
    assert set(after_picker['coverage']['existingAutonyms']['missing']) <= set(before_picker['coverage']['existingAutonyms']['missing'])
    picker_asset = output / 'picker.binfont'
    outputs[picker_asset] = picker
    receipt = {'schemaVersion': 1, 'locale': 'uk', 'target': target, 'native': native_ref,
               'probeConfiguration': ref(CONFIG, configuration_raw), 'sourceProject': project,
               'roles': [{'role': role, 'face': filename, 'metricsSuffixHex': metrics[role]}
                         for role, filename in roles.items()],
               'langUnits': len(rows), 'nativeUnits': len(native_values), 'faces': faces,
               'primaryFont': primary, 'supplementarySources': ref(supplement_path, supplement_raw),
               'thaiSupplementConfiguration': ref(thai_config, thai_raw),
               'licenses': licenses, 'supplementByCodepoint': {f'U+{ord(c):04X}': sources[c] for c in sorted(sources)},
               'picker': {'archivePath': PICKER_FONT, 'priorSha256': before_picker['sha256'], 'addedGlyphs': added,
                          'asset': ref(picker_asset, picker), **after_picker},
               'pillow': pillow_version, 'freetype': features.version_module('freetype2'),
               'runtime': 'pending for this corpus, including combining placement, wrapping and small HUD legibility'}
    output.mkdir()
    write_rebind_outputs(outputs, {checkpoint_path: checkpoint, CONFIG: configuration_raw},
                         output / 'receipt.json', encode(receipt))
    assert all(path.read_bytes() == raw for path, raw in outputs.items())
    print(f'{len(characters)} codepoints across {len(faces)} faces and {len(roles)} roles')


if __name__ == '__main__':
    main()
