"""Stage Windows text and registry from checked candidate LNGP inputs for all 20 locales."""
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from build_windows_locale_catalog import MAC_ENGLISH, checked, decoded_data, english, locale_header, read_index
from build_windows_locale_probe import LANGUAGE_LABEL_PREFIX, WINDOWS_BASE, rebind
from frostpunk_archive_overlay import append_overrides, records_from_bytes
from frostpunk_assets import build_lang, digest, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale
from frostpunk_language_pack import add_pack_to_localizations, build_pack, filename_hash, parse_pack

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[1]
INPUTS = WORK/'inputs'
STEM = 'localizations'
STAFF_KEY = 'VN/Staff/Zero00'


def open_verified(stack, name, expected):
    path = INPUTS/name
    with path.open('rb') as source:
        if hashlib.file_digest(source,'sha256').hexdigest() != expected:
            raise ValueError(f'Archive digest differs: {name}')
    return stack.enter_context(ZipFile(path))


def pinned_mac_originals(stack):
    policy = json.loads((ROOT/'archival-sources.json').read_bytes())
    z = open_verified(stack,policy['asset'],policy['archiveSha256'])
    raw = z.read(policy['inventoryMember'])
    if digest(raw) != policy['inventorySha256']:
        raise ValueError('Source inventory differs')
    index = json.loads(raw)['groups']['build-context']
    source = {}
    for name in ('localization/assets/localizations/english.lang',
                 'localization/runtime/2026-10-29/FrostpunkProbe.app/Contents/Resources/localizations.str'):
        row = index[name]
        data = z.read(row.get('member',name))
        if digest(data) != row['sha256']:
            raise ValueError(f'Source member differs: {name}')
        source[Path(name).name] = data
    if digest(source['english.lang']) != MAC_ENGLISH:
        raise ValueError('Pinned English digest differs')
    return source


def language_labels(archive, resource_prefix, tail_start=None):
    index = read_index(archive.read(resource_prefix+'localizations.idx'))
    tail = archive.read(resource_prefix+'localizations.dat.append')
    if tail_start is None:
        tail_start = max(row[3]+row[1] for row in index.values()) - len(tail)
    row = index[filename_hash('english.lang')]
    offset = row[3]-tail_start
    if offset < 0:
        raise ValueError('English fallback not present in the sealed archive tail')
    table = decoded_data(io.BytesIO(tail), (*row[:3],offset,row[4]))
    return {row['key'].removeprefix(LANGUAGE_LABEL_PREFIX): row['value'] for row in parse_lang(table)
            if row['key'].startswith(LANGUAGE_LABEL_PREFIX)}


def decoded_packs(files):
    with io.BytesIO(files[STEM+'.dat']) as stream:
        return {row['name']: parse_pack(read_payload(stream,row)) for row in records_from_bytes(files,STEM)
                if row['name'].endswith('.lngp')}


def key_values(lang, amount):
    return [(row['key'],row['value']) for row in parse_lang(lang)[:amount]]


def compile_windows(stock, source_mac, selected, definitions, fallbacks, require_no_staff_key):
    original = english(stock)
    source_row_count = len(parse_lang(original))
    current = append_overrides(stock,STEM,{
        'english.lang':add_autonyms(original,[dict(name=name,guidHex=rule['guidHex'],nativeName=fallbacks[name])
                                              for name,rule in definitions.items()]),
    })
    report = {}
    registry = {}
    for code, selected_pack in selected.items():
        name = selected_pack['runtimeName']
        record_name = selected_pack['filename']
        definition = definitions[name]
        path = WORK/'candidate-locale-catalog'/record_name
        pack = parse_pack(checked(path,selected_pack['sha256']).read_bytes())
        if (name,definition['isoCode'],definition['guidHex']) != (pack['name'],code,pack['guid']):
            raise ValueError(f'Selected package registry differs: {name}')
        lang = pack['lang']
        rows = parse_lang(lang)
        removed = [row for row in rows if row['key']==STAFF_KEY]
        if removed:
            if not require_no_staff_key or code not in {'el','he'} or len(removed)!=1 or removed[0]['ordinal']<23475:
                raise ValueError(f'Unscoped staffing exception: {name}')
            kept = [row for row in rows if row['key']!=STAFF_KEY]
            lang = build_lang([dict(row,ordinal=i) for i,row in enumerate(kept)])
        picker = {row['key'].removeprefix(LANGUAGE_LABEL_PREFIX):row['value']
                  for row in rows if row['key'].startswith(LANGUAGE_LABEL_PREFIX)}
        locale = {'name':name,'nativeName':pack['nativeName'],'guidHex':pack['guid'],'isoCode':code,
                  'referenceLanguage':definition['referenceLanguage']}
        guid = check_locale(locale)
        rebound,binding = rebind(source_mac,original,lang,dict(locale,nativeName=picker.get(name,fallbacks[name])))
        rebound = add_autonyms(rebound,[dict(name=key,guidHex=rule['guidHex'],nativeName=picker.get(key,fallbacks[key]))
                                       for key,rule in definitions.items() if key!=name])
        rendered = build_pack(rebound,guid,name,pack['nativeName'])
        current = add_pack_to_localizations(current,rendered,record_name)
        report[code] = {'sha256':digest(rendered),'originalRows':source_row_count,
                        'retainedEnglishRows':len(binding['windowsOnlyRows'])+len(binding['changedWindowsRows']),
                        'unreferencedMacOnlySupplementalRows':[x['key'] for x in removed]}
        registry[name] = dict(locale,fallback=fallbacks[name],filename=record_name)
    return current, report, registry


