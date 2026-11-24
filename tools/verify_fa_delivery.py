#!/usr/bin/env python3
"""Reconcile the Persian candidate's editorial, ZIP and installed artifact receipts."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile

from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL, adapt_descriptor
from build_fa_corpus_fonts import PICKER, PICKER_PREFIX, archive_values
from build_fa_cumulative_bridge import CHECKPOINT, ROOT, encode, pin, ref, sha
from build_fa_vn_package import BRIDGE, DESC, RESOURCE
from frostpunk_assets import build_lang, parse_lang
from frostpunk_language_pack import parse_pack
from ru_editorial_review_sets import ids_hash
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from validate_source import validate_target
from verify_fa_independent_receipts import verify_acceptance
from verify_fa_semantic_coverage import verify as verify_semantic


def verify_scope(editorial):
    coverage_ref = editorial['semantic']['coverageVerification']
    coverage = json.loads(pin(coverage_ref))
    assert verify_semantic() == coverage
    application = editorial['correctionApplication']
    scope_ref = editorial['dependencyClosure']['manifest']
    scope = json.loads(pin(scope_ref))
    assert pin(editorial['dependencyClosure']['rebuildManifest']) == pin(scope_ref)
    assert scope['baseline'] == editorial['preflight'] == coverage['baseline']
    assert scope['correctedLang'] == application['correctedLang']
    assert scope['nativeText'] == application['nativeText']
    assert pin(application['verification']) == pin(application['rebuildVerification'])
    target_dir = ROOT / application['rebuildVerification']['path']
    assert file_sha(target_dir.with_name('persian-vn.lang')) == scope['correctedLang']['sha256']

    root = (ROOT / scope_ref['path']).parent
    for name, digest in scope['outputs'].items():
        assert file_sha(root / name) == digest, name
    rows = [json.loads(line) for line in (root / 'review-rows.jsonl').read_bytes().splitlines()]
    ids = [row['id'] for row in rows]
    assert len(ids) == len(set(ids)) == scope['closureUnits']
    assert ids_hash(ids) == scope['closureIdsSha256']
    lookup = {row['id']: row for row in rows}
    changes = {row['id'] for row in rows if row['target'] != row['baselineTarget']}
    assert ids_hash([i for i in ids if i in changes]) == scope['changedIdsSha256']
    packets = json.loads((root / 'packet-index.json').read_bytes())
    seen = set()
    for packet in packets:
        raw = (root / packet['path']).read_bytes()
        assert sha(raw) == packet['sha256']
        actual = [json.loads(line) for line in raw.splitlines()]
        assert [row['id'] for row in actual] == packet['ids']
        assert seen.isdisjoint(packet['ids'])
        for row in actual:
            expected = lookup[row['id']]
            if row['id'] not in changes:
                expected = {k: v for k, v in expected.items() if not k.startswith('baselineTarget')}
            assert row == expected
        seen.update(packet['ids'])
    assert seen == set(ids)
    mandatory = json.loads((root / 'mandatory-regressions.json').read_bytes())['ids']
    assert len(mandatory) == scope['mandatoryRegressionUnits'] == coverage['mandatoryRegressionUnits']
    assert ids_hash(mandatory) == coverage['orderedMandatoryIdsSha256'] and set(mandatory) <= seen
    return coverage, scope, scope_ref


def verify(final=False):
    fa = json.loads(CHECKPOINT.read_bytes())['locales']['fa']
    coverage, scope, scope_ref = verify_scope(fa['editorial'])
    candidate = fa['package']['final' if final else 'reviewCandidate']
    build = json.loads(pin(candidate['build']))
    assert build['package'] == candidate['package']
    assert build['target'] == scope['correctedLang'] and build['closure'] == scope_ref
    assert build['nativeText'] == scope['nativeText']
    assert build['bridge'] == fa['package']['bridgeVerification']
    assert build['fonts'] == fa['package']['fontCoverage']
    bridge, fonts = (json.loads(pin(build[key])) for key in ('bridge', 'fonts'))
    assert fonts['target'] == build['target'] and fonts['native'] == build['nativeText']
    assert bridge['deliveredRomanianPackage'] == build['sourcePackage']
    zip_path = ROOT / candidate['package']['path']
    assert zip_path.stat().st_size == build['packageBytes']
    assert file_sha(zip_path) == candidate['package']['sha256']
    assert pin(candidate['checksum']) == f"{candidate['package']['sha256']}  {zip_path.name}\n".encode()
    with ZipFile(zip_path) as package:
        assert len(package.namelist()) == len(set(package.namelist()))
        raw = package.read('manifest.json')
        assert sha(raw) == candidate['packageManifestSha256'] == build['packageManifestSha256']
        manifest = json.loads(raw)
        assert manifest['packageStatus'] == ('editorial-accepted' if final else 'editorial-review-candidate')
        if final:
            acceptance = fa['editorial']['independentAcceptance']
            assert manifest['editorialAcceptance'] == build['editorialAcceptance'] == acceptance
            verify_acceptance(acceptance, scope_ref, scope['correctedLang'], scope['nativeText'])
        assert manifest['editorialCandidate'] == build['target']
        assert manifest['independentReviewInput'] == scope_ref
        assert manifest['fontCoverage'] == build['fonts'] and manifest['persianRendererEvidence'] == build['bridge']
        for name, digest in {**manifest['payloadHashes'], **manifest['fontLicenses']}.items():
            assert sha(package.read(name)) == digest, name
        assert package.read('install.py') == (ROOT / 'tools/ru_vn_installer.py').read_bytes()
        assert package.testzip() is None

    installation = candidate['installationReadBack']
    install = json.loads(pin(installation))
    assert install['package'] == candidate['package'] and install['installation'] == install['readBack'] == 'passed'
    assert install['runtime'] == 'not run'
    app = (ROOT / install['app']).resolve(strict=True)
    assert app.is_relative_to(zip_path.parent / 'installation-test')
    require_closed(app)
    verify_signature(app)
    assert state(app, manifest) == 'installed'
    assert file_sha(app / BRIDGE) == bridge['bridge']['sha256']
    assert file_sha(app / RUNTIME_ENGINE) == manifest['runtimeSha256']
    assert file_sha(app / RUNTIME_ORIGINAL) == manifest['originalExecutableSha256']

    baseline = json.loads(pin(scope['baseline']))
    english_path = 'localization/assets/localizations/english.lang'
    english = pin({'path': english_path, 'sha256': baseline['inputs'][english_path]})
    target = pin(build['target'])
    stock_rows, target_rows = map(parse_lang, (english, target))
    assert len(stock_rows) == len(target_rows) == coverage['reviewedLang'] == 23475
    assert validate_target(stock_rows, target_rows) and build_lang(target_rows) == target
    pack_name = fa['runtimeIdentity']['filename']
    preserved = build['preservedLocalizationPayloads']
    local = archive_values(app / RESOURCE, 'localizations', {*preserved, 'english.lang', pack_name})
    assert {k: sha(local[k]) for k in preserved} == preserved
    assert 'farsi.lang' in preserved and len([k for k in preserved if k.endswith('.lngp')]) == 12
    assert local['english.lang'][8:len(english)] == english[8:]
    assert parse_lang(local['english.lang'])[-1]['key'] == PICKER_PREFIX + fa['runtimeLanguageId']
    assert parse_lang(local['english.lang'])[-1]['value'] == fonts['picker']['fallbackAutonym']
    assert sha(local[pack_name]) == candidate['languagePackSha256']
    pack = parse_pack(local[pack_name])
    identity = fonts['runtimeIdentity']
    assert (pack['name'], pack['guid'], pack['nativeName']) == (
        identity['name'], identity['guidHex'], identity['nativeName'])
    assert pack['lang'][8:len(target)] == target[8:]

    font_assets = {*fonts['assets'], PICKER}
    found = archive_values(app / RESOURCE, 'common', font_assets)
    expected = {**fonts['assets'], PICKER: fonts['picker']}
    assert {name: sha(value) for name, value in found.items()} == {
        name: entry['asset']['sha256'] for name, entry in expected.items()
    }
    descriptor = json.loads((app / DESC).read_bytes())
    installed = descriptor['languages'].pop(identity['name'])
    native = json.loads(pin(build['nativeText']))
    authored = json.loads(pin(native['authored']))
    expected_descriptor, fixed_slots = adapt_descriptor((app / RUNTIME_ORIGINAL).read_bytes(),
                                                        descriptor, authored, identity, tuple(descriptor['languages']))
    expected_native = json.loads(expected_descriptor)['languages'][identity['name']]
    assert installed == dict(expected_native, nativeRTLProbe=True)
    assert fixed_slots == native['verification'] and fixed_slots['changedSourceIds'] == coverage['reviewedNative']
    return {
        'siteLocale': 'fa', 'package': candidate['package'], 'packageManifestSha256': sha(raw),
        'target': build['target'], 'closure': scope_ref, 'installationReadBack': installation,
        'langRecords': len(target_rows), 'nativeDisplayUnits': len(fixed_slots['changedSourceIds']),
        'closureUnits': scope['closureUnits'], 'mandatoryRegressions': scope['mandatoryRegressionUnits'],
        'priorCustomPacks': 12, 'buildEvidence': candidate['build'],
        'status': 'Immutable final package integrity passed.' if final else 'Immutable review candidate integrity passed.',
        'independentEditorialReview': 'accepted' if final else 'pending acceptance',
        'exactZipRuntime': 'not run',
    }


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--final', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists() or Path.cwd() != ROOT:
        parser.error('From the project root choose a fresh verification receipt under dist/.')
    report = verify(args.final)
    with output.open('xb') as stream:
        stream.write(encode(report))
    print(json.dumps(ref(output)))
