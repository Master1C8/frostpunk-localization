#!/usr/bin/env python3
"""Build the Romanian casing extension against the shipped cumulative bridge."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
BRIDGE_SOURCE = ROOT / 'native/locale-bridge'
BRIDGE_NAME = 'VNFrostpunkLanguages.dylib'
BASE_BRIDGE_SHA256 = '18f070f22217d2f71c098150af3ac1b0f657a7ad1bf5df74a74f712bafe6b9dd'
PATCHED_SOURCE_SHA256 = 'db02a50577d7d052f301e063d423a3f4da01d65264ab4b49cebc872cac0b3737'
BASE_BUILD_SCRIPT_SHA256 = 'd68ddd2aaea18bd107a287201c07dd754b9cc3558f2fd8b47911f7b8bea0fe69'
EXTRA_SOURCES = ('romanian_uppercase.h', 'test_romanian_uppercase.cpp')
BASE_SOURCES = (
    'runtime_hook.h', 'runtime_hook.c', 'locale_bridge.mm', 'game_launcher.c',
    'test_runtime_hook.c', 'hook_fixture.s',
)


def digest(data):
    return sha256(data).hexdigest()


def build(predecessor, output):
    if output.exists() or not output.is_relative_to(ROOT / 'dist') or output == ROOT / 'dist':
        raise ValueError('Use a new output directory under dist/')
    receipt = json.loads(predecessor.read_bytes())
    library = predecessor.with_name(BRIDGE_NAME)
    if receipt['artifacts'][BRIDGE_NAME] != BASE_BRIDGE_SHA256 or digest(library.read_bytes()) != BASE_BRIDGE_SHA256:
        raise ValueError('Predecessor bridge differs from the shipped build')
    if set(receipt['sourceSha256']) != set(BASE_SOURCES):
        raise ValueError('Predecessor source inventory differs from the shipped build')
    raw = {name: (predecessor.parent / 'source' / name).read_bytes() for name in BASE_SOURCES}
    if {name: digest(data) for name, data in raw.items()} != receipt['sourceSha256']:
        raise ValueError('Predecessor bridge source hash mismatch')
    build_source = (BRIDGE_SOURCE / 'build.py').read_bytes()
    if digest(build_source) != BASE_BUILD_SCRIPT_SHA256:
        raise ValueError('Shared bridge build script differs from the validated recipe')
    source_list_end = b"'test_runtime_hook.c','hook_fixture.s']"
    if build_source.count(source_list_end) != 1:
        raise ValueError('Expected one source inventory in the bridge build script')
    extras = b''.join(b"," + repr(name).encode('ascii') for name in EXTRA_SOURCES)
    raw['build.py'] = build_source.replace(source_list_end, source_list_end[:-1] + extras + b']')
    raw.update({name: (BRIDGE_SOURCE / name).read_bytes() for name in EXTRA_SOURCES})

    recipe = output / 'recipe'
    recipe.mkdir(parents=True)
    for name, data in raw.items():
        with (recipe / name).open('xb') as stream:
            stream.write(data)
    subprocess.run(['/usr/bin/patch', '-p1', '-F', '0', '-i',
                    str(BRIDGE_SOURCE / 'romanian_uppercase.patch')], cwd=recipe, check=True)
    if digest((recipe / 'locale_bridge.mm').read_bytes()) != PATCHED_SOURCE_SHA256:
        raise ValueError('Patched bridge differs from the validated Romanian source')

    destination = output / 'build'
    subprocess.run([sys.executable, '-B', str(recipe / 'build.py'), '--output',
                    str(destination)], check=True)
    test = output / 'test_romanian_uppercase'
    subprocess.run(['clang++', '-arch', 'x86_64', '-mmacosx-version-min=11.0', '-std=c++17',
                    '-O2', '-Wall', '-Wextra', '-Werror', str(destination / 'source' / EXTRA_SOURCES[1]),
                    '-o', str(test)], check=True)
    tested = subprocess.check_output([str(test)])
    with (output / 'unit-test.txt').open('xb') as stream:
        stream.write(tested)
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(destination / BRIDGE_NAME)], check=True)
    print(tested.decode('ascii').strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--predecessor-build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(args.predecessor_build.resolve(strict=True), args.output.resolve())


if __name__ == '__main__':
    main()
