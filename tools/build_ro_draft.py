#!/usr/bin/env python3
"""Compile the Romanian source-bound special decisions and ordinary batches."""
import argparse
import json
from pathlib import Path

from build_es419_draft import GLOSSARY, ROOT, apply_values, case_values_sha256, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues, frame
from localization_review_scope import index_review_groups, resolve_review_groups
from validate_source import validate_target


LOCALE = ROOT / 'localization/locales/ro'
SOURCE = ROOT / 'localization/source'


def pin(reference):
    path = ROOT / reference['path']
    if sha(path.read_bytes()) != reference['sha256']:
        raise ValueError(f'Pinned input differs: {path}')
    return path


def bind(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def apply_special_decisions(config, cases, source, target, spans, locks):
    index = load(pin(config['pretranslation']['specialSceneDecisions']).read_bytes())
    assert index['siteLocale'] == 'ro'
    assert index['sourceRegistry'] == bind(SOURCE / 'special-scenes.json')
    assert index['modelSelection'] == config['modelSelection']
    assert index['localeGlossarySha256'] == config['glossary']['roLayerSha256']
    registered = {case['id']: case for case in index['cases']}
    assert registered.keys() == cases.keys()
    sheets = {}
    for case_id, case in registered.items():
        for binding in case['wording']:
            path = pin(binding)
            assert path.parent == LOCALE / 'special-cases' and path not in sheets
            sheets[path] = case_id
    dependency = pin(index['caseDependency'])
    assert dependency.parent == LOCALE / 'special-cases' and dependency not in sheets
    sheets[dependency] = None
    assert sheets.keys() == set((LOCALE / 'special-cases').glob('*.json'))

    authored = {}
    occurrence_paths = {}
    for path, case_id in sheets.items():
        data = load(path.read_bytes())
        assert data['siteLocale'] == 'ro' and data.get('caseId') == case_id
        if case_id is not None:
            assert data['sourceRegistry'] == index['sourceRegistry']
            assert data['localeGlossarySha256'] == index['localeGlossarySha256']
        assert data['modelSelection'] == config['modelSelection']
        assert data['sourceLang'] in config['source']['inputs']
        values = {row['id']: row['target'] for row in data.get('targets', [])}
        assert len(values) == len(data.get('targets', []))
        unchanged = {row['id']: row['intentionalUnchanged'] for row in data.get('targets', [])
                     if 'intentionalUnchanged' in row}
        if case_id == 'FP-CREDITS':
            contract = load(pin(data['creditsContract']).read_bytes())
            original = source[330]['value']
            identity = data['id']
            assert identity == 'english.lang:330' == contract['sourceId']
            assert data['editableSpansCovered'] == len(data['authoredSpans'])
            values[identity] = apply_authored_headings(original, data['authoredSpans'], contract)
            assert sha(values[identity].encode('utf-8')) == data['targetValueSha256']
        elif case_id == 'FP-SUBTITLE':
            for track in data['tracks']:
                identity = track['id']
                assert identity not in values
                row = source[int(identity.split(':')[1])]
                values[identity] = apply_authored_cues(row['value'], track['cues'])
        if case_id is not None:
            assert values.keys() <= set(cases[case_id]['sourceIds'])
        assert values and not values.keys() & authored.keys()
        apply_values(values, unchanged, source, target, spans, locks)
        authored.update({identity: identity not in unchanged for identity in values})
        occurrence_paths.update(dict.fromkeys(values, path))

    union = set().union(*(set(case['sourceIds']) for case in cases.values()))
    assert len(union) == index['registeredLangDispositions']
    assert authored.keys() == union | {item['id'] for item in load(dependency.read_bytes())['targets']}
    assert len(authored) - len(union) == index['linkedLangDispositions']
    for case_id, case in cases.items():
        decision = registered[case_id]
        own = {ROOT / item['path'] for item in decision['wording']}
        shared = {identity: str(occurrence_paths[identity].relative_to(ROOT)) for identity in case['sourceIds']
                  if occurrence_paths[identity] not in own}
        assert decision['sharedWording'] == shared
        assert decision['registeredDispositions'] == len(case['sourceIds'])
    return authored


def apply_ordinary_batches(config, glossary, source, target, authored, spans, locks):
    paths = sorted((LOCALE / 'batches').glob('*.json'))
    if not paths:
        return []
    if config['pretranslation']['status'] != 'passed for ordinary translation':
        raise ValueError('Ordinary batches require a passed locale entry gate')
    index = index_review_groups(source)
    inventory = next(item for item in config['source']['inputs']
                     if item['path'] == 'localization/source/english-occurrences.jsonl')
    receipts = []
    for path in paths:
        raw = path.read_bytes()
        batch = load(raw)
        assert (batch['locale'], batch['sourceLocale']) == ('ro', 'en')
        assert batch['sourceInventorySha256'] == inventory['sha256']
        assert batch['sourceGlossaryRawSha256'] == config['glossary']['canonicalSource']['sha256']
        assert batch['targetGlossaryLayerSha256'] == config['glossary']['roLayerSha256']
        assert set(batch['glossaryIds']) <= glossary.keys()
        groups = batch['ordinaryGroups']
        members = resolve_review_groups(source, groups, index=index)
        expected = {f"english.lang:{row['ordinal']}" for row in members} - authored.keys()
        values = batch['translations']
        assert values and values.keys() == expected, path
        unchanged = batch.get('intentionalUnchanged', {})
        apply_values(values, unchanged, source, target, spans, locks)
        authored.update({identity: identity not in unchanged for identity in values})
        receipts.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(raw),
                         'ordinaryGroups': groups, 'dispositions': len(values)})
    return receipts


