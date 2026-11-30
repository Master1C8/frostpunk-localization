"""Prepare exact locale and font declarations for both Frostpunk base builds."""
from collections import defaultdict
from contextlib import ExitStack
import gzip
import hashlib
import io
import json
from pathlib import Path
import struct
from zipfile import ZipFile

from build_windows_locale_catalog import configured_project, decoded_data, read_index
from frostpunk_assets import digest
from frostpunk_custom_locales import SOURCE_NAMES, project_font_rules
from frostpunk_language_pack import filename_hash

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[1]
INPUTS = WORK / 'inputs'
PROJECT_ID = filename_hash('project.configbin')
SERBIAN = 'dist/screenshot-qa-sequential-20261126/sr/SerbianVN-candidate/Frostpunk.app/Contents/Resources/common.'


def open_pinned(stack, name, expected):
    path = INPUTS / name
    with path.open('rb') as file:
        if hashlib.file_digest(file, 'sha256').hexdigest() != expected:
            raise ValueError(f'Input differs: {name}')
    return stack.enter_context(ZipFile(path))


def read_overlay_project(zipped, prefix, stock_size=None):
    index = read_index(zipped.read(prefix + 'common.idx'))
    appended = zipped.read(prefix + 'common.dat.append')
    start = stock_size if stock_size is not None else max(row[3]+row[1] for row in index.values()) - len(appended)
    item = index[PROJECT_ID]
    local_offset = item[3] - start
    if local_offset < 0 or local_offset + item[1] > len(appended):
        raise ValueError('Project configuration is outside the sealed append')
    return decoded_data(io.BytesIO(appended), (*item[:3], local_offset, item[4]))


def read_indexed_serbian(stack, exact, locator, stock_size):
    files = {}
    with gzip.open(exact.open(locator['indexes']['primary']['path']), 'rt') as source:
        for line in source:
            if SERBIAN not in line:
                continue
            raw = json.loads(line)
            if raw['path'] in (SERBIAN+'idx', SERBIAN+'dat'):
                files[Path(raw['path']).suffix] = raw
    containers = {}

    def archive(node):
        name = Path(node['path']).name
        expected = locator['variantAssets'][name]['sha256']
        if node['archiveSha256'] != expected:
            raise ValueError(f'Unexpected variant block owner: {name}')
        if name not in containers:
            containers[name] = open_pinned(stack, name, expected)
        return containers[name]

    def read(node):
        raw = archive(node).read(node['member'])
        if digest(raw) != Path(node['member']).name:
            raise ValueError('Invalid content-addressed recovery block')
        return raw

    index_rule = files['.idx']
    archive_idx = read(index_rule['source'])
    if digest(archive_idx) != index_rule['sha256']:
        raise ValueError('Recovered Serbian index differs')
    item = read_index(archive_idx)[PROJECT_ID]
    data_rule = files['.dat']['source']
    parts = data_rule['parts']
    if data_rule['kind'] != 'concatenation' or parts[0] != {'kind':'stock','path':'Contents/Resources/common.dat'}:
        raise ValueError('Unexpected Serbian archive layout')
    current = stock_size
    for node in parts[1:]:
        block_size = archive(node).getinfo(node['member']).file_size
        if current <= item[3] and item[3] + item[1] <= current + block_size:
            return decoded_data(io.BytesIO(read(node)), (*item[:3], item[3]-current, item[4]))
        current += block_size
    raise ValueError('Serbian project is missing from the indexed archive append')


def namestring(data, pos):
    if data[pos] != 1:
        raise ValueError('Unexpected NameString encoding')
    end = data.index(0, pos+1)
    return data[pos+1:end].decode('ascii'), end+1


def extract_rules(data, stock):
    stock_fonts = project_font_rules(stock)
    if data[:35] != stock[:35] or data[39:146] != stock[39:146]:
        raise ValueError('Changed stock project header')
    count, = struct.unpack_from('<I',data,35)
    pos = 146
    names = []
    for _ in range(count-len(SOURCE_NAMES)):
        name, pos = namestring(data,pos)
        names.append(name)
    if len(set(names)) != len(names) or data[pos:pos+13] != stock[146:159]:
        raise ValueError('Invalid custom name table')
    font_count, = struct.unpack_from('<I',data,pos+13)
    start = pos+17
    if data[start:start+2930] != stock[163:3093]:
        raise ValueError('Changed stock font entries')
    pos = start+2930
    rules = defaultdict(dict)
    for _ in range(font_count-len(stock_fonts)):
        first = pos
        name, pos = namestring(data,pos)
        role, pos = namestring(data,pos)
        face, pos = namestring(data,pos)
        pos += 32
        if name not in names or role in rules[name]:
            raise ValueError(f'Unknown or duplicate custom font rule: {name} {role}')
        rules[name][role] = (face, data[first:pos])
    if data[pos:] != stock[3093:] or set(names) != rules.keys():
        raise ValueError('Changed project suffix or missing custom font declaration')
    return names, rules


