#!/usr/bin/env python3
"""Compile coordinator adjudications and rebuild the Hindi independent correction closure."""

import argparse
from collections import defaultdict
from pathlib import Path

from build_es419_draft import case_values_sha256, encode, load, sha
from frostpunk_assets import parse_lang
from prepare_es419_review_bundle import json_lines
from prepare_hi_editorial_closure import glossary_selectors, parent, subtitle_evidence
from record_hi_semantic_adjudication import reference, utf16_hash
from ru_editorial_review_sets import build_closure, compare_corpora, ids_hash
from verify_hi_independent_delta import verify as verify_delta
from verify_hi_independent_review import read_output, verify
from verify_hi_review_adjudications import compile_drafts
from verify_hi_special_preparation import CHECKPOINT, ROOT, read_pinned


def with_target(rows, lang):
    updated = {}
    for identity, row in rows.items():
        index = row['ordinal']
        if index is None:
            updated[identity] = row
        else:
            record = lang[index]
            assert (record['ordinal'], record['key']) == (index, row['key'])
            value = record['value']
            updated[identity] = dict(row, target=value, targetUtf16Sha256=utf16_hash(value))
    return updated


def plan_closure(previous, changes, decisions, rows, prior_plan, registry, cinematic,
                 entry_ref, verified_archive_dependencies):
    order = list(rows)
    position = {identity: index for index, identity in enumerate(order)}
    changed = set(changes)
    groups = defaultdict(list)
    for identity, row in rows.items():
        groups[parent(row)].append(identity)
    important_groups = {parent(rows[identity]) for identity in changed}
    dependents = {identity: set(groups[parent(rows[identity])]) for identity in changes}
    context = set(prior_plan['contextIds'])
    context.update(identity for group in important_groups for identity in groups[group])
    context.update(identity for key in changed for identity in decisions[key]['dependencyIds'])
    runtime = set(prior_plan['runtimeIds'])
    files = {row['path']: row.copy() for row in prior_plan['contextFiles']}
    special = {}
    archive_context = dict(prior_plan.get('archiveContext', {}))
    for case in registry['cases']:
        matched = changed.intersection(case['sourceIds'])
        if not matched:
            continue
        kind = case['id']
        special[kind] = [identity for identity in order if identity in matched]
        runtime.update(matched)
        if kind == 'FP-DYNAMIC':
            for key in ('dateMonthDependencyGroup', 'cityRenameDependencyGroup', 'prototypeIntroDependencyGroup'):
                members = case[key]['sourceIds']
                if matched.intersection(members):
                    runtime.update(members)
        elif kind == 'FP-CINEMATIC':
            for basket in cinematic['baskets']:
                for entry in basket['entries']:
                    members = [line['sourceId'] for part in entry['parts'] for line in part['lines']]
                    touched = matched.intersection(members)
                    if touched:
                        runtime.update(members)
                        for identity in touched:
                            dependents[identity].update(members)
        elif kind != 'FP-COND':
            runtime.update(case['sourceIds'])
        for dep in case['nonTextDependencies']:
            path = dep['resource']
            if dep['storage'] == 'zstd-lossless' or path.startswith('localization/assets/videos/'):
                evidence = verified_archive_dependencies.get(path)
                expected = {'decodedSha256': dep['decodedSha256'], 'evidence': 'isolated archive read-back'}
                if evidence != expected:
                    raise ValueError(f'No pinned archive read-back for {path}')
                prior = archive_context.get(path, {})
                case_ids = list(dict.fromkeys([*prior.get('registryCases', []), kind]))
                archive_context[path] = {**evidence, 'registryCases': case_ids, 'reason': dep['locator']}
                continue
            entry = {'path': path, 'sha256': dep['decodedSha256'], 'reason': dep['locator']}
            if path in files:
                assert entry['sha256'] == files[path]['sha256']
            else:
                files[path] = entry
    for identity in changes:
        for entry in decisions[identity].get('contextFiles', []):
            path = entry['path']
            assert entry['reason'].strip()
            if path in files:
                assert files[path]['sha256'] == entry['sha256']
            else:
                files[path] = entry
    if archive_context:
        files[str(entry_ref['path'])] = {
            **entry_ref, 'reason': 'Isolated archive read-back for unchanged special-scene resources.',
        }
    for ref in files.values():
        read_pinned(ref)
    assert runtime <= rows.keys()
    selected = {**prior_plan['selectedParents'], **{
        group: members for group, members in groups.items() if group in important_groups
    }}
    reasons = {**prior_plan['standaloneReasons'], **{
        identity: 'Complete source-parent membership is recorded in selectedParents.' for identity in changes
    }}
    recheck = {identity for identity, item in decisions.items() if item.get('recheck')}
    invalidated = set(prior_plan.get('invalidatedIds', [])) | recheck
    return {
        **prior_plan, 'cycle': previous['cycle'] + 1,
        'contextIds': [identity for identity in order if identity in context],
        'runtimeIds': [identity for identity in order if identity in runtime],
        'selectedParents': selected, 'standaloneReasons': reasons,
        'cycleCorrectedIds': changes, 'currentCycleSpecialSceneChanges': special,
        'invalidatedIds': [identity for identity in order if identity in invalidated],
        'cycleContextDependents': {
            identity: sorted(peers - {identity}, key=position.__getitem__)
            for identity, peers in dependents.items()
        },
        'contextFiles': list(files.values()),
        'archiveContext': archive_context,
    }