def apply_editorial_corrections(config, binding, source, target, authored, spans, locks, accepted):
    correction_path = pin(binding)
    assert correction_path.parent == LOCALE / 'audit'
    corrections = load(correction_path.read_bytes())
    assert corrections['siteLocale'] == 'ro' and corrections['model'] == config['model']
    assert corrections['baseLangSha256'] == sha(build_lang(target))
    edits = corrections['edits']
    assert edits.keys() <= authored.keys() and edits.keys().isdisjoint(locks)
    assert edits.keys().isdisjoint(corrections['retainedIds'])
    structured = {'english.lang:330', *(f'english.lang:{number}' for number in TRACKS)}
    assert all(isinstance(entry['wording'], dict) == (identity in structured) for identity, entry in edits.items())
    original_values = {identity: target[ordinal(identity)]['value'] for identity in edits}
    assert all(sha(value.encode('utf-16-le', errors='surrogatepass')) ==
               edits[identity]['beforeUtf16Sha256'] for identity, value in original_values.items())
    plain = {identity: entry['wording'] for identity, entry in edits.items()
             if isinstance(entry['wording'], str)}
    apply_values(plain, {}, source, target, spans, locks)
    if len(plain) != len(edits):
        apply_structured_edits(config, source, target, edits, plain.keys(), accepted)
    for identity, original in original_values.items():
        current = target[ordinal(identity)]['value']
        assert current != original and current != source[ordinal(identity)]['value'], identity
        authored[identity] = True
    for identity, entry in edits.items():
        wording = entry['wording']
        if isinstance(wording, dict):
            accepted.setdefault(identity, {}).update(wording)


def apply_structured_edits(config, source, target, edits, plain, accepted):
    decisions = load(pin(config['pretranslation']['specialSceneDecisions']).read_bytes())
    cases = {case['id']: case for case in decisions['cases']}
    credits_binding, = cases['FP-CREDITS']['wording']
    subtitles_binding, = cases['FP-SUBTITLE']['wording']
    credits = load(pin(credits_binding).read_bytes())
    contract = load(pin(credits['creditsContract']).read_bytes())
    tracks = {track['id']: track for track in load(pin(subtitles_binding).read_bytes())['tracks']}
    for identity in edits.keys() - plain:
        index = ordinal(identity)
        original = source[index]['value']
        replacements = edits[identity]['wording']
        assert isinstance(replacements, dict) and replacements
        if identity == credits['id']:
            headings = credits['authoredSpans'] | accepted.get(identity, {})
            assert replacements.keys() <= headings.keys()
            assert replacements.keys().isdisjoint(credits['intentionalUnchanged'])
            assert apply_authored_headings(original, headings, contract) == target[index]['value']
            target[index]['value'] = apply_authored_headings(original, headings | replacements, contract)
        else:
            previous = tracks[identity]['cues'] | accepted.get(identity, {})
            assert replacements.keys() <= previous.keys()
            assert apply_authored_cues(original, previous) == target[index]['value']
            target[index]['value'] = apply_authored_cues(original, previous | replacements)
            assert frame(target[index]['value']) == frame(original)