def main():
    candidate = json.loads((WORK/'candidate-locale-catalog/catalog.json').read_bytes())
    expected_names = {row['runtimeName'] for row in candidate.values()}
    stock_rules = json.loads((ROOT/'localization/discovery/installation.json').read_bytes())['files']
    stock_size, = (row['size'] for row in stock_rules if row['path'].endswith('/common.dat'))
    context = json.loads((ROOT/'archival-sources.json').read_bytes())
    locator = json.loads((ROOT/'archival-exact-copies-20261129.json').read_bytes())
    release = json.loads((ROOT/'archival-deliveries-20261129.json').read_bytes())['inputs'][0]
    former = json.loads((WORK/'resume.json').read_bytes())['recoveredInputs']
    with ExitStack() as stack:
        zip_context = open_pinned(stack, context['asset'], context['archiveSha256'])
        inventory = zip_context.read(context['inventoryMember'])
        if digest(inventory) != context['inventorySha256']:
            raise ValueError('Archived stock context inventory differs')
        name = 'localization/assets/common/project.configbin'
        source_pin = json.loads(inventory)['groups']['build-context'][name]
        source_mac = zip_context.read(source_pin.get('member',name))
        if digest(source_mac) != source_pin['sha256']:
            raise ValueError('Archived Mac stock project differs')
        zip_release = open_pinned(stack, release['asset'],release['archiveSha256'])
        source_release = read_overlay_project(zip_release,'payload/',stock_size)
        hebrew = 'frostpunk-he-qa-overlay.zip'
        zip_hebrew = open_pinned(stack, hebrew, former[hebrew]['sha256'])
        source_hebrew = read_overlay_project(zip_hebrew,'Contents/Resources/')
        copies = open_pinned(stack, locator['asset'],locator['archiveSha256'])
        source_serbian = read_indexed_serbian(stack,copies,locator,stock_size)
    original_order, published = extract_rules(source_release,source_mac)
    qa_order, omitted = extract_rules(source_hebrew,source_mac)
    _, serbian = extract_rules(source_serbian,source_mac)
    chosen = dict(omitted)
    chosen.update(published)
    chosen['SerbianVN'] = serbian['SerbianVN']
    order = original_order + [name for name in qa_order if name not in published] + ['SerbianVN']
    if set(order) != expected_names or chosen.keys() != expected_names:
        raise ValueError('Font declarations do not cover the exact 20 runtime identities')
    bitmap_rules = [data for name in order for _,data in chosen[name].values()]
    count = struct.pack('<I',len(order)+len(SOURCE_NAMES))
    names = b''.join(b'\1'+name.encode('ascii')+b'\0' for name in order)
    fonts = struct.pack('<I',37+len(bitmap_rules)) + source_mac[163:3093] + b''.join(bitmap_rules)
    compiled_mac = source_mac[:35]+count+source_mac[39:146]+names+source_mac[146:159]+fonts+source_mac[3093:]
    source_win = (WORK/'windows-stock/project.configbin').read_bytes()
    compiled_win = configured_project(source_win,source_mac,compiled_mac,order)
    if extract_rules(compiled_mac,source_mac) != (order,chosen):
        raise ValueError('Mac project declaration readback differs')
    output = WORK/'candidate-project-bindings'
    output.mkdir()
    for name, raw in (('macos',compiled_mac),('windows',compiled_win)):
        (output/(name+'.configbin')).write_bytes(raw)
    receipt = {'compileOnly':True,'locales':order,'fontRules':{
        name:{role:face for role,(face,_) in chosen[name].items()} for name in order},
        'macosSha256':digest(compiled_mac),'windowsSha256':digest(compiled_win)}
    (output/'manifest.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
    print(f'Prepared and read back {len(order)} locale declarations and {len(bitmap_rules)} custom font rules')


if __name__ == '__main__':
    main()