def assemble(draft_refs, checkpoint, canonical):
    lane = load(checkpoint)['locales']['hi']
    state = lane['editorial']
    previous_ref = state['dependencyClosure']['manifest']
    previous = load(read_pinned(previous_ref))
    prior_plan = load(read_output(previous_ref, previous, 'closure-plan.json'))
    baseline_ref = previous['auditBinding']['baseline']
    baseline = load(read_pinned(baseline_ref))
    corpus = read_output(baseline_ref, baseline, 'paired-corpus.jsonl')
    rows = {row['id']: row for line in corpus.splitlines() if (row := load(line))}
    assert len(rows) == baseline['sourceUnits'] == 23479
    old_ref, lang, compiled, decisions, changed = compile_drafts(draft_refs, checkpoint)
    assert old_ref == previous['correctedLANG']
    prior = with_target(rows, parse_lang(read_pinned(old_ref)))
    current = with_target(rows, lang)
    assert compare_corpora(list(prior.values()), list(current.values())) == changed
    registry_ref = load(read_pinned(state['correctionApplication']['verification']))['sharedSpecialScenes']
    registry = load(read_pinned(registry_ref))
    cinematic_path = 'localization/source/cinematic-structure.json'
    cinematic = load(read_pinned({'path': cinematic_path, 'sha256': previous['inputs'][cinematic_path]}))
    entry_ref = {key: lane['specialScenePreparation']['ordinaryEntry'][key] for key in ('path', 'sha256')}
    entry = load(read_pinned(entry_ref))
    assert entry['locale'] == 'hi' and entry['status'] == 'passed' and entry['registry'] == registry_ref
    assert entry['sourceBinding'] == lane['sourceBinding'] and entry['workflowBinding'] == lane['workflowBinding']
    plan = plan_closure(previous, changed, decisions, current, prior_plan, registry, cinematic,
                        entry_ref, entry['nonTextDependenciesVerified'])
    glossary_raw = read_output(previous_ref, previous, 'glossary-hi.json')
    glossary = load(glossary_raw)
    workflow = load(read_pinned(lane['workflowBinding']))
    terms = load(read_pinned(workflow['glossary']['canonicalSource']))
    assert list(glossary) == [row['id'] for row in terms]
    selectors = {item['id']: item for item in plan['selectors']}
    assert len(selectors) == len(plan['selectors'])
    glossary_new = list(glossary_selectors(terms, glossary, rows, current, set(changed)))
    for item in glossary_new:
        identity = item['id']
        prior = selectors.get(identity)
        members = set(item['sourceIds']) | set(prior['sourceIds'] if prior else ())
        triggers = set(item['triggers']) | set(prior.get('triggers', []) if prior else ())
        selectors[identity] = {**item, 'sourceIds': [i for i in current if i in members],
                               'triggers': [i for i in current if i in triggers]}
    plan['selectors'] = list(selectors.values())
    regressions = read_output(previous_ref, previous, 'mandatory-regressions.json')
    mandatory = load(regressions)['ids']
    closure = build_closure(list(rows.values()), list(current.values()), plan, mandatory)
    review = [dict(current[i], baselineTarget=rows[i]['target'],
                   baselineTargetUtf16Sha256=rows[i]['targetUtf16Sha256'])
              for i in closure['closureIds']]
    payloads = {
        'closure-plan.json': encode(plan), 'closure.json': encode(closure),
        'review-rows.jsonl': json_lines(review), 'glossary-hi.json': glossary_raw,
        'mandatory-regressions.json': regressions,
        'timed-subtitle-cues.json': encode(subtitle_evidence(rows, current)),
    }
    for name in ('changed', 'closure'):
        ids = closure[f'{name}Ids']
        data = ('\n'.join(ids) + '\n').encode() if ids else b''
        assert sha(data) == ids_hash(ids)
        payloads[f'{name}-ids.txt'] = data
    digest = sha(compiled)
    name = f'corrected-{digest[:16]}.lang'
    target_ref = {'path': str((canonical / name).relative_to(ROOT)), 'sha256': digest}
    original = parse_lang(read_pinned(baseline['compiledLANG']))
    all_changes = set(closure['changedIds'])
    special = {
        case['id']: {
            'changedIds': [i for i in case['sourceIds'] if i in all_changes],
            'beforeValuesSha256': case_values_sha256(case, original),
            'afterValuesSha256': case_values_sha256(case, lang),
        }
        for case in registry['cases'] if all_changes.intersection(case['sourceIds'])
    }
    verification = {
        'schemaVersion': 1, 'siteLocale': 'hi', 'auditBinding': previous['auditBinding'],
        'baselineLANG': baseline['compiledLANG'], 'previousCorrectedLANG': old_ref,
        'correctedLangSha256': digest, 'nativeVerification': previous['nativeVerification'],
        'sharedSpecialScenes': registry_ref, 'affectedSpecialCases': special,
        'changedIds': closure['changedIds'], 'cycleChangedIds': changed,
        'orderedChangedIdsSha256': closure['changedIdsSha256'], 'langRecords': len(lang),
        'creditProtectedSpansVerified': True,
    }
    helpers = ('build_hi_review_corrections.py', 'verify_hi_review_adjudications.py')
    input_refs = [previous_ref, old_ref, entry_ref, *draft_refs, *plan['contextFiles'],
                  *(reference(ROOT / 'tools' / name) for name in helpers)]
    manifest = {
        **previous, 'cycle': plan['cycle'], 'correctedLANG': target_ref,
        'previousClosure': previous_ref, 'coordinatorAdjudications': draft_refs,
        'closureUnits': len(review), 'changedUnits': len(closure['changedIds']),
        'closureIdsSha256': closure['closureIdsSha256'], 'changedIdsSha256': closure['changedIdsSha256'],
        'affectedGlossaryConcepts': len([item for item in selectors.values() if 'sourceForms' in item]),
        'inputs': {**previous['inputs'], **{item['path']: item['sha256'] for item in input_refs}},
        'outputs': {key: sha(value) for key, value in payloads.items()},
    }
    return manifest, verification, {name: compiled, **payloads}, decisions


