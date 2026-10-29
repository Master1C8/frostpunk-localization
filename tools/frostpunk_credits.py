#!/usr/bin/env python3
"""Apply authored credits headings while preserving all other source characters.

This bounded adapter does not authorize translation or replace the shared source
gate. Its explicit reviewed contract is tied to one original credits value.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT = ROOT / 'localization/source/credits-contract.json'


def plain_display(value):
    return (isinstance(value, str) and bool(value) and value.strip() == value
            and not re.search(r'[<>|{}]|\s{3,}', value)
            and not any(ord(c) < 32 or (c.isspace() and c not in ' \u00a0\u202f') for c in value))


def contract_lines(source, contract):
    if hashlib.sha256(source.encode()).hexdigest() != contract['sourceValueSha256']:
        raise ValueError('credit source fingerprint changed')
    lines = source.splitlines(keepends=True)
    if len(lines) != contract['sourceLineCount']:
        raise ValueError('credit source line count changed')
    grouped = collections.defaultdict(list)
    seen = set()
    for span in contract['editableSpans']:
        if span['id'] in seen:
            raise ValueError('duplicate credit span identity')
        seen.add(span['id'])
        line_id, start, end = span['lineOrdinal'], span['start'], span['end']
        if not (0 <= line_id < len(lines) and 0 <= start < end <= len(lines[line_id].rstrip('\r\n'))):
            raise ValueError('credit span out of bounds')
        if lines[line_id][start:end] != span['source']:
            raise ValueError('credit span source mismatch')
        if not plain_display(span['source']):
            raise ValueError('credit span contains protected syntax')
        grouped[line_id].append(span)
    for spans in grouped.values():
        for left, right in zip(spans, spans[1:]):
            if left['end'] > right['start']:
                raise ValueError('credit spans overlap or change order')
    return lines, grouped


def validate_credits(source, target, contract):
    source_lines, grouped = contract_lines(source, contract)
    target_lines = target.splitlines(keepends=True)
    if len(target_lines) != len(source_lines):
        raise ValueError('credit target line count changed')
    for i, (old, new) in enumerate(zip(source_lines, target_lines)):
        if i not in grouped:
            if old != new:
                raise ValueError('credit protected line changed: ' + str(i))
            continue
        pattern, pos = [], 0
        for span in grouped[i]:
            pattern.append(re.escape(old[pos:span['start']]))
            pattern.append(r'([^\s<>|{}](?:[^<>|{}\r\n]*[^\s<>|{}])?)')
            pos = span['end']
        pattern.append(re.escape(old[pos:]))
        match = re.fullmatch(''.join(pattern), new)
        if not match:
            raise ValueError('credit protected span or display syntax changed: ' + str(i))
        if any(not plain_display(value) for value in match.groups()):
            raise ValueError('credit protected padding or display syntax changed: ' + str(i))
    return True


def apply_authored_headings(source, authored, contract):
    lines, grouped = contract_lines(source, contract)
    allowed = {span['id'] for span in contract['editableSpans']}
    if set(authored) - allowed:
        raise ValueError('unknown authored credit identity')
    for line_id, spans in grouped.items():
        line = lines[line_id]
        for span in reversed(spans):
            if span['id'] not in authored:
                continue
            value = authored[span['id']]
            if not plain_display(value):
                raise ValueError('invalid authored credit display text')
            line = line[:span['start']] + value + line[span['end']:]
        lines[line_id] = line
    target = ''.join(lines)
    validate_credits(source, target, contract)
    return target


def protected_spans(source, contract):
    lines, grouped = contract_lines(source, contract)
    mutable, offset = [], 0
    for line_id, line in enumerate(lines):
        for span in grouped.get(line_id, []):
            mutable.append((offset + span['start'], offset + span['end']))
        offset += len(line)
    result, pos = [], 0
    for start, end in mutable:
        if start > pos:
            result.append({'start': pos, 'end': start, 'value': source[pos:start],
                           'kind': 'credits-protected-context'})
        pos = end
    if pos < len(source):
        result.append({'start': pos, 'end': len(source), 'value': source[pos:],
                       'kind': 'credits-protected-context'})
    return result


def regressions(source, contract):
    def reject(action, expected):
        try:
            action()
        except ValueError as error:
            assert expected in str(error), (str(error), expected)
        else:
            raise AssertionError('missing credit rejection: ' + expected)

    assert apply_authored_headings(source, {}, contract) == source
    sid = 'english.lang:330/line:23/span:0'
    assert any(s['id'] == sid and s['source'] == 'GAME DIRECTORS' for s in contract['editableSpans'])
    good = apply_authored_headings(source, {sid: 'FP-PROBE'}, contract)
    assert good != source
    expected = source.replace('\nGAME DIRECTORS\n', '\nFP-PROBE\n', 1)
    assert good == expected
    validate_credits(source, good, contract)
    reject(lambda: validate_credits(source, good.replace('Łukasz Juszczyk', 'FP-PROBE', 1), contract), 'credit protected line changed')
    reject(lambda: validate_credits(source, good.replace('11 BIT STUDIOS', 'FP-PROBE', 1), contract), 'credit protected line changed')
    reject(lambda: validate_credits(source, good.replace('Copyright © 1994', 'Copyright © 1995', 1), contract), 'credit protected line changed')
    reject(lambda: validate_credits(source, good.replace('<HEADER>', '<NAME>', 1), contract), 'credit protected line changed')
    reject(lambda: apply_authored_headings(source, {sid: '<NAME>FP-PROBE'}, contract), 'invalid authored credit display text')
    reject(lambda: apply_authored_headings(source, {sid: 'FP\nPROBE'}, contract), 'invalid authored credit display text')
    reject(lambda: apply_authored_headings(source, {sid: ' FP-PROBE '}, contract), 'invalid authored credit display text')
    reject(lambda: apply_authored_headings(source, {'unknown': 'FP-PROBE'}, contract), 'unknown authored credit identity')
    # Names on lines that also contain a translatable parenthetical role are protected too.
    reject(lambda: validate_credits(source, good.replace('PETYA DIMITROVA', 'FP-PROBE', 1), contract), 'credit protected span')
    padded = good.replace('DESIGN                                 GAME PROGRAMMING', 'DESIGN                                  GAME PROGRAMMING', 1)
    reject(lambda: validate_credits(source, padded, contract), 'credit protected')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true', required=True)
    args = parser.parse_args()
    from frostpunk_assets import parse_lang
    rows = parse_lang((ROOT / 'localization/assets/localizations/english.lang').read_bytes())
    row = rows[330]
    if row['key'] != 'CREDITS':
        raise ValueError('credit source identity changed')
    contract = json.loads(DEFAULT_CONTRACT.read_text())
    regressions(row['value'], contract)
    print(json.dumps({'status': 'passed', 'editableSourceSpans': len(contract['editableSpans']),
                      'sourceLines': contract['sourceLineCount'],
                      'boundary': 'Original credits field, reviewed source spans, exact no-op and synthetic heading edit, protected names/brands/legal/style and malformed authored input. No translated wording, game loading, layout or editorial acceptance.'}, indent=2))


if __name__ == '__main__':
    main()
