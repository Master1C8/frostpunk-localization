#!/usr/bin/env python3
"""Prepare the exact Czech independent reread after applied editorial corrections."""
import argparse
from collections import defaultdict
from pathlib import Path

from build_es419_draft import ROOT, encode, load, sha
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from prepare_ar_editorial_closure import structured_text_evidence
from prepare_ar_independent_delta import native_rows, review_packets
from prepare_cs_editorial_closure import affected_terms
from prepare_cs_semantic_baseline import fingerprint
from prepare_es419_review_bundle import json_lines
from read_vi_editorial_packet import parent
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, delta_review, ids_hash
from validate_source import validate_target

COMPOSITE_CASES = {'FP-COND', 'FP-DYNAMIC', 'FP-CINEMATIC', 'FP-SUBTITLE'}
CONTEXT_LOCAL_TERMS = {
    'frostpunk-convicts': ({22964}, 'The change concerns guarding and keeps the convict class.'),
    'frostpunk-lords': ({9488}, 'The change concerns the escort and keeps the lords as the target group.'),
    'frostpunk-hungry': ({23375}, 'The change widens the set of worse conditions and keeps the Hungry threshold.'),
    'frostpunk-cookhouse': ({1183, 1184, 1189, 1190, 1199, 1200},
                           'The product captions restore readiness while preserving the Cookhouse identity.'),
    'frostpunk-prison': ({5189}, 'The change specifies a custodial sentence and preserves both Prison references.'),
    'frostpunk-foreman': ({3270, 21046}, 'The changes concern the speaker and prior employment within their scenes.'),
    'frostpunk-shipment': ({9015, 9037, 9044}, 'The telegrams concern dispatch status and preserve the shipment identity.'),
    'frostpunk-workers': ({3304}, 'The strike report corrects causality and retains the worker class in the genitive.'),
    'frostpunk-bridge': ({6053}, 'The dismantling outcome changes how snow settles and retains the same bridge.'),
    'frostpunk-outpost-team': ({12593}, 'The tutorial inflects the existing team name for the assignment instruction.'),
}
HUNGARIAN_CONTEXT_LOCAL_TERMS = {
    'frostpunk-generator': ({23112}, 'The deictic construction-site logistics instruction changes syntax. The Generator referent and its displayed name are unchanged.'),
    'frostpunk-discontent': ({15732, 15734}, 'The identical captions restore an actual reduction effect and keep the same Discontent metric and wording.'),
    'frostpunk-order': ({7394}, 'The scene corrects the relationship between city unity and the player leading the New Order. The separate Order faction name is unchanged.'),
    'frostpunk-guards': ({9828}, 'The capture outcome keeps the guards and clarifies who recovered the supplies. The troop name is unchanged.'),
    'frostpunk-londoners': ({6765}, 'The outcome restores persuasion to stay and keeps the same named Londoners group. Only its syntactic case changes.'),
    'frostpunk-wood': ({7065}, 'The recovered amount stays 47 units of Wood. The resource noun changes from object case to subject case.'),
    'frostpunk-efficiency': ({23044}, 'Potential gains the exact extraction-efficiency referent in this panel. The established efficiency measurement and other labels are unchanged.'),
    'frostpunk-shipment': ({22801}, 'This evacuation panel distinguishes a mixed transport from cargo. The typed evacuation surfaces are bound explicitly in the adjudication.'),
    'frostpunk-raw-food': ({14174}, 'The objective keeps the Raw Food resource and corrects the staffing complement for this industry.'),
}
HUNGARIAN_CYCLE_3_LOCAL_TERMS = {
    'frostpunk-londoners': ({6849}, 'The agitator remains a member of the named Londoners faction. The three related crowd outcomes are linked explicitly.'),
    'frostpunk-wood': ({9762}, 'This requirement retains 100 units of Wood and switches to an impersonal requirement using the same resource noun.'),
    'frostpunk-hope': ({22046}, 'The introductory subtitle resumes the plural weeks across the neighboring cues. It uses hope as an ordinary emotion outside the game metric.'),
    'frostpunk-discontent': ({14616}, 'The two-shift tooltip identifies the schedule as the cause of greater discontent. The name and definition of the metric stay fixed.'),
    'frostpunk-dreadnought': ({10950}, 'The group sets out for the same Dreadnought under its own means. The correction changes arrival certainty and the grammatical case of the ship name.'),
    'frostpunk-two-shifts': ({2600}, 'The worker dialogue asks whether the same Two Shifts schedule is justified. The linked strike and schedule fields retain that approved name.'),
}
HUNGARIAN_CYCLE_4_LOCAL_TERMS = {
    'frostpunk-discontent': ({14616}, 'The tooltip restores the stated comparison in the specific Two Shifts tradeoff. The Discontent metric name and its other consumers stay fixed.'),
    'frostpunk-dreadnought': ({10958}, 'This tooltip adopts the wording of the exact 10950 match. The ship identity and label stay fixed.'),
    'frostpunk-two-shifts': ({14616}, 'The tooltip makes Two Shifts the grammatical subject and restores the comparison stated in the adjacent named effect.'),
}
HUNGARIAN_CYCLE_5_LOCAL_TERMS = {
    'frostpunk-convicts': ({3035}, 'The Irish republicans arrive among the convicts in this intake scene. The approved convict class stays fixed and the exact intake counterparts are linked.'),
    'frostpunk-administration': ({22179}, 'The patch-note heading adopts the previously verified building label. The tutorial, building labels and relevant completion scene are linked explicitly.'),
}