def delta_evidence(drafts, previous, current, old_ids, new_ids, changed, context_dependents):
    inherited = set(old_ids)
    current_ids = set(new_ids)
    retained = inherited & current_ids
    revised = set(changed)
    assert set(context_dependents) == revised
    assert all(set(members) <= current_ids for members in context_dependents.values())
    invalidations = {}
    retirements = {}
    for draft in drafts:
        wording = load(read_pinned(draft))
        for item in wording['decisions']:
            if item.get('recheck'):
                assert isinstance(item['recheck'], str) and item['recheck'].strip()
                assert item['id'] in retained and item['id'] not in revised
                entry = invalidations.setdefault(item['id'], {'evidence': draft, 'revisions': []})
                entry['reason'] = item['recheck']
            if item['id'] not in revised:
                continue
            related_ids = dict.fromkeys((*item['dependencyIds'], *context_dependents[item['id']]))
            for related in related_ids:
                if related in retained and related not in revised:
                    entry = invalidations.setdefault(related, {'evidence': draft, 'revisions': []})
                    entry['revisions'].append(item['id'])
        for identity, reason in wording.get('retirementReasons', {}).items():
            assert identity not in retirements and reason.strip()
            retirements[identity] = reason
    if set(retirements) != inherited - current_ids:
        raise ValueError('Every retirement from the previous closure needs an exact authored reason.')
    for entry in invalidations.values():
        if entry['revisions']:
            reason = 'Adjudicated or complete source-context dependent of: ' + ', '.join(entry['revisions'])
            entry['reason'] = ' '.join(filter(None, (entry.get('reason'), reason)))
    return {
        'previousClosure': previous, 'currentClosure': current,
        'invalidations': invalidations, 'retirementReasons': retirements,
    }


