"""Prepare a text-data-only unsigned candidate; never modify or install a game.

The original Developer ID signature necessarily becomes invalid. This helper
does not sign, install, launch, or claim an acceptable runtime artifact.
"""
import hashlib

from frostpunk_native_strings import decode_macho, extract_strings


def patch_literal_data(original, authored):
    if hashlib.sha256(original).hexdigest() != authored['sourceSha256']:
        raise ValueError('native original fingerprint differs')
    graph = decode_macho(original)
    rows = extract_strings(original, graph)
    by_id = {r['id']: r for r in rows}
    edits = authored['edits']
    if not edits or len({r['id'] for r in edits}) != len(edits):
        raise ValueError('empty or duplicate native edits')
    target = bytearray(original)
    changed_spans = []
    for edit in edits:
        if edit['id'] not in by_id:
            raise ValueError('unknown native source ID')
        row = by_id[edit['id']]
        if row['encoding'] != 'utf-16le' or row['value'] != edit['source']:
            raise ValueError('native source text/encoding differs')
        if row['sourceSpan'] != edit['sourceSpan']:
            raise ValueError('native source span differs')
        value = edit['target']
        if not value or '\0' in value:
            raise ValueError('native target must be nonempty without NUL')
        encoded = value.encode('utf-16le')
        start, end = row['sourceSpan']
        if len(encoded) > end-start:
            raise ValueError('native target exceeds its fixed source slot')
        if any(start < b and a < end for a, b in changed_spans):
            raise ValueError('overlapping native slots')
        target[start:end] = encoded+b'\0'*(end-start-len(encoded))
        changed_spans.append((start, end))
    target = bytes(target)
    reconstructed = bytearray(target)
    for start, end in changed_spans:
        reconstructed[start:end] = original[start:end]
    if bytes(reconstructed) != original:
        raise ValueError('bytes outside explicit text slots differ')
    after_graph = decode_macho(target)
    after_rows = {r['id']: r for r in extract_strings(target, after_graph)}
    if after_graph != graph or set(after_rows) != set(by_id):
        # decode_macho includes its input fingerprint; compare layout separately.
        if ({k: v for k, v in after_graph.items() if k != 'sha256'} !=
                {k: v for k, v in graph.items() if k != 'sha256'} or set(after_rows) != set(by_id)):
            raise ValueError('native layout or physical string identities differ')
    edited = {r['id']: r for r in edits}
    for identity, before in by_id.items():
        after = after_rows[identity]
        if identity in edited:
            if after['value'] != edited[identity]['target']:
                raise ValueError('native target read-back differs')
        elif after != before:
            raise ValueError('unrelated native literal differs')
    return target, {'sourceSha256': hashlib.sha256(original).hexdigest(),
                    'targetSha256': hashlib.sha256(target).hexdigest(),
                    'bytes': len(target), 'unchangedBytesOutsideTextSlots': True,
                    'physicalStringIdentitiesPreserved': len(rows),
                    'changedSourceIds': [r['id'] for r in edits],
                    'changedSlots': [list(s) for s in changed_spans],
                    'instructionsAndMachOLayoutExact': True,
                    'originalSignature': 'invalidated; candidate must not be installed',
                    'signed': False, 'installed': False, 'runtimeExercised': False}
