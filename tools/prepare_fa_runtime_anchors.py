#!/usr/bin/env python3
"""Read runtime expectations from the exact installed Persian candidate."""
import argparse
import json
from pathlib import Path

from build_fa_corpus_fonts import PICKER_PREFIX, archive_values
from build_fa_cumulative_bridge import CHECKPOINT, ROOT, encode, pin, ref, sha
from build_fa_vn_package import DESC, RESOURCE
from frostpunk_assets import parse_lang
from frostpunk_language_pack import parse_pack
from prepare_ro_runtime_anchors import NATIVE_SURFACES


ANCHORS = {
    'title': (22141, 'UI/Menu/MainPanel/PressStart'),
    'newHome': (22138, 'UI/Menu/MainPanel/NewGame'),
    'settings': (22148, 'UI/Menu/MainPanel/Settings'),
    'photoModeMenu': (22140, 'UI/Menu/MainPanel/PhotoModeEnable'),
    'picker': (22227, 'UI/Menu/Settings/Language'),
    'apply': (22051, 'UI/Menu/Buttons/Apply'),
    'graphics': (22224, 'UI/Menu/Settings/Graphics'),
    'resolution': (22254, 'UI/Menu/Settings/Resolution'),
    'openingChoice': (7079, 'Generated/DilemmasConfig/Dilemmas/Main Scenario + GAME ENDING EVENTS/Entries/Intro/Choices/And so it begins/Text'),
    'openingMultiline': (7080, 'Generated/DilemmasConfig/Dilemmas/Main Scenario + GAME ENDING EVENTS/Entries/Intro/Description'),
    'cityHeading': (12462, 'Generated/MessagesConfig/Messages/Main Narrative Line/Entries/001 START/Title'),
    'confirm': (21981, 'UI/Buttons/Ok'),
    'hudDay': (22640, 'UI/OtherPanels/Time/DayNumber'),
    'hudWorkTime': (22644, 'UI/OtherPanels/Time/WorkTime'),
    'hudChildCount': (22517, 'UI/OtherPanels/Population/ChildCountTooltip'),
    'hudWorkerCount': (22546, 'UI/OtherPanels/Population/WorkerCountTooltip'),
    'generatorCoalIncome': (22862, 'UI/SelectionPanel/Controls/GeneratorMain/CoalIncome'),
    'workRigorTooltip': (23182, 'UI/SelectionPanel/Controls/WorkRigorInfo/ToggleRigorTooltipInactive'),
    'workingHours': (22765, 'UI/SelectionPanel/Controls/EmploymentManagement/WorkRigor/WorkingHours'),
    'mixedKeyboardLabels': (22508, 'UI/OtherPanels/PhotoMode/TooltipCamera'),
    'mixedPhotoLogo': (22491, 'UI/OtherPanels/PhotoMode/FrostpunkLogo'),
    'styledAutomatonTutorial': (
        12587, 'Generated/MessagesConfig/Messages/Tutorial/Entries/25. Automatons/Description fields/TutorialMessageTextDescriptionField716/Description',
    ),
    'creditsButton': (22133, 'UI/Menu/MainPanel/Credits'),
    'mainSubtitles': (22048, 'UI/IntroSubtitles/Main'),
    'communicate': (22584, 'UI/OtherPanels/SettlementPanel/Communicate'),
}


