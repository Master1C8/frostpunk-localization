"""Source-bound editability decisions for the reviewed legacy LANG values.

These are source classifications, shared by every locale. They do not establish
runtime visibility or authorize changing original game resources.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = ROOT / 'localization/source/held-display-adjudication.json'
ENGLISH_SHA256 = 'de699eadec1bae4a6e538be511cc0569946c6ed29383ddbdcf6115e6095bacd2'


@lru_cache(maxsize=1)
def decisions():
    data = json.loads(DECISIONS.read_bytes())
    if data['schemaVersion'] != 1 or data['sourceLangSha256'] != ENGLISH_SHA256:
        raise ValueError('Source adjudication version differs')
    entries = data['entries']
    if len(entries) != 485 or len({e['id'] for e in entries}) != len(entries):
        raise ValueError('Source adjudication membership differs')
    by_key = {}
    for entry in entries:
        if entry['key'] in by_key:
            raise ValueError('Duplicate adjudicated source key')
        if entry['role'] not in ('display', 'mixed', 'preserve-exactly'):
            raise ValueError('Invalid adjudicated role')
        if entry['rationale'] not in data['rationales']:
            raise ValueError('Missing source adjudication rationale')
        by_key[entry['key']] = entry
    return data, by_key


def source_decision(row):
    """Return an override only for its exact original key, identity and value."""
    data, by_key = decisions()
    entry = by_key.get(row['key'])
    if entry is None:
        return None
    if ('ordinal' in row and entry['id'] != 'english.lang:' + str(row['ordinal'])):
        raise ValueError('Adjudicated source occurrence differs')
    digest = hashlib.sha256(row['value'].encode('utf-8')).hexdigest()
    if digest != entry['sourceValueSha256']:
        raise ValueError('Adjudicated source value differs')
    if not row['value'].startswith(entry['protectedPrefix']):
        raise ValueError('Adjudicated source prefix differs')
    return entry, data['rationales'][entry['rationale']]


def validate_source_prefix(source, target):
    decision = source_decision(source)
    if decision:
        prefix = decision[0]['protectedPrefix']
        if prefix and not target['value'].startswith(prefix):
            raise ValueError('source-deprecation prefix changed')
