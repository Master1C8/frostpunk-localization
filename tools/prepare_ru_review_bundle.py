#!/usr/bin/env python3
"""Freeze complete source/target review inputs; never launch reviewers or edit text."""
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess

from frostpunk_assets import parse_lang, build_lang
from validate_source import validate_target
from rebind_source_classification import write_rebind_outputs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'localization/locales/ru/audit/release-readiness-20261101'
sha = lambda data: hashlib.sha256(data).hexdigest()
encode = lambda obj: (json.dumps(obj, ensure_ascii=True, indent=2)+'\n').encode()
read = lambda path: json.loads(path.read_bytes())
ref = lambda path: {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def main(output=OUT, readiness_path=None):
    global OUT
    OUT = output.resolve()
    if not OUT.is_relative_to(ROOT):
        raise ValueError('Review output must remain in the canonical project')
    if OUT.exists():
        raise ValueError('Existing review bundle outcome requires reconciliation')
    readiness = None
    extra_frozen = {}
    native_info = None
    if readiness_path is not None:
        readiness_path = readiness_path.resolve()
        readiness_raw = readiness_path.read_bytes()
        readiness = json.loads(readiness_raw)
        if readiness['status'] != 'passed' or readiness['targetLocale'] != 'ru':
            raise ValueError('Static source/glossary/special readiness required')
        extra_frozen[readiness_path] = readiness_raw
        for path, digest in readiness['bindings'].items():
            p = ROOT/path
            raw = p.read_bytes()
            if sha(raw) != digest:
                raise ValueError('Readiness input changed: '+path)
            extra_frozen[p] = raw
    manifest_path = ROOT/'localization/locales/ru/build/draft-manifest.json'
    manifest = read(manifest_path)
    source_path = ROOT/'localization/assets/localizations/english.lang'
    inventory_path = ROOT/'localization/source/english-occurrences.jsonl'
    target_path = ROOT/manifest['artifact']
    original = source_path.read_bytes()
    translated = target_path.read_bytes()
    inventory_raw = inventory_path.read_bytes()
    assert sha(original) == manifest['sourceLangSha256']
    assert sha(translated) == manifest['artifactSha256']
    assert sha(inventory_raw) == manifest['sourceInventorySha256']
    source, target = parse_lang(original), parse_lang(translated)
    inventory = [json.loads(line) for line in inventory_raw.splitlines()]
    assert len(source) == len(target) == len(inventory) == 23475
    assert build_lang(source) == original and build_lang(target) == translated
    validate_target(source, target)
    for path, digest in manifest['validationDependencies'].items():
        assert sha((ROOT/path).read_bytes()) == digest
    owners = {}
    reasons = {}
    packets = []
    for record in manifest['batches']:
        path = ROOT/record['path']
        raw = path.read_bytes()
        assert sha(raw) == record['sha256']
        batch = json.loads(raw)
        ids = list(batch['translations'])
        if 'creditsHeadings' in batch:
            ids.append('english.lang:330')
        if 'subtitleCues' in batch:
            ids.extend(read(ROOT/batch['subtitleCues'])['tracks'])
        assert len(ids) == record['strings']
        for identity in ids:
            assert identity not in owners
            owners[identity] = record['path']
        reasons.update(batch.get('intentionalUnchanged', {}))
        packets.append({'id': path.stem, 'authoringPath': record['path'],
                        'ids': sorted(ids, key=lambda value: int(value.split(':')[1])),
                        'context': 'Owning author batch, not proof of a complete consumer scene. Consult the full inventory and frozen scene/consumer evidence for required neighbors.'})
    assert len(owners) == 23475 and len(packets) == 236
    paired = []
    for row, a, b in zip(inventory, source, target):
        identity = f"english.lang:{a['ordinal']}"
        assert identity == row['id'] and a['key'] == b['key'] == row['key']
        assert a['value'] == row['value']
        paired.append({'id': identity, 'ordinal': a['ordinal'], 'key': a['key'],
                       'role': row['role'], 'source': a['value'], 'target': b['value'],
                       'sourceUtf16Sha256': sha(a['value'].encode('utf-16le', 'surrogatepass')),
                       'targetUtf16Sha256': sha(b['value'].encode('utf-16le', 'surrogatepass')),
                       'owner': owners[identity], 'intentionalUnchanged': reasons.get(identity)})
    assert sum(r['source'] != r['target'] for r in paired) == 22613
    candidate_unchanged = [r for r in paired if r['role'] in ('display', 'mixed') and r['source'] == r['target']]
    assert len(candidate_unchanged) == 58 and all(r['intentionalUnchanged'] for r in candidate_unchanged)
    if readiness is not None:
        from frostpunk_native_text_patch import patch_literal_data
        from frostpunk_native_strings import decode_macho, extract_strings
        from sign_ru_native_candidate import verify_signer_changes
        authored_path = ROOT/readiness['nativeAuthored']
        receipt_path = ROOT/readiness['nativeReceipt']
        original_path = ROOT/readiness['nativeOriginal']
        authored = read(authored_path)
        receipt = read(receipt_path)
        signed_path = ROOT/receipt['artifact']
        original_native = original_path.read_bytes()
        signed_native = signed_path.read_bytes()
        if sha(original_native) != readiness['nativeOriginalSha256'] or sha(signed_native) != receipt['sha256']:
            raise ValueError('Native source/target identity differs')
        unsigned, _ = patch_literal_data(original_native, authored)
        verify_signer_changes(unsigned, signed_native)
        after_native = {r['id']: r for r in extract_strings(signed_native, decode_macho(signed_native))}
        edits = sorted(authored['edits'], key=lambda r: r['sourceSpan'])
        if len(edits) != readiness['nativeDisplayUnits']:
            raise ValueError('Native display inventory differs')
        for edit in edits:
            assert after_native[edit['id']]['value'] == edit['target']
            paired.append({'id': edit['id'], 'ordinal': None, 'key': None,
                           'resourceKind': 'native UTF16 physical slot', 'sourceSpan': edit['sourceSpan'],
                           'role': 'display', 'source': edit['source'], 'target': edit['target'],
                           'sourceUtf16Sha256': sha(edit['source'].encode('utf-16le')),
                           'targetUtf16Sha256': sha(edit['target'].encode('utf-16le')),
                           'owner': str(authored_path.relative_to(ROOT)), 'intentionalUnchanged': None,
                           'consumerContext': edit['context'], 'adaptation': edit['adaptation']})
        packets.append({'id': 'native-confirmed-display', 'authoringPath': str(authored_path.relative_to(ROOT)),
                        'ids': [r['id'] for r in edits], 'context': 'Use the adopted native role ledger and full actual consumer/branch evidence, including all Invalid references and bound LANG dependencies.'})
        if len(paired) != readiness['declaredEditorialUnits']:
            raise ValueError('Declared editorial unit inventory differs')
        native_info = {'source': ref(original_path), 'target': ref(signed_path),
                       'authored': ref(authored_path), 'receipt': ref(receipt_path), 'units': len(edits)}
        extra_frozen[original_path] = original_native
    corpus = b''.join((json.dumps(row, ensure_ascii=True, separators=(',', ':'))+'\n').encode() for row in paired)
    briefs = {}
    common = '''Work only in /Users/antonkrutov/Desktop/frostpunk. Read applicable AGENTS.md, the mandatory site/localization references and this bundle manifest. The owner must separately authorize this assignment before launch. Model: openai/gpt-6.1-sol/high, explicitly pinned; no Astra, no inherited history, no descendants or other model calls. Read-only source/target/glossary/code; write only your own evidence directory. Never stage, commit, change a helper, launch a game/installer, install a mod, publish, deploy or alter a server. Do not read official Russian wording. All Russian replacement wording remains the coordinator's responsibility; return findings and correction requirements in English, not newly translated phrases. Bind coverage/findings to exact input hashes. No sampling, estimated read counts or inferred clean status. Report actual token telemetry if available; otherwise unknown.\n\n'''
    briefs['01-source-review.txt'] = (common+'''Role: independent source-readiness review before the complete semantic audit.
Inspect the current source handoff, original-source anomalies, the frozen native source inventory, actual relevant native consumers and source/glossary roster evidence. Resolve display text versus technical identities, generated save data, diagnostics, unused/unknown scope and locale formatting from evidence. Focus native save-name/feedback/ordinal/24h surfaces and relevant aliases; do not demand a speculative proof of all engine behavior or quietly exclude a plausible visible field. Classify remaining original source defects and runtime uncertainty separately from missing extraction. No invented English originals or foreign pivots. Do not rerun unchanged byte searches. Use LC_FUNCTION_STARTS rather than distant retained RTTI symbols for native function bounds. Explain which source/glossary/special-case prerequisites can actually pass and the exact remaining work, with reproducible selectors/IDs. No ordinary target review or native patch until prerequisites are settled.
Output only evidence/01-source-review/: one complete objective finding list, supported dispositions, exact read scope/hashes and a concise final report. Do not declare unknowns passed.
''').encode()
    briefs['02-semantic-review.txt'] = (common+'''Role: one complete source-to-Russian semantic audit under the universal editorial protocol.
Entry guard: the coordinator must first settle source/glossary/special-case prerequisites and refreeze the actual final pre-audit wording; this candidate bundle is not permission to bypass that guard. Reconcile every hash before reading. Read every final in-scope unit once with complete scene/branch/consumer context, including titles, choices, voices, UI, credits and subtitle/cinematic assembly. Owning batches are a queue, not complete-scene proof. Read the complete compact working glossary once, then only concrete evidence as needed. Check fidelity, omission/addition, person/agency/tense/modality, quantities/domains, unknown/hidden gender, approved terminology, grammar, humor and information state. Preserve classified source defects rather than inventing repairs. Return one exhaustive objective finding list after complete coverage; no taste rewrites or serial first-error cycles. Describe correction requirements in English without authoring replacement Russian. Do not count a loop, validator, sample or truncated output as reading. Reconcile all23475 stored dispositions and any additional accepted native text scope.
Output only evidence/02-semantic-review/: immutable source/target/glossary hashes, exact fully read IDs/subunits, unresolved units and one consolidated findings list. Large credits/subtitles may be read in complete tracked subunits; credit the parent only when all required subunits are read. No independent-diff acceptance claimed from this role.
''').encode()
    briefs['03-independent-diff.txt'] = (common+'''Role: clean independent dependency-aware diff audit after the complete semantic pass and consolidated coordinator corrections.
Entry guard: do not launch until the first full pass, adjudicated correction batch and immutable current closure/regression catalog exist. The coordinator will pin the actual final artifact and closure; this candidate bundle alone is insufficient. Review every changed ID and complete current first-cycle closure plus mandatory regressions against source/glossary and actual context. For a later delta use exactly corrected IDs + new closure IDs + explicitly invalidated prior IDs. Preserve justified removed dependencies without rereading unchanged retired rows. Identify actors/possessors and preserve unknown identities/agency; check numerical labels in whole prose and actual declared domains. Return objective findings in English without Russian replacement generation. A clean verdict requires unchanged hashes and complete actual coverage, not only structural success. Be distinct from the author and first semantic reviewer. Do not infer runtime/font/loader success.
Output only evidence/03-independent-diff/: input/closure/component hashes, exact read set, findings and clean/needs-review verdict. Report actual usage when exposed, never estimated counts.
''').encode()
    if readiness is not None:
        briefs['02-semantic-review.txt'] += b'''\nCurrent entry: the source/glossary/static special prerequisites are now passed for this pinned declared corpus. The owner authorized this read-only reviewer as role2; no new permission or descendants are implied. This bundle contains23475 LANG dispositions plus four genuine native physical IDs,23479 total. Native rows have null ordinal/key, never a fabricated LANG key. Read every unit, and track semantic coverage independently from protected syntax or role-ledger metadata. Use contracts-20261101/cinematic-review-order.json to review all840 lines in actual212-part order; do not review them solely in LANG order. Keep original unavailable keys/slides and classified developer/data/ordinal runtime questions explicit. Runtime unobserved alone does not block the authorized static semantic pass. Report objective source/context gaps if found, but finish all available units instead of stopping at the first finding.\n'''
    source_refs = [
        'localization/project.json', 'localization/locales/ru/config.json', 'localization/ASSET_HANDOFF.md',
        'localization/source/preserve-exactly.json', 'localization/source/special-scenes.json',
        'localization/source/credits-contract.json', 'localization/source/cinematic-structure.json',
        'localization/source/native-text-inventory.json',
        'localization/source/review/native-source-inventory-20261101/current-decision.json',
        'localization/source/review/native-source-inventory-20261101/utf16-literals.json',
        'localization/source/review/native-source-inventory-20261101/interior-view-inspection.json',
        'localization/glossary/glossary.json', 'localization/glossary/locales/ru/draft.json',
        'localization/glossary/locales/ru/working-reference.txt', 'localization/glossary/locales/ru/draft-state.json',
        'localization/glossary/locales/ru/review/coverage-index.json',
        'localization/glossary/readiness/2026-10-29/source-roster-selection-20261031.json',
        'localization/glossary/readiness/2026-10-29/source-selection-review-20261031.json',
        'localization/probe/runtime-control-20261029/result.json',
    ]
    if readiness is not None:
        source_refs = list(readiness['bindings'])
    pending = {OUT/'paired-corpus.jsonl': corpus, OUT/'packet-index.json': encode(packets)}
    pending.update({OUT/name: raw for name, raw in briefs.items()})
    result = {'schemaVersion': 1, 'kind': 'complete candidate review input; not editorial acceptance or a player release',
              'createdFromHead': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'locale': 'ru', 'sourceLocale': 'en', 'model': {'provider': 'openai', 'model': 'gpt-6.1-sol', 'reasoning': 'high'},
              'reviewersAuthorized': False, 'authoringDelegated': False, 'workersLaunched': 0,
              'source': ref(source_path), 'inventory': ref(inventory_path), 'target': ref(target_path),
              'targetManifest': ref(manifest_path), 'records': len(paired), 'packets': len(packets),
              'changedLANGValues': 22613, 'intentionalUnchangedLANGCandidates': 58,
              'preflight': 'All record identities/values align with canonical source, target keys and protected syntax validate; both binaries reconstruct exactly. Every authored/derived record has one owner. No editorial read credit.',
              'sourcePrerequisites': 'needs-review; source/native/glossary/special-case decisions must be settled before the formal full semantic pass',
              'reviewSequence': ['source readiness', 'coordinator source/adaptation resolution and refreeze', 'one full semantic audit', 'one consolidated coordinator correction and closure', 'distinct independent diff audit and necessary deltas'],
              'runtime': 'owner-skipped; unverified, not passed',
              'frozenContext': [ref(ROOT/path) for path in source_refs],
              'authorBatches': manifest['batches'],
              'outputs': {str(path.relative_to(ROOT)): {'sha256': sha(raw), 'bytes': len(raw)} for path, raw in pending.items()},
              'dependencies': {str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in [Path(__file__).resolve(), ROOT/'tools/frostpunk_assets.py', ROOT/'tools/validate_source.py', ROOT/'tools/rebind_source_classification.py']},
              'writeBoundary': 'Shared immutable plan first, independent review files, completion manifest last. No rollback; reconcile partial hashes before any recovery.'}
    if readiness is not None:
        result.update(kind='complete pinned semantic-audit input; no editorial acceptance yet',
                      reviewersAuthorized=True, sourceReadiness=ref(readiness_path),
                      sourcePrerequisites='passed for declared static source/glossary/special contracts; classified runtime/source defects retained',
                      changedNativeValues=len(authored['edits']), native=native_info,
                      semanticCoverageCredited=0, regressionCatalog=readiness['regressionCatalog'],
                      previousAcceptedRussianRelease=None)
        for path in [ROOT/'tools/frostpunk_native_text_patch.py', ROOT/'tools/frostpunk_native_strings.py', ROOT/'tools/sign_ru_native_candidate.py']:
            result['dependencies'][str(path.relative_to(ROOT))] = sha(path.read_bytes())
    frozen = {source_path: original, target_path: translated, inventory_path: inventory_raw, manifest_path: manifest_path.read_bytes()}
    frozen.update(extra_frozen)
    OUT.mkdir(parents=True)
    write_rebind_outputs(pending, frozen, OUT/'manifest.json', encode(result))
    print(json.dumps({'reviewRows': len(paired), 'packets': len(packets), 'corpusSha256': sha(corpus), 'reviewersLaunched': 0}))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUT)
    parser.add_argument('--readiness', type=Path)
    args = parser.parse_args()
    main(args.output, args.readiness)
