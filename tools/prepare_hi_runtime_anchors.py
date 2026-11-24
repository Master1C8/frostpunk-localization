#!/usr/bin/env python3
"""Read Hindi runtime expectations from the exact installed package."""

import argparse
from pathlib import Path
from zipfile import ZipFile

from build_es419_draft import encode, load, sha
from build_hi_probe import LOCALE
from frostpunk_assets import archive_records, parse_lang, read_payload
from frostpunk_language_pack import parse_pack
from frostpunk_subtitles import TRACKS, cues, frame
from prepare_hi_package import DESCRIPTOR, ORIGINAL, RESOURCE, ref
from ru_vn_installer import require_closed, state, verify_signature
from verify_hi_special_preparation import ROOT, read_pinned


LANG_ANCHORS = {
    'scenarioOpening': (7080, 'Generated/DilemmasConfig/Dilemmas/Main Scenario + GAME ENDING EVENTS/'
                              'Entries/Intro/Description'),
    'credits': (22133, 'UI/Menu/MainPanel/Credits'),
    'endlessMode': (22135, 'UI/Menu/MainPanel/EndlessMode'),
    'graphicsTab': (22224, 'UI/Menu/Settings/Graphics'),
    'graphicsResolution': (22254, 'UI/Menu/Settings/Resolution'),
    'workTime': (22644, 'UI/OtherPanels/Time/WorkTime'),
    'hope': (22598, 'UI/OtherPanels/SocietyStatePanel/HopeBarTag'),
    'discontent': (22597, 'UI/OtherPanels/SocietyStatePanel/DiscontentBarTag'),
    'workforce': (22766, 'UI/SelectionPanel/Controls/EmploymentManagement/Workforce'),
    'childCount': (22517, 'UI/OtherPanels/Population/ChildCountTooltip'),
}
NATIVE_SURFACES = {
    'native.__ustring:20364802': 'Second dilemma panel with a positive revealed-site count.',
    'native.__ustring:20365028': 'Native Feedback fallback in the empty-title path.',
    'native.__ustring:20365152': 'Compact full-day work-hours option in a staffed workplace.',
    'native.__ustring:20365682': 'Native invalid objective parameter in a missing-entity branch.',
}


def prepare(build_ref):
    build = load(read_pinned(build_ref))
    assert build['siteLocale'] == 'hi'
    package_ref = build['package']
    package = ROOT / package_ref['path']
    assert ref(package) == package_ref
    install = load(read_pinned(build['installationReadBack']))
    assert install['package'] == package_ref and install['installation'] == install['readBack'] == 'passed'
    app = (ROOT / install['app']).resolve(strict=True)
    assert app == package.parent / 'installation-test/Frostpunk.app'
    require_closed(app)
    verify_signature(app)
    with ZipFile(package) as archive:
        manifest_raw = archive.read('manifest.json')
        descriptor_raw = archive.read('payload/locales.json')
    assert sha(manifest_raw) == build['manifestSha256']
    manifest = load(manifest_raw)
    assert manifest['editorialCandidate'] == build['correctedLANG']
    assert (manifest['runtimeName'], manifest['displayName']) == (LOCALE['name'], LOCALE['nativeName'])
    assert state(app, manifest) == 'installed' and descriptor_raw == (app / DESCRIPTOR).read_bytes()

    atlas = load(read_pinned(build['atlas']))
    assert atlas['lang'] == build['correctedLANG']
    inverse = {alias: grapheme for grapheme, alias in atlas['aliases'].items()}
    assert len(inverse) == len(atlas['aliases'])

    def logical(text):
        return ''.join(inverse.get(char, char) for char in text)

    resources = app / RESOURCE
    row, = [row for row in archive_records(resources, 'localizations') if row['name'] == LOCALE['filename']]
    with (resources / 'localizations.dat').open('rb') as file:
        raw = read_payload(file, row)
    assert sha(raw) == build['languagePackSha256']
    pack = parse_pack(raw)
    assert (pack['name'], pack['guid'], pack['nativeName']) == (
        LOCALE['name'], LOCALE['guidHex'], LOCALE['nativeName'],
    )
    authored = parse_lang(read_pinned(build['correctedLANG']))
    rows = parse_lang(pack['lang'])
    assert len(authored) == 23475 and len(rows) - len(authored) == len(manifest['customLocales'])
    assert len(manifest['customLocales']) == build['priorVnPacksPreserved'] + 1
    for expected, actual in zip(authored, rows[:len(authored)], strict=True):
        assert (expected['ordinal'], expected['key'], expected['value']) == (
            actual['ordinal'], actual['key'], logical(actual['value']),
        )
    anchors = {}
    for name, (ordinal, key) in LANG_ANCHORS.items():
        assert rows[ordinal]['key'] == key
        anchors[name] = {'id': f'english.lang:{ordinal}', 'key': key, 'expected': authored[ordinal]['value']}
    subtitles = {}
    for ordinal, (name, count) in TRACKS.items():
        text = authored[ordinal]['value']
        frames = frame(text)
        translated = cues(text)
        assert len(translated) == count
        subtitles[name] = {
            'id': f'english.lang:{ordinal}', 'key': rows[ordinal]['key'],
            'firstCue': translated[0], 'firstTiming': frames[0].strip().splitlines()[-1].strip(),
        }

    native = load(read_pinned(atlas['native']))
    assert ref(app / ORIGINAL)['sha256'] == native['originalExecutable']['sha256']
    entry = load(descriptor_raw)['languages'][LOCALE['name']]
    assert entry['guidHex'] == LOCALE['guidHex']
    slots = {slot['id']: slot for slot in entry['nativeText']}
    assert slots.keys() == native['values'].keys() == NATIVE_SURFACES.keys()
    expected_native = {}
    for identity, surface in NATIVE_SURFACES.items():
        slot = slots[identity]
        stored = bytes.fromhex(slot['targetHex']).decode('utf-16le').rstrip('\0')
        value = logical(stored)
        assert value == native['values'][identity]['value'], identity
        expected_native[identity] = {'expected': value, 'capture': surface}

    return {
        'locale': 'hi', 'build': build_ref, 'package': package_ref,
        'installationReadBack': build['installationReadBack'],
        'target': build['correctedLANG'], 'installedPackSha256': sha(raw),
        'runtimeLanguage': LOCALE['name'], 'pickerLabel': LOCALE['nativeName'],
        'rawGuid': LOCALE['guidHex'],
        'languageAnchors': anchors, 'subtitleAnchors': subtitles, 'nativeAnchors': expected_native,
        'boundary': 'Static installed-resource expectations. Live picker, persistence and visual checks are separate.',
    }


def main():
    if not __debug__:
        raise SystemExit('Run the Hindi runtime anchor builder with assertions enabled.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh output file under dist.')
    evidence = prepare(ref(args.build))
    with output.open('xb') as file:
        file.write(encode(evidence))
    print(output)


if __name__ == '__main__':
    main()
