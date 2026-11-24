#!/usr/bin/env python3
"""Rebuild the Persian LANG draft from verified special cases and ordinary batches."""
import argparse
import json
from pathlib import Path

from build_es419_draft import ROOT, apply_values, sha
from frostpunk_assets import build_lang, parse_lang
from localization_review_scope import index_review_groups, resolve_review_groups
from validate_source import validate_target
from verify_fa_special_preparation import load, pin, targets, verify_preparation


LOCALE = ROOT / 'localization/locales/fa'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    if not __debug__:
        raise ValueError('Persian draft verification requires enabled assertions')
    if ROOT / 'dist' not in output.parents or output.exists():
        raise ValueError('Choose a fresh output directory under the project dist directory')

    source, target, used, spans, locks, preparation = verify_preparation()
    workflow = load(LOCALE / 'workflow-binding.json')
    entry = workflow['translationEntry']
    assert entry['status'] == 'passed for ordinary translation'
    decision = json.loads(pin(entry['specialSceneDecision']))
    assert (decision['siteLocale'], decision['sourceLocale']) == ('fa', 'en')
    assert decision['status'] == entry['status']
    assert decision['sourceBinding'] == workflow['sourceBinding']
    assert decision['modelSelection'] == workflow['model']
    assert decision['localeGlossarySha256'] == workflow['glossary']['translationLayerSha256']
    assert decision['rendererFeasibility'] == entry['rendererFeasibility']
    pin(entry['rendererFeasibility'])
    assert decision['verification'] == preparation

    source_index = index_review_groups(source)
    source_binding = json.loads(pin(workflow['sourceBinding']))
    inventory, = (item for item in source_binding['inputs']
                  if item['path'] == 'localization/source/english-occurrences.jsonl')
    expected_changes = {f"english.lang:{row['ordinal']}" for row in source
                        if target[row['ordinal']]['value'] != row['value']}
    assert len(expected_changes) == preparation['changedLangValues']
    prepared_ids = used.copy()
    introduced_groups = set()
    batch_receipts = []
    layer = load(workflow['glossary']['canonicalTranslationFile'])['fa']
    for path in sorted((LOCALE / 'batches').glob('*.json')):
        raw = path.read_bytes()
        batch = json.loads(raw)
        assert (batch['siteLocale'], batch['sourceLocale']) == ('fa', 'en')
        assert batch['modelSelection'] == workflow['model']
        assert batch['sourceInventory'] == inventory
        assert batch['localeGlossarySha256'] == decision['localeGlossarySha256']
        assert set(batch['glossaryIds']) <= layer.keys()
        assert batch['coordinatorEdit'].strip()
        groups = batch['ordinaryGroups']
        assert introduced_groups.isdisjoint(groups), 'Repeated ordinary group'
        members = resolve_review_groups(source, groups, index=source_index)
        member_ids = {f"english.lang:{row['ordinal']}" for row in members}
        assert not member_ids.intersection(used - prepared_ids), 'Overlapping ordinary groups'
        values, unchanged = targets(batch)
        assert values and values.keys() == member_ids - prepared_ids, 'Incomplete ordinary group'
        for identity in unchanged:
            if identity in locks:
                assert locks[identity] == values[identity]
        apply_values(values, unchanged, source, target, spans, locks)
        used.update(values)
        expected_changes.update(values.keys() - unchanged.keys())
        introduced_groups.update(groups)
        batch_receipts.append({
            'path': str(path.relative_to(ROOT)), 'sha256': sha(raw),
            'sourceMembers': len(member_ids), 'ordinaryDispositions': len(values),
            'specialDispositionsReused': len(member_ids & prepared_ids),
        })

    assert validate_target(source, target)
    compiled = build_lang(target)
    read_back = parse_lang(compiled)
    assert len(read_back) == len(source) and build_lang(read_back) == compiled
    observed_changes = {f"english.lang:{original['ordinal']}" for original, added in zip(source, read_back)
                        if original['value'] != added['value']}
    assert observed_changes == expected_changes
    report = {
        'siteLocale': 'fa', 'recordCount': len(source),
        'preparedSpecialDispositions': len(prepared_ids),
        'ordinaryDispositions': len(used - prepared_ids),
        'changedLangValues': len(observed_changes),
        'undisposedLangRecords': len(source) - len(used),
        'compiledLangSha256': sha(compiled),
        'entryDecision': entry['specialSceneDecision'],
        'batches': batch_receipts,
    }
    output.mkdir()
    (output / 'persian-vn.lang').write_bytes(compiled)
    assert (output / 'persian-vn.lang').read_bytes() == compiled
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