def prepare(final=False):
    fa = json.loads(CHECKPOINT.read_bytes())['locales']['fa']
    candidate = fa['package']['final' if final else 'reviewCandidate']
    if final:
        authorization = fa['package']['finalRuntimeAuthorization']
        assert authorization['authorized'] is True
        assert authorization['package'] == candidate['package']
    integrity = candidate['integrityVerification']
    verified = json.loads(pin(integrity))
    assert verified['package'] == candidate['package']
    install = json.loads(pin(candidate['installationReadBack']))
    assert install['package'] == verified['package'] and install['readBack'] == 'passed'
    app = (ROOT / install['app']).resolve(strict=True)
    assert app == (ROOT / candidate['package']['path']).parent / 'installation-test/Frostpunk.app'
    identity = fa['runtimeIdentity']
    name = identity['filename']
    assets = archive_values(app / RESOURCE, 'localizations', [name, 'english.lang'])
    assert sha(assets[name]) == candidate['languagePackSha256']
    pack = parse_pack(assets[name])
    assert (pack['name'], pack['guid'], pack['nativeName']) == (
        identity['name'], identity['guidHex'], identity['nativeName'])
    target = pin(verified['target'])
    assert pack['lang'][8:len(target)] == target[8:]
    rows = parse_lang(pack['lang'])
    language = {}
    for field, (ordinal, key) in ANCHORS.items():
        row = rows[ordinal]
        assert (row['ordinal'], row['key']) == (ordinal, key) and row['value'].strip()
        language[field] = {'id': f'english.lang:{ordinal}', 'key': key, 'logical': row['value']}
    assert {'\u200c', '\n'} <= set(language['openingMultiline']['logical'])
    assert all(key in language['mixedKeyboardLabels']['logical'] for key in ('WSAD', 'QE', 'Tab'))
    assert '{Value}' in language['hudDay']['logical']
    assert '{Resource}' in language['generatorCoalIncome']['logical']
    styled = language['styledAutomatonTutorial']['logical']
    assert styled.count('|#color=FFD000|') == styled.count('|#defaultcolor|') == 2
    assert '«' + language['communicate']['logical'] + '»' in rows[12668]['value']
    english_picker = parse_lang(assets['english.lang'])[-1]
    assert english_picker['key'] == PICKER_PREFIX + identity['name']
    fonts = json.loads(pin(fa['package']['fontCoverage']))
    assert english_picker['value'] == fonts['picker']['fallbackAutonym']

    native_ref = fa['editorial']['correctionApplication']['nativeText']
    native = json.loads(pin(json.loads(pin(native_ref))['authored']))
    descriptor = json.loads((app / DESC).read_bytes())['languages'][identity['name']]
    native_fields = {r['id']: r for r in descriptor['nativeText']}
    assert set(native_fields) == set(NATIVE_SURFACES) == {r['id'] for r in native['edits']}
    expectations = {}
    for edit in native['edits']:
        identity_key = edit['id']
        literal = bytes.fromhex(native_fields[identity_key]['targetHex']).decode('utf-16le')
        assert literal.rstrip('\0') == edit['target']
        expectations[identity_key] = {
            'logical': edit['target'], 'fixedSlotHex': native_fields[identity_key]['targetHex'],
            'capture': NATIVE_SURFACES[identity_key],
        }
    probe_refs = {name: fa['probe'][name] for name in (
        'rendererRestart', 'fixedViewportHud', 'wrapHudRuntime', 'narrowGraphicsGlyphs',
        'nativeHoursRuntime', 'feasibility',
    )}
    for evidence in probe_refs.values():
        pin(evidence)
    return {
        'siteLocale': 'fa', 'package': verified['package'], 'integrity': integrity,
        'installationReadBack': candidate['installationReadBack'], 'referenceApp': install['app'],
        'target': verified['target'], 'runtimeLanguage': identity['name'],
        'pickerLabel': identity['nativeName'], 'fallbackPickerText': english_picker['value'],
        'languageAnchors': language, 'nativeAnchors': expectations, 'earlierProbeEvidence': probe_refs,
        'launch': 'Authorized on this package hash. The installed reference is preserved for read-back.'
                  if final else 'Pending acceptance. The installed reference is preserved for read-back.',
        'visual': 'Pending. These values are logical expectations read from assets, and the probe used different text.',
    }


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--final', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh receipt under dist/.')
    report = prepare(args.final)
    with output.open('xb') as stream:
        stream.write(encode(report))
    print(json.dumps(ref(output)))
