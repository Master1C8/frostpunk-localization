#!/usr/bin/env python3
"""Read Romanian control text back from the exact installed package for runtime QA."""
import argparse
from pathlib import Path
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import DESCRIPTOR, RUNTIME_ORIGINAL
from build_zh_tw_probe import parse_pack, pinned
from frostpunk_assets import archive_records, parse_lang, read_payload
from prepare_cs_final_runtime import ANCHORS
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature

ROMANIAN_ANCHORS = {
    **ANCHORS,
    'menuEndlessMode': (22135, 'UI/Menu/MainPanel/EndlessMode'),
    'graphicsTab': (22224, 'UI/Menu/Settings/Graphics'),
    'graphicsResolution': (22254, 'UI/Menu/Settings/Resolution'),
    'back': (22052, 'UI/Menu/Buttons/Back'),
    'hudWorkTime': (22644, 'UI/OtherPanels/Time/WorkTime'),
    'hudDiscontent': (22597, 'UI/OtherPanels/SocietyStatePanel/DiscontentBarTag'),
    'hudHope': (22598, 'UI/OtherPanels/SocietyStatePanel/HopeBarTag'),
    'hudDiscontentDisplayName': (2205, 'Generated/CitizenNeedsConfig/Discontent/Display name'),
    'hudHopeDisplayName': (1026, 'Generated/AgentStatisticsConfig/Hope/Display name'),
    'workplaceWorkforce': (22766, 'UI/SelectionPanel/Controls/EmploymentManagement/Workforce'),
    'steelWreckage': (21695, 'Resources/Names/SteelWreckage'),
    'hudCoalObjective': (13800, 'Generated/QuestsConfig/Quests/Default/Entries/'
                               '[Main Narrative Line] 001 ACTIVATE GENERATOR/Objectives/GatherResourceQuestObjective377/Text'),
    'hudChildCount': (22517, 'UI/OtherPanels/Population/ChildCountTooltip'),
}

NATIVE_SURFACES = {
    'native.__ustring:20364802': 'Second dilemma panel with a positive revealed-site count.',
    'native.__ustring:20365028': 'Native feedback fallback, distinguished from possible LANG controls.',
    'native.__ustring:20365152': 'Compact full-day work-rigor option in a staffed workplace.',
    'native.__ustring:20365682': 'Normal objective branch with a verified missing-entity fixture.',
}


def prepare(build):
    assert build['locale'] == 'ro'
    package_ref = build['package']
    package = ROOT / package_ref['path']
    install_ref = build['installationReadBack']
    install = load(pinned(install_ref))
    app = (ROOT / install['app']).resolve(strict=True)
    assert app == package.parent / 'installation-test/Frostpunk.app'
    assert install['package'] == package_ref and install['installation'] == install['readBack'] == 'passed'
    assert file_sha(package) == package_ref['sha256']
    require_closed(app)
    verify_signature(app)
    with ZipFile(package) as archive:
        raw = archive.read('manifest.json')
        descriptor = archive.read('payload/locales.json')
    assert sha(raw) == build['packageManifestSha256']
    manifest = load(raw)
    assert manifest['editorialCandidate'] == build['target'] and state(app, manifest) == 'installed'
    assert descriptor == (app / DESCRIPTOR).read_bytes()
    identity = build['runtimeIdentity']
    resources = app / 'Contents/Resources'
    record, = [r for r in archive_records(resources, 'localizations') if r['name'] == identity['filename']]
    with (resources / 'localizations.dat').open('rb') as stream:
        packed = read_payload(stream, record)
    assert sha(packed) == build['languagePackSha256']
    pack = parse_pack(packed)
    assert (pack['name'], pack['guid'], pack['nativeName']) == (identity['name'], identity['guidHex'], identity['nativeName'])
    rows = parse_lang(pack['lang'])
    authored = parse_lang(pinned(build['target']))
    assert len(authored) == 23475 and rows[:len(authored)] == authored
    assert len(rows) - len(authored) == len(manifest['customLocales']) == 12
    language = {}
    for name, (i, key) in ROMANIAN_ANCHORS.items():
        row = rows[i]
        assert (row['ordinal'], row['key']) == (i, key) and row['value'].strip()
        language[name] = {'id': f'english.lang:{i}', 'key': key, 'expected': row['value']}
    native_ref = manifest['nativeDraft']
    native = load(pinned(native_ref))
    assert file_sha(app / RUNTIME_ORIGINAL) == native['sourceSha256']
    roles = {row['id']: row for row in load(pinned(native['sourceRoleLedger']))['rows']}
    values = {edit['id']: edit['target'] for edit in native['edits']}
    values.update({key: value['value'] for key, value in native['intentionalUnchanged'].items()})
    assert values.keys() == NATIVE_SURFACES.keys()
    assert all(roles[key]['category'] == 'confirmed-display-with-authored-adaptation' for key in values)
    return {'locale': 'ro', 'scope': 'Static expectations read from the exact installed package.',
            'package': package_ref, 'installationReadBack': install_ref, 'target': build['target'],
            'nativeAuthored': native_ref, 'installedPackSha256': sha(packed), 'runtimeLanguage': identity['name'],
            'pickerLabel': identity['nativeName'], 'languageAnchors': language,
            'nativeAnchors': {key: {'expected': value, 'capture': NATIVE_SURFACES[key]}
                              for key, value in values.items()}}


def main():
    if not __debug__:
        raise RuntimeError('Runtime anchor checks require enabled assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert ROOT / 'dist' in output.parents and not output.exists()
    evidence = prepare(load(args.build.read_bytes()))
    with output.open('xb') as stream:
        stream.write(encode(evidence))
    print(f'{len(evidence["languageAnchors"])} ordered LANG anchors and {len(evidence["nativeAnchors"])} native expectations.')


if __name__ == '__main__':
    main()
