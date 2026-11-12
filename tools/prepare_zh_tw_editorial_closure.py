#!/usr/bin/env python3
"""Prepare the first independent review closure for corrected Frostpunk zh-TW."""
import argparse
import json
from pathlib import Path
import re
import subprocess

from build_es419_draft import ROOT, encode, load, sha
from prepare_es419_editorial_closure import has_term, inflected, source_parent, spellings, units_in, words
from prepare_es419_review_bundle import json_lines
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, compare_corpora, ids_hash

CONTEXT_FIELDS = {
    'contextOnlyDependencies', 'laterDependenciesToCheck', 'pendingCrossScopeChecks',
    'pendingTermConsistencyCandidates', 'crossScopeChecksResolved',
}

LOCAL_GLOSSARY_USES = {
    'frostpunk-workers': 'Restored worker role in the Hot Springs complaint. Use its linked dispute context.',
    'frostpunk-children': 'Changed the building name Child Shelter. Select its building and law variants.',
    'frostpunk-guards': 'Removed an unspecified guard type from one Winterhome outcome. Use its containing scene.',
    'frostpunk-steel': 'Changed the resource deposit Steel Wreckage. Select the full deposit name and its variants.',
    'frostpunk-hope': 'Changed the narrator’s ordinary expression of hope in an evacuation outcome.',
    'frostpunk-workshop': 'Removed an unproven building type from the inventor’s private workshop.',
}

CONCEPT_LINKS = (
    {
        'id': 'winterhome-dreadnought-departure',
        'reason': 'Coal, cabins, and the two distinct actions of starting the engine and departing.',
        'sourceRegex': [
            r'\bDreadnought\b[\s\S]{0,90}\b(?:launch|depart|sustain|operational)\w*\b',
            r'\b(?:launch|depart|sustain|operational)\w*\b[\s\S]{0,90}\bDreadnought\b',
        ],
        'targetRegex': [r'無畏艦.{0,18}(?:啟程|啟動|出發)'],
    },
    {
        'id': 'winterhome-generator-and-staffing',
        'reason': 'Repair timing depends on staffing and on capability, not the current on/off state.',
        'sourceRegex': [
            r'\b(?:fully|adequately|inadequately|minimally) staffed\b',
            r'\b(?:generator|repair station)\b.{0,25}\b(?:operational|usable|serviceable|staff)\w*\b',
            r'\b(?:operational|usable|serviceable)\b.{0,25}\b(?:generator|repair station)\b',
        ],
        'targetRegex': [r'維修站.{0,14}(?:人手|人員|編制)', r'能量塔.{0,8}可用狀態'],
    },
    {
        'id': 'settlement-depots-and-shipping-limits',
        'reason': 'The named upgrade, its objective, home depot, and shipment-limit wording cross resource and UI families.',
        'sourceRegex': [
            r'\b(?:safe[ -]route\s*:\s*depot upgrade|(?:upgrade\w*|build\w*) (?:\w+ ){0,3}(?:transport|trading) depot)\b',
            r'\blogistic(?:al|s)? (?:limit|cost|means)\b',
        ],
        'targetRegex': [r'後勤上限|安全路線[：:]\s*(?:運輸|交易)站升級'],
    },
    {
        'id': 'escort-and-independent-travel',
        'reason': 'The expedition choice and outcome distinguish escorting a group from sending it without an escort.',
        'sourceRegex': [
            r'\b(?:escort|send|leave)\w*\b.{0,85}\b(?:on (?:their|his|her) own|without (?:us|them))\b',
            r'\bscouts will set off\b.{0,100}\b(?:survivors|volunteers)\b',
        ],
        'targetRegex': [r'(?:護送|送往).{0,25}(?:自行前往|平安護送)'],
    },
    {
        'id': 'numbered-resource-and-literal-output',
        'reason': 'Shared resource-count and caption consumers, including both numbered percent markers.',
        'sourceRegex': [r'\{(?:wood|f_rations|ShipmentLimit)\}', r'%[12]'],
        'targetRegex': [r'\d+單位結構型材|(?:領取|消耗)\{wood\}單位木材'],
    },
    {
        'id': 'illness-threshold-and-triage',
        'reason': 'Triage and timely admission distinguish people receiving care, recovering, and dying.',
        'sourceRegex': [
            r'\b(?:gravely|critically) (?:ill|sick)\b', r'\btriag(?:e|ing)\b',
            r'\badmit\b.{0,50}\bto treatment\b',
        ],
        'targetRegex': [r'檢傷取捨|重病.{0,16}(?:收治|康復)'],
    },
    {
        'id': 'technology-tree-and-locked-technology',
        'reason': 'Technology Tree aliases and the matching scenario-lock labels appear in menus, tutorials, and notifications.',
        'sourceRegex': [r'\btech(?:nology)?[ -]tree\b', r'\blocked in the current scenario\b'],
        'targetRegex': [r'科技樹|此劇本中未解鎖'],
    },
    {
        'id': 'map-state-and-scenario-voices',
        'reason': 'Related map labels, observations and role-specific lines are coupled across stored parents.',
        'sourceRegex': [
            r'\b(?:crash[ -]site|freshwater[ -]springs|snow[ -]cliff|ice[ -]crevice)\b',
            r'\b(?:younger|youngest|bigger) (?:children|kids|boys|girls)\b',
        ],
        'targetRegex': [r'車輛失事處|清泉|個頭較大'],
    },
    {
        'id': 'named-shelter-and-wreckage',
        'reason': 'The edits concern the Child Shelter building and Steel Wreckage deposit. The ordinary child and steel nouns retain their existing evidence.',
        'sourceRegex': [
            r'\bchild[ -]shelters?\b', r'\bsteel[ -]wreckage\b',
            r'\b(?:children|kids)\b.{0,50}\b(?:learn|spend|stay|help)\w*\b.{0,40}\bshelters?\b',
        ],
        'targetRegex': [r'兒童庇護所|鋼(?:製|材)殘骸'],
    },
)


