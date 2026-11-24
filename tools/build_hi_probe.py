#!/usr/bin/env python3
"""Build a detached Hindi archive fixture and compare reference shaping controls."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import re
import subprocess

from build_zh_tw_probe import adapt_archive
from frostpunk_assets import archive_records, build_lang, file_digest, parse_lang, read_payload
from frostpunk_custom_locales import check_locale
from frostpunk_language_pack import parse_pack
from validate_source import validate_target


ROOT = Path(__file__).resolve().parents[1]
ENGLISH = 'localization/assets/localizations/english.lang'
BASE = 'dist/nl-release-20261124/installation-test/receipt.json'
FONT = Path('/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttc')
LATIN_FONT = Path('/System/Library/Fonts/Supplemental/Arial.ttf')
LOCALE = {
    'name': 'HindiVN', 'nativeName': 'हिन्दी (VN)', 'isoCode': 'hi',
    'guidHex': 'a358cf31e7f64fc69f0ebba9336d90bc', 'filename': 'hindi-vn.lngp',
}
FEATURES = {
    'preBaseI': 'कि', 'conjunct': 'क्ष', 'visibleHalant': 'क्',
    'reph': 'र्क', 'rakar': 'क्र', 'nukta': 'क़', 'aboveBase': 'पँ',
    'belowBase': 'कु', 'mixed': 'हिन्दी (VN) FP-161 −40°C 24 घं.',
}
SAMPLES = {
    7080: 'कि क्ष त्र ज्ञ र्क क्र क़ पँ कु क्।\n\nहिन्दी (VN) FP-161 −40°C 24 घं.\n\nकि क्ष र्क क्र क़ पँ कु।',
    22133: LOCALE['nativeName'],
    22254: 'कि क्ष र्क क्र क़ पँ कु 1920×1080',
    22539: '{Count}/{TotalCount} कर्मी',
    22640: 'दिन {Value}',
    23031: '%1/%2 कर्मी',
}


def shape(value, fallback=False):
    command = ['hb-shape', '--output-format=json', '--no-glyph-names', '--show-extents',
               '--direction=ltr', '--face-index=0', '--font-size=1024']
    if fallback:
        command.append('--shapers=fallback')
    glyphs = []
    for span in re.finditer(r'[\u0900-\u097f]+|[^\u0900-\u097f]+', value):
        font = FONT if '\u0900' <= span[0][0] <= '\u097f' else LATIN_FONT
        run = json.loads(subprocess.check_output([*command, str(font), span[0]]))
        for glyph in run:
            glyph['cl'] += span.start()
        glyphs.extend(run)
    assert glyphs and all(glyph['g'] for glyph in glyphs), value
    return glyphs


def break_offsets(text, kind):
    icu = ct.CDLL('/usr/lib/libicucore.A.dylib')
    icu.ubrk_open.argtypes = [ct.c_int, ct.c_char_p, ct.c_void_p, ct.c_int, ct.POINTER(ct.c_int)]
    icu.ubrk_open.restype = ct.c_void_p
    for fn in (icu.ubrk_first, icu.ubrk_next, icu.ubrk_close):
        fn.argtypes = [ct.c_void_p]
    icu.ubrk_close.restype = None
    raw = text.encode('utf-16-le')
    status = ct.c_int()
    iterator = icu.ubrk_open(kind, b'hi', raw, len(raw) // 2, ct.byref(status))
    if not iterator or status.value > 0:
        raise ValueError(f'Unable to open ICU break iterator: {status.value}')
    try:
        return [icu.ubrk_first(iterator), *iter(lambda: icu.ubrk_next(iterator), -1)]
    finally:
        icu.ubrk_close(iterator)


def measure(value, em, width, height):
    glyphs = shape(value)
    x = 0
    left = right = top = bottom = 0
    for g in glyphs:
        if g['w'] and g['h']:
            start = x + g['dx'] + g['xb']
            peak = g['dy'] + g['yb']
            left, right = min(left, start), max(right, start + g['w'])
            top, bottom = max(top, peak), min(bottom, peak + g['h'])
        x += g['ax']
    scale = em / 1024
    ink_width = (right - left) * scale
    ink_height = (top - bottom) * scale
    return {'text': value, 'emPx': em, 'boxPx': [width, height],
            'advancePx': round(x * scale, 3), 'inkPx': [round(ink_width, 3), round(ink_height, 3)],
            'aboveBaselinePx': round(top * scale, 3), 'belowBaselinePx': round(-bottom * scale, 3),
            'fitsBoxDimensions': max(ink_width, x * scale) <= width and ink_height <= height}


def reference_controls():
    runs = {name: {'logical': value, 'shaped': shape(value), 'glyphOnly': shape(value, True)}
            for name, value in FEATURES.items()}
    for name in ('preBaseI', 'conjunct', 'reph', 'rakar', 'nukta', 'aboveBase', 'belowBase'):
        assert runs[name]['shaped'] != runs[name]['glyphOnly'], name
    prebase = runs['preBaseI']['shaped']
    assert len(prebase) == 2 and prebase[0]['g'] != shape('क')[0]['g']
    assert prebase[1]['g'] == shape('क')[0]['g'] and prebase[0]['cl'] == prebase[1]['cl'] == 0
    assert len(runs['conjunct']['shaped']) < len(runs['conjunct']['glyphOnly'])
    assert len(runs['visibleHalant']['shaped']) == 2
    for name in ('aboveBase', 'belowBase'):
        assert any(g['ax'] == 0 and (g['dx'] or g['dy']) for g in runs[name]['shaped'])
    mixed = runs['mixed']
    clusters = [g['cl'] for g in mixed['shaped']]
    assert clusters == sorted(clusters)
    assert all(mixed['logical'].index(part) in clusters for part in ('(VN)', 'FP-161', '−40°C', '24', 'घं.'))
    wrap = 'कि क्ष र्क क्र क़ पँ कु FP-161 24\u00a0घं.\nहिन्दी (VN)'
    graphemes, lines = break_offsets(wrap, 0), break_offsets(wrap, 2)
    assert set(lines) <= set(graphemes)
    nbsp = wrap.index('\u00a0')
    assert nbsp not in lines and nbsp + 1 not in lines
    assert wrap.index('\n') + 1 in lines
    assert 1 not in graphemes and 4 not in graphemes and 5 not in graphemes
    boxes = {
        'picker': measure(LOCALE['nativeName'], 18, 85, 23),
        'narrowMenu': measure('कि क्ष र्क क्र क़ पँ कु 1920×1080', 16, 150, 21),
        'smallHud': measure('24/120 कर्मी', 12, 80, 16),
        'smallHudStress': measure('99999/99999 कर्मी', 12, 56, 12),
        'subtitle': measure('कि क्ष र्क क्र क़ पँ कु FP-161 24 घं.', 18, 240, 24),
    }
    assert boxes['smallHud']['fitsBoxDimensions'] and not boxes['smallHudStress']['fitsBoxDimensions']
    return {'harfbuzz': subprocess.check_output(['hb-shape', '--version'], text=True).splitlines()[0],
            'fonts': [{'path': str(font), 'sha256': file_digest(font), 'faceIndex': 0, 'face': name}
                      for font, name in ((FONT, 'Devanagari Sangam MN Regular'), (LATIN_FONT, 'Arial Regular'))],
            'fontBoundary': 'Local reference only. Latin and Devanagari runs are explicitly itemized.',
            'runs': runs, 'icuBreaks': {'text': wrap, 'graphemeUtf16': graphemes, 'lineUtf16': lines},
            'diagnosticBoxes': boxes, 'boxBoundary': 'Synthetic dimensions, no game baseline or clipping geometry.'}


def fixture():
    source = (ROOT / ENGLISH).read_bytes()
    rows = parse_lang(source)
    assert len(rows) == 23475 and build_lang(rows) == source
    assert file_digest(ROOT / ENGLISH) == 'de699eadec1bae4a6e538be511cc0569946c6ed29383ddbdcf6115e6095bacd2'
    target = [dict(row) for row in rows]
    changes = dict(SAMPLES)
    subtitle = rows[22048]
    assert subtitle['key'] == 'UI/IntroSubtitles/Main'
    cue = 'We roam the still, cold world. No horizon in sight.'
    assert subtitle['value'].count(cue) == 1
    changes[22048] = subtitle['value'].replace(cue, 'कि क्ष र्क क्र क़ पँ कु FP-161 24 घं.', 1)
    for index, value in changes.items():
        assert rows[index]['value'].count('\n') == value.count('\n'), index
        target[index]['value'] = value
    compiled = build_lang(target)
    decoded = parse_lang(compiled)
    assert build_lang(decoded) == compiled and validate_target(rows, decoded)
    assert {a['ordinal'] for a, b in zip(rows, decoded) if a['value'] != b['value']} == changes.keys()

    receipt = json.loads((ROOT / BASE).read_bytes())
    assert receipt['readBack'] == 'passed'
    assert file_digest(ROOT / receipt['package']['path']) == receipt['package']['sha256']
    resources = ROOT / receipt['app'] / 'Contents/Resources'
    descriptor = resources / 'VNLocalizations/locales.json'
    languages = json.loads(descriptor.read_bytes())['languages']
    files = archive_records(resources, 'localizations')
    with (resources / 'localizations.dat').open('rb') as stream:
        fallback = parse_lang(read_payload(stream, next(row for row in files if row['name'] == 'english.lang')))
        packs = {}
        for row in files:
            if row['name'].endswith('.lngp'):
                pack = parse_pack(read_payload(stream, row))
                packs[pack['name']] = (pack['guid'], row['name'])
    previous = []
    for row in fallback[len(rows):]:
        name = row['key'].removeprefix('UI/Menu/Settings/LanguageNames/')
        guid, filename = packs[name]
        assert guid == languages[name]['guidHex']
        previous.append(dict(name=name, guidHex=guid, filename=filename, nativeName=row['value']))
    assert set(packs) == set(languages) == {locale['name'] for locale in previous}
    assert len(previous) == len(packs)
    return source, rows, compiled, changes, resources, descriptor, previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output.resolve()
    dist = ROOT / 'dist'
    if not __debug__ or not output.is_relative_to(dist) or output == dist or output.exists():
        raise ValueError('Use assertions and a fresh project dist directory')
    reference = reference_controls()
    source, rows, compiled, changes, resources, descriptor, previous = fixture()
    checkpoint = json.loads((ROOT / 'localization/CHECKPOINT.json').read_bytes())
    pending = [row['runtimeIdentity'] for row in checkpoint['locales'].values() if 'runtimeIdentity' in row]
    seen = previous + pending
    check_locale(LOCALE)
    for locale in seen:
        for field in ('name', 'nativeName', 'filename', 'guidHex'):
            assert str(locale.get(field, '')).casefold() != LOCALE[field].casefold(), (field, locale)
        assert str(locale.get('rawGuid', '')).lower() != LOCALE['guidHex']
    archive, pack_sha, preserved = adapt_archive(resources, source, compiled, previous, LOCALE)
    inventory = ROOT / 'localization/discovery/fonts.json'
    stock = json.loads(inventory.read_bytes())['fonts']
    assert len(stock) == 20
    coverage = {font['font']: font['sampleCoverage']['devanagari'] for font in stock}
    missing = coverage[next(iter(coverage))]['missing']
    assert missing and all(row['missing'] == missing and row['tested'] == len(missing)
                           for row in coverage.values())
    refs = (ROOT / ENGLISH, ROOT / BASE, descriptor, inventory,
            ROOT / 'localization/source/special-scenes.json', ROOT / 'localization/source/native-text-inventory.json',
            ROOT / 'native/locale-bridge/locale_bridge.mm',
            ROOT / 'tools/build_hi_probe.py')
    report = {
        'status': 'Static probe passed. Stock font route insufficient. Adapted in-game rendering unverified.',
        'scope': {'siteLocale': 'hi', 'platform': 'GOG macOS x86_64', 'version': '1.6.1',
                  'langRecords': len(rows), 'confirmedNativeDisplayUnits': 4, 'translatedUnits': 0},
        'model': {'provider': 'openai', 'name': 'gpt-6.2-sol', 'reasoning': 'medium'},
        'inputs': {str(path.relative_to(ROOT)): file_digest(path) for path in refs},
        'probeIdentity': LOCALE,
        'checks': {'sourceLangByteExact': True, 'protectedSyntaxAndCueTimings': True,
                   'englishFallbackOldRecordsPreserved': len(rows) + len(previous),
                   'preservedExistingPayloads': preserved,
                   'preservedPreviousVNCount': len(previous), 'packSha256': pack_sha},
        'changedFixtures': [{'id': f'english.lang:{i}', 'key': rows[i]['key']} for i in sorted(changes)],
        'reference': reference,
        'stockFontCoverage': {'testedFonts': list(coverage), 'missingInEveryFont': missing},
        'rendererBoundary': 'The stock bitmap inventory is keyed by codepoint. The checked-in locale bridge '
                            'handles locale identity and native string replacement, with no Devanagari shaper. '
                            'The existing detached Arabic layout route is scoped to ArabicVN.',
        'feasibility': {
            'picker': 'Logical autonym verified in archive. Picker font and rendered shaping unverified.',
            'menu': 'Logical menu fixtures and reference shaping checked. Narrow in-game geometry unverified.',
            'hud': 'Dynamic tokens preserved. Reference stress box overflows. Game formatter, wrapping and clipping unverified.',
            'subtitles': 'One synthetic cue body and all source timings verified. In-game shaping and advance unverified.',
            'nativeLabels': 'Source inventory pinned. Native label shaping and visibility unverified.',
            'massTranslation': 'blocked on in-game renderer feasibility',
            'runtime': 'not-run', 'visual': 'not-run',
        },
    }
    output.mkdir()
    for filename, payload in archive.items():
        (output / filename).write_bytes(payload)
    report['archive'] = {name: file_digest(output / name) for name in sorted(archive)}
    receipt = output / 'receipt.json'
    receipt.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(receipt)


if __name__ == '__main__':
    main()
