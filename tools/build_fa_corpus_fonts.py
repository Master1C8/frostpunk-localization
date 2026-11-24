#!/usr/bin/env python3
"""Extend the tested Persian font atlases to cover the corrected corpus."""
import argparse
import json
from pathlib import Path
import struct
import unicodedata

from PIL import ImageFont, __version__ as pillow_version, features

from build_ar_probe import PICKER, replace_picker_ink
from build_fa_cumulative_bridge import CHECKPOINT, ROOT, encode, pin, ref, sha
from build_th_bitmap_probe import EM, build_bitmap
from build_th_corpus_font import ASCII, SUPPLEMENTARY
from build_vi_probe import glyphs, verify_bitmap
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_custom_locales import project_font_rules
from verify_id_corpus_fonts import GLYPH, bitmap, codes, measure


LOCALE = ROOT / 'localization/locales/fa'
PICKER_PREFIX = 'UI/Menu/Settings/LanguageNames/'


def archive_values(resources, archive, names):
    records = {r['name']: r for r in archive_records(resources, archive)}
    with (resources / (archive + '.dat')).open('rb') as stream:
        return {name: read_payload(stream, records[name]) for name in names}


def pages(raw, heights):
    start = 12 + 4 * len(heights)
    stop = start + 4096 * 4 * sum(heights)
    return memoryview(raw)[start:stop]


def extend_atlas(raw, extra):
    heights, existing, metrics = bitmap(raw)
    extra_heights, new, extra_metrics = bitmap(extra)
    assert len(heights) + len(extra_heights) < 255 and extra_metrics == metrics
    assert new.keys().isdisjoint(existing)
    assert all(g[8] < len(extra_heights) for g in new.values())
    glyphs = {**existing, **{cp: (*g[:8], g[8] + len(heights), g[9]) for cp, g in new.items()}}
    all_heights = (*heights, *extra_heights)
    result = b''.join((
        raw[:8], struct.pack(f'<{len(all_heights) + 1}I', len(all_heights), *all_heights),
        pages(raw, heights), pages(extra, extra_heights), struct.pack('<I', len(glyphs)),
        b''.join(GLYPH.pack(*glyphs[cp]) for cp in sorted(glyphs)), raw[-12:],
    ))
    reread_heights, actual, reread_metrics = bitmap(result)
    assert (reread_heights, actual, reread_metrics) == (all_heights, glyphs, metrics)
    assert all(actual[cp] == info for cp, info in existing.items())
    assert pages(result, reread_heights)[:len(pages(raw, heights))] == pages(raw, heights)
    return result


def picker_asset(base, picker_receipt, primary, identity):
    stock, = archive_values(base, 'common', [PICKER]).values()
    assert sha(stock) == picker_receipt['beforeSha256']
    english, = archive_values(base, 'localizations', ['english.lang']).values()
    labels = [r['value'] for r in parse_lang(english) if r['key'].startswith(PICKER_PREFIX)]
    control = picker_receipt['physicalFallbackCandidate']
    assert unicodedata.normalize('NFKC', control[5:])[::-1] == identity['nativeName'][:-5]
    repairs = {int(code[2:], 16) for code in picker_receipt['changedGlyphs']}
    assert repairs <= set(map(ord, control)) and repairs.isdisjoint(map(ord, ''.join(labels)))
    picker = replace_picker_ink(stock, str(primary), repairs)
    assert sha(picker) == picker_receipt['candidateSha256']
    old_heights, original, _ = bitmap(stock)
    new_heights, actual, _ = bitmap(picker)
    assert original.keys() == actual.keys()
    assert {code for code in original if original[code] != actual[code]} == repairs
    assert pages(picker, new_heights)[:len(pages(stock, old_heights))] == pages(stock, old_heights)
    coverage = measure(picker, {'logicalAutonym': set(identity['nativeName']), 'fallbackAutonym': set(control)})
    assert all(not r['missing'] for r in coverage['coverage'].values())
    return picker, control, coverage, len(labels)


