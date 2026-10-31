"""Candidate shared-suffix views over physical native string-pool segments.

These are hashed consumer-context components, not new translation IDs. Actual
instruction alignment, indirect/data pointers and runtime visibility remain open.
"""
import bisect
import re
import struct


def interior_views(data, graph, rows):
    ordered = sorted(rows, key=lambda row: row['address'])
    starts = [row['address'] for row in ordered]
    if len(set(starts)) != len(starts):
        raise ValueError('ambiguous native pool addresses')
    section = next(row for row in graph['sections'] if row['section'] == '__text'
                   and row['segment'] == '__TEXT')
    body = data[section['offset']:section['offset']+section['bytes']]
    views = {}
    references = []
    for match in re.finditer(rb'[\x48-\x4f]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', body):
        pos = match.start()
        if pos+7 > len(body):
            continue
        pc = section['address']+pos
        destination = pc+7+struct.unpack_from('<i', body, pos+3)[0]
        index = bisect.bisect_right(starts, destination)-1
        if index < 0:
            continue
        parent = ordered[index]
        delta = destination-parent['address']
        width = 2 if parent['encoding'] == 'utf-16le' else 1
        length = parent['sourceSpan'][1]-parent['sourceSpan'][0]
        if not 0 < delta < length or delta % width:
            continue
        begin = parent['sourceSpan'][0]+delta
        end = parent['sourceSpan'][1]
        value = data[begin:end].decode(parent['encoding'], 'surrogateescape')
        identity = f'native-view:{destination:x}'
        views[identity] = {'id': identity, 'parentSourceId': parent['id'],
                           'sourceSpan': [begin, end], 'address': destination,
                           'value': value, 'parentValue': parent['value'],
                           'encoding': parent['encoding'],
                           'role': 'candidate shared-byte context; not an independent translation unit'}
        references.append({'viewId': identity, 'instructionAddress': pc,
                           'sourceSpan': [section['offset']+pos, section['offset']+pos+7],
                           'status': 'RIP-relative LEA byte candidate; no instruction/visibility pass'})
    return {'views': sorted(views.values(), key=lambda row: row['sourceSpan']),
            'referenceCandidates': references,
            'limits': 'Physical segments can have shared suffix consumers. This scan covers direct RIP-relative LEA candidates only, not stored/indirect pointers or complete consumer reachability.'}
