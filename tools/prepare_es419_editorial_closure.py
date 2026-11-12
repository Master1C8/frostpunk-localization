#!/usr/bin/env python3
"""Bind the es-419 corrected draft to the first independent review set."""
import argparse
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess
import unicodedata

from build_es419_draft import LOCALE, ROOT, encode, load, sha
from prepare_es419_review_bundle import json_lines
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, compare_corpora, ids_hash


def source_parent(key):
    if '/Entries/' in key:
        head, tail = key.split('/Entries/', 1)
        return head + '/Entries/' + tail.split('/')[0]
    if key.startswith('Generated/Templates/') and '/Components/' in key:
        return key.split('/Components/', 1)[0]
    parts = key.split('/')
    if parts[:3] == ['UI', 'SelectionPanel', 'Controls']:
        return '/'.join(parts[:4])
    if parts[0] == 'Oneliners':
        return '/'.join(parts[:-2]) if len(parts) >= 5 else '/'.join(parts[:2])
    if parts[:3] == ['Messages', 'Tutorial', 'TutorialCustom']:
        return '/'.join(parts[:4])
    if len(parts) == 3 and parts[:2] in (['UI', 'Menu'], ['Messages', 'Tutorial'], ['Generated', 'WorldMapConfig']):
        return key
    if key == 'Expeditions/GenericSiteDepletedDescription':
        return key
    return '/'.join(parts[:-1]) if len(parts) > 1 else key


def units_in(value):
    if isinstance(value, str):
        return set(re.findall(r'english\.lang:[0-9]+|native\.__ustring:[0-9]+', value))
    if isinstance(value, list):
        return set().union(*(units_in(item) for item in value))
    if isinstance(value, dict):
        return units_in(list(value)) | units_in(list(value.values()))
    return set()


@lru_cache(maxsize=None)
def words(value):
    value = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', value)
    value = ''.join(c for c in unicodedata.normalize('NFKD', value.casefold())
                    if not unicodedata.combining(c))
    return tuple(re.findall(r'[^\W_]+', value))


def spellings(label):
    return {form for part in label.split(' / ') if (form := words(part))}


def inflected(form, spanish):
    variants = {form}
    for index, word in enumerate(form):
        if word in {'of', 'the', 's', 'in', 'for', 'de', 'del', 'la', 'el', 'los', 'las', 'en', 'y', 'por', 'para'}:
            continue
        if len(word) < 3 or not word.isalpha():
            continue
        alternatives = set()
        if word.endswith('s') and not word.endswith('ss'):
            if len(word) > 3:
                alternatives.add(word[:-1])
            if word.endswith('es') and len(word) > 4:
                alternatives.add(word[:-2])
        elif spanish:
            alternatives.add(word + ('s' if word[-1] in 'aeiou' else 'es'))
            if word.endswith(('o', 'a')):
                other = word[:-1] + ('a' if word.endswith('o') else 'o')
                alternatives.update((other, other + 's'))
        elif word.endswith('y') and word[-2] not in 'aeiou':
            alternatives.add(word[:-1] + 'ies')
        else:
            alternatives.add(word + ('es' if word.endswith(('s', 'sh', 'ch', 'x', 'z')) else 's'))
        variants.update(form[:index] + (item,) + form[index+1:] for item in alternatives)
    return variants


def has_term(tokens, forms):
    return any(tokens[index:index + len(form)] == form for index in range(len(tokens)) for form in forms)


