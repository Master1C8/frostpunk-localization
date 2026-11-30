"""Stage a compact macOS common archive append with the 20-language font bindings."""
from contextlib import ExitStack
import io
import json
from pathlib import Path
import runpy
import struct

from build_windows_locale_catalog import ATLAS_NAME, decoded_data, picker_atlas, read_index
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import HEADER, RECORD, digest, names_from_str, parse_lang
from frostpunk_language_pack import filename_hash
from frostpunk_vi_picker_font import GLYPH, WIDTH

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[1]


def padding_size(stem):
    files = json.loads((ROOT/'localization/discovery/installation.json').read_bytes())['files']
    size, = (row['size'] for row in files if row['path'].endswith('/Resources/'+stem+'.dat'))
    return size


def read_labels():
    text = WORK/'candidate-macos-text'
    idx = read_index((text/'localizations.idx').read_bytes())
    record = idx[filename_hash('english.lang')]
    offset = record[3] - padding_size('localizations')
    if offset < 0:
        raise ValueError('Fallback is outside the macOS append')
    raw = (text/'localizations.dat.append').read_bytes()
    fallback = decoded_data(io.BytesIO(raw), (*record[:3],offset,record[4]))
    labels = {row['key'].split('/')[-1]:row['value'] for row in parse_lang(fallback)
              if row['key'].startswith('UI/Menu/Settings/LanguageNames/') and row['key'].endswith('VN')}
    return labels


def glyph_codes(atlas):
    _, _, pages = struct.unpack_from('<3I',atlas)
    start = 12 + pages*4 + WIDTH*4*sum(struct.unpack_from(f'<{pages}I',atlas,12))
    count, = struct.unpack_from('<I',atlas,start)
    result = {row[7] for row in GLYPH.iter_unpack(memoryview(atlas)[start+4:-12])}
    if len(result)!=count:
        raise ValueError('Picker glyph table count differs')
    return result


def main():
    imported = runpy.run_path(str(WORK/'build-windows-resource-candidate-greek.py'))
    pinned_zip, appended_record = imported['pinned_zip'], imported['appended_record']
    project_info = json.loads((WORK/'candidate-project-bindings/manifest.json').read_bytes())
    labels = read_labels()
    if set(labels)!=set(project_info['locales']) or len(labels)!=20:
        raise ValueError('macOS picker and project language identities differ')
    project = (WORK/'candidate-project-bindings/macos.configbin').read_bytes()
    if digest(project)!=project_info['macosSha256']:
        raise ValueError('macOS compiled project fingerprint differs')
    labels_required = {ord(c) for label in labels.values() for c in label if not c.isspace()}
    previous = json.loads((ROOT/'archival-deliveries-20261129.json').read_bytes())['inputs'][0]
    qa = json.loads((WORK/'resume.json').read_bytes())['recoveredInputs']['frostpunk-he-qa-overlay.zip']
    picker_id = filename_hash(ATLAS_NAME)
    with ExitStack() as stack:
        prior = pinned_zip(stack,WORK/'inputs'/previous['asset'],previous['archiveSha256'])
        reference = pinned_zip(stack,WORK/'inputs/frostpunk-he-qa-overlay.zip',qa['sha256'])
        original_index = read_index(prior.read('payload/common.idx'))
        original_names = names_from_str(prior.read('payload/common.str'))
        original_tail = prior.read('payload/common.dat.append')
        old_picker = appended_record(prior,'payload/',picker_id)
        ref_picker = appended_record(reference,'Contents/Resources/',picker_id)
        thai_font = appended_record(prior,'payload/',filename_hash('fonts/notosansthailooped.ttf.binfont'))
    if original_index.keys()!=original_names.keys():
        raise ValueError('Published macOS common archive identity mismatch')
    stock_size = padding_size('common')
    supplied = WORK/'candidate-unique-font-inputs'
    font_info = json.loads((supplied/'index.json').read_bytes())
    updates = {filename_hash('project.configbin'):(engine_gzip(project),len(project),1)}
    old_glyphs = glyph_codes(old_picker)
    picker = picker_atlas(old_picker,ref_picker,labels_required,(thai_font,))
    if picker is not None:
        packed, size, flag = picker
        checked = decoded_data(io.BytesIO(packed),(picker_id,len(packed),size,0,flag))
        if glyph_codes(checked)!=old_glyphs|labels_required:
            raise ValueError('Repacked picker lost a published or required glyph')
        updates[picker_id]=picker
    greek_dir = WORK/'greek-playfair-qa-input'
    greek_pin = json.loads((greek_dir/'verified-extension.json').read_bytes())['platforms']['macos']
    greek = (greek_dir/'macos.binfont').read_bytes()
    if digest(greek)!=greek_pin['sha256'] or len(greek)!=greek_pin['compressedBytes']:
        raise ValueError('Verified Greek Playfair extension changed')
    greek_id = filename_hash('fonts/playfair.ttf.binfont')
    if greek_id in updates or greek_id not in original_index:
        raise ValueError('Unexpected Greek Playfair archive identity')
    updates[greek_id]=(greek,greek_pin['decodedBytes'],greek_pin['flag'])
    names = dict(original_names)
    for name, pin in font_info.items():
        key = filename_hash(name)
        if key in names:
            raise ValueError(f'Existing macOS resource identity: {name}')
        data = (supplied/Path(name).name).read_bytes()
        if digest(data)!=pin['sha256'] or len(data)!=pin['compressedBytes']:
            raise ValueError(f'Changed candidate font asset: {name}')
        names[key]=name
        updates[key]=(data,pin['decodedBytes'],pin['flag'])
    tail = bytearray()
    compiled_index = {}
    for identity in sorted(names):
        if identity in updates:
            data, size, flag = updates[identity]
        else:
            row = original_index[identity]
            offset = row[3]-stock_size
            if offset < 0:
                if row[3]+row[1]>stock_size:
                    raise ValueError('Published stock row crosses archive append')
                compiled_index[identity]=row
                continue
            data = original_tail[offset:offset+row[1]]
            if len(data)!=row[1]:
                raise ValueError('Truncated published macOS append')
            size, flag = row[2],row[4]
        compiled_index[identity]=(identity,len(data),size,stock_size+len(tail),flag)
        tail.extend(data)
    head = HEADER+struct.pack('<Q',len(compiled_index))
    idx = head+b''.join(RECORD.pack(*row) for row in compiled_index.values())
    named = bytearray(head)
    for key in sorted(names):
        name = names[key].encode('utf-8')
        named.extend(struct.pack('<II',key,len(name))+name)
    if read_index(idx)!=compiled_index or names_from_str(named)!=names:
        raise ValueError('Compiled macOS common archive did not read back')
    out = WORK/'candidate-macos-common-greek'
    out.mkdir()
    data = {'common.dat.append':tail,'common.idx':idx,'common.str':named}
    for filename, raw in data.items():
        (out/filename).write_bytes(raw)
    receipt={'stockSize':stock_size,'localeIdentities':sorted(labels),
             'greekPlayfairExtensionSha256':greek_pin['sha256'],'namedFontAssets':sorted(font_info),'pickerGlyphsAdded':sorted(labels_required-old_glyphs),
             'requiredPickerGlyphs':len(labels_required),'memberSha256':{k:digest(v) for k,v in data.items()},
             'validation':'append readback only, awaiting complete checked macOS stock app'}
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
    print(f'Staged macOS common append ({len(tail)} bytes), checked {len(font_info)} added named fonts and {len(labels_required)} picker glyphs.')


if __name__=='__main__':
    main()
