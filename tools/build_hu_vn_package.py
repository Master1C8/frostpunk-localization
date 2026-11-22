#!/usr/bin/env python3
"""Assemble the editorially accepted Hungarian package and install its exact ZIP."""
import argparse
from copy import deepcopy
from pathlib import Path
import subprocess

from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL
from build_es419_vn_package import verified_payload
from build_id_vn_package import RESOURCE
from build_uk_vn_package import COMMON_DATA, ref, replace_tail, verify_common, write_zip
from build_vi_vn_package import install_check
from prepare_hu_package import CHECKPOINT, prepare
from record_hu_editorial_packets import verify_review
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
from verify_cs_semantic_adjudication import pinned
from verify_hu_corpus_fonts import verify as verify_fonts
from verify_hu_independent_delta import verify as verify_delta


def accepted_evidence(locale):
    editorial = locale.get('independentEditorialReview', {})
    acceptance_ref = editorial.get('acceptance')
    if acceptance_ref is None:
        raise ValueError('Final Hungarian ZIP requires independent editorial acceptance')
    acceptance = load(pinned(acceptance_ref))
    independent_input = locale['independentReviewInput']
    draft = locale['draft']
    expected = {
        'locale': 'hu', 'status': 'accepted', 'target': draft['compiledLang'], 'native': draft['nativeAuthored'],
        'closureManifest': independent_input['manifest'], 'fontCoverage': locale['fontCorpusCoverage']['receipt'],
        'glossaryFingerprint': locale['glossary']['localeSha256'],
        'reviewerSessionId': locale['editorialAuthorization']['sessionId'],
    }
    if any(acceptance.get(key) != value for key, value in expected.items()):
        raise ValueError('Hungarian editorial acceptance differs from the release inputs')
    closure_proof = load(pinned(acceptance['closureVerification']))
    assert closure_proof['closureManifest'] == independent_input['manifest']
    assert closure_proof['reviewedTarget'] == independent_input['target']
    assert closure_proof['reviewedUnits'] == independent_input['closureUnits']
    assert closure_proof['mandatoryRegressionsReviewed'] == independent_input['mandatoryRegressionUnits']
    assert closure_proof == verify_review(independent_input['manifest'], closure_proof['reviewReceipts'])
    if closure_proof['findings'] or closure_proof['reviewedTarget'] != draft['compiledLang']:
        delta = load(pinned(acceptance['deltaVerification']))
        assert delta == verify_delta(delta['closureManifest'], delta['reviewReceipts'])
        assert delta['status'] == 'clean' and delta['reviewedTarget'] == draft['compiledLang']
        assert delta['native'] == draft['nativeAuthored']
        assert delta['previousVerification'] == acceptance['closureVerification']
    return acceptance_ref, acceptance


def run(output):
    locales = load(CHECKPOINT.read_bytes())['locales']
    locale = locales['hu']
    editorial, acceptance = accepted_evidence(locale)
    data = prepare(locales)
    plan = data['plan']
    assert plan == load(pinned(locale['releaseBindingPreflight']['receipt']))
    assert plan['target'] == acceptance['target'] and plan['fontCoverage'] == acceptance['fontCoverage']
    source, base, predecessor = data['source'], data['base'], data['predecessor']
    identity = locale['runtimeIdentity']
    manifest = deepcopy(predecessor)
    previous_editorial = {key: manifest[key] for key in (
        'editorialCandidate', 'nativeDraft', 'editorialAcceptance', 'fontCoverage', 'independentReviewInput')}
    manifest.update(
        runtimeName=identity['name'], displayName=identity['nativeName'], packageStatus='editorial-accepted',
        editorialCandidate=acceptance['target'], nativeDraft=acceptance['native'], editorialAcceptance=editorial,
        fontCoverage=acceptance['fontCoverage'], independentReviewInput=acceptance['closureManifest'],
        predecessorCzechVN={'package': plan['czechPackage'], **previous_editorial},
    )
    manifest['customLocales'].append({'runtimeName': identity['name'], 'displayName': identity['nativeName'],
                                      'guidHex': identity['guidHex']})
    assert len(manifest['customLocales']) == 10 and manifest['builtInSlotsReplaced'] == 0

    output.mkdir()
    build_copy = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(build_copy)], check=True)
    require_closed(build_copy)
    replacements = data['replacements']
    for relative, content in replacements.items():
        (build_copy / relative).write_bytes(content)
    replace_tail(build_copy / COMMON_DATA, data['start'], data['tail'])
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(build_copy)], check=True)
    for relative in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][relative]['target'] = file_sha(build_copy / relative)
    assert state(source, manifest) == 'original' and state(build_copy, manifest) == 'installed'
    verify_signature(build_copy)

    payload = verified_payload(source, build_copy, manifest)
    manifest['payloadHashes'] = {name: sha(content) for name, content in payload.items()}
    package = output / 'frostpunk-hu-vn-1.6.1.zip'
    manifest_hash = write_zip(package, payload, manifest, data['licenses'])
    del payload
    checksum = package.with_suffix('.zip.sha256')
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')
    subprocess.run(['/usr/bin/shasum', '-a', '256', '--check', checksum.name], cwd=output, check=True)

    font_path = output / 'installation-test/corpus-font-coverage.json'

    def verify_installed(clone):
        verify_signature(clone)
        assert state(clone, manifest) == 'installed'
        assert file_sha(clone / RUNTIME_ORIGINAL) == plan['originalExecutableSha256']
        assert file_sha(clone / RUNTIME_ENGINE) == plan['signingDerivativeSha256']
        assert all((clone / relative).read_bytes() == content for relative, content in replacements.items())
        verify_common(base / RESOURCE, clone / RESOURCE, data['oldCommon'], data['start'], data['tail'],
                      data['project'], {}, data['pickerSha256'])
        proof = verify_fonts(locales, clone)
        assert proof['target'] == plan['target'] and proof['native'] == plan['native']
        with font_path.open('xb') as stream:
            stream.write(encode(proof))

    readback = install_check(package, source, output, manifest, verify_installed)
    assert state(source, manifest) == 'original' and state(base, predecessor) == 'installed'
    report = dict(
        plan, package=ref(package), checksum=ref(checksum), packageManifestSha256=manifest_hash,
        installationReadBack=readback, installedCorpusFonts=ref(font_path), editorialAcceptance=editorial,
        packageSize=package.stat().st_size, recipe=ref(Path(__file__).resolve()),
        status='editorial-accepted; exact ZIP installed and read back',
        boundary='Independent editing, clean installation and static coverage verified. Game runtime pending.',
    )
    with (output / 'build.json').open('xb') as stream:
        stream.write(encode(report))
    print(package)


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output.resolve()
    assert (ROOT / 'dist') in output.parents and output.parent.is_dir() and not output.exists()
    run(output)


if __name__ == '__main__':
    main()
