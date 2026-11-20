#!/usr/bin/env python3
"""Build a synthetic zh-TW probe in a new isolated app. Never launches it."""
import argparse
from hashlib import sha256
import io
import math
from pathlib import Path
import struct
import subprocess
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_archive_overlay import append_overrides, engine_gzip, records_from_bytes
from frostpunk_assets import RECORD, archive_records, build_lang, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale, custom_project_config, project_font_rules
from frostpunk_language_pack import add_pack_to_localizations, build_pack, parse_pack
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from validate_source import validate_target

CONFIG = ROOT / 'localization/locales/zh-TW/config.json'
RESOURCE_DIR = 'Contents/Resources'
DESCRIPTOR = RESOURCE_DIR + '/VNLocalizations/locales.json'
ARCHIVE = 'localizations'
VARIANTS = '台臺裏裡為爲峯峰着著啓啟綫線'
PUNCTUATION = '「」『』，。！？；：、（）《》……—・％−°–－｜／'
MIXED = 'ABC xyz 0123456789 /:+-%.()'
SAMPLES = {
    7080: ('Generated/DilemmasConfig/Dilemmas/Main Scenario + GAME ENDING EVENTS/Entries/Intro/Description',
           'FP-ZH：臺灣繁體字形：台／臺、裏／裡、為／爲、峯／峰、着／著、啓／啟、綫／線。'
           '「鋼鐵與醫療」『氣溫與資源』，蒸汽、產業、學習；難度！可以嗎？\n\n'
           '《測試》：Alpha-9（DLC 2）12/34、−40°C、50％……—邊界・換行。\n\n'
           'FP-ZH END'),
    22133: ('UI/Menu/MainPanel/Credits', '字形測試 (VN)'),
    22254: ('UI/Menu/Settings/Resolution', '顯示測試'),
    22539: ('UI/OtherPanels/Population/SpecialistCountTooltip', '工程測試：{Count}／{TotalCount}'),
    22546: ('UI/OtherPanels/Population/WorkerCountTooltip', '工人測試：{Count}／{TotalCount}'),
    22640: ('UI/OtherPanels/Time/DayNumber', '第 {Value} 日（VN）'),
}


def pinned(ref):
    path = ROOT / ref['path']
    raw = path.read_bytes()
    if sha(raw) != ref['sha256']:
        raise ValueError(f'Pinned input differs: {path}')
    return raw


def synthetic_lang(english):
    rows = parse_lang(english)
    assert len(rows) == 23475 and build_lang(rows) == english
    target = [dict(row) for row in rows]
    for ordinal, (key, value) in SAMPLES.items():
        assert rows[ordinal]['key'] == key
        target[ordinal]['value'] = value
    compiled = build_lang(target)
    decoded = parse_lang(compiled)
    validate_target(rows, decoded)
    assert build_lang(decoded) == compiled
    assert {a['ordinal'] for a,b in zip(rows, decoded) if a['value'] != b['value']} == SAMPLES.keys()
    return compiled


def adapt_archive(resources, english, compiled, previous, locale, *, fallback_autonym=None):
    files = {f'{ARCHIVE}.{ext}': (resources/f'{ARCHIVE}.{ext}').read_bytes()
             for ext in ('dat','idx','str')}
    before = {row['name']:row for row in records_from_bytes(files, ARCHIVE)}
    assert len(before) == 20 + len(previous)
    assert {name for name in before if name.endswith('.lngp')} == {x['filename'] for x in previous}
    with io.BytesIO(files['localizations.dat']) as old:
        fallback = read_payload(old, before['english.lang'])
        assert fallback == add_autonyms(english, previous)
        for existing in previous:
            pack = parse_pack(read_payload(old, before[existing['filename']]))
            assert (pack['name'],pack['guid']) == (existing['name'],existing['guidHex'])
    fallback_locale = locale if fallback_autonym is None else dict(locale, nativeName=fallback_autonym)
    new_fallback = add_autonyms(fallback, [fallback_locale])
    archive = append_overrides(files, ARCHIVE, {'english.lang':new_fallback})
    embedded = add_autonyms(compiled, previous+[locale])
    raw = build_pack(embedded, guid=check_locale(locale), name=locale['name'], native_name=locale['nativeName'])
    archive = add_pack_to_localizations(archive, raw, filename=locale['filename'])
    assert archive['localizations.dat'].startswith(files['localizations.dat'])
    after = {row['name']:row for row in records_from_bytes(archive, ARCHIVE)}
    assert after.keys() == before.keys() | {locale['filename']}
    preserved = {}
    with io.BytesIO(files['localizations.dat']) as old, io.BytesIO(archive['localizations.dat']) as new:
        for name, row in before.items():
            if name == 'english.lang':
                assert read_payload(new, after[name]) == new_fallback
                continue
            assert all(after[name][key]==value for key,value in row.items() if key!='ordinal')
            payload = read_payload(new, after[name])
            assert payload == read_payload(old, row)
            preserved[name] = sha(payload)
        parsed = parse_pack(read_payload(new, after[locale['filename']]))
        assert (parsed['name'],parsed['guid'],parsed['nativeName'],parsed['lang']) == (
            locale['name'],locale['guidHex'],locale['nativeName'],embedded)
    return archive, sha(raw), preserved