def build(checkpoint, drafts, review_ref, receipt_dir, destination, canonical):
    state = load(checkpoint)['locales']['hi']['editorial']
    review = load(read_pinned(review_ref))
    if review['complete'] is not True:
        raise ValueError('A partial audit cannot authorize application of the correction cycle.')
    if 'deltaManifest' in review:
        authorization = state['independent']['deltaAuthorization']
        assert review['authorization'] == authorization
        delta = load(read_pinned(review['deltaManifest']))
        packets = load(read_pinned(delta['currentPackets']))
        assert packets['closureManifest'] == state['dependencyClosure']['manifest']
        assert verify_delta(review['deltaManifest'], receipt_dir, authorization) == review
    else:
        assert verify(state, receipt_dir, require_complete=True) == review
    manifest, verification, payloads, decisions = assemble(drafts, checkpoint, canonical)
    required = {item['id'] for field in ('findings', 'unresolved') for item in review[field]}
    if not required <= decisions.keys():
        raise ValueError(f'Missing adjudications: {sorted(required - decisions.keys())}')
    if not verification['cycleChangedIds']:
        raise ValueError('Use unchanged-hash validation when all findings are rejected.')
    verification['completedReview'] = review_ref
    manifest['completedReview'] = review_ref
    manifest['inputs'][review_ref['path']] = review_ref['sha256']
    previous_ref = manifest['previousClosure']
    previous = load(read_pinned(previous_ref))
    old_ids = read_output(previous_ref, previous, 'closure-ids.txt').decode().splitlines()
    new_ids = payloads['closure-ids.txt'].decode().splitlines()
    manifest_bytes = encode(manifest)
    current_ref = {'path': str((canonical / 'manifest.json').relative_to(ROOT)), 'sha256': sha(manifest_bytes)}
    context_dependents = load(payloads['closure-plan.json'])['cycleContextDependents']
    evidence = delta_evidence(drafts, previous_ref, current_ref, old_ids, new_ids,
                              verification['cycleChangedIds'], context_dependents)
    destination.mkdir()
    for name, raw in {**payloads, 'verification.json': encode(verification),
                      'invalidation-evidence.json': encode(evidence), 'manifest.json': manifest_bytes}.items():
        with (destination / name).open('xb') as stream:
            stream.write(raw)
    return manifest


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--draft', action='append', type=Path, required=True)
    parser.add_argument('--review-verification', type=Path, required=True)
    parser.add_argument('--receipts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--canonical', type=Path)
    args = parser.parse_args()
    destination = args.output.resolve()
    canonical = args.canonical.resolve() if args.canonical else destination
    if any(ROOT / 'dist' not in path.parents for path in (destination, canonical)) or destination.exists():
        parser.error('Choose paths under dist and a fresh output.')
    drafts = [reference(path.resolve(strict=True)) for path in args.draft]
    accepted = reference(args.review_verification.resolve(strict=True))
    result = build(CHECKPOINT.read_bytes(), drafts, accepted, args.receipts.resolve(strict=True),
                   destination, canonical)
    print(result['correctedLANG'])
