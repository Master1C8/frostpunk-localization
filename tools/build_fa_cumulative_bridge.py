#!/usr/bin/env python3
"""Build the tested Persian renderer on top of the delivered Romanian bridge."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from build_fa_corrected import ROOT, encode, sha
from build_ro_uppercase_bridge import BASE_BUILD_SCRIPT_SHA256, EXTRA_SOURCES
from frostpunk_assets import parse_lang


NATIVE = ROOT / 'native/locale-bridge'
CHECKPOINT = ROOT / 'localization/CHECKPOINT.json'
LIBRARY = 'VNFrostpunkLanguages.dylib'
RENDERER_EVIDENCE = {
    'path': 'localization/locales/fa/probe/renderer-static-20261124.json',
    'sha256': '758440578f0b32bdb84480ae958f08d3d78ce090992bbbc1a93e25010249282d',
}
MERGE_PATCH = {
    'path': 'localization/locales/fa/probe/persian-romanian-renderer.patch',
    'sha256': 'e8db019e8730c048d26e60ca178b6c6d8096e0576909781620936fae06c899fa',
}
MERGED_SOURCE_SHA256 = 'a2ef37eabceb110c35193e83cfa22ea5d6ca14f916d3b3bca25fa411b03f3a22'
STAR_BANNER_PATCH = {
    'path': 'localization/locales/fa/probe/persian-star-banners.patch',
    'sha256': '3991c24452d2c8d01b2acd32dd46073b07742e951a3b8865161a3d99515f9462',
}
STAR_BANNER_SOURCE_SHA256 = 'b46f74310867d7c001edbed9881badbb2fd755087a723c21b22352621ae9aac0'
HUD_NUMBERS_PATCH = {
    'path': 'localization/locales/fa/probe/persian-hud-numbers.patch',
    'sha256': '7c6f7887b89678971a495fc31aea0e0ed50d9816097bf0288ad59a8b03491e14',
}
FINAL_SOURCE_SHA256 = 'c3a3d146958aabbc9477c4eca3c666125b5f64dc5eb394d12c0570749f910ad8'
ARCH = ['-arch', 'x86_64', '-mmacosx-version-min=11.0']
ARABIC_CASES = [
    ('plain', 'plain-mixed', 'ar-plain-mixed-bidi-preflight-20261121/input.bin',
     '0f29d30c6411d0b1efd738b4779c7293ff925d26fc6657dab86398fc4d825590',
     '720750df384301b9b68c2ada9e21f27500f932a77d610aa34186b6eda6266e45'),
    ('color', 'color', 'ar-styled-color-span-20261121/accepted-color-all.bin',
     'c7cfadd4b0505e71e956836f3ea3e0a397067c3b08aa4e472fa0a1c1dd3f33d6',
     'ec9ed79f199e78d2e7177bdade8caaf5f8668699af6e908b9ad8a8524e9ceb83'),
]
HUD_NUMBERS_FIXTURE = br'''
    assert(preparePersianNumericLabel(u"-20\u00b0C",visual) && visual==u"-20\u00b0C");
    assert(preparePersianNumericLabel(u"+0\u00b0C",visual) && visual==u"+0\u00b0C");
    assert(preparePersianNumericLabel(u"100",visual) && visual==u"100");
    assert(preparePersianNumericLabel(u"\u2212\u0662\u0660\u00b0C",visual) &&
           visual==u"\u2212\u06f2\u06f0\u00b0C");
    assert(preparePersianNumericLabel(u"\u06f1\u06f0:\u06f0\u06f5",visual) &&
           visual==u"\u06f1\u06f0:\u06f0\u06f5");
    for (const std::u16string_view other : {u"F1",u"\u00b0C",u"|Point|20",u"20 Coal",
                                          u"\u06f2\u06f4\u0633",u"20\n30"})
        assert(!preparePersianNumericLabel(other,visual));
    puts("PASS: stock Persian HUD numbers use forward layout without rewriting ASCII values");
'''


def pin(ref):
    raw = (ROOT / ref['path']).read_bytes()
    assert sha(raw) == ref['sha256'], ref['path']
    return raw


def ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def renderer_section(source):
    start = source.index(b'struct ArabicIcu {')
    end = source.index(b'static void drawArabicVisualText', start)
    return source[start:end].strip()


def run_fixture(source, executable, *args):
    subprocess.run(['clang++', *ARCH, '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-function', str(source), '-o', str(executable)], check=True)
    return subprocess.check_output([str(executable), *map(str, args)], text=True).strip()


def make_banner_fixture(lang_ref):
    banners = [(row['ordinal'], row['value']) for row in parse_lang(pin(lang_ref))
               if '|Star|' in row['value']]
    assert [ordinal for ordinal, _ in banners] == list(range(22090, 22095))
    values = []
    for _, text in banners:
        assert text.startswith('|Star|') and text.endswith('|Star|') and text.count('|Star|') == 2
        values.append('u' + json.dumps(text, ensure_ascii=True))
    fixture = r'''
    constexpr std::u16string_view star=u"|Star|";
    for (const std::u16string_view banner : {BANNERS}) {
        std::u16string plain, styled;
        assert(!prepareColorArabic(banner,styled,true));
        assert(preparePlainMixedArabic(banner.substr(star.size(),banner.size()-2*star.size()),plain,true));
        assert(preparePersianStarBanner(banner,styled));
        assert(styled.substr(0,star.size())==star && styled.substr(styled.size()-star.size())==star);
        assert(styled.substr(star.size(),styled.size()-2*star.size())==plain);
        assert(!preparePersianStarBanner(banner.substr(0,banner.size()-star.size()),styled));
    }
    assert(!preparePersianStarBanner(u"|Star|New content available|Star|",visual));
    assert(!preparePersianStarBanner(u"|Star|\u0641\u0627\u0631\u0633\u06cc|Point||Star|",visual));
    puts("PASS: all five stock Persian star banners use the same visual text as plain shaping");
'''
    return fixture.replace('BANNERS', ', '.join(values)).encode(), [ordinal for ordinal, _ in banners]


def build(output):
    state = json.loads(CHECKPOINT.read_bytes())['locales']
    fa, ro = state['fa'], state['ro']
    package = json.loads(pin(ro['finalPackage']['build']))
    prototype_ref = package['uppercaseBridgePrototype']
    prototype = json.loads(pin(prototype_ref))['prototype']
    assert package['installedBridgeSha256'] == prototype['dylib']['sha256']
    install = json.loads(pin(ro['finalPackage']['installationReadBack']))
    assert install['readBack'] == 'passed'
    delivered = ROOT / install['app'] / 'Contents/Frameworks' / LIBRARY
    assert sha(delivered.read_bytes()) == package['installedBridgeSha256']
    delivered_build = json.loads(pin(prototype['build']))
    assert delivered_build['artifacts'][LIBRARY] == sha(pin(prototype['dylib']))
    delivered_source = ROOT / prototype['build']['path']
    sources = {name: pin({'path': delivered_source.parent / 'source' / name, 'sha256': digest})
               for name, digest in delivered_build['sourceSha256'].items()}
    assert set(EXTRA_SOURCES) <= sources.keys()
    patch = pin(MERGE_PATCH)

    persian = json.loads(pin(RENDERER_EVIDENCE))
    assert persian['model'] == {'provider': 'openai', 'name': 'gpt-6.2-sol', 'reasoning': 'medium'}
    persian_build = json.loads(pin(persian['candidate']))
    persian_source_path = ROOT / persian['candidate']['path']
    persian_sources = {name: pin({'path': persian_source_path.parent / 'source' / name, 'sha256': digest})
                       for name, digest in persian_build['sourceSha256'].items()}
    for name in persian_sources.keys() - {'locale_bridge.mm'}:
        assert sources[name] == persian_sources[name], name
    runtime = json.loads(pin(fa['probe']['wrapHudRuntime']))
    wrap = json.loads(pin(runtime['build']))
    installed_persian = ROOT / wrap['app'] / 'Contents/Frameworks' / LIBRARY
    assert sha(installed_persian.read_bytes()) == persian_build['artifacts'][LIBRARY]
    tool_source = pin(persian['persianFixtureTool'])
    build_script = pin({'path': NATIVE / 'build.py', 'sha256': BASE_BUILD_SCRIPT_SHA256})
    ending = b"'test_runtime_hook.c','hook_fixture.s']"
    assert build_script.count(ending) == 1
    extra = b''.join(b',' + repr(name).encode('ascii') for name in EXTRA_SOURCES)
    sources['build.py'] = build_script.replace(ending, ending[:-1] + extra + b']')

    recipe = output / 'recipe'
    recipe.mkdir(parents=True)
    for name, data in sources.items():
        with (recipe / name).open('xb') as file:
            file.write(data)
    subprocess.run(['/usr/bin/patch', '-p1', '-F', '0', '-i', str(ROOT / MERGE_PATCH['path'])],
                   cwd=recipe, check=True)
    merged = (recipe / 'locale_bridge.mm').read_bytes()
    assert sha(merged) == MERGED_SOURCE_SHA256 and sha(patch) == MERGE_PATCH['sha256']
    section = renderer_section(merged)
    assert section == renderer_section(persian_sources['locale_bridge.mm'])
    pin(STAR_BANNER_PATCH)
    subprocess.run(['/usr/bin/patch', '-p1', '-F', '0', '-i', str(ROOT / STAR_BANNER_PATCH['path'])],
                   cwd=recipe, check=True)
    assert sha((recipe / 'locale_bridge.mm').read_bytes()) == STAR_BANNER_SOURCE_SHA256
    pin(HUD_NUMBERS_PATCH)
    subprocess.run(['/usr/bin/patch', '-p1', '-F', '0', '-i', str(ROOT / HUD_NUMBERS_PATCH['path'])],
                   cwd=recipe, check=True)
    fixed = (recipe / 'locale_bridge.mm').read_bytes()
    assert sha(fixed) == FINAL_SOURCE_SHA256
    updated_section = renderer_section(fixed)

    destination = output / 'build'
    subprocess.run([sys.executable, '-B', str(recipe / 'build.py'), '--output', str(destination)], check=True)
    result = json.loads((destination / 'build.json').read_bytes())
    assert result['sourceSha256']['locale_bridge.mm'] == FINAL_SOURCE_SHA256
    for name, digest in delivered_build['sourceSha256'].items():
        if name != 'locale_bridge.mm':
            assert result['sourceSha256'][name] == digest
    assert result['test'].startswith('PASS:')
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(destination / LIBRARY)], check=True)

    # Compile the exact shaping code from the merged source in the detached tests.
    test = output / 'test-persian.cpp'
    start = tool_source.index(b'struct ArabicIcu {')
    end = tool_source.index(b'int main()', start)
    assert tool_source[start:end].strip() == section
    target = fa['editorial']['correctionApplication']['correctedLang']
    banner_fixture, banner_ids = make_banner_fixture(target)
    harness = tool_source[end:]
    before_report = b'    puts("PASS: Persian joining'
    assert harness.count(before_report) == 1
    harness = harness.replace(before_report, banner_fixture + HUD_NUMBERS_FIXTURE + before_report)
    test.write_bytes(tool_source[:start] + updated_section + b'\n\n' + harness)
    tests = {'persian': run_fixture(test, output / 'test-persian')}
    test_ro = destination / 'source/test_romanian_uppercase.cpp'
    tests['romanian'] = run_fixture(test_ro, output / 'test-romanian')
    arabic = []
    for mode, name, input_name, input_hash, source_hash in ARABIC_CASES:
        fixture_path = ROOT / f'dist/fa-renderer-recipe-20261124/regress-test-{name}.cpp'
        fixture = pin({'path': fixture_path, 'sha256': source_hash})
        start = fixture.index(b'struct ArabicIcu {')
        end = fixture.index(b'int main(', start)
        assert fixture[start:end].strip() == section
        test = output / f'test-arabic-{mode}.cpp'
        test.write_bytes(fixture[:start] + updated_section + b'\n\n' + fixture[end:])
        fixture_input = ROOT / 'dist' / input_name
        input_ref = {'path': str(fixture_input.relative_to(ROOT)), 'sha256': input_hash}
        pin(input_ref)
        actual = output / f'arabic-{mode}.out'
        tests['arabic-' + mode] = run_fixture(test, output / f'test-arabic-{mode}', fixture_input, actual)
        expected, = (r for r in persian['arabicRegressions'] if r['path'] == mode)
        assert actual.read_bytes() == pin(expected['baseline'])
        arabic.append({'mode': mode, 'fields': expected['fields'], 'input': input_ref,
                       'result': ref(actual), 'expected': expected['baseline']})
    report = {
        'siteLocale': 'fa', 'sourcePatch': MERGE_PATCH, 'mergedSourceSha256': MERGED_SOURCE_SHA256,
        'starBannerPatch': STAR_BANNER_PATCH, 'hudNumbersPatch': HUD_NUMBERS_PATCH,
        'finalSourceSha256': FINAL_SOURCE_SHA256,
        'stockStarBannerCoverage': {'target': target, 'ids': banner_ids},
        'deliveredRomanianPackage': ro['finalPackage']['package'], 'romanianBridge': prototype_ref,
        'testedPersianBridge': RENDERER_EVIDENCE, 'testedPersianRuntime': fa['probe']['wrapHudRuntime'],
        'build': ref(destination / 'build.json'), 'bridge': ref(destination / LIBRARY),
        'tests': tests, 'arabicRegressions': arabic,
        'boundary': 'Detached tests and static bridge signature passed. The combined bridge has not been launched.',
    }
    (output / 'manifest.json').write_bytes(encode(report))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use the bridge builder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output directory under dist/.')
    build(output)