def glossary_dependencies(glossary, layer, before, current, changed):
    """Match affected terms via corrected forms, approved source forms and serialized labels."""
    changed_rows = [current[identity] for identity in changed]
    corpus = {}
    for identity, row in current.items():
        corpus[identity] = (words(row['source']), words(row.get('key', '')),
                            words(before[identity]['target']), words(row['target']))
    word_index = defaultdict(set)
    for identity, fields in corpus.items():
        for token in set().union(*fields):
            word_index[token].add(identity)

    def candidates(forms):
        return set().union(*(word_index[form[0]] for form in forms))

    result = []
    role_ids = {'frostpunk-workers', 'frostpunk-engineers', 'frostpunk-children', 'frostpunk-scouts'}
    for term in glossary:
        glossary_id = term['id']
        # These common roles have narrower anonymous-voice or age constraints.
        # Purpose in the affected rows belongs to the idiom "on purpose".
        if glossary_id in role_ids | {'frostpunk-purpose'}:
            continue
        source_forms = spellings(term['term'])
        target_forms = spellings(layer[glossary_id]['term'])
        if not source_forms or not target_forms:
            continue
        source_variants = set().union(*(inflected(form, False) for form in source_forms))
        target_variants = set().union(*(inflected(form, True) for form in target_forms))
        aliases = []
        if glossary_id == 'frostpunk-technology-tree':
            aliases.append(words('Tech Tree'))
        source_variants.update(aliases)
        affected = []
        for row in changed_rows:
            identity = row['id']
            english, key, old, new = corpus[identity]
            if glossary_id == 'frostpunk-cold' and re.search(r'\bcold[- ]blooded\b', row['source'], re.IGNORECASE):
                continue
            if (english in source_variants or
                    (has_term(old, target_variants) != has_term(new, target_variants)
                     and (has_term(english, source_variants) or has_term(key, source_variants)))):
                affected.append(identity)
        if not affected:
            continue
        matched = set(affected)
        for identity in candidates(source_variants | target_variants):
            english, key, old, new = corpus[identity]
            if glossary_id == 'frostpunk-cold' and re.search(r'\bcold[- ]blooded\b', current[identity]['source'], re.IGNORECASE):
                continue
            if (has_term(english, source_variants) or has_term(old, target_variants) or
                    has_term(new, target_variants) or
                    (len(english) <= 5 and has_term(key, source_variants))):
                matched.add(identity)
        result.append({'id':glossary_id,
                       'reason':'Approved term with changed wording, a changed exact display value, or changed use of its approved forms.',
                       'triggers':affected,'sourceForms':sorted(source_variants),'targetForms':sorted(target_variants),
                       'sourceIds':[identity for identity in current if identity in matched]})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(ROOT/'dist') or output == ROOT/'dist':
        raise ValueError('Use a new output directory under project dist/')
    frozen = {}

    def pin(path, digest=None):
        path = ROOT/path
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        if digest is not None and sha(raw) != digest:
            raise ValueError(f'Input fingerprint differs: {path}')
        return raw

    def read_reference(ref):
        return pin(ref['path'], ref['sha256'])

    def ref(path):
        path = ROOT/path
        return {'path':str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                'sha256':sha(pin(path))}

    checkpoint = load(pin('localization/CHECKPOINT.json'))['es419']
    audit = checkpoint['semanticAudit']
    first, final = audit['manifest'], audit['independentReviewInput']['manifest']
    first_manifest, final_manifest = (load(read_reference(reference)) for reference in (first, final))
    report = load(read_reference(audit['consolidation']))
    assert first_manifest['source'] == final_manifest['source'] == report['sourceLang']
    assert first_manifest['inventory'] == final_manifest['inventory']
    assert first_manifest['native'] == final_manifest['native']
    assert first_manifest['model'] == final_manifest['model'] == {
        'provider':'openai','name':'gpt-6.1-sol','reasoning':'high'}
    assert first_manifest['target'] == report['beforeLang'] and final_manifest['target'] == report['afterLang']
    assert read_reference(first_manifest['source']) and read_reference(first_manifest['inventory'])
    assert read_reference(first_manifest['target']) and read_reference(final_manifest['target'])

    def bundle_file(reference, manifest, filename):
        raw = pin(Path(reference['path']).with_name(filename), manifest['outputs'][filename]['sha256'])
        assert len(raw) == manifest['outputs'][filename]['bytes']
        return raw

    before_raw = bundle_file(first, first_manifest, 'paired-corpus.jsonl')
    final_raw = bundle_file(final, final_manifest, 'paired-corpus.jsonl')
    before, current = ([load(line) for line in raw.splitlines()] for raw in (before_raw, final_raw))
    changed = compare_corpora(before, current)
    assert len(before) == len(current) == audit['reviewedUnits'] == 23479
    assert len(changed) == len(report['changedLangUnits']) == 803
    assert changed == [edit['id'] for edit in report['changedLangUnits']]
    assert all(a.get('owner') == b.get('owner') and a.get('wholeValueLock') == b.get('wholeValueLock')
               and a.get('intentionalUnchanged') == b.get('intentionalUnchanged') for a, b in zip(before, current))
    by_id = {row['id']:row for row in current}
    old = {row['id']:row for row in before}
    for edit in report['changedLangUnits']:
        identity = edit['id']
        assert edit['before'] == old[identity]['targetUtf16Sha256']
        assert edit['after'] == by_id[identity]['targetUtf16Sha256']
        assert edit['owner'] == by_id[identity]['owner']

    regressions = load(bundle_file(final, final_manifest, 'mandatory-regressions.json'))
    assert regressions == load(bundle_file(first, first_manifest, 'mandatory-regressions.json'))
    mandatory = regressions['ids']
    assert len(set(mandatory)) == len(mandatory) == final_manifest['mandatoryRegressionUnits'] == 4176
    assert set(mandatory) == set().union(*map(set, regressions['components'].values()))

    groups = {source_parent(by_id[identity]['key']) for identity in changed}
    groups = {group for group in groups if not any(group.startswith(other+'/') for other in groups)}
    assert all(group for group in groups)
    context_ids, explicit_selectors, runtime_ids = set(), [], set()
    scope_fields = {
        'linkedSourceContexts','linkedLaterTerminology','linkedLaterVoiceContext','linkedTerminology',
        'closedExactRepeatLinks','openExactRepeatLinks','linkedLaterExactRepeats','linkedManufacturingEffects',
        'formatterDependencies','outstandingDependencies','resolvedDependencies','exactRepeatDependencies',
        'modifierBonusGroups','fragmentBonusGroups',
    }
    receipt_refs = audit['receipts']
    assert receipt_refs == report['reviewReceipts'] and len(receipt_refs) == 28
    for receipt_ref in receipt_refs:
        receipt = load(read_reference(receipt_ref))
        selected = units_in({key:receipt[key] for key in scope_fields & receipt.keys()})
        assert selected <= by_id.keys(), (receipt_ref['path'], selected - by_id.keys())
        context_ids.update(selected)
        if selected:
            explicit_selectors.append({
                'id':'semantic-receipt-'+Path(receipt_ref['path']).stem[:3],
                'reason':'Stored semantic-audit links covering referents, equivalent wording, dialogue and formatter dependencies.',
                'sourceIds':[identity for identity in by_id if identity in selected],
            })
        for span in receipt.get('linkedReviewRanges', []):
            context_ids.update(f'english.lang:{i}' for i in range(span['first'], span['last']+1))
    registry = load(pin('localization/source/special-scenes.json'))
    affected = report['specialSceneChanges']
    for case in registry['cases']:
        if case['id'] in affected:
            runtime_ids.update(case['sourceIds'])
    for component in ('interface-and-input','confirmed-native-display','all-special-scenes'):
        runtime_ids.update(regressions['components'][component])

    # Real links that cross serialized parents or change while the approved term stays the same.
    selectors = [
        {'id':'winterhome-dreadnought-departure','reason':'Coal requirements, launch and status share the departure action with story, tutorials and controls.',
         'sourceRegex':[r'\bDreadnought\b[\s\S]{0,100}\b(?:launch|depart|sustain)\w*\b',r'\b(?:launch|depart|sustain)\w*\b[\s\S]{0,100}\bDreadnought\b'],
         'targetRegex':[r'\b(?:zarpe|zarpar)\b']},
        {'id':'operating-consumption','reason':'Generator levels, building resources and supply warnings use expenditure during operation.',
         'sourceRegex':[r'\bup[ -]?keep\b',r'\b(?:coal|fuel|resource) consumption\b'],
         'targetRegex':[r'\bconsumo (?:por hora|total|bajo|normal|de recursos)\b']},
        {'id':'related-relief-and-location-variants','reason':'Edited display names and descriptions feed scene text, map state names and objectives.',
         'sourceRegex':[r'\b(?:Snow Cliff|Ice Crevasse|Freshwater Springs|Supply Train|Frozen Grove|Arctic Eye|Steel Bridge|Last Stand|White Pass|Administration clerks?)\b'],
         'targetRegex':[r'\b(?:Acantilado de nieve|Grieta en el hielo|Manantiales de agua dulce|Convoy de suministros)\b']},
        {'id':'technology-tree-short-name','reason':'Both source labels are shown or referenced by menus, notices and tutorials.',
         'sourceRegex':[r'\bTech(?:nology)?[ -]Tree\b'],'targetRegex':[r'\bÁrbol de tecnologías\b']},
        {'id':'expedition-escort-alternatives','reason':'The same send, leave, escort and unaided travel roles occur across map panels and quest branches.',
         'sourceRegex':[r'\b(?:escort|send|leave)\w*\b.{0,85}\b(?:on (?:their|his|her) own|behind|without (?:us|them))\b',
                        r'\b(?:go|travel|reach|walk)\w*\b.{0,85}\b(?:on (?:their|his|her) own|without (?:us|them))\b'],
         'targetRegex':[r'\b(?:enviar(?:los|las)|envi[ée]n(?:los|las))\s+(?:solos|solas|por su cuenta)\b']},
        {'id':'injury-care-and-work-capacity','reason':'Reviewed changes distinguish timely care, completed recovery, severe-illness subsets and work capability.',
         'sourceRegex':[r'\b(?:gravely|critically|severely) (?:ill|sick|injured)\b',
                        r'\b(?:treat|care|help)\w*\b.{0,60}\bin time\b',
                        r'\b(?:working|operational|usable|fully functional|serviceable) (?:generator|repair station)\b'],
         'targetRegex':[r'\b(?:en estado grave|tratamiento a tiempo|reparaciones en curso)\b']},
        {'id':'anonymous-person-and-age-context','reason':'Anonymous individuals stay distinct from the group and explicit younger labels refer to age.',
         'sourceIds':[f'english.lang:{i}' for i in (2312,3437,5421,6616,7263,7717,8069,8238,8585,8619,17044)],
         'sourceRegex':[r"\b(?:one|somebody|someone) of (?:the |our )?(?:workers|engineers|scouts|children)\b",
                        r'\b(?:younger|youngest|older|oldest|bigger) (?:children|kids|boys|girls)\b'],
         'targetRegex':[r'\balguien (?:de entre|del equipo de) (?:los Trabajadores|ingeniería)\b']},
        {'id':'hot-springs-settlement-referent','reason':'Settlement display names and the springs as a physical workplace are linked by the relevant dialogue.',
         'sourceIds':['english.lang:7652'],
         'sourceRegex':[r'\bHot[ -]Springs\b',r'\bclean(?:ing)? the springs\b'],
         'targetRegex':[r'\b(?:aguas termales|limpiar los manantiales)\b']},
        {'id':'case-count-and-material-recipients','reason':'Evacuation supplies and group sizes agree with their numeric destinations and role.',
         'sourceIds':['english.lang:11140'],
         'sourceRegex':[r'\b(?:cabin|food ration|steam core)s?\b[^\n]{0,90}\b(?:aboard|on the Dreadnought|for the journey)\b']},
        {'id':'opening-and-closing-work-stoppages','reason':'Inactive workplace reason, time schedule and returning personnel are coupled with the population display.',
         'sourceRegex':[r'\b(?:closed for the night|waiting for workers|not assigned to any workplace|nobody will return|on strike)\b'],
         'targetRegex':[r'\b(?:turno de emergencia|lugar de trabajo inactivo|estado del trabajo)\b']},
    ]
    layer_raw = bundle_file(final, final_manifest, 'glossary-es-419.json')
    assert layer_raw == bundle_file(first, first_manifest, 'glossary-es-419.json')
    source_glossary_ref = next(item for item in final_manifest['frozenInputs']
                               if item['path'].endswith('/SiteForMods/data/games/frostpunk/glossary.json'))
    glossary = load(read_reference(source_glossary_ref))
    layer = load(layer_raw)
    assert [term['id'] for term in glossary] == list(layer) and len(layer) == 328
    glossary_selectors = glossary_dependencies(glossary, layer, old, by_id, changed)
    context_paths = {
        'localization/source/special-scenes.json':'Typed special-scene source IDs, resources and unresolved original behavior.',
        'localization/source/cinematic-structure.json':'Serialized part order and source line bindings.',
        'localization/source/cinematic-structure-validation.json':'Readback of ordered parts and unresolved source placeholders.',
        'localization/source/credits-contract.json':'Editable credit spans and protected credit material.',
        'localization/source/consumer-coverage.json':'Observed serialized reference limits and original unresolved keys.',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json':'Native text slot, player-facing consumer and unresolved candidate dispositions.',
        'localization/runtime/es-419-20261111/binding.json':'Synthetic separate-locale identity and archive binding.',
        'localization/runtime/es-419-render-20261111/render-binding.json':'Synthetic glyph, format and narrow field scope.',
        'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json':'Current source roster and character evidence.',
        'localization/glossary/readiness/2026-10-29/source-roster-selection-20261031.json':'Bound source occurrences and distinct voice facts.',
    }
    plan = {
        'schemaVersion':1,'cycle':1,'completeGroups':sorted(groups),
        'contextIds':[identity for identity in by_id if identity in context_ids],
        'runtimeIds':[identity for identity in by_id if identity in runtime_ids],
        'selectors':explicit_selectors + selectors + glossary_selectors,
        'contextFiles':[dict(ref(path), reason=reason) for path,reason in context_paths.items()],
        'cycleCorrectedIds':changed,
    }
    assert context_ids <= by_id.keys() and runtime_ids <= by_id.keys()
    closure = build_closure(before, current, plan, mandatory)
    assert closure['changedIds'] == changed
    assert set(mandatory) <= set(closure['closureIds'])
    assert set(changed) <= set(closure['components']['context']['ids'])
    assert ids_hash(closure['closureIds']) == closure['closureIdsSha256']
    selected = set(closure['closureIds'])
    rows = [dict(row,baselineTarget=old[identity]['target'],
                 baselineTargetUtf16Sha256=old[identity]['targetUtf16Sha256'])
            for identity,row in by_id.items() if identity in selected]
    assert [row['id'] for row in rows] == closure['closureIds']
    for path in (__file__, 'tools/ru_editorial_review_sets.py',
                 '/Users/antonkrutov/.codex/instructions/game-localization-audit-workflow.md'):
        pin(path)
    pending = {
        output/'closure-plan.json':encode(plan),output/'closure.json':encode(closure),
        output/'review-rows.jsonl':json_lines(rows),
        output/'changed-ids.txt':(''.join(identity+'\n' for identity in changed)).encode(),
        output/'closure-ids.txt':(''.join(identity+'\n' for identity in closure['closureIds'])).encode(),
    }
    assert sha(pending[output/'changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(pending[output/'closure-ids.txt']) == closure['closureIdsSha256']
    manifest = {
        'schemaVersion':1,'locale':'es-419','cycle':1,'baseline':first,'corrected':final,
        'application':audit['consolidation'],'glossaryEntries':len(layer),'reviewerModel':final_manifest['model'],
        'headAtPreparation':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'coordinatorCoverageUnits':len(current),'changedUnits':len(changed),'closureUnits':len(rows),
        'mandatoryRegressionUnits':len(mandatory),'closureIdsSha256':closure['closureIdsSha256'],
        'affectedGlossaryConcepts':len(glossary_selectors),
        'inputs':[dict(ref(path), bytes=len(raw)) for path,raw in sorted(frozen.items())],
        'outputs':[{'path':str(path.relative_to(ROOT)),'sha256':sha(raw),'bytes':len(raw)}
                   for path,raw in pending.items()],
        'status':'Prepared deterministic input. Independent semantic review and final runtime validation pending.',
    }
    output.mkdir()
    write_rebind_outputs(pending,frozen,output/'manifest.json',encode(manifest))
    print(json.dumps({key:manifest[key] for key in ('changedUnits','closureUnits','mandatoryRegressionUnits',
                                                  'affectedGlossaryConcepts','closureIdsSha256')}))


if __name__ == '__main__':
    main()
