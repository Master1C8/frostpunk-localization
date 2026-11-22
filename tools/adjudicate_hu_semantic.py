#!/usr/bin/env python3
"""Check and record a contiguous group of Hungarian semantic decisions."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

from build_es419_draft import ROOT, apply_values, encode, load, ordinal, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import apply_authored_cues
from prepare_hu_semantic_baseline import CHECKPOINT, HUNGARIAN, fingerprint
from validate_source import validate_target


def pinned(ref):
    data = (ROOT / ref['path']).read_bytes()
    if sha(data) != ref['sha256']:
        raise ValueError(f"Pinned input differs: {ref['path']}")
    return data


def proposal_key(finding):
    if 'label' in finding:
        return f"{finding['stableId']}/{finding['label']}"
    return finding['stableId']


def proposals(audit, start, end):
    refs = audit['receipts'][start - 1:end]
    pending = {}
    for ref in refs:
        receipt = load(pinned(ref))
        assert receipt['baseline'] == audit['baseline']
        for packet in receipt['packets']:
            for finding in packet['findings']:
                key = proposal_key(finding)
                assert key not in pending and finding['stableId'] in packet['ids'], key
                pending[key] = finding
    return refs, pending


def build_receipt(locale, start, end, overrides, observation):
    audit = locale['semanticAudit']
    assert 1 <= start <= end <= audit['readingCoverage']['readingReceipts']
    refs, pending = proposals(audit, start, end)
    assert overrides.keys() <= pending.keys()
    assert observation.strip()

    baseline = load(pinned(audit['baseline']))
    assert baseline['model'] == locale['modelGate']['approved']
    source = parse_lang(pinned(baseline['source']))
    previous = parse_lang(pinned(baseline['target']))
    target = [row.copy() for row in previous]
    protection = load(pinned(baseline['protection']))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in protection['spans']}
    subtitle_sheets = load(pinned(baseline['subtitles']))['tracks']
    credit_edits = {}
    cue_edits = defaultdict(dict)
    ordinary = {}
    decisions = []

    for key, finding in pending.items():
        identity = finding['stableId']
        index = ordinal(identity)
        old, src = previous[index]['value'], source[index]['value']
        revised = key in overrides
        wording = finding['proposedWording']
        decision = {
            'proposal': key,
            'sourceUtf16Sha256': fingerprint(src),
            'previousTargetUtf16Sha256': fingerprint(old),
            'decision': 'accept',
        }
        if revised:
            override = overrides[key]
            assert override['reason'].strip(), key
            wording = override.get('wording')
            decision.update(
                decision='reject' if wording is None else 'revise',
                reason=override['reason'],
            )
            if wording is not None:
                assert wording != finding['proposedWording'], key
                decision['wording'] = wording
        decisions.append(decision)
        if wording is None:
            continue
        assert identity not in locks, identity
        if 'label' in finding:
            label = finding['label']
            assert label not in credit_edits, key
            credit_edits[label] = wording
        elif 'cue' in finding or 'cues' in finding:
            indices = [finding['cue']] if 'cue' in finding else finding['cues']
            values = [wording] if 'cue' in finding else wording
            assert len(indices) == len(values)
            for cue, value in zip(indices, values):
                assert str(cue) not in cue_edits[identity]
                assert subtitle_sheets[identity]['cues'][str(cue)] != value
                cue_edits[identity][str(cue)] = value
        else:
            assert identity not in ordinary and wording != old, identity
            assert re.match(r'[ \t]*', wording)[0] == re.match(r'[ \t]*', old)[0], identity
            assert re.findall(r'[ \t]*\n', wording) == re.findall(r'[ \t]*\n', old), identity
            ordinary[identity] = wording

    apply_values(ordinary, {}, source, target, spans, locks)
    for identity, edits in cue_edits.items():
        i = ordinal(identity)
        sheet = subtitle_sheets[identity]['cues']
        assert apply_authored_cues(source[i]['value'], sheet) == previous[i]['value']
        target[i]['value'] = apply_authored_cues(source[i]['value'], {**sheet, **edits})
    if credit_edits:
        verification = load(pinned(baseline['verification']))
        derived, = (batch['derived'] for batch in verification['batches']
                    if 'headingsPath' in batch.get('derived', {}))
        contract = load(pinned({'path': DEFAULT_CONTRACT, 'sha256': derived['contractSha256']}))
        headings = load(pinned({'path': derived['headingsPath'],
                                'sha256': derived['headingsSha256']}))['headingsBySource']
        assert all(headings[label] != wording for label, wording in credit_edits.items())

        def span_values(values):
            return {span['id']: values[span['source']] for span in contract['editableSpans']}

        i = ordinal(contract['sourceId'])
        src = source[i]['value']
        assert apply_authored_headings(src, span_values(headings), contract) == previous[i]['value']
        target[i]['value'] = apply_authored_headings(
            src, span_values({**headings, **credit_edits}), contract)
    validate_target(source, target)
    return {
        'schemaVersion': 1,
        'locale': 'hu',
        'baseline': audit['baseline'],
        'model': baseline['model'],
        'readingReceiptRange': [start, end],
        'readingReceipts': refs,
        'observation': observation,
        'decisions': decisions,
        'counts': dict(Counter(row['decision'] for row in decisions)),
        'validatedTargetHashes': {
            f'english.lang:{i}': fingerprint(after['value'])
            for i, (before, after) in enumerate(zip(previous, target)) if before != after
        },
    }


def main():
    if not __debug__:
        raise RuntimeError('Semantic decision validation requires assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('start', type=int)
    parser.add_argument('end', type=int)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    name = Path(args.output)
    assert name.name == args.output and re.fullmatch(r'adjudication-\d{3}\.json', name.name)
    locale = load((ROOT / CHECKPOINT).read_bytes())['locales']['hu']
    options = load(sys.stdin.buffer.read())
    receipt = build_receipt(locale, args.start, args.end, **options)
    path = ROOT / HUNGARIAN / 'audit' / name
    with path.open('xb') as stream:
        stream.write(encode(receipt))
    print(receipt['counts'], len(receipt['validatedTargetHashes']))


if __name__ == '__main__':
    main()