def main():
    catalog = json.loads((WORK/'candidate-locale-catalog/catalog.json').read_bytes())
    root = WORK/'windows-stock'
    for name, sha in WINDOWS_BASE.items():
        checked(root/name,sha)
    files = {STEM+ext:(root/(STEM+ext)).read_bytes() for ext in ('.dat','.idx')}
    releases = json.loads((ROOT/'archival-deliveries-20261129.json').read_bytes())['inputs']
    previous_macos,previous_windows = releases
    overlays = json.loads((WORK/'resume.json').read_bytes())['recoveredInputs']
    he_name = 'frostpunk-he-qa-overlay.zip'
    sr_name = 'frostpunk-sr-qa-layout-and-law-v3.zip'
    input_records = json.loads((ROOT/'localization/discovery/installation.json').read_bytes())['files']
    mac_prefix, = (row['size'] for row in input_records if row['path'].endswith('/Resources/localizations.dat'))
    with ExitStack() as stack:
        originals = pinned_mac_originals(stack)
        files[STEM+'.str'] = originals[STEM+'.str']
        baseline = open_verified(stack,previous_macos['asset'],previous_macos['archiveSha256'])
        old_definitions = json.loads(baseline.read('payload/locales.json'))['languages']
        old_fallback = language_labels(baseline,'payload/',mac_prefix)
        he = open_verified(stack,he_name,overlays[he_name]['sha256'])
        definitions = json.loads(he.read('Contents/Resources/VNLocalizations/locales.json'))['languages']
        fallbacks = language_labels(he,'Contents/Resources/')
        definitions.update(old_definitions)
        fallbacks.update(old_fallback)
        sr_qa = json.loads((ROOT/'localization/qa/acceptance-2026-11-28/sr.json').read_bytes())
        sr_sha, = (row['sha256'] for row in sr_qa['packages'] if Path(row['path']).name==sr_name)
        sr = open_verified(stack,sr_name,sr_sha)
        identity = json.loads(sr.read('manifest.json'))['identity']
        definitions[identity['name']] = identity
        fallbacks[identity['name']] = identity['nativeName']
        old_windows = open_verified(stack,previous_windows['asset'],previous_windows['archiveSha256'])
        prior = decoded_packs({STEM+ext:old_windows.read('Localization/payload/'+STEM+ext)
                               for ext in ('.dat','.idx','.str')})
    if set(definitions) != {row['runtimeName'] for row in catalog.values()}:
        raise ValueError('Selected packs and source descriptors differ')
    template_name = 'ui/controls/selectionpanelcontrols.binarytemplate'
    index = read_index(checked(root/'templates.idx','022e17d6e1c3fa4aa96a99885f19ebb97310ac1e6921b5087bd8d83c5b76e415').read_bytes())
    with checked(root/'templates.dat','f8d2b88574e3045cd0b9afd0c5ec37546fe5593fb554ba76263b0310cc9d97b3').open('rb') as resource:
        template = decoded_data(resource,index[filename_hash(template_name)])
    if digest(template) != '8db09c9972e8134336f51fd6e77ea5df56908d79a020edb7a4238259c714dac8':
        raise ValueError('Unexpected Windows staffing template')
    no_staff_key = STAFF_KEY.encode() not in template and STAFF_KEY.encode('utf-16le') not in template
    result, receipt, registry = compile_windows(files,originals['english.lang'],catalog,definitions,fallbacks,no_staff_key)
    decoded = decoded_packs(result)
    if len(decoded)!=20 or set(decoded)!={row['filename'] for row in catalog.values()}:
        raise ValueError('Packed Windows locale identity set differs')
    for name, pack in prior.items():
        if key_values(pack['lang'],23485)!=key_values(decoded[name]['lang'],23485):
            raise ValueError(f'An existing Windows translation changed: {name}')
    for before in records_from_bytes(files,STEM):
        if before['name']=='english.lang':
            continue
        current = next(x for x in records_from_bytes(result,STEM) if x['name']==before['name'])
        if any(before[k]!=current[k] for k in before if k!='ordinal'):
            raise ValueError(f'A stock record changed: {before["name"]}')
    if not result[STEM+'.dat'].startswith(files[STEM+'.dat']):
        raise ValueError('Stock archive prefix differs')
    out = WORK/'candidate-windows-text'
    out.mkdir()
    for name, data in result.items():
        (out/name).write_bytes(data)
    (out/'locale-registry.inc').write_text(locale_header(registry),encoding='utf-8')
    (out/'receipt.json').write_text(json.dumps({'locales':receipt,'stockRecordsPreserved':True,
                                              'status':'text data and bridge registry only'},indent=2,sort_keys=True)+'\n')
    print('Staged and decoded all 20 Windows text packs. The 14 previously published Windows core text tables are exact.')


if __name__=='__main__':
    main()