def build(output):
    states = json.loads(CHECKPOINT.read_bytes())['locales']
    fa, ro, ar = (states[locale] for locale in ('fa', 'ro', 'ar'))
    target_ref = fa['editorial']['correctionApplication']['correctedLang']
    native_ref = fa['editorial']['correctionApplication']['nativeText']
    rows = parse_lang(pin(target_ref))
    native = json.loads(pin(json.loads(pin(native_ref))['authored']))
    assert len(rows) == 23475 and len(native['edits']) == 4
    evidence = json.loads(pin(fa['probe']['narrowGraphicsGlyphs']))
    probe = json.loads(pin(evidence['installedProbe']))
    identity = probe['identity']
    assert all(identity[k] == v for k, v in fa['runtimeIdentity'].items())
    probe_resources = ROOT / probe['app'] / 'Contents/Resources'
    base_ref = ro['finalPackage']['installationReadBack']
    base = ROOT / json.loads(pin(base_ref))['app'] / 'Contents/Resources'
    assets = archive_values(probe_resources, 'common', evidence['atlasHashes'])
    assert {name: sha(raw) for name, raw in assets.items()} == evidence['atlasHashes']

    probe_evidence = json.loads(pin(fa['probe']['staticEvidence']))
    static_ref, = (r for r in probe_evidence['artifacts'] if r['path'].endswith('/fa-static-probe-20261124.json'))
    static = json.loads(pin(static_ref))
    primary = ROOT / static['fontSource']['path']
    pin(static['fontSource'])
    font_license = ar['probe']['fontLicense']
    pin(font_license)
    standard = ROOT / SUPPLEMENTARY
    extra_refs = []
    supplemental = {}
    for entry in json.loads(standard.read_bytes())['sources']:
        if entry['family'] == 'NotoSansArabic':
            continue
        assert entry['licenseSpdx'] == 'OFL-1.1'
        pin(entry['subset'])
        pin(entry['license'])
        path = ROOT / entry['subset']['path']
        letters = {chr(int(code[2:], 16)) for code in entry['codepoints']}
        assert glyphs(path, letters) == letters and supplemental.keys().isdisjoint(letters)
        supplemental.update(dict.fromkeys(letters, path))
        extra_refs.append({'font': entry['subset'], 'license': entry['license']})

    usage = set().union(*(set(r['value']) for r in rows), *(set(r['target']) for r in native['edits']),
                        set(identity['nativeName']))
    controls = {c for c in usage if unicodedata.category(c)[0] == 'C'}
    assert controls == {'\n', '\u200c'}
    logical = usage - controls
    digit_range = set('۰۱۲۳۴۵۶۷۸۹')
    forms = glyphs(primary, {chr(i) for i in range(0xFB50, 0xFEFF)
                             if unicodedata.decomposition(chr(i)).startswith(('<isolated>', '<final>', '<initial>', '<medial>'))})
    required = logical | digit_range | set(ASCII) | {'\u00a0'} | forms
    data = {}
    for name, raw in assets.items():
        _, original, metrics = bitmap(raw)
        assert not {0x200c, 0x0a}.intersection(original)
        needed = required - set(map(chr, original))
        own = glyphs(primary, needed)
        missing = needed - own
        assert missing <= supplemental.keys(), codes(missing - supplemental.keys())
        face = ImageFont.truetype(str(primary), EM, layout_engine=ImageFont.Layout.BASIC)
        weight = 400 if 'regular' in name else 700
        face.set_variation_by_axes([weight, 100])
        supplemental_faces = {path: ImageFont.truetype(str(path), EM, layout_engine=ImageFont.Layout.BASIC)
                              for path in {supplemental[c] for c in missing}}
        extra = build_bitmap(face, needed, {c: supplemental_faces[supplemental[c]] for c in missing})
        verify_bitmap(extra, needed)
        result = extend_atlas(raw, extra)
        coverage = measure(result, {'logicalCorpus': logical, 'presentationForms': forms,
                                    'asciiUi': set(ASCII), 'persianDigits': digit_range})
        assert all(not g['missing'] for g in coverage['coverage'].values())
        data[name] = (result, dict(coverage, probeGlyphsPreserved=len(original), added=codes(needed),
                                  supplement=codes(missing), fontTail=metrics))

    picker_ref, = (r for r in probe_evidence['artifacts'] if r['path'].endswith('/fa-picker-ink-probe-20261124.json'))
    picker = json.loads(pin(picker_ref))
    picker_project = json.loads(pin(picker['projectReceipt']))
    project_ref = picker_project['sourceProject']
    project = pin(project_ref)
    picker['physicalFallbackCandidate'] = picker_project['physicalFallbackCandidate']
    picker_bytes, fallback, coverage, prior_labels = picker_asset(base, picker, primary, identity)
    roles = identity['fontFaceOverrides']
    source_roles = {role: suffix[-32:].hex() for (language, role, _), suffix in project_font_rules(project)
                    if language == identity['fontReferenceLanguage']}
    assert source_roles.keys() == roles.keys()
    assert {f'fonts/{name.lower()}.binfont' for name in roles.values()} == data.keys()
    output.mkdir()
    entries = {}
    for name, (raw, proof) in data.items():
        path = output / Path(name).name
        path.write_bytes(raw)
        entries[name] = {'asset': ref(path), **proof}
    path = output / Path(PICKER).name
    path.write_bytes(picker_bytes)
    receipt = {
        'siteLocale': 'fa', 'target': target_ref, 'native': native_ref, 'runtimeIdentity': identity,
        'sourceProject': project_ref, 'sourceInstall': base_ref, 'fontSource': static['fontSource'],
        'fontLicense': font_license, 'supplementary': extra_refs, 'supplementarySources': ref(standard),
        'probe': fa['probe']['narrowGraphicsGlyphs'], 'sourceUnits': len(rows) + len(native['edits']),
        'roles': [{'role': role, 'face': name, 'metricsHex': source_roles[role]} for role, name in roles.items()],
        'assets': entries, 'picker': {'asset': ref(path), 'archivePath': PICKER, 'originalSha256': picker['beforeSha256'],
                                     'fallbackAutonym': fallback, 'priorStoredLabelsExact': prior_labels,
                                     'replacementCodepoints': picker['changedGlyphs'], **coverage},
        'controls': codes(controls), 'logicalCodepoints': codes(logical),
        'dependencies': {'pillow': pillow_version, 'freetype': features.version_module('freetype2')},
        'boundary': 'Static coverage and original probe glyph preservation passed. Final in-game font use remains unverified.',
    }
    path = output / 'receipt.json'
    path.write_bytes(encode(receipt))
    print(json.dumps({'receipt': ref(path), 'roles': roles, 'units': receipt['sourceUnits'],
                      'priorStoredLabelsExact': prior_labels, 'logicalCodepoints': len(logical),
                      'added': {name: len(entry['added']) for name, entry in entries.items()}}, indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use the font builder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist/.')
    build(output)
