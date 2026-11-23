#!/usr/bin/env python3
"""Compile authored locale batches into a checked partial LANG."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from build_ru_draft import unique_object, validate_authored_value
from frostpunk_assets import build_lang, parse_lang
from frostpunk_cinematics import build_report
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from frostpunk_locale_formats import format_adaptation_applied, load_format_adaptations
from localization_review_scope import index_review_groups, resolve_review_groups
from prepare_source_handoff import TOKEN, spans
from validate_source import validate_target

ROOT = Path(__file__).resolve().parents[1]
LOCALE = ROOT / 'localization/locales/es-419'
GLOSSARY = ROOT.parent / 'SiteForMods/data/games/frostpunk'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def encode(obj, *, errors='strict'):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode('utf-8', errors=errors)


def ordinal(identity):
    if not re.fullmatch(r'english\.lang:(0|[1-9][0-9]*)', identity):
        raise ValueError('Invalid occurrence ID: ' + identity)
    return int(identity.split(':')[1])


def batch_scope(batch, cases, cinematic_graph, source, *, review_group_index=None):
    fields = {'caseId', 'caseIds', 'caseGroups', 'cinematicBaskets', 'conditionalPrefixes', 'dynamicPrefixes', 'ordinaryGroups'} & batch.keys()
    if len(fields) != 1:
        raise ValueError('A batch must declare one source scope')
    if 'ordinaryGroups' in batch:
        groups = batch['ordinaryGroups']
        members = resolve_review_groups(source, groups, index=review_group_index)
        return groups, {f"english.lang:{row['ordinal']}" for row in members}
    if 'conditionalPrefixes' in batch:
        prefixes = batch['conditionalPrefixes']
        registered = cases['FP-COND']['sourceIds']
        expected = set()
        if not prefixes or len(prefixes) != len(set(prefixes)):
            raise ValueError('Conditional scope requires distinct complete prefixes')
        for prefix in prefixes:
            if not prefix or not prefix.endswith('/'):
                raise ValueError('Conditional group requires a complete key prefix')
            ids = {identity for identity in registered if source[ordinal(identity)]['key'].startswith(prefix)}
            if not ids:
                raise ValueError('Empty conditional group: ' + prefix)
            if ids & expected:
                raise ValueError('Overlapping conditional group: ' + prefix)
            expected.update(ids)
        return {'FP-COND': prefixes}, expected
    if 'dynamicPrefixes' in batch:
        prefixes = batch['dynamicPrefixes']
        context_prefixes = set(batch.get('dynamicContextPrefixes', []))
        if not context_prefixes <= set(prefixes):
            raise ValueError('Dynamic context must belong to its registered group')
        registered = cases['FP-DYNAMIC']['sourceIds']
        expected = set()
        for prefix in prefixes:
            if not prefix or not prefix.endswith('/'):
                raise ValueError('Dynamic group requires a complete key prefix')
            ids = {identity for identity in registered if source[ordinal(identity)]['key'].startswith(prefix)}
            if not ids:
                raise ValueError('Empty dynamic group: ' + prefix)
            if prefix in context_prefixes:
                ids = {f"english.lang:{row['ordinal']}" for row in source if row['key'].startswith(prefix)}
            if ids & expected:
                raise ValueError('Overlapping dynamic group: ' + prefix)
            expected.update(ids)
        if not expected:
            raise ValueError('Empty dynamic scope')
        return {'FP-DYNAMIC': prefixes}, expected
    if 'cinematicBaskets' in batch:
        names = batch['cinematicBaskets']
        selected = [basket for basket in cinematic_graph['baskets'] if basket['name'] in names]
        if not names or len(selected) != len(names) or set(names) != {basket['name'] for basket in selected}:
            raise ValueError('Unknown, empty or duplicate cinematic basket selection')
        expected = {line['sourceId'] for basket in selected for entry in basket['entries']
                    for part in entry['parts'] for line in part['lines']}
        if not expected or not expected <= set(cases['FP-CINEMATIC']['sourceIds']):
            raise ValueError('Cinematic basket membership differs from the source registry')
        return {'FP-CINEMATIC': names}, expected
    if 'caseGroups' in batch:
        scope = batch['caseGroups']
    else:
        ids = [batch['caseId']] if 'caseId' in batch else batch['caseIds']
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate case ID')
        scope = dict.fromkeys(ids, [])
    expected = set()
    for case_id, groups in scope.items():
        case = cases[case_id]
        if 'caseGroups' in batch and (not groups or len(groups) != len(set(groups))):
            raise ValueError('Explicit, distinct dependency groups required: ' + case_id)
        if groups:
            group_ids = {identity for name in groups for identity in case[name]['sourceIds']}
            if not group_ids <= set(case['sourceIds']):
                raise ValueError('Dependency group extends outside ' + case_id)
            expected.update(group_ids)
        else:
            expected.update(case['sourceIds'])
    if not expected:
        raise ValueError('Empty batch scope')
    return scope, expected


def add_subtitles(batch, values, source, fingerprints, locale_root):
    path = (ROOT / batch['subtitleCues']).resolve()
    assert path.is_relative_to(locale_root)
    raw = path.read_bytes()
    sheet = load(raw)
    assert sheet['locale'] == batch['locale']
    for key in ('sourceLangSha256', 'sourceInventorySha256', 'targetGlossaryLayerSha256'):
        assert sheet[key] == fingerprints[key], (path, key)
    assert set(sheet['tracks']) == {f'english.lang:{i}' for i in TRACKS}
    for identity, track in sheet['tracks'].items():
        index = ordinal(identity)
        key, count = TRACKS[index]
        assert identity not in values and source[index]['key'] == 'UI/IntroSubtitles/' + key
        assert len(track['cues']) == count
        values[identity] = apply_authored_cues(source[index]['value'], track['cues'])
    return {'cuePath': str(path.relative_to(ROOT)), 'cueSha256': sha(raw),
            'cues': sum(count for _, count in TRACKS.values())}


def add_credits(batch, values, source, fingerprints, locale_root):
    path = (ROOT / batch['creditsHeadings']).resolve()
    assert path.is_relative_to(locale_root)
    raw = path.read_bytes()
    sheet = load(raw)
    contract_raw = DEFAULT_CONTRACT.read_bytes()
    contract = load(contract_raw)
    identity = contract['sourceId']
    row = source[ordinal(identity)]
    assert identity == sheet['sourceId'] and identity not in values and row['key'] == 'CREDITS'
    assert sheet['locale'] == batch['locale']
    assert sheet['sourceContractSha256'] == sha(contract_raw)
    assert sheet['sourceValueSha256'] == contract['sourceValueSha256']
    assert sheet['targetGlossaryLayerSha256'] == fingerprints['targetGlossaryLayerSha256']
    headings = sheet['headingsBySource']
    assert set(headings) == {span['source'] for span in contract['editableSpans']}
    unchanged = sheet['intentionalUnchanged']
    assert set(unchanged) == {original for original, wording in headings.items() if original == wording}
    assert all(isinstance(reason, str) and reason.strip() for reason in unchanged.values())
    authored = {span['id']: headings[span['source']] for span in contract['editableSpans']}
    values[identity] = apply_authored_headings(row['value'], authored, contract)
    return {'headingsPath': str(path.relative_to(ROOT)), 'headingsSha256': sha(raw),
            'contractSha256': sha(contract_raw), 'headings': len(authored)}


def apply_values(values, unchanged, source, target, protected_spans, locks):
    assert set(unchanged) <= values.keys()
    empty_locks = {identity for identity, value in locks.items() if value == ''}
    for identity, wording in values.items():
        index = ordinal(identity)
        row = source[index]
        original = row['value']
        validate_authored_value(identity, wording, original, unchanged, empty_locks)
        assert (wording == original) == (identity in unchanged), identity
        if identity in unchanged:
            assert isinstance(unchanged[identity], str) and unchanged[identity].strip(), identity
        assert wording.count('\n') == original.count('\n'), identity
        assert re.search(r'\s*\Z', wording)[0] == re.search(r'\s*\Z', original)[0], identity
        assert Counter(re.findall(r'\d+', TOKEN.sub('', wording))) == Counter(
            re.findall(r'\d+', TOKEN.sub('', original))), identity
        target[index]['value'] = wording
        # Bind the stored spans to the original. validate_target checks the
        # edited value with the target validators, including the legacy prefix.
        if identity in protected_spans and row['key'] != 'CREDITS':
            assert spans(row) == protected_spans[identity], identity


def case_values_sha256(case, rows):
    return sha(encode([[identity, rows[ordinal(identity)]['value']] for identity in case['sourceIds']]))


def verify_special_decisions(config, cases, target, authored, fingerprints, registry_sha256, locale_root):
    binding = config.get('pretranslation', {}).get('specialSceneDecisions')
    if binding is None:
        raise ValueError('Ordinary translation requires reviewed special-scene decisions')
    path = (ROOT / binding['path']).resolve()
    assert path.is_relative_to(locale_root / 'special-cases')
    raw = path.read_bytes()
    assert sha(raw) == binding['sha256']
    decisions = load(raw)
    assert (decisions['locale'], decisions['status']) == (config['siteLocale'], 'passed for ordinary translation')
    assert decisions['registrySha256'] == registry_sha256
    assert all(decisions[key] == value for key, value in fingerprints.items())
    if decisions['cases'].keys() != cases.keys():
        raise ValueError('Special-scene decision membership differs')
    for case_id, case in cases.items():
        decision = decisions['cases'][case_id]
        if (not set(case['sourceIds']) <= authored.keys()
                or decision['targetValuesSha256'] != case_values_sha256(case, target)):
            raise ValueError('Special-scene decision target differs: ' + case_id)


def main(locale='es-419', configuration='config.json'):
    if not __debug__:
        raise RuntimeError('Draft compilation requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    dist = ROOT / 'dist'
    if output == dist or not output.is_relative_to(dist) or output.exists():
        raise ValueError('Use a new output directory under project dist/')

    if locale not in ('es-419', 'zh-TW', 'th', 'vi', 'id', 'uk', 'ar', 'cs', 'hu', 'nl'):
        raise ValueError('Unsupported draft locale: ' + locale)
    locale_root = LOCALE.parent / locale
    config = load((locale_root / configuration).read_bytes())
    assert (config['siteLocale'], config['sourceLocale']) == (locale, 'en')
    format_adaptations = load_format_adaptations(config)
    glossary_source = (GLOSSARY / 'glossary.json').read_bytes()
    glossary = load((GLOSSARY / 'glossary-translations.json').read_bytes())[locale]
    assert [entry['id'] for entry in load(glossary_source)] == list(glossary)
    assert len(glossary) == config['glossary']['entries']
    glossary_config = config['glossary']
    if 'source' in glossary_config:
        assert sha(glossary_source) == glossary_config['source']['sha256']
    else:
        assert sha(glossary_source) == glossary_config['sourceSha256']
    assert sha(encode(glossary)) == config['glossary']['layerSha256']

    source_root = ROOT / 'localization/source'
    registry_raw = (source_root / 'special-scenes.json').read_bytes()
    registry = load(registry_raw)
    cases = {case['id']: case for case in registry['cases']}
    inventory = (source_root / 'english-occurrences.jsonl').read_bytes()
    assert sha(inventory) == registry['sourceInventorySha256']
    protection_raw = (source_root / 'preserve-exactly.json').read_bytes()
    protection = load(protection_raw)
    locks = {item['id']: item['value'] for item in protection['wholeValueLocks']}
    protected_spans = {item['id']: item['spans'] for item in protection['spans']}

    source_raw = (ROOT / 'localization/assets/localizations/english.lang').read_bytes()
    assert sha(source_raw) == protection['sourceSha256']
    if 'source' in config:
        for reference in config['source']['inputs']:
            path = ROOT / reference['path']
            if sha(path.read_bytes()) != reference['sha256']:
                raise ValueError('Pinned source input differs: ' + str(path))
    else:
        assert sha(source_raw) == config['selectorProbe']['binding']['sourceSha256']
    source = parse_lang(source_raw)
    assert build_lang(source) == source_raw
    review_group_index = index_review_groups(source)
    target = [row.copy() for row in source]
    fingerprints = {
        'sourceLangSha256': sha(source_raw),
        'sourceInventorySha256': sha(inventory),
        'sourceGlossaryRawSha256': sha(glossary_source),
        'targetGlossaryLayerSha256': sha(encode(glossary)),
    }
    authored, receipts = {}, []
    cinematic_graph = None
    decisions_verified = False
    for path in sorted((locale_root / 'batches').glob('*.json')):
        raw = path.read_bytes()
        batch = load(raw)
        assert (batch['locale'], batch['sourceLocale']) == (locale, 'en')
        for key in ('sourceInventorySha256', 'sourceGlossaryRawSha256', 'targetGlossaryLayerSha256'):
            assert batch[key] == fingerprints[key], (path, key)
        assert set(batch['glossaryIds']) <= glossary.keys()
        if 'cinematicBaskets' in batch and cinematic_graph is None:
            dependency, = cases['FP-CINEMATIC']['nonTextDependencies']
            binary = (ROOT / dependency['resource']).read_bytes()
            if sha(binary) != dependency['decodedSha256']:
                raise ValueError('Cinematic source configuration differs')
            cinematic_graph = build_report(binary, [load(line) for line in inventory.splitlines()],
                                           fingerprints['sourceInventorySha256'])
        ordinary = 'ordinaryGroups' in batch
        if ordinary and not decisions_verified:
            verify_special_decisions(config, cases, target, authored, fingerprints, sha(registry_raw), locale_root)
            decisions_verified = True
        scope, expected = batch_scope(batch, cases, cinematic_graph, source,
                                      review_group_index=review_group_index)
        values = dict(batch['translations'])
        derived = {}
        if 'cinematicBaskets' in batch:
            derived['cinematicConfigSha256'] = cinematic_graph['configSha256']
        if 'subtitleCues' in batch:
            derived.update(add_subtitles(batch, values, source, fingerprints, locale_root))
        if 'creditsHeadings' in batch:
            derived.update(add_credits(batch, values, source, fingerprints, locale_root))
        previous = expected & authored.keys()
        if values.keys() & authored.keys() or values.keys() | previous != expected or not values:
            raise ValueError(f'Batch coverage differs: {path.name}')
        unchanged = batch.get('intentionalUnchanged', {})
        apply_values(values, unchanged, source, target, protected_spans, locks)
        authored.update({identity: identity not in unchanged for identity in values})
        scope_key = 'ordinaryGroups' if ordinary else 'caseGroups'
        receipts.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw),
                         scope_key: scope, 'dispositions': len(values), 'derived': derived})

    validate_target(source, target, format_adaptations)
    compiled = build_lang(target)
    decoded = parse_lang(compiled)
    validate_target(source, decoded, format_adaptations)
    assert [(r['key'], r['value']) for r in target] == [(r['key'], r['value']) for r in decoded]
    changed = {f"english.lang:{a['ordinal']}" for a, b in zip(source, decoded) if a['value'] != b['value']}
    assert changed == {identity for identity, edited in authored.items() if edited}
    adapted_ids = []
    for identity, value in locks.items():
        original = source[ordinal(identity)]
        assert original['value'] == value
        if format_adaptation_applied(original, decoded[ordinal(identity)]['value'], format_adaptations):
            adapted_ids.append(identity)
        else:
            assert decoded[ordinal(identity)]['value'] == value
    city_group = set(cases['FP-DYNAMIC']['cityRenameDependencyGroup']['sourceIds'])
    if city_group & authored.keys():
        city_name = glossary['frostpunk-new-london']['term']
        bare_city_ids = {f"english.lang:{row['ordinal']}" for row in source if row['value'] == 'New London'}
        if (city_group != bare_city_ids or not city_group <= authored.keys()
                or any(decoded[ordinal(identity)]['value'] != city_name for identity in city_group)):
            raise ValueError('City-name dependency group differs from the approved term or source')
    complete_cases = [case_id for case_id, case in cases.items() if set(case['sourceIds']) <= authored.keys()]
    artifact = output / f'draft-{sha(compiled)[:16]}.lang'
    receipt = {
        **fingerprints,
        'registrySha256': sha(registry_raw), 'protectionSha256': sha(protection_raw),
        'compiledLangSha256': sha(compiled), 'artifact': str(artifact.relative_to(ROOT)),
        'totalRecords': len(source), 'authoredDispositions': len(authored), 'changedRecords': len(changed),
        'unchangedDispositions': [identity for identity, edited in authored.items() if not edited],
        'wholeValueLocksChecked': len(locks), 'batches': receipts, 'completeDraftCases': complete_cases,
        'preservationAndReadback': 'passed',
    }
    if format_adaptations:
        receipt.update(protectedFormatAuthorization=config['protectedFormatAdaptation'],
                       approvedProtectedFormats=adapted_ids,
                       wholeValueLocksExact=len(locks) - len(adapted_ids))
    # Scope names can contain surrogateescaped bytes from legacy LANG keys.
    receipt_bytes = encode(receipt, errors='backslashreplace')
    output.mkdir(parents=True)
    artifact.write_bytes(compiled)
    assert artifact.read_bytes() == compiled
    (output / 'verification.json').write_bytes(receipt_bytes)
    adaptation_summary = f'{len(adapted_ids)} approved format adaptations, ' if adapted_ids else ''
    print(f'{len(authored)} dispositions, {len(changed)} changed, '
          f'{len(locks) - len(adapted_ids)} locks exact, '
          f'{adaptation_summary}'
          f'{len(complete_cases)} complete special-scene drafts.')


if __name__ == '__main__':
    main()