def font_coverage(resources, common, known_fonts, groups, selected):
    report = {}
    with (resources/'common.dat').open('rb') as stream:
        for record in common:
            name = record['name']
            if name not in known_fonts:
                continue
            info = known_fonts[name]
            raw = read_payload(stream, record)
            assert sha(raw) == info['sha256']
            pos = info['glyphRecordOffset']
            glyphs = {row[7]:row for row in struct.iter_unpack('<7fHBB', raw[pos:-12])}
            assert len(glyphs) == info['uniqueCodepointRecords']
            pages = info['pageHeights']
            drawable = {code for code,row in glyphs.items()
                        if row[8] < min(255,len(pages)) and row[1]>row[0] and row[3]>row[2]}
            assert len(drawable) == info['drawableCodepoints']
            space = glyphs[0x20][4]
            assert math.isfinite(space) and space > 0
            report[name] = {
                'sha256':info['sha256'], 'drawableCodepoints':len(drawable), 'spaceMetric':space,
                'groups':{key:{'tested':len(chars), 'missing':[c for c in chars if ord(c) not in drawable]}
                          for key,chars in groups.items()},
            }
    assert report.keys() == known_fonts.keys()
    for name in selected:
        missing = report[name]['groups']['syntheticText']['missing']
        assert not missing, (name, missing)
    return report