def prepare(correction_ref, locale='cs'):
    frozen = {}

    def pin(ref):
        path = (ROOT / ref['path']).resolve()
        if path not in frozen:
            frozen[path] = path.read_bytes()
        data = frozen[path]
        assert sha(data) == ref['sha256'], path
        return data

    def output(ref, manifest, name):
        expected = manifest['outputs'][name]
        data = pin({'path': str(Path(ref['path']).with_name(name)), 'sha256': expected['sha256']})
        assert len(data) == expected['bytes']
        return data

    correction = load(pin(correction_ref))
    prior_ref = correction['previousClosure']
    prior = load(pin(prior_ref))
    decisions = load(pin(correction['independentAdjudication']))
    verification_ref = decisions['verification']
    verified = load(pin(verification_ref))
    cycle = correction['cycle']
    assert correction['locale'] == prior['locale'] == decisions['locale'] == locale
    assert cycle == prior['cycle'] + 1 and correction['beforeLang'] == prior['target']
    assert prior_ref == verified['closureManifest'] == decisions['closureManifest']
    if locale == 'cs':
        assert verified['locale'] == locale and verified['target'] == prior['target'] and not verified['clean']
        assert prior['closureIdsSha256'] == verified['closureIdsSha256']
    else:
        assert locale == 'hu' and verified['reviewedTarget'] == prior['target'] and verified['findings']
    assert verified['reviewedUnits'] == prior.get('reviewUnits', prior['closureUnits'])

    baseline_ref = prior['baseline']
    baseline = load(pin(baseline_ref))
    source, old, final = [parse_lang(pin(r)) for r in (baseline['source'], correction['beforeLang'], correction['target'])]
    assert len(source) == len(old) == len(final) == 23475
    assert all(validate_target(source, rows) for rows in (old, final))
    build, repeat = (load(pin(correction[k])) for k in ('buildVerification', 'rebuildVerification'))
    assert {k: v for k, v in build.items() if k != 'artifact'} == {k: v for k, v in repeat.items() if k != 'artifact'}
    assert build['compiledLangSha256'] == correction['target']['sha256'] and build['wholeValueLocksChecked'] == 804
    assert pin(correction['target']) == pin({'path': repeat['artifact'], 'sha256': repeat['compiledLangSha256']})

    baseline_rows = [load(line) for line in output(baseline_ref, baseline, 'paired-corpus.jsonl').splitlines()]
    order = [row['id'] for row in baseline_rows]
    assert len(order) == 23479 and ids_hash(order) == baseline['canonicalIdsSha256']
    native_sources = {row['id']: row for row in baseline_rows[len(source):]}
    native_ref = correction['native']['authored']
    prior_native = prior.get('native')
    if prior_native is None:
        prior_native = load(pin(prior['application']))['native']['authored']
    assert correction['previousNativeSnapshot']['sha256'] == prior_native['sha256']
    native = pin(native_ref)
    before, after = [], []
    for row, src, a, b in zip(baseline_rows, source, old, final):
        assert row['id'] == f"english.lang:{src['ordinal']}" and row['source'] == src['value']
        assert row['key'] == src['key'] == a['key'] == b['key']
        for records, lang in ((before, a), (after, b)):
            records.append(dict(row, target=lang['value'], targetUtf16Sha256=fingerprint(lang['value'])))
    before.extend(native_rows(load(pin(correction['previousNativeSnapshot'])), native_sources))
    after.extend(native_rows(load(native), native_sources))
    past, current = ({row['id']: row for row in records} for records in (before, after))
    assert list(past) == list(current) == order
    changed = correction['changedLang'] + correction['changedNative']
    assert changed == [i for i in order if past[i]['target'] != current[i]['target']]
    accepted = [row for row in decisions['decisions'] if row['decision'] != 'reject']
    accepted.extend(decisions.get('supplementalCorrections', []))
    edits = {row['id']: row for row in accepted}
    assert len(edits) == len(accepted)
    assert set(changed) == edits.keys()
    assert all(edits[i]['value'] == current[i]['target'] for i in changed)

    prior_closure = load(output(prior_ref, prior, 'closure.json'))
    assert prior_closure['closureIdsSha256'] == prior['closureIdsSha256']
    old_scope = set(prior_closure['closureIds'])
    mandatory_raw = output(prior_ref, prior, 'mandatory-regressions.json')
    mandatory = load(mandatory_raw)['ids']
    assert len(mandatory) == prior['mandatoryRegressionUnits']
    glossary_filename = f'glossary-{locale}.json'
    glossary_raw = output(prior_ref, prior, glossary_filename)
    glossary = load(glossary_raw)
    canonical_ref, = [ref for ref in baseline['frozenInputs'] if ref['path'].endswith('/frostpunk/glossary.json')]
    terms = load(pin(canonical_ref))
    assert list(glossary) == [row['id'] for row in terms] and len(terms) == 328

    groups = defaultdict(list)
    owner = {row['id']: parent(row.get('key'), row['id']) for row in after}
    for i in order:
        groups[owner[i]].append(i)
    links = {i for entry in edits.values() for i in entry['dependencyIds']}
    context_scope = set(changed)
    # Keep cycle 2 reproducible. Later Hungarian cycles retain every linked
    # unit in the selectors without expanding unrelated rows of its parent.
    if locale == 'hu' and cycle == 2:
        context_scope.update(links)
    context = {member for i in context_scope for member in groups[owner[i]]}
    scenes = load(pin(baseline['specialScenes']))['cases']
    runtime = set()
    for scene in scenes:
        name = scene['id']
        if name not in correction['specialSceneChanges']:
            continue
        members = set(scene['sourceIds'])
        assert set(correction['specialSceneChanges'][name]) == members & set(changed)
        # Composite registry entries cover multiple independent consumers.
        # Complete parents and adjudicated links identify the affected ones.
        runtime.update(members & (context | links) if name in COMPOSITE_CASES else members)
    native_proof = correction['native']['staticVerification']
    replacements = {ref['path']: ref['sha256'] for ref in (correction['specialSceneDecisions'], native_proof)}
    context_files = [dict(r, sha256=replacements.get(r['path'], r['sha256'])) for r in prior_closure['nonUnitContext']]
    if not any(r['path'] == native_proof['path'] for r in context_files):
        context_files.append(dict(native_proof, reason='Source-pinned native display declaration and read-back.'))
    for context_ref in context_files:
        pin(context_ref)
    selectors = [
        {'id': i, 'sourceIds': [i, *entry['dependencyIds']], 'reason': entry['reason']}
        for i, entry in edits.items() if entry['dependencyIds']
    ]
    excluded_matches = []
    local_terms = CONTEXT_LOCAL_TERMS if locale == 'cs' else {}
    if locale == 'hu':
        local_terms = {
            2: HUNGARIAN_CONTEXT_LOCAL_TERMS,
            3: HUNGARIAN_CYCLE_3_LOCAL_TERMS,
            4: HUNGARIAN_CYCLE_4_LOCAL_TERMS,
            5: HUNGARIAN_CYCLE_5_LOCAL_TERMS,
        }.get(cycle, {})
    for item in affected_terms(terms, glossary, past, current, set(changed)):
        identifier = item['id']
        triggers = {int(i.rsplit(':', 1)[1]) for i in item['triggerIds']}
        local = local_terms.get(identifier)
        if locale == 'hu' and local is not None:
            assert triggers == local[0], identifier
        if local is not None and triggers <= local[0]:
            assert set(item['triggerIds']) <= context
            excluded_matches.append({'id': identifier, 'triggerIds': item['triggerIds'], 'reason': local[1]})
            continue
        if locale == 'cs' and identifier == 'frostpunk-citizens' and triggers <= {21441, 21443, 21444}:
            typed = ('Population/AgentTypes/', 'Population/SocialClasses/')
            item['sourceIds'] = [i for i in item['sourceIds'] if current[i]['key'].startswith(typed)]
            assert set(item['triggerIds']) <= set(item['sourceIds'])
            item['reason'] = 'This change corrects the typed Citizen filters and class names. Keep their exact label consumers and the explicitly linked quest templates.'
        selectors.append(item)
    plan = {
        'schemaVersion': 1, 'cycle': cycle, 'contextIds': [i for i in order if i in context],
        'standaloneReasons': {i: 'The full source parent is in contextIds.' for i in correction['changedLang']},
        'runtimeIds': [i for i in order if i in runtime], 'cycleCorrectedIds': changed,
        'selectors': selectors, 'contextLocalTermMatches': excluded_matches, 'contextFiles': context_files,
        'nativeContext': {i: {'files': [native_proof['path']], 'unitIds': [i]} for i in correction['changedNative']},
    }
    initial = build_closure(before, after, plan, mandatory)
    affected_components = ('context', 'repetitions', 'concepts-referents-risk', 'runtime-bindings')
    affected = {i for name in affected_components for i in initial['components'][name]['ids']}
    invalidated = (old_scope & affected) - set(changed)
    plan['invalidatedIds'] = [i for i in order if i in invalidated]
    closure = build_closure(before, after, plan, mandatory)
    assert closure['changedIds'] == changed
    retired = old_scope - set(closure['closureIds'])
    retirement = {i: 'Unchanged and outside the current corrections and their dependencies.' for i in order if i in retired}
    delta = delta_review(order, prior_closure, closure, changed, invalidated, retirement)
    delta.update(previousClosure=prior_ref, previousVerification=verification_ref)

    review = [dict(current[i], baselineTarget=past[i]['target'],
                   baselineTargetUtf16Sha256=past[i]['targetUtf16Sha256']) for i in closure['closureIds']]
    by_id = {row['id']: row for row in review}
    derived, = [record['derived'] for record in build['batches'] if 'headingsPath' in record['derived']]
    contract = load(pin({'path': str(DEFAULT_CONTRACT), 'sha256': derived['contractSha256']}))
    headings = pin({'path': derived['headingsPath'], 'sha256': derived['headingsSha256']})
    credits, tracks = structured_text_evidence(current, past, contract, load(headings))
    packets, index = review_packets([by_id[i] for i in delta['reviewIds']], changed, mandatory, contract['sourceId'])
    outputs = {
        'closure-plan.json': encode(plan), 'closure.json': encode(closure), 'delta.json': encode(delta),
        'changed-ids.txt': ('\n'.join(changed) + '\n').encode(),
        'closure-ids.txt': ('\n'.join(closure['closureIds']) + '\n').encode(),
        'review-ids.txt': ('\n'.join(delta['reviewIds']) + '\n').encode(),
        'mandatory-regressions.json': mandatory_raw, glossary_filename: glossary_raw,
        'review-rows.jsonl': json_lines(review), 'native-authored.json': native,
        'editable-credit-headings.jsonl': json_lines(credits), 'timed-subtitle-cues.json': encode(tracks), **packets,
    }
    assert sha(outputs['review-ids.txt']) == ids_hash(delta['reviewIds'])
    reviewed = set(delta['reviewIds'])
    manifest = {
        'schemaVersion': 1, 'locale': locale, 'cycle': cycle, 'baseline': baseline_ref, 'correction': correction_ref,
        'previousClosure': prior_ref, 'previousVerification': verification_ref, 'target': correction['target'],
        'native': native_ref, 'currentGlossaryFingerprint': prior['currentGlossaryFingerprint'],
        'imageTextScope': prior['imageTextScope'], 'closureUnits': len(review), 'changedUnits': len(changed),
        'mandatoryRegressionUnits': len(mandatory), 'mandatoryRegressionReviewUnits': len(reviewed & set(mandatory)),
        'closureIdsSha256': closure['closureIdsSha256'], 'reviewUnits': len(reviewed),
        'reviewIdsSha256': delta['reviewIdsSha256'], 'packets': len(index),
        'structuredReview': {
            'creditHeadingSpans': len(credits) if contract['sourceId'] in reviewed else 0,
            'timedSubtitleCues': sum(len(track['cues']) for track in tracks if track['id'] in reviewed),
        },
        'outputs': {name: {'sha256': sha(data), 'bytes': len(data)} for name, data in outputs.items()},
    }
    if locale == 'hu':
        manifest['model'] = prior['model']
    return manifest, outputs, frozen


def main():
    if not __debug__:
        raise RuntimeError('Delta preparation requires validation assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--correction', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--locale', choices=('cs', 'hu'), default='cs')
    args = parser.parse_args()
    output = args.output.resolve()
    correction = args.correction.resolve()
    assert (ROOT / 'dist') in output.parents and not output.exists()
    reference = {'path': str(correction.relative_to(ROOT)), 'sha256': sha(correction.read_bytes())}
    manifest, files, frozen = prepare(reference, args.locale)
    output.mkdir()
    write_rebind_outputs({output / name: data for name, data in files.items()}, frozen,
                         output / 'manifest.json', encode(manifest))
    print(f"{manifest['reviewUnits']} independent {args.locale} delta units in {manifest['packets']} packets")


if __name__ == '__main__':
    main()
