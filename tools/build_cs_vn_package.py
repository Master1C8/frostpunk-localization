#!/usr/bin/env python3
"""Assemble the accepted Czech add-on and install-check the exact ZIP."""
import argparse
from copy import deepcopy
from pathlib import Path
import subprocess
import sys

from build_es419_draft import ROOT, encode, load, sha
from build_es419_vn_candidate import RUNTIME_ENGINE, RUNTIME_ORIGINAL
from build_es419_vn_package import verified_payload
from build_id_vn_package import RESOURCE
from build_uk_vn_package import COMMON_DATA, ref, replace_tail, verify_common, write_zip
from build_vi_vn_package import install_check
from prepare_cs_package import CHECKPOINT, prepare
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature
import verify_cs_independent_delta
import verify_cs_independent_review
from verify_cs_semantic_adjudication import pinned


def accepted_evidence(locale):
    acceptance_ref = locale['independentEditorialReview'].get('acceptance')
    if acceptance_ref is None:
        raise ValueError('Final Czech ZIP requires independent editorial acceptance')
    acceptance = load(pinned(acceptance_ref))
    draft = locale['draft']
    font_coverage = {k: locale['corpusFontPreflight'][k] for k in ('path', 'sha256')}
    expected = {
        'locale': 'cs', 'status': 'accepted', 'closureManifest': locale['editorialClosure']['manifest'],
        'target': draft['compiledLang'], 'native': draft['nativeAuthored'], 'fontCoverage': font_coverage,
        'glossaryFingerprint': locale['glossary']['localeSha256'],
    }
    if any(acceptance.get(key) != value for key, value in expected.items()):
        raise ValueError('Czech acceptance bindings differ from the package inputs')
    verification = load(pinned(acceptance['verification']))
    bindings = {key: verification[key] for key in ('authorization', 'index')}
    closure = expected['closureManifest']
    checker = (verify_cs_independent_review if load(pinned(closure))['cycle'] == 1
               else verify_cs_independent_delta)
    replay = checker.verify(closure, *(load(pinned(bindings[k])) for k in ('authorization', 'index')))
    if verification != {**replay, **bindings} or not replay['clean']:
        raise ValueError('Replayed Czech independent review must be clean')
    return acceptance_ref, acceptance


def run(output):
    checkpoint = load(CHECKPOINT.read_bytes())
    locale = checkpoint['locales']['cs']
    editorial, acceptance = accepted_evidence(locale)
    data = prepare(checkpoint)
    plan = data['plan']
    assert plan == load(pinned(locale['releaseBindingPreflight']['receipt']))
    source, base = data['source'], data['base']
    predecessor = data['predecessor']
    manifest = deepcopy(predecessor)
    identity = data['identity']
    previous_editorial = {k: manifest[k] for k in ('editorialAcceptance', 'editorialCandidate',
                                                   'nativeDraft', 'fontCoverage', 'independentReviewInput')}
    manifest.update(
        runtimeName=identity['name'], displayName=identity['nativeName'], packageStatus='editorial-accepted',
        editorialCandidate=acceptance['target'], nativeDraft=acceptance['native'], editorialAcceptance=editorial,
        fontCoverage=acceptance['fontCoverage'], independentReviewInput=acceptance['closureManifest'],
        predecessorArabicVN={'package': plan['arabicPackage'], **previous_editorial},
        fontLicenses=plan['fontLicenses'],
    )
    manifest['customLocales'].append({'runtimeName': identity['name'], 'displayName': identity['nativeName'],
                                      'guidHex': identity['guidHex']})
    assert len(manifest['customLocales']) == 9 and not manifest['builtInSlotsReplaced']

    output.mkdir()
    build_copy = output / 'Frostpunk.app'
    subprocess.run(['/bin/cp', '-cRP', str(base), str(build_copy)], check=True)
    require_closed(build_copy)
    replacements = data['replacements']
    for path, content in replacements.items():
        (build_copy / path).write_bytes(content)
    replace_tail(build_copy / COMMON_DATA, data['start'], data['tail'])
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', str(build_copy)], check=True)
    for relative in (*replacements, COMMON_DATA, 'Contents/MacOS/Frostpunk', 'Contents/_CodeSignature/CodeResources'):
        manifest['files'][relative]['target'] = file_sha(build_copy / relative)
    assert state(source, manifest) == 'original' and state(build_copy, manifest) == 'installed'
    verify_signature(build_copy)
    payload = verified_payload(source, build_copy, manifest)
    manifest['payloadHashes'] = {name: sha(content) for name, content in payload.items()}
    package = output / 'frostpunk-cs-vn-1.6.1.zip'
    manifest_hash = write_zip(package, payload, manifest, data['licenses'])
    del payload
    checksum = package.with_suffix('.zip.sha256')
    checksum.write_text(f'{file_sha(package)}  {package.name}\n', encoding='ascii')
    subprocess.run(['/usr/bin/shasum', '-a', '256', '--check', checksum.name], cwd=output, check=True)

    font_path = output / 'installation-test/corpus-font-coverage.json'

    def verify_installed(clone):
        assert state(clone, manifest) == 'installed'
        verify_signature(clone)
        assert file_sha(clone / RUNTIME_ORIGINAL) == plan['originalExecutableSha256']
        assert file_sha(clone / RUNTIME_ENGINE) == plan['signingDerivativeSha256']
        assert all((clone / name).read_bytes() == content for name, content in replacements.items())
        verify_common(base / RESOURCE, clone / RESOURCE, data['oldCommon'], data['start'], data['tail'],
                      data['project'], {}, data['pickerSha256'])
        subprocess.run([sys.executable, '-B', str(ROOT / 'tools/verify_cs_corpus_fonts.py'),
                        '--app', str(clone), '--output', str(font_path)], check=True)
        font_proof = load(font_path.read_bytes())
        assert font_proof['target'] == plan['target'] and font_proof['native'] == plan['native']

    readback = install_check(package, source, output, manifest, verify_installed)
    assert state(source, manifest) == 'original' and state(base, predecessor) == 'installed'
    report = dict(
        plan, package=ref(package), checksum=ref(checksum), packageManifestSha256=manifest_hash,
        installationReadBack=readback, installedCorpusFonts=ref(font_path), editorialAcceptance=editorial,
        status='editorial-accepted; exact ZIP installed and read back',
        boundary='Independent editing, clean installation and static coverage verified. Game runtime pending.',
        packageSize=package.stat().st_size, recipe=ref(Path(__file__).resolve()),
    )
    with (output / 'build.json').open('xb') as stream:
        stream.write(encode(report))
    print(package)


def main():
    if not __debug__:
        raise RuntimeError('Package assembly requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    assert (ROOT / 'dist') in output.parents and output.parent.is_dir() and not output.exists()
    run(output)


if __name__ == '__main__':
    main()