def main():
    if not __debug__:
        raise RuntimeError('Probe requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-app', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    base, output = args.base_app.resolve(), args.output.resolve()
    dist = ROOT/'dist'
    if not base.is_relative_to(dist) or base.name != 'Frostpunk.app' or not base.is_dir():
        raise ValueError('Use the project-owned, verified es-419 package fixture')
    if output == dist or not output.is_relative_to(dist) or output.exists() or base in output.parents:
        raise ValueError('Select a new independent project dist directory')
    config = load(CONFIG.read_bytes())
    assert config['siteLocale'] == 'zh-TW'
    probe = config['probe']
    previous, locale = probe['previousLocales'], config['runtimeIdentity']
    assert len({check_locale(x) for x in previous+[locale]}) == 3
    english, source_config = (pinned(ref) for ref in config['source']['inputs']
                              if ref['path'].endswith(('english.lang','project.configbin')))
    pinned(config['glossary']['source'])
    target = load(Path(config['glossary']['canonicalTranslationsPath']).read_bytes())['zh-TW']
    assert len(target) == 328 and sha(encode(target)) == config['glossary']['layerSha256']
    with ZipFile(io.BytesIO(pinned(probe['basePackage']))) as package:
        baseline = load(package.read('manifest.json'))
    assert baseline['runtimeName'] == previous[-1]['name'] and baseline['builtInSlotsReplaced'] == 0
    require_closed(base)
    assert state(base, baseline) == 'installed'
    verify_signature(base)
    resources = base/RESOURCE_DIR

    compiled = synthetic_lang(english)
    archive, pack_sha, preserved = adapt_archive(resources, english, compiled, previous, locale)
    common = archive_records(resources, 'common')
    project, = [row for row in common if row['name']=='project.configbin']
    with (resources/'common.dat').open('rb') as stream:
        assert read_payload(stream, project) == custom_project_config(source_config, previous)
    candidate = custom_project_config(source_config, previous+[locale])
    # Change only the existing config record's lengths and DAT offset.
    tail = engine_gzip(candidate) if project['compressionFlag'] else candidate
    index = bytearray((resources/'common.idx').read_bytes())
    common_size = (resources/'common.dat').stat().st_size
    struct.pack_into('<QQQ', index, 11+project['ordinal']*RECORD.size+4, len(tail), len(candidate), common_size)
    descriptor = load((base/DESCRIPTOR).read_bytes())
    assert list(descriptor['languages']) == [x['name'] for x in previous]
    old_descriptors = dict(descriptor['languages'])
    descriptor['languages'][locale['name']] = {
        key:locale[key] for key in ('guidHex','referenceLanguage','isoCode')
    }
    assert all(descriptor['languages'][name]==value for name,value in old_descriptors.items())

    matrix = load(pinned(probe['matrix']))
    early, = [row for row in matrix['locales'] if row['locale']=='zh-TW']
    known = {row['font']:row for row in load(pinned(probe['fontInventory']))['fonts']}
    mappings = [{'role': role, 'face': face, 'resource': 'fonts/'+face.lower()+'.binfont',
                 'ruleSuffixHex':suffix.hex()}
                for (language,role,face),suffix in project_font_rules(source_config)
                if language == locale['fontReferenceLanguage']]
    assert len(mappings) == 4
    group_text = {
        'matrixHan':early['sample'], 'traditionalVariants':VARIANTS, 'punctuation':PUNCTUATION,
        'mixedLatinDigits':MIXED, 'picker':locale['nativeName'],
        'glossaryTerms':''.join(row['term'] for row in target.values()),
        'syntheticText':''.join(value for _,value in SAMPLES.values()),
    }
    groups = {name:sorted(set(value)-{' ','\n','{','}'}) for name,value in group_text.items()}
    coverage = font_coverage(resources, common, known, groups, {row['resource'] for row in mappings})

    output.mkdir()
    app = output/'Frostpunk.app'
    subprocess.run(['/bin/cp','-cRP',str(base),str(app)],check=True)
    assert not (app/'Contents').is_symlink()
    require_closed(app)
    updates = {RESOURCE_DIR+'/'+name:raw for name,raw in archive.items()}
    updates[RESOURCE_DIR+'/common.idx'] = bytes(index)
    updates[DESCRIPTOR] = encode(descriptor)
    for path, raw in updates.items():
        (app/path).write_bytes(raw)
    with (app/RESOURCE_DIR/'common.dat').open('ab') as stream:
        stream.write(tail)
    checked_resources = app/RESOURCE_DIR
    checked_rows = archive_records(checked_resources, 'common')
    assert checked_rows[:project['ordinal']] == common[:project['ordinal']]
    assert checked_rows[project['ordinal']+1:] == common[project['ordinal']+1:]
    with (checked_resources/'common.dat').open('rb') as stream:
        assert read_payload(stream, checked_rows[project['ordinal']]) == candidate
    subprocess.run(['/usr/bin/codesign','--force','--sign','-','--timestamp=none',str(app)],check=True)
    verify_signature(app)
    changed = list(updates) + [RESOURCE_DIR+'/common.dat','Contents/MacOS/Frostpunk',
                               'Contents/_CodeSignature/CodeResources']
    hashes = {path:{'before':baseline['files'][path]['target'],'after':file_sha(app/path)}
              for path in changed}
    for path, raw in updates.items():
        assert hashes[path]['after'] == sha(raw)
    common_hash = sha256()
    with (resources/'common.dat').open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):
            common_hash.update(block)
    assert common_hash.hexdigest() == hashes[RESOURCE_DIR+'/common.dat']['before']
    common_hash.update(tail)
    assert common_hash.hexdigest() == hashes[RESOURCE_DIR+'/common.dat']['after']
    for path, change in hashes.items():
        baseline['files'][path]['target'] = change['after']
    assert state(app, baseline) == 'installed'
    receipt = {
        'schemaVersion':1, 'status':'static probe passed', 'runtime':'not-run',
        'configurationSha256':file_sha(CONFIG), 'basePackage':probe['basePackage'],
        'baseApp':str(base.relative_to(ROOT)), 'probeApp':str(app.relative_to(ROOT)),
        'locale':locale, 'sourceSha256':sha(english), 'syntheticLangSha256':sha(compiled),
        'languagePackSha256':pack_sha, 'projectConfigSha256':sha(candidate),
        'changedRecords':{f'english.lang:{i}':{'key':k,'value':v} for i,(k,v) in SAMPLES.items()},
        'unchangedRuntimeControls':['english.lang:22230','english.lang:22639'],
        'storedLangRecords':23475, 'authoredGameTextUnits':0,
        'preservedArchivePayloads':preserved, 'preservedLocaleDescriptors':list(old_descriptors),
        'changedBundleFiles':hashes, 'fontMappings':mappings,
        'fontCoverageGroups':group_text, 'fontCoverage':coverage,
        'limits':[
            'Chinese mappings are candidates. Taiwan glyph form, actual active font, fallbacks and spacing need runtime observation.',
            'Check picker before Apply, custom Apply, fresh restart, built-in Chinese and the two existing VN languages.',
            'Check the opening, resolution caption, changing day/clock and both narrow population tooltips at actual game sizes.',
            'Native zh-TW display slots are outside this synthetic probe. No game process, profile or save was used.',
        ],
    }
    (output/'receipt.json').write_bytes(encode(receipt))
    print(output/'receipt.json')


if __name__ == '__main__':
    main()