def main():
    if not __debug__:
        raise RuntimeError('Draft compilation requires enabled validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--configuration', type=Path, default=LOCALE / 'translation.json')
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        raise ValueError('Use a new output directory under project dist/')

    config_path = args.configuration.resolve()
    if config_path.parent != LOCALE:
        raise ValueError('Use a Romanian configuration in the canonical locale directory')
    config = load(config_path.read_bytes())
    assert (config['siteLocale'], config['sourceLocale']) == ('ro', 'en')
    assert load(pin(config['modelSelection']).read_bytes())['model'] == config['model']
    for reference in config['source']['inputs']:
        pin(reference)
    approved = config['glossary']
    glossary_source = load(pin(approved['canonicalSource']).read_bytes())
    glossary = load((GLOSSARY / 'glossary-translations.json').read_bytes())['ro']
    assert list(glossary) == [item['id'] for item in glossary_source]
    assert len(glossary) == approved['entries']
    compact = json.dumps(glossary, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    assert sha(compact) == approved['roLayerSha256']

    protection = load((SOURCE / 'preserve-exactly.json').read_bytes())
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in protection['spans']}
    source_raw = (ROOT / 'localization/assets/localizations/english.lang').read_bytes()
    assert sha(source_raw) == protection['sourceSha256']
    source = parse_lang(source_raw)
    assert len(source) == config['source']['langRecords'] and build_lang(source) == source_raw
    target = [dict(row) for row in source]
    cases = {case['id']: case for case in load((SOURCE / 'special-scenes.json').read_bytes())['cases']}
    authored = apply_special_decisions(config, cases, source, target, spans, locks)
    batches = apply_ordinary_batches(config, glossary, source, target, authored, spans, locks)
    if 'editorialCorrections' in config:
        assert len(authored) == len(source)
        accepted = {}
        for binding in (config['editorialCorrections'], *config.get('independentCorrections', [])):
            apply_editorial_corrections(config, binding, source, target, authored, spans, locks, accepted)
    else:
        assert not config.get('independentCorrections')
    special_hashes = {case_id: case_values_sha256(case, target) for case_id, case in cases.items()}

    artifact = build_lang(target)
    readback = parse_lang(artifact)
    assert validate_target(source, readback)
    fields = ('ordinal', 'key', 'value')
    assert all(tuple(a[k] for k in fields) == tuple(b[k] for k in fields) for a, b in zip(target, readback))
    changed = {f"english.lang:{a['ordinal']}" for a, b in zip(source, readback) if a['value'] != b['value']}
    assert changed == {identity for identity, edited in authored.items() if edited}
    assert all(readback[int(identity.split(':')[1])]['value'] == value for identity, value in locks.items())
    city_ids = set(cases['FP-DYNAMIC']['cityRenameDependencyGroup']['sourceIds'])
    assert city_ids == {f"english.lang:{row['ordinal']}" for row in source if row['value'] == 'New London'}
    city_name = glossary['frostpunk-new-london']['term']
    assert all(readback[int(identity.split(':')[1])]['value'] == city_name for identity in city_ids)

    path = output / f'draft-{sha(artifact)[:16]}.lang'
    report = {'siteLocale': 'ro', 'translationConfig': bind(config_path),
              'sourceLangSha256': sha(source_raw), 'localeGlossarySha256': approved['roLayerSha256'],
              'compiledLang': {'path': str(path.relative_to(ROOT)), 'sha256': sha(artifact)},
              'totalRecords': len(source), 'authoredDispositions': len(authored),
              'changedRecords': len(changed), 'wholeValueLocksChecked': len(locks),
              'unchangedDispositions': [identity for identity, edited in authored.items() if not edited],
              'caseValueHashes': special_hashes, 'batches': batches,
              'status': 'LANG draft complete' if len(authored) == len(source) else 'partial LANG draft'}
    if 'editorialCorrections' in config:
        report['editorialCorrections'] = config['editorialCorrections']
    if config.get('independentCorrections'):
        report['independentCorrections'] = config['independentCorrections']
    output.mkdir()
    path.write_bytes(artifact)
    assert path.read_bytes() == artifact
    (output / 'verification.json').write_bytes(encode(report, errors='backslashreplace'))
    print(f"{report['status']}: {len(authored)}/{len(source)} dispositions, {len(changed)} changed")


if __name__ == '__main__':
    main()
