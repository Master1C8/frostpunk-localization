"""Preserve the two stock Playfair atlases and add the archived Greek QA page."""
import hashlib
import io
import json
import struct
from pathlib import Path
from zipfile import ZipFile

from build_windows_locale_catalog import decoded_data, read_index
from frostpunk_archive_overlay import engine_gzip
from frostpunk_assets import digest, parse_lang
from frostpunk_language_pack import filename_hash, parse_pack
from verify_id_corpus_fonts import GLYPH, bitmap, measure

WORK = Path(__file__).resolve().parent
PAGE_STRIDE = 4096 * 4


def pages(raw, heights):
    base = 12 + 4 * len(heights)
    return memoryview(raw)[base:base + sum(heights) * PAGE_STRIDE]


def main():
    directory = WORK / 'greek-playfair-qa-input'
    pin = json.loads((directory / 'receipt.json').read_bytes())
    donor_packed = (directory / 'playfair.ttf.binfont').read_bytes()
    key = filename_hash(pin['record'])
    if digest(donor_packed) != pin['sha256']:
        raise ValueError('Greek QA font payload changed')
    donor = decoded_data(io.BytesIO(donor_packed),
                         (key, len(donor_packed), pin['decodedBytes'], 0, pin['flag']))
    if digest(donor) != pin['decodedSha256']:
        raise ValueError('Greek QA decoded font changed')
    mac = WORK / 'restored-macos/Frostpunk.app/Contents/Resources'
    with (mac / 'common.dat').open('rb') as stock:
        mac_stock = decoded_data(stock, read_index((mac / 'common.idx').read_bytes())[key])
    asset = WORK / 'inputs/frostpunk-gog-windows-1.6.1-vn-14.zip'
    with ZipFile(asset) as archive, (WORK / 'windows-stock/common.dat').open('rb') as stock:
        win_stock = decoded_data(stock, read_index(archive.read('Localization/payload/common.idx'))[key])
    expected = ['dbc11beca3cbe3589da316a8a92e55e54b33333e7bc24269bf26b44c94f85112',
                '91c96542f7b0b47ed398fdcd5d7bde684696d76b40710d6b7e5236bcc15f9348']
    if [digest(raw) for raw in (mac_stock, win_stock)] != expected:
        raise ValueError('Platform Playfair originals differ from pinned hashes')
    mac_heights, mac_rows, mac_tail = bitmap(mac_stock)
    donor_heights, donor_rows, donor_tail = bitmap(donor)
    win_heights, win_rows, win_tail = bitmap(win_stock)
    mac_pixels, donor_pixels, win_pixels = (pages(raw, heights) for raw, heights in (
        (mac_stock, mac_heights), (donor, donor_heights), (win_stock, win_heights)))
    added = donor_rows.keys() - mac_rows.keys()
    new_page = len(mac_heights)
    if (donor[:8] != mac_stock[:8] or donor[:8] != win_stock[:8]
            or donor_tail != mac_tail or donor_tail != win_tail
            or donor_heights[:-1] != mac_heights or donor_pixels[:len(mac_pixels)] != mac_pixels
            or any(donor_rows.get(code) != row for code, row in mac_rows.items())
            or not added or any(donor_rows[code][8] != new_page for code in added)):
        raise ValueError('QA donor differs outside the additive glyph page')
    win_new = dict(win_rows)
    for code in added - win_rows.keys():
        row = donor_rows[code]
        win_new[code] = (*row[:8], len(win_heights), row[9])
    new_heights = (*win_heights, donor_heights[-1])
    windows = b''.join((win_stock[:8], struct.pack(f'<{len(new_heights)+1}I', len(new_heights), *new_heights),
                        win_pixels, donor_pixels[len(mac_pixels):],
                        struct.pack('<I', len(win_new)),
                        b''.join(GLYPH.pack(*win_new[code]) for code in sorted(win_new)),
                        win_stock[-12:]))
    heights, rows, tail = bitmap(windows)
    if (heights != new_heights or rows != win_new or tail != win_tail
            or pages(windows, heights)[:len(win_pixels)] != win_pixels):
        raise ValueError('Windows donor extension did not preserve the stock atlas')
    catalog = json.loads((WORK / 'candidate-locale-catalog/catalog.json').read_bytes())
    pack_path = WORK / 'candidate-locale-catalog' / catalog['el']['filename']
    pack = pack_path.read_bytes()
    if hashlib.sha256(pack).hexdigest() != catalog['el']['sha256']:
        raise ValueError('Greek corpus changed')
    corpus = parse_lang(parse_pack(pack)['lang'])
    import unicodedata
    letters = {c for row in corpus for c in row['value'] if 'GREEK' in unicodedata.name(c, '')
               and unicodedata.category(c).startswith(('L', 'M'))}
    result = {'stockDecodedSha256': dict(zip(('macos','windows'), expected)),
              'originalGlyphsPreserved': {'macos':len(mac_rows),'windows':len(win_rows)},
              'addedGreekQAGlyphs':len(added), 'greekCorpusSha256':catalog['el']['sha256'],
              'mappedGreekCorpusCodepoints':len(letters), 'platforms':{}}
    for platform, raw, packed in (('macos', donor, donor_packed), ('windows', windows, engine_gzip(windows))):
        coverage = measure(raw, {'Greek corpus':letters, 'space and NBSP':{' ', '\u00a0'}})
        if any(entry['missing'] for entry in coverage['coverage'].values()):
            raise ValueError(f'{platform} atlas has an unresolved glyph')
        if decoded_data(io.BytesIO(packed), (key,len(packed),len(raw),0,1)) != raw:
            raise ValueError(f'{platform} atlas failed compressed readback')
        result['platforms'][platform] = {'decodedSha256':digest(raw),'sha256':digest(packed),
                                         'decodedBytes':len(raw),'compressedBytes':len(packed),'flag':1}
        with (directory / (platform + '.binfont')).open('xb') as f:
            f.write(packed)
    with (directory / 'verified-extension.json').open('x') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
