"""Rebuild the Mac localization append from pinned stock and accepted locale sources."""
import io
import json
from pathlib import Path
import runpy
import struct
from contextlib import ExitStack

from build_windows_locale_catalog import decoded_data, read_index
from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_assets import digest, read_payload
from frostpunk_custom_locales import add_autonyms
from frostpunk_language_pack import add_pack_to_localizations, filename_hash

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[1]
RES = 'Contents/Resources/'
STEM = 'localizations'
EXTENSIONS = ('.dat', '.idx', '.str')
ADDED_ORDER = ('bg', 'el', 'fil', 'he', 'sr', 'sw')


def main():
    helpers = runpy.run_path(str(WORK/'build-windows-text-catalog.py'))
    pinned_zip, labels = helpers['open_verified'], helpers['language_labels']
    catalog = json.loads((WORK/'candidate-locale-catalog/catalog.json').read_bytes())
    pinned = json.loads((ROOT/'archival-deliveries-20261129.json').read_bytes())['inputs'][0]
    recovered = json.loads((WORK/'resume.json').read_bytes())['recoveredInputs']
    he = 'frostpunk-he-qa-overlay.zip'
    sr = 'frostpunk-sr-qa-layout-and-law-v3.zip'
    sr_acceptance = json.loads((ROOT/'localization/qa/acceptance-2026-11-28/sr.json').read_bytes())
    sr_hash, = [row['sha256'] for row in sr_acceptance['packages'] if Path(row['path']).name == sr]
    stock = WORK/'restored-macos/Frostpunk.app'/RES
    names = tuple(STEM+extension for extension in EXTENSIONS)
    files = {name:(stock/name).read_bytes() for name in names}
    size = len(files[STEM+'.dat'])
    with ExitStack() as stack:
        baseline = pinned_zip(stack,pinned['asset'],pinned['archiveSha256'])
        expected = json.loads(baseline.read('manifest.json'))['files']
        if any(digest(data)!=expected[RES+name]['source'] for name,data in files.items()):
            raise ValueError('Original Mac localization archive differs from the owned stock')
        original_labels = labels(baseline,'payload/',size)
        old_index = read_index(baseline.read('payload/localizations.idx'))
        row = old_index[filename_hash('fonts.config')]
        if row[3]<size:
            raise ValueError('The old Mac release did not declare its additional fonts')
        prior_font_bytes = decoded_data(io.BytesIO(baseline.read('payload/localizations.dat.append')),
                                        (*row[:3],row[3]-size,row[4]))
        hebrew = pinned_zip(stack,he,recovered[he]['sha256'])
        supplemental = labels(hebrew,RES)
        serbian = pinned_zip(stack,sr,sr_hash)
        identity = json.loads(serbian.read('manifest.json'))['identity']
        supplemental[identity['name']] = identity['nativeName']
    by_id = {row['runtimeName']:row for row in catalog.values()}
    previous_order = [name for name in original_labels if name in by_id]
    order = previous_order + [catalog[code]['runtimeName'] for code in ADDED_ORDER]
    if set(order)!=by_id.keys() or len(order)!=20:
        raise ValueError('Locale picker labels do not cover the accepted product')
    labels_data = [dict(name=name, guidHex=by_id[name]['guid'],
                        nativeName=original_labels[name] if name in original_labels else supplemental[name])
                   for name in order]
    rows = {row['name']:row for row in records_from_bytes(files,STEM)}
    with io.BytesIO(files[STEM+'.dat']) as dat:
        english = read_payload(dat,rows['english.lang'])
        raw_fonts = read_payload(dat,rows['fonts.config'])
    fonts = set(raw_fonts[4:-1].split(b'\0'))
    base_count, = struct.unpack_from('<I',raw_fonts)
    if len(fonts)!=base_count or not raw_fonts.endswith(b'\0'):
        raise ValueError('Original font registry differs')
    prior_count, = struct.unpack_from('<I',prior_font_bytes)
    prior_fonts = set(prior_font_bytes[4:-1].split(b'\0'))
    if not prior_font_bytes.endswith(b'\0') or not fonts<=prior_fonts or len(prior_fonts)!=prior_count:
        raise ValueError('Previously published Mac font registry differs')
    fonts = prior_fonts
    new_fonts = json.loads((WORK/'candidate-unique-font-inputs/index.json').read_bytes())
    additions = {b'\x01'+Path(font).name.removesuffix('.binfont').encode() for font in new_fonts}
    if fonts & additions or len(additions)!=12:
        raise ValueError('Unexpected additional font registry names')
    fonts |= additions
    overrides = {'english.lang':add_autonyms(english,labels_data),
                 'fonts.config':struct.pack('<I',len(fonts))+b'\0'.join(sorted(fonts))+b'\0'}
    packs = {row['filename']:row['sha256'] for row in catalog.values()}
    for name in sorted(overrides.keys() | packs.keys(), key=filename_hash):
        if name in overrides:
            files = append_overrides(files,STEM,{name:overrides[name]})
        else:
            pack = (WORK/'candidate-locale-catalog'/name).read_bytes()
            if digest(pack)!=packs[name]:
                raise ValueError(f'Accepted locale pack differs: {name}')
            files = add_pack_to_localizations(files,pack,name)
    out = WORK/'candidate-macos-text'
    out.mkdir()
    for name in names:
        raw = files[name]
        if name.endswith('.dat'):
            name += '.append'
            raw = raw[size:]
        (out/name).write_bytes(raw)
    print('Rebuilt the macOS text append and the English picker from 20 accepted packs')


if __name__=='__main__':
    main()
