"""Compile Windows candidate fonts, picker, and project declarations from pinned inputs."""
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
import struct
from zipfile import ZipFile

from build_windows_locale_catalog import ATLAS_NAME, COMMON_SOURCE_BYTES, decoded_data, picker_atlas, read_index
from frostpunk_archive_overlay import append_overrides, engine_gzip
from frostpunk_assets import HEADER, RECORD, digest, file_digest, read_payload
from frostpunk_archive_overlay import records_from_bytes
from frostpunk_language_pack import filename_hash
from seal_windows_locale_catalog import COMMON_DAT_SHA256

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[1]
RESOURCE = 'Localization/payload/'


def pinned_zip(stack, path, expected):
    if file_digest(path) != expected:
        raise ValueError(f'Archive fingerprint differs: {path}')
    return stack.enter_context(ZipFile(path))


def appended_record(archive, root, identity):
    index = read_index(archive.read(root+'common.idx'))
    appended = archive.read(root+'common.dat.append')
    start = max(record[3]+record[1] for record in index.values()) - len(appended)
    record = index[identity]
    offset = record[3] - start
    if offset < 0 or offset+record[1]>len(appended):
        raise ValueError('Required picker asset is outside the pinned archive append')
    return decoded_data(io.BytesIO(appended),(*record[:3],offset,record[4]))


def registry_names(files):
    rows = records_from_bytes(files,'localizations')
    record, = [row for row in rows if row['name']=='fonts.config']
    raw = read_payload(io.BytesIO(files['localizations.dat']),record)
    names = raw[4:-1].split(b'\0')
    count, = struct.unpack_from('<I',raw)
    if raw[-1:]!=b'\0' or count!=len(names) or names!=sorted(set(names)):
        raise ValueError('Malformed fonts.config')
    return set(names)


