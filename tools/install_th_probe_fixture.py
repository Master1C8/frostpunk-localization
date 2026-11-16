#!/usr/bin/env python3
"""Assemble a disposable Thai probe bundle. Never launches or touches a profile."""
import argparse
import bisect
import hashlib
import io
import struct
import subprocess
from zipfile import ZipFile

from build_es419_draft import ROOT, encode, load, sha
from build_th_bitmap_probe import BASE_RECEIPT
from build_th_probe import CONFIG, DESCRIPTOR, pinned
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import HEADER, RECORD, archive_records, names_from_str, read_payload
from frostpunk_language_pack import filename_hash
from ru_vn_installer import require_closed, sha as file_sha, state, verify_signature

RESOURCES = 'Contents/Resources'


def common_updates(resources, config, font_name, font_data):
    idx = bytearray((resources/'common.idx').read_bytes())
    names = names_from_str((resources/'common.str').read_bytes())
    ids = list(names)
    old = archive_records(resources, 'common')
    assert ids == [filename_hash(row['name']) for row in old] == sorted(ids)
    identity = filename_hash(font_name)
    if identity in names:
        raise ValueError('Candidate font already present or archive hash collision')
    project, = [row for row in old if row['name'] == 'project.configbin']
    offset = (resources/'common.dat').stat().st_size
    assert project['compressionFlag'] == 1
    config_tail = engine_gzip(config)
    font_tail = engine_gzip(font_data)
    struct.pack_into('<QQQ', idx, 11+project['ordinal']*RECORD.size+4, len(config_tail), len(config), offset)
    pos = bisect.bisect_left(ids, identity)
    idx_pos = 11 + pos*RECORD.size
    names[identity] = font_name
    prefix = HEADER + struct.pack('<Q', len(names))
    record = RECORD.pack(identity, len(font_tail), len(font_data), offset+len(config_tail), 1)
    index = prefix + idx[11:idx_pos] + record + idx[idx_pos:]
    strings = [prefix]
    for key, name in sorted(names.items()):
        raw = name.encode('utf-8')
        strings.append(struct.pack('<II', key, len(raw)) + raw)
    return old, bytes(index), b''.join(strings), config_tail+font_tail


def main():
    if not __debug__:
        raise RuntimeError('Probe requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture', required=True)
    parser.add_argument('--bitmap', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--verify-existing', action='store_true',
                        help='Verify an already assembled and signed fixture without editing the app')
    args = parser.parse_args()
    fixture, bitmap, out = ((ROOT / item).resolve() for item in (args.fixture, args.bitmap, args.output))
    if not out.is_relative_to(ROOT/'dist') or out == ROOT/'dist':
        raise ValueError('Use a project dist directory')
    if out.exists() != args.verify_existing or (out/'receipt.json').exists():
        raise ValueError('Use a fresh directory or explicitly verify an unreceipted fixture')
    base_evidence = load(BASE_RECEIPT.read_bytes())
    bitmap_evidence = load((bitmap/'receipt.json').read_bytes())
    assert bitmap_evidence['baseReceiptSha256'] == sha(BASE_RECEIPT.read_bytes())
    candidate = {name: (bitmap/name).read_bytes() for name in bitmap_evidence['files']}
    assert all(sha(raw) == bitmap_evidence['files'][name] for name, raw in candidate.items())
    config = load(CONFIG.read_bytes())
    probe = config['probe']
    assert sha(CONFIG.read_bytes()) == base_evidence['configurationSha256']
    descriptor = (fixture/'locales.json').read_bytes()
    project = (fixture/'project.configbin').read_bytes()
    assert sha(descriptor) == base_evidence['files']['locales.json']
    assert sha(project) == base_evidence['files']['project.configbin']
    font_name = bitmap_evidence['bitmapResource']
    assert font_name == base_evidence['candidateBitmapResource']['path']
    font_data = candidate.pop(font_name)
    with ZipFile(io.BytesIO(pinned(probe['basePackage']))) as package:
        manifest = load(package.read('manifest.json'))
    base = ROOT / probe['baseApp']
    require_closed(base)
    assert state(base, manifest) == 'installed'
    verify_signature(base)
    old, index, strings, tail = common_updates(base/RESOURCES, project, font_name, font_data)
    updates = {RESOURCES+'/'+name: raw for name, raw in candidate.items()}
    updates.update({DESCRIPTOR: descriptor, RESOURCES+'/common.idx': index, RESOURCES+'/common.str': strings})

    app = out/'Frostpunk.app'
    if not args.verify_existing:
        out.mkdir()
        subprocess.run(['/bin/cp','-cRP',str(base),str(app)],check=True)
    assert app.is_dir() and not app.is_symlink()
    assert not (app/'Contents').is_symlink()
    require_closed(app)
    common_dat = RESOURCES+'/common.dat'
    if not args.verify_existing:
        for name, raw in updates.items():
            (app/name).write_bytes(raw)
        with (app/common_dat).open('ab') as stream:
            stream.write(tail)
        subprocess.run(['/usr/bin/codesign','--force','--sign','-','--timestamp=none',str(app)],check=True)
    for name, raw in updates.items():
        assert file_sha(app/name) == sha(raw)
    before = hashlib.sha256()
    with (base/RESOURCES/'common.dat').open('rb') as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b''):
            before.update(block)
    assert before.hexdigest() == manifest['files'][common_dat]['target']
    before.update(tail)
    assert before.hexdigest() == file_sha(app/common_dat)
    after = archive_records(app/RESOURCES,'common')
    by_name = {row['name']: row for row in after}
    assert by_name.keys() == {row['name'] for row in old} | {font_name}
    for row in old:
        if row['name'] != 'project.configbin':
            current = by_name[row['name']]
            assert all(row[k] == v for k,v in current.items() if k != 'ordinal')
    with (app/common_dat).open('rb') as stream:
        assert read_payload(stream, by_name['project.configbin']) == project
        assert read_payload(stream, by_name[font_name]) == font_data

    verify_signature(app)
    signature = ('Contents/MacOS/Frostpunk','Contents/_CodeSignature/CodeResources')
    changes = {name: file_sha(app/name) for name in (*updates, common_dat, *signature)}
    common_strings = RESOURCES+'/common.str'
    assert common_strings in manifest['guards']
    manifest['guards'][common_strings] = changes[common_strings]
    for name in changes.keys() - {common_strings}:
        digest = changes[name]
        manifest['files'][name]['target'] = digest
    assert state(app, manifest) == 'installed'
    receipt = {
        'status':'signed disposable fixture verified by full bundle read-back',
        'app':str(app.relative_to(ROOT)),
        'basePackage':probe['basePackage'],
        'bitmapReceiptSha256':file_sha(bitmap/'receipt.json'),
        'changedBundleFiles':changes,
        'unchangedCommonRecords':len(old)-1,
        'gameLaunches':0,
        'runtime':'not-run',
    }
    (out/'receipt.json').write_bytes(encode(receipt))
    print(out/'receipt.json')


if __name__ == '__main__':
    main()
