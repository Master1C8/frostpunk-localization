#!/usr/bin/env python3
"""Enumerate source-bound Hindi review candidates for recurring findings."""

import argparse
from collections import Counter, defaultdict
import json
import re
from pathlib import Path

from build_es419_draft import encode, load, sha
from frostpunk_assets import parse_lang
from prepare_es419_editorial_closure import has_term, words
from prepare_hi_editorial_closure import hindi_words, parent
from prepare_es419_review_bundle import json_lines
from record_hi_semantic_adjudication import reference, utf16_hash
from ru_editorial_review_sets import ids_hash
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


SCOPES = {
    'efficiency': {
        'pattern': r'\befficien(?:cy|cies|t|tly)\b',
        'keyWords': {'efficiency'},
        'concept': 'frostpunk-efficiency',
        'targetForms': ('कार्यक्षमता', 'कार्यकुशलता', 'दक्षता', 'कुशलता'),
        'scope': 'Read source context to distinguish the gameplay stat from technical efficiency or personal skill.',
    },
    'house-tier': {
        'pattern': r'\b(?:house|houses)\b',
        'keyWords': {'house', 'houses'},
        'concept': 'frostpunk-house',
        'targetForms': ('मकान', 'घर'),
        'scope': 'Separate the named building tier from everyday homes and distinct named buildings.',
    },
    'execution': {
        'pattern': r'\bexecut(?:e[ds]?|ion(?:s)?|ing)\b|\bdeath sentence\b',
        'keyWords': set(),
        'targetForms': ('मृत्युदंड', 'मौत की सज़ा', 'फाँसी'),
        'scope': 'Distinguish imposing a sentence, carrying it out and unrelated uses of execute.',
    },
    'denunciation': {
        'pattern': r'\bdenounc(?:e[ds]?|ing)\b|\bdenunciations?\b',
        'keyWords': {'denounce', 'denunciation'},
        'concept': 'frostpunk-righteous-denunciation',
        'targetForms': ('मुखबिरी', 'निंदा', 'शिकायत', 'सूचना'),
        'scope': 'Read the event or law context to distinguish informing from public condemnation.',
    },
}


def prepare(destination):
    checkpoint = load(CHECKPOINT.read_bytes())['locales']['hi']
    binding_ref = checkpoint['sourceBinding']
    binding = load(read_pinned(binding_ref))
    source_ref, = (item for item in binding['inputs'] if item['path'].endswith('/english.lang'))
    target_ref = checkpoint['editorial']['correctionApplication']['correctedLANG']
    source = parse_lang(read_pinned(source_ref))
    target = parse_lang(read_pinned(target_ref))
    assert len(source) == len(target) == 23475
    workflow_ref = checkpoint['workflowBinding']
    workflow = load(read_pinned(workflow_ref))
    glossary = workflow['glossary']
    terms = load(read_pinned(glossary['canonicalSource']))
    layer = load(Path(glossary['canonicalTranslationFile']).read_bytes())['hi']
    canonical = json.dumps(layer, separators=(',', ':'), ensure_ascii=False).encode()
    assert len(layer) == glossary['entryCount'] == 328
    assert list(layer) == [entry['id'] for entry in terms]
    assert sha(canonical) == glossary['translationLayerSha256']

    rows, members = [], defaultdict(list)
    for old, new in zip(source, target, strict=True):
        assert (old['ordinal'], old['key']) == (new['ordinal'], new['key'])
        identity = f'english.lang:{old["ordinal"]}'
        row = {'id': identity, 'key': old['key'], 'source': old['value'], 'target': new['value']}
        group = parent(row)
        row.update(parent=group, sourceUtf16Sha256=utf16_hash(row['source']),
                   targetUtf16Sha256=utf16_hash(row['target']))
        members[group].append(identity)
        rows.append(row)

    result, files = {}, {}
    for name, spec in SCOPES.items():
        regex = re.compile(spec['pattern'], flags=re.IGNORECASE)
        selected = []
        groups = set()
        counts = Counter()
        target_tokens = {form: {hindi_words(form)} for form in spec['targetForms']}
        for row in rows:
            source_hit = bool(regex.search(row['source']))
            key_hit = bool(spec['keyWords'] & set(words(row['key'])))
            if not (source_hit or key_hit):
                continue
            translated = hindi_words(row['target'])
            forms = [form for form, form_tokens in target_tokens.items() if has_term(translated, form_tokens)]
            counts.update(forms or ['no listed form'])
            selected.append(dict(row, sourceHit=source_hit, keyHit=key_hit, checkedTargetForms=forms))
            groups.add(row['parent'])
        selected_ids = [row['id'] for row in selected]
        selected_set = set(selected_ids)
        context_set = set().union(*(members[group] for group in groups)) - selected_set
        context = [row for row in rows if row['id'] in context_set]
        context_ids = [row['id'] for row in context]
        files[f'{name}-candidates.jsonl'] = json_lines(selected)
        files[f'{name}-context.jsonl'] = json_lines(context)
        concept = spec.get('concept')
        result[name] = {
            'pattern': spec['pattern'], 'keyWords': sorted(spec['keyWords']), 'scope': spec['scope'],
            'glossaryConcept': concept, 'glossaryTerm': layer[concept]['term'] if concept else None,
            'candidates': len(selected_ids), 'candidateIdsSha256': ids_hash(selected_ids),
            'contextOnly': len(context_ids), 'contextIdsSha256': ids_hash(context_ids),
            'targetFormIncidence': dict(counts),
        }
    manifest = {
        'siteLocale': 'hi', 'sourceBinding': binding_ref, 'workflowBinding': workflow_ref,
        'sourceLANG': source_ref, 'targetLANG': target_ref, 'glossaryLayerSha256': sha(canonical),
        'sourceRecords': len(rows), 'scope': result,
        'generator': reference(Path(__file__).resolve()),
        'outputs': {name: sha(raw) for name, raw in files.items()},
        'status': 'Candidate selection only. Adjudication and correction application are separate.',
    }
    destination.mkdir()
    for name, raw in files.items():
        with (destination / name).open('xb') as stream:
            stream.write(raw)
    with (destination / 'manifest.json').open('xb') as stream:
        stream.write(encode(manifest))
    return manifest


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    destination = parser.parse_args().output.resolve()
    if ROOT / 'dist' not in destination.parents or destination.exists():
        parser.error('Choose a fresh output under dist.')
    info = prepare(destination)
    for name, result in info['scope'].items():
        print(name, result['candidates'], 'candidates and', result['contextOnly'], 'context units')