def glossary_selectors(glossary, layer, before, current, changed):
    """Use inflected English phrases and literal Traditional Chinese forms."""
    fields = {
        identity: (
            words(row['source']), words(row.get('key', '')),
            before[identity]['target'], row['target'],
        ) for identity, row in current.items()
    }
    selectors = []
    for term in glossary:
        identity = term['id']
        if identity in LOCAL_GLOSSARY_USES:
            continue
        source_forms = spellings(term['term'])
        source_forms = {variant for form in source_forms for variant in inflected(form, False)}
        if identity == 'frostpunk-technology-tree':
            source_forms.add(words('Tech Tree'))
        target_forms = [v.strip() for v in layer[identity]['term'].split(' / ') if v.strip()]
        if not source_forms or not target_forms:
            continue

        def target_has(value):
            return any(term in value for term in target_forms)

        def source_has(source, key):
            return has_term(source, source_forms) or (len(source) <= 5 and has_term(key, source_forms))

        affected = []
        for row_id in changed:
            source, key, old, new = fields[row_id]
            if identity == 'frostpunk-cold' and re.search(r'\bcold[- ]blooded\b', current[row_id]['source'], re.I):
                continue
            if source in source_forms or (target_has(old) != target_has(new) and source_has(source, key)):
                affected.append(row_id)
        if not affected:
            continue
        matched = set(affected)
        for row_id, (source, key, old, new) in fields.items():
            if identity == 'frostpunk-cold' and re.search(r'\bcold[- ]blooded\b', current[row_id]['source'], re.I):
                continue
            if target_has(old) or target_has(new) or source_has(source, key):
                matched.add(row_id)
        selectors.append({
            'id': identity,
            'reason': 'An approved glossary term has a changed display value or a changed use of its approved form.',
            'triggers': affected,
            'sourceForms': sorted(source_forms),
            'targetForms': target_forms,
            'sourceIds': [i for i in current if i in matched],
        })
    return selectors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corrected', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or output == ROOT/'dist' or not output.is_relative_to(ROOT/'dist'):
        raise ValueError('Use a new output directory under project dist/')
    corrected_path = args.corrected.resolve()
    if not corrected_path.is_relative_to(ROOT/'dist') or corrected_path.name != 'manifest.json':
        raise ValueError('Use the corrected paired-corpus manifest from project dist/')
    frozen = {}

    def pin(path, expected=None):
        path = ROOT/path
        if path not in frozen:
            frozen[path] = path.read_bytes()
        raw = frozen[path]
        if expected is not None and sha(raw) != expected:
            raise ValueError(f'Input fingerprint differs: {path}')
        return raw

    def reference(path):
        path = ROOT/path
        return {'path': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                'sha256': sha(pin(path))}

    def read_ref(ref):
        return pin(ref['path'], ref['sha256'])

    checkpoint = load(pin('localization/CHECKPOINT.json'))['locales']['zh-TW']
    editorial = checkpoint['editorial']
    baseline_ref, corrected_ref = editorial['preflight'], reference(corrected_path)
    original, corrected = [load(read_ref(r)) for r in (baseline_ref, corrected_ref)]
    correction = load(read_ref(editorial['consolidation']))
    assert original['source'] == corrected['source'] == correction['sourceLang']
    assert original['inventory'] == corrected['inventory']
    assert original['native'] == corrected['native'] == correction['native']
    assert original['imageTextScope'] == corrected['imageTextScope']
    assert original['model'] == corrected['model'] == {'provider':'openai','name':'gpt-6.1-sol','reasoning':'high'}
    assert original['target'] == correction['beforeLang']
    assert corrected['target'] == checkpoint['draft']['compiledLang'] == correction['afterLang']
    assert corrected['targetManifest'] == correction['buildVerification']
    for ref in (original['source'], original['inventory'], original['target'], corrected['target'],
                corrected['targetManifest'], correction['rebuildVerification'], editorial['correctedCandidate']['fontCoverage']):
        read_ref(ref)

    def bundle(ref, manifest, name):
        expected = manifest['outputs'][name]
        raw = pin(Path(ref['path']).with_name(name), expected['sha256'])
        assert len(raw) == expected['bytes']
        return raw

    before, current = [
        [load(line) for line in bundle(ref, manifest, 'paired-corpus.jsonl').splitlines()]
        for ref, manifest in ((baseline_ref, original), (corrected_ref, corrected))
    ]
    changed = compare_corpora(before, current)
    assert len(before) == len(current) == editorial['semanticCoverageCredited'] == 23479
    assert changed == [r['id'] for r in correction['changedLangUnits']] and len(changed) == 1573
    assert all(a.get('owner') == b.get('owner') and a.get('wholeValueLock') == b.get('wholeValueLock')
               and a.get('intentionalUnchanged') == b.get('intentionalUnchanged') for a,b in zip(before,current))
    old, by_id = [{r['id']:r for r in rows} for rows in (before,current)]
    for row in correction['changedLangUnits']:
        identity = row['id']
        assert (row['before'],row['after'],row['owner']) == (
            old[identity]['targetUtf16Sha256'],by_id[identity]['targetUtf16Sha256'],by_id[identity]['owner'])
    regressions = load(bundle(corrected_ref, corrected, 'mandatory-regressions.json'))
    assert regressions == load(bundle(baseline_ref, original, 'mandatory-regressions.json'))
    mandatory = regressions['ids']
    assert len(set(mandatory)) == len(mandatory) == corrected['mandatoryRegressionUnits'] == 4151
    assert set(mandatory) == set().union(*map(set,regressions['components'].values()))
    groups = {source_parent(by_id[i]['key']) for i in changed}
    groups = {g for g in groups if not any(g.startswith(other+'/') for other in groups)}
    assert all(groups)

    context_ids = set()
    receipt_selectors = []
    for ref in correction['reviewReceipts']:
        receipt = load(read_ref(ref))
        linked = units_in({k:receipt[k] for k in CONTEXT_FIELDS & receipt.keys()})
        if linked:
            assert linked <= by_id.keys(), (ref['path'], linked-by_id.keys())
            context_ids.update(linked)
            receipt_selectors.append({
                'id': 'semantic-receipt-'+Path(ref['path']).stem[:3],
                'reason': 'Bound semantic review dependencies for related labels, phrasing and consumer context.',
                'sourceIds': [i for i in by_id if i in linked],
            })
    for ref in correction['adjudicationReceipts']:
        receipt = load(read_ref(ref))
        linked = units_in([receipt.get('crossScopeDecisions',{}),receipt.get('verifiedCinematicJoins',[])])
        assert linked <= by_id.keys()
        context_ids.update(linked)
    runtime_ids = set()
    registry_path = 'localization/source/special-scenes.json'
    registry = load(pin(registry_path))
    for case in registry['cases']:
        if case['id'] in correction['specialSceneChanges']:
            runtime_ids.update(case['sourceIds'])
    for component in ('interface-and-input','confirmed-native-display','all-special-scenes'):
        runtime_ids.update(regressions['components'][component])

    glossary_name = 'glossary-zh-TW.json'
    layer_raw = bundle(corrected_ref,corrected,glossary_name)
    assert layer_raw == bundle(baseline_ref,original,glossary_name)
    glossary_ref, = [r for r in corrected['frozenInputs'] if r['path'].endswith('/frostpunk/glossary.json')]
    glossary, layer = load(read_ref(glossary_ref)), load(layer_raw)
    assert [r['id'] for r in glossary] == list(layer) and len(layer) == 328
    approved = glossary_selectors(glossary, layer, old, by_id, changed)
    context_paths = {
        registry_path: 'Special-scene memberships and source dependency bindings.',
        'localization/source/cinematic-structure.json': 'Serialized cinematic order, predicates, and slot bindings.',
        'localization/source/cinematic-structure-validation.json': 'Round-trip check and unresolved source references.',
        'localization/source/credits-contract.json': 'Credits spans and preserved framing.',
        'localization/source/consumer-coverage.json': 'Known serialized consumers and unresolved source references.',
        'localization/source/review/native-source-dispositions-20261101/role-ledger.json': 'Native display units, consumer scope and reviewed non-display strings.',
        'localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json': 'Source voice and role decisions.',
        'localization/glossary/readiness/2026-10-29/source-roster-selection-20261031.json': 'Bound character and event role evidence.',
        checkpoint['probe']['receipt']['path']: 'Static probe, target locale identity and candidate face mapping.',
        editorial['correctedCandidate']['fontCoverage']['path']: 'Static glyph coverage on the corrected candidate.',
    }
    plan = {
        'schemaVersion':1,'cycle':1,'completeGroups':sorted(groups),
        'contextIds':[i for i in by_id if i in context_ids],
        'runtimeIds':[i for i in by_id if i in runtime_ids],
        'selectors':[*receipt_selectors,*CONCEPT_LINKS,*approved],
        'boundedGlossaryUses':LOCAL_GLOSSARY_USES,
        'contextFiles':[dict(reference(path),reason=reason) for path,reason in context_paths.items()],
        'cycleCorrectedIds':changed,
    }
    closure = build_closure(before,current,plan,mandatory)
    assert closure['changedIds'] == changed
    assert set(mandatory) <= set(closure['closureIds'])
    assert set(changed) <= set(closure['components']['context']['ids'])
    assert ids_hash(closure['closureIds']) == closure['closureIdsSha256']
    rows = [dict(by_id[i],baselineTarget=old[i]['target'],
                 baselineTargetUtf16Sha256=old[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    pending = {
        output/'closure-plan.json': encode(plan),
        output/'closure.json': encode(closure),
        output/'review-rows.jsonl': json_lines(rows),
        output/'changed-ids.txt': ('\n'.join(changed)+'\n').encode(),
        output/'closure-ids.txt': ('\n'.join(closure['closureIds'])+'\n').encode(),
    }
    assert sha(pending[output/'changed-ids.txt']) == closure['changedIdsSha256']
    assert sha(pending[output/'closure-ids.txt']) == closure['closureIdsSha256']
    for path in (__file__, 'tools/prepare_es419_editorial_closure.py', 'tools/ru_editorial_review_sets.py',
                 '/Users/antonkrutov/.codex/instructions/game-localization-audit-workflow.md'):
        pin(path)
    manifest = {
        'schemaVersion':1,'locale':'zh-TW','cycle':1,'baseline':baseline_ref,'corrected':corrected_ref,
        'application':editorial['consolidation'],'reviewerModel':corrected['model'],
        'headAtPreparation':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'coordinatorCoverageUnits':len(current),'changedUnits':len(changed),'closureUnits':len(rows),
        'mandatoryRegressionUnits':len(mandatory),'closureIdsSha256':closure['closureIdsSha256'],
        'affectedGlossaryConcepts':len(approved),
        'inputs':[dict(reference(path),bytes=len(raw)) for path,raw in sorted(frozen.items())],
        'outputs':[{'path':str(path.relative_to(ROOT)),'sha256':sha(raw),'bytes':len(raw)}
                   for path,raw in pending.items()],
        'status':'Independent dependency review pending owner authorization.',
    }
    output.mkdir()
    write_rebind_outputs(pending,frozen,output/'manifest.json',encode(manifest))
    print(json.dumps({k:manifest[k] for k in (
        'changedUnits','closureUnits','mandatoryRegressionUnits','affectedGlossaryConcepts','closureIdsSha256')}))


if __name__ == '__main__':
    main()