def main():
    release = json.loads((ROOT/'archival-deliveries-20261129.json').read_bytes())['inputs'][1]
    qa = json.loads((WORK/'resume.json').read_bytes())['recoveredInputs']['frostpunk-he-qa-overlay.zip']
    draft = WORK/'candidate-windows-text'
    fonts = WORK/'candidate-unique-font-inputs'
    font_infos = json.loads((fonts/'index.json').read_bytes())
    project = (WORK/'candidate-project-bindings/windows.configbin').read_bytes()
    project_info = json.loads((WORK/'candidate-project-bindings/manifest.json').read_bytes())
    if digest(project)!=project_info['windowsSha256'] or len(project_info['locales'])!=20:
        raise ValueError('Windows candidate project differs')
    stock = WORK/'windows-stock/common.dat'
    if stock.stat().st_size!=COMMON_SOURCE_BYTES or file_digest(stock)!=COMMON_DAT_SHA256:
        raise ValueError('Windows source archive fingerprint differs')
    with ExitStack() as stack:
        previous = pinned_zip(stack,WORK/'inputs'/release['asset'],release['archiveSha256'])
        reference = pinned_zip(stack,WORK/'inputs/frostpunk-he-qa-overlay.zip',qa['sha256'])
        previous_index = read_index(previous.read(RESOURCE+'common.idx'))
        prior_tail = previous.read(RESOURCE+'common.dat.append')
        prior_text = {'localizations.'+extension:previous.read(RESOURCE+'localizations.'+extension)
                      for extension in ('dat','idx','str')}
        current_text = {name:(draft/name).read_bytes() for name in prior_text}
        next_locales = {row['name']:row for row in records_from_bytes(current_text,'localizations')}
        english = read_payload(io.BytesIO(current_text['localizations.dat']),next_locales['english.lang'])
        from frostpunk_assets import parse_lang
        labels = [x['value'] for x in parse_lang(english)
                  if x['key'].startswith('UI/Menu/Settings/LanguageNames/') and x['key'].endswith('VN')]
        if len(labels)!=20:
            raise ValueError('Windows picker label inventory differs')
        required = {ord(c) for label in labels for c in label if not c.isspace()}
        picker_id = filename_hash(ATLAS_NAME)
        old_picker = appended_record(previous,RESOURCE,picker_id)
        new_picker_reference = appended_record(reference,'Contents/Resources/',picker_id)
    packed_fonts = {}
    for name, meta in font_infos.items():
        raw = (fonts/Path(name).name).read_bytes()
        if digest(raw)!=meta['sha256'] or len(raw)!=meta['compressedBytes']:
            raise ValueError(f'Independent font payload differs: {name}')
        packed_fonts[name] = (raw,meta['decodedBytes'],meta['flag'])
    picker = picker_atlas(old_picker,new_picker_reference,required)
    updates = {filename_hash('project.configbin'):(engine_gzip(project),len(project),1)}
    if picker is not None:
        updates[picker_id]=picker
    for name, data in packed_fonts.items():
        identity=filename_hash(name)
        if identity in previous_index or identity in updates:
            raise ValueError(f'Independent font identity collides: {name}')
        updates[identity]=data
    greek_dir = WORK/'greek-playfair-qa-input'
    greek_pin = json.loads((greek_dir/'verified-extension.json').read_bytes())['platforms']['windows']
    greek = (greek_dir/'windows.binfont').read_bytes()
    if digest(greek)!=greek_pin['sha256'] or len(greek)!=greek_pin['compressedBytes']:
        raise ValueError('Verified Greek Playfair extension changed')
    greek_id = filename_hash('fonts/playfair.ttf.binfont')
    if greek_id in updates or greek_id not in previous_index:
        raise ValueError('Unexpected Greek Playfair archive identity')
    updates[greek_id]=(greek,greek_pin['decodedBytes'],greek_pin['flag'])
    prior_registry = registry_names(prior_text)
    new_registry = {b'\1'+Path(name).name.removesuffix('.binfont').encode() for name in packed_fonts}
    if prior_registry & new_registry:
        raise ValueError('New font was already in the previous registry')
    joined = sorted(prior_registry|new_registry)
    current_text = append_overrides(current_text,'localizations',{
        'fonts.config':struct.pack('<I',len(joined))+b'\0'.join(joined)+b'\0',
    })
    if registry_names(current_text)!=set(joined):
        raise ValueError('Compiled font registry readback differs')
    payload = bytearray()
    result = {}
    for identity in sorted(previous_index.keys()|updates.keys()):
        if identity in updates:
            raw,size,flag = updates[identity]
        else:
            prior = previous_index[identity]
            if prior[3]<COMMON_SOURCE_BYTES:
                result[identity]=prior
                continue
            offset = prior[3]-COMMON_SOURCE_BYTES
            raw = prior_tail[offset:offset+prior[1]]
            if len(raw)!=prior[1]:
                raise ValueError('Previous Windows archive has an out-of-range append')
            size,flag = prior[2],prior[4]
        result[identity]=(identity,len(raw),size,COMMON_SOURCE_BYTES+len(payload),flag)
        payload.extend(raw)
    index = HEADER+struct.pack('<Q',len(result))+b''.join(RECORD.pack(*row) for row in result.values())
    if read_index(index)!=result:
        raise ValueError('Windows resource index readback differs')
    with stock.open('rb') as file:
        install_hash = hashlib.file_digest(file,'sha256')
    install_hash.update(payload)
    output = WORK/'candidate-windows-resources-greek'
    output.mkdir()
    (output/'common.idx').write_bytes(index)
    (output/'common.dat.append').write_bytes(payload)
    for name, raw in current_text.items():
        (output/name).write_bytes(raw)
    (output/'receipt.json').write_text(json.dumps({
        'status':'compile-only project, data, and fonts',
        'commonSourceSha256':COMMON_DAT_SHA256,'commonTargetSha256':install_hash.hexdigest(),
        'commonPayloadSha256':digest(payload),'requiredPickerGlyphs':len(required),
        'greekPlayfairExtensionSha256':greek_pin['sha256'],'newNamedFonts':sorted(packed_fonts),'locales':20},indent=2)+'\n')
    print(f'Compiled Windows overlay with {len(packed_fonts)} new fonts and {len(required)} required picker glyphs.')


if __name__=='__main__':
    main()
