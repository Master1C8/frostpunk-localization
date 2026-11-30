"""Recover the uniquely named font assets used by the six added language declarations."""
from contextlib import ExitStack
import gzip
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from build_windows_locale_catalog import decoded_data, read_index
from frostpunk_assets import digest, names_from_str
from frostpunk_language_pack import filename_hash

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[1]
INPUTS = WORK/'inputs'
QA = 'dist/screenshot-qa-sequential-20261126/'
RESOURCES = '/Frostpunk.app/Contents/Resources/common.'
DONORS = {'hebrew-branch': QA+'he/HebrewVN-candidate'+RESOURCES,
          'serbian-branch': QA+'sr/SerbianVN-candidate'+RESOURCES}


def open_pinned(stack, filename, sha):
    path = INPUTS/filename
    with path.open('rb') as member:
        if hashlib.file_digest(member,'sha256').hexdigest() != sha:
            raise ValueError(f'Archive fingerprint differs: {filename}')
    return stack.enter_context(ZipFile(path))


def main():
    rule_set = json.loads((WORK/'candidate-project-bindings/manifest.json').read_bytes())['fontRules']
    target = {'hebrew-branch':{'BulgarianVN','HebrewVN'}, 'serbian-branch':{'SerbianVN'}}
    assets = {category:{'fonts/'+filename.lower()+'.binfont' for language in languages
                       for role,filename in rule_set[language].items() if role.lower()!=filename.lower()}
              for category,languages in target.items()}
    manifest = json.loads((ROOT/'archival-exact-copies-20261129.json').read_bytes())
    installation = json.loads((ROOT/'localization/discovery/installation.json').read_bytes())['files']
    stock_size, = (fi['size'] for fi in installation if fi['path'].endswith('/Resources/common.dat'))
    previous_macos,previous_windows = json.loads((ROOT/'archival-deliveries-20261129.json').read_bytes())['inputs']
    needed = {root+extension for root in DONORS.values() for extension in ('idx','str','dat')}
    packed, report = {}, {}
    with ExitStack() as stack:
        indexes = open_pinned(stack,manifest['asset'],manifest['archiveSha256'])
        matches = {}
        with gzip.open(indexes.open(manifest['indexes']['primary']['path']),'rt') as rows:
            for line in rows:
                if not any(branch in line for branch in DONORS.values()):
                    continue
                entry = json.loads(line)
                if entry['path'] in needed:
                    matches[entry['path']] = entry
        if matches.keys() != needed:
            raise ValueError('Missing common archive paths: '+str(needed-matches.keys()))
        containers = {}

        def container(source):
            filename = Path(source['path']).name
            claimed = source['archiveSha256']
            expected = manifest['variantAssets'][filename]['sha256']
            if claimed!=expected:
                raise ValueError('Recovery index points to a different block archive')
            if filename not in containers:
                containers[filename] = open_pinned(stack,filename,expected)
            return containers[filename]

        def checked_member(source):
            raw = container(source).read(source['member'])
            if digest(raw)!=Path(source['member']).name:
                raise ValueError('Recovery block hash differs')
            return raw

        def verified_file(path):
            rule = matches[path]
            raw = checked_member(rule['source'])
            if len(raw)!=rule['bytes'] or digest(raw)!=rule['sha256']:
                raise ValueError(f'Archive index or name table differs: {path}')
            return raw

        mac = open_pinned(stack,previous_macos['asset'],previous_macos['archiveSha256'])
        win = open_pinned(stack,previous_windows['asset'],previous_windows['archiveSha256'])
        existing_macos = read_index(mac.read('payload/common.idx'))
        existing_windows = read_index(win.read('Localization/payload/common.idx'))
        for branch, root in DONORS.items():
            index = read_index(verified_file(root+'idx'))
            names = names_from_str(verified_file(root+'str'))
            parts = matches[root+'dat']['source']['parts']
            if parts[0]!={'kind':'stock','path':'Contents/Resources/common.dat'}:
                raise ValueError(f'Unexpected stock prefix for {branch}')
            selected = {}
            for asset in assets[branch]:
                identity = filename_hash(asset)
                if names[identity]!=asset or identity in existing_macos or identity in existing_windows:
                    raise ValueError(f'Unexpected existing archive member: {asset}')
                selected[asset] = index[identity]
            offset = stock_size
            for source in parts[1:]:
                bound = offset + container(source).getinfo(source['member']).file_size
                matching = [name for name,row in selected.items()
                            if offset <= row[3] and row[3] + row[1] <= bound]
                if matching:
                    block = checked_member(source)
                    for name in matching:
                        row = selected.pop(name)
                        local = row[3] - offset
                        payload = block[local:local+row[1]]
                        font = decoded_data(io.BytesIO(payload),(*row[:3],0,row[4]))
                        if name in packed:
                            raise ValueError(f'Duplicate independent font: {name}')
                        packed[name] = payload
                        report[name] = {'donor':branch,'sha256':digest(payload),'decodedSha256':digest(font),
                                        'decodedBytes':len(font),'compressedBytes':len(payload),'flag':row[4]}
                offset = bound
            if selected:
                raise ValueError('Missing packed font assets: '+str(selected.keys()))
    output = WORK/'candidate-unique-font-inputs'
    output.mkdir()
    for name, payload in packed.items():
        (output/Path(name).name).write_bytes(payload)
    (output/'index.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(f'Checked {len(report)} new named font assets for collisions and exact payload decode.')


if __name__ == '__main__':
    main()
