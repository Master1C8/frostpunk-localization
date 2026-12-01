#!/usr/bin/env python3
"""Prepare the source-bound editorial review set for the integrated Afrikaans text."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from replay_review import CHECKPOINT, CONSISTENCY, corrections, decode, encode, packet_paths
from verify_text import NATIVE_LEDGER, ROOT, load_source, pinned_bytes, sha256, verify_packets

from prepare_es419_editorial_closure import has_term, inflected, spellings, words
from prepare_vi_editorial_closure import closure_context, referenced_units
from rebind_source_classification import write_rebind_outputs
from ru_editorial_review_sets import build_closure, ids_hash
from ru_regression_catalog import resolve


SCOPE = ROOT / "localization/locales/af/audit/closure-scope-1.json"
SOURCE = ROOT / "localization/source"
SOURCE_GLOSSARY = ROOT / "localization/glossary/glossary.json"
ROSTER = ROOT / "localization/glossary/readiness/2026-10-29/source-selection-review-20261101.json"
ABSOLUTE_ID = re.compile(r"english\.lang:[0-9]+|native\.__ustring:[0-9]+")
COMMON_ROLES = {
    "frostpunk-workers", "frostpunk-engineers", "frostpunk-children", "frostpunk-scouts",
    "frostpunk-anonymous-speakers", "frostpunk-purpose",
}


def json_lines(rows):
    return b"".join((json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n").encode()
                    for row in rows)


def value_hash(value):
    return sha256(value.encode("utf-16le", "surrogatepass"))


def fit_native_packet(locale, baseline, replacements, ledger, fit):
    """Verify the final text-only native pass before accepting its packet bytes."""
    path = Path(locale["ordinaryText"]["nativePacket"])
    previous = replacements.get(path, baseline[path])
    assert str(path) == fit["packetPath"] and sha256(previous) == fit["beforeSha256"]
    values = decode(previous)
    source_by_id = {row["id"]: row for row in ledger["rows"] if row["id"] in values}
    assert list(values) == list(source_by_id) == locale["sharedSource"]["verifiedNativeDisplayIds"]
    assert [entry["id"] for entry in fit["decisions"]] == list(values)
    changed = []
    for entry in fit["decisions"]:
        identity = entry["id"]
        source = source_by_id[identity]
        capacity = (source["sourceSpan"][1] - source["sourceSpan"][0]) // 2
        assert capacity == len(source["value"].encode("utf-16le")) // 2
        assert entry["capacityUtf16Units"] == capacity and entry["source"] == source["value"]
        assert entry["before"] == values[identity]["value"] and entry["reason"].strip()
        assert entry["beforeUnits"] == len(entry["before"].encode("utf-16le")) // 2
        assert entry["afterUnits"] == len(entry["after"].encode("utf-16le")) // 2 <= capacity
        if entry["after"] != entry["before"]:
            assert "intentionalUnchanged" not in values[identity]
            assert entry["beforeUnits"] > capacity
            changed.append(identity)
        else:
            assert values[identity].get("intentionalUnchanged") and entry["after"] == source["value"]
        values[identity]["value"] = entry["after"]
    assert changed == fit["changedIds"] and ids_hash(changed) == fit["changedIdsSha256"]
    replacements[path] = encode(values)
    assert sha256(replacements[path]) == fit["afterSha256"] == locale["ordinaryText"]["nativePacketSha256"]


def paired_corpora(locale, application, inventory, ledger, fit, frozen):
    replay, replacements, baseline = corrections(locale)
    assert all(application[field] == replay[field] for field in replay)
    fit_native_packet(locale, baseline, replacements, ledger, fit)
    ordinary, credits, subtitles = packet_paths(locale)
    for path, raw in baseline.items():
        raw_current = (ROOT / path).read_bytes()
        assert raw_current == replacements.get(path, raw), path
        frozen[ROOT / path] = raw_current
    source, ids, locks, native, special_cases = load_source(locale)
    assert ids == [row["id"] for row in inventory]
    assert replay["verification"]["pendingTextDecisions"] == 0
    with TemporaryDirectory(prefix="frostpunk-af-closure-") as directory:
        original = {}
        for index, (path, raw) in enumerate(baseline.items()):
            original[path] = Path(directory) / f"{index}.json"
            original[path].write_bytes(raw)
        previous, _ = verify_packets(source, ids, locks, native, [original[p] for p in ordinary],
                                     original[credits], original[subtitles])
    current, _ = verify_packets(source, ids, locks, native, [ROOT / p for p in ordinary],
                                ROOT / credits, ROOT / subtitles)
    old_values = {**locks, **previous}
    values = {**locks, **current}
    owners = {identity: str(path) for path in ordinary for identity in decode(frozen[ROOT / path])}
    owners.update({identity: str(subtitles) for identity in special_cases["FP-SUBTITLE"]})
    owners.update({identity: str(credits) for identity in special_cases["FP-CREDITS"]})
    assert owners.keys() == current.keys() == previous.keys()
    native_rows = {row["id"]: row for row in ledger["rows"] if row["id"] in native}
    assert list(native_rows) == list(native)
    core = [
        {
            "id": row["id"], "ordinal": row["ordinal"], "key": row["key"],
            "role": row["role"], "source": row["value"], "sourceSpan": row["sourceSpan"],
            "valueSpan": row["valueSpan"], "protectedSpans": row["protectedSpans"],
            "packet": owners.get(row["id"]),
        }
        for row in inventory
    ]
    for identity, original in native.items():
        row = native_rows[identity]
        assert row["value"] == original
        core.append({
            "id": identity, "ordinal": None, "key": None, "role": "display",
            "source": original, "sourceSpan": row["sourceSpan"], "packet": owners[identity],
            "consumerContext": {
                "reason": row["reason"], "sourceDisposition": row.get("reviewDisposition"),
            },
        })
    assert len(core) == len(old_values) == len(values) == 23479
    for row in core:
        row["sourceUtf16Sha256"] = value_hash(row["source"])
    ordered_final = [[row["id"], values[row["id"]]] for row in core]
    decision_hash = sha256(json.dumps(ordered_final, ensure_ascii=True, separators=(",", ":")).encode())
    assert decision_hash == locale["textCompletion"]["orderedDecisionValuesSha256"]
    assert decision_hash == fit["orderedDecisionValuesSha256"]

    def with_target(targets):
        return [dict(row, target=targets[row["id"]], targetUtf16Sha256=value_hash(targets[row["id"]]))
                for row in core]

    return with_target(old_values), with_target(values)


def replay_semantic_coverage(locale, previous, frozen):
    """Verify immutable baseline receipts at their complete packet boundaries."""
    audit = locale["semanticAudit"]
    by_id = {row["id"]: row for row in previous}
    order = list(by_id)
    positions = {identity: index for index, identity in enumerate(order)}
    seen = set()
    receipts = []
    observation_index = defaultdict(list)
    for ref in audit["reviewReceipts"]:
        path = ROOT / ref["path"]
        raw = frozen[path] = pinned_bytes(path, ref["sha256"])
        receipt = decode(raw)
        assert receipt["sourceInventorySha256"] == locale["sharedSource"]["inventorySha256"]
        assert receipt["specialSceneRegistrySha256"] == locale["sharedSource"]["specialScenesSha256"]
        assert receipt["glossarySha256"] == locale["glossary"]["candidateRawSha256"]
        assert receipt["baselineCommit"] == audit["baselineCommit"]
        assert receipt["baselineOrderedDecisionValuesSha256"] == audit["baselineOrderedDecisionValuesSha256"]
        assert receipt["boundedExecutionSha256"] == locale["processBinding"]["executionContractSha256"]
        included = []
        for packet in receipt["packets"]:
            if "ids" in packet:
                members = packet["ids"]
            else:
                start, end = (positions[packet[field]] for field in ("first", "last"))
                members = order[start:end + 1]
            scoped = [by_id[identity] for identity in members]
            pairs = ([row[field] for field in ("id", "key", "source", "target")] for row in scoped)
            assert len(members) == packet["count"] and sha256(json_lines(pairs)) == packet["pairedSha256"], ref["path"]
            if "exactLocks" in packet:
                assert sum(row["role"] == "preserve-exactly" for row in scoped) == packet["exactLocks"]
            included.extend(members)
        assert len(included) == len(set(included)) == ref["reviewed"] == receipt["reviewed"]
        assert ids_hash(included) == receipt["reviewedIdsSha256"] and seen.isdisjoint(included)
        assert {row["id"] for row in receipt["findings"]} <= set(included)
        for note in receipt["sourceObservations"]:
            assert note["id"] in by_id
            observation_index[note["id"]].append({"receipt": ref["path"], "text": note["observation"]})
        seen.update(included)
        receipts.append(receipt)
    assert seen == by_id.keys() and len(seen) == audit["requiredUnits"] == audit["reviewedUnits"]
    assert ids_hash(order) == audit["baselineCoverageIdsSha256"]
    return receipts, observation_index


def glossary_dependencies(source_terms, target_terms, previous, current, changed):
    assert len(source_terms) == len(target_terms) and len(previous) == len(current)
    order = [row["id"] for row in current]
    fields = {}
    index = defaultdict(set)
    for old, row in zip(previous, current):
        identity = row["id"]
        assert old["id"] == identity
        leaf = (row["key"] or "").rsplit("/", 1)[-1]
        fields[identity] = (words(row["source"]), words(leaf), words(old["target"]), words(row["target"]))
        for token in set().union(*fields[identity]):
            index[token].add(identity)
    for source, target in zip(source_terms, target_terms):
        identity = source["id"]
        assert identity == target["id"]
        if identity in COMMON_ROLES:
            continue
        exact = spellings(source["term"])
        english = set().union(*(inflected(form, False) for form in exact))
        afrikaans = spellings(target["term"])
        if identity == "frostpunk-technology-tree":
            english.add(words("Tech Tree"))
        # Target morphology is checked alongside source variants. The explicit
        # selectors cover irregular forms and the cross-surface names.
        variants = afrikaans | {
            form[:-1] + (form[-1] + suffix,)
            for form in afrikaans for suffix in ("e", "s", "en", "te", "ne")
        }
        candidates = set().union(*(index[form[0]] for form in english | variants))
        triggers = []
        selected = set()
        for unit in candidates:
            original, leaf, baseline, localized = fields[unit]
            source_hit = has_term(original, english) or (len(original) <= 5 and leaf in english)
            old_has = has_term(baseline, variants)
            new_has = has_term(localized, variants)
            if not (source_hit or baseline in variants or localized in variants):
                continue
            selected.add(unit)
            if unit in changed and (original in exact or (source_hit and old_has != new_has)):
                triggers.append(unit)
        if triggers:
            yield {
                "id": identity,
                "reason": "A display label or the use of this approved term changed.",
                "triggers": [unit for unit in order if unit in triggers],
                "sourceForms": sorted(english), "targetForms": sorted(variants),
                "sourceIds": [unit for unit in order if unit in selected],
            }


def mandatory_regressions(scope, rows, special, inherited, native_context):
    selected = set(scope["sharedSourceRegressions"]["components"])
    components = [item for item in inherited["components"] if item["id"] in selected]
    assert {item["id"] for item in components} == selected
    equal_display = [row["id"] for row in rows if row["role"] != "preserve-exactly"
                     and row["source"] == row["target"]]
    marked_text = [row["id"] for row in rows if row["role"] != "preserve-exactly"
                   and row.get("protectedSpans")]
    native_ids = next(item["sourceIds"] for item in components if item["id"] == "confirmed-native-display")
    assert set(native_ids) == {row["id"] for row in rows if row["key"] is None}
    components.extend([
        {
            "id": "af-intentional-source-equality",
            "rationale": "Keep intentional names, symbols, keycaps and native compact forms with their source-equal wording and recorded reasons.",
            "sourceIds": equal_display,
        },
        {
            "id": "af-embedded-controls",
            "rationale": "Read around protected controls, variables and exact prefixes. Preserve the surrounding sense and any exact source anomaly.",
            "sourceIds": marked_text,
        },
        {
            "id": "af-native-consumers",
            "rationale": "Read templates used by the confirmed native display and fallback forms.",
            "sourceIds": native_context,
        },
    ])
    return resolve(rows, special, {"components": components})


def static_regressions(rows, special, glossary, ledger, fit):
    glossary = {entry["id"]: entry["term"] for entry in glossary["entries"]}
    assert glossary["frostpunk-craven"] == "lord Craven"
    dynamic, = [case for case in special["cases"] if case["id"] == "FP-DYNAMIC"]
    cities = dynamic["cityRenameDependencyGroup"]["sourceIds"]
    assert len(cities) == len(set(cities)) == 40 and "english.lang:13516" in cities
    assert all(rows[identity]["target"] == glossary["frostpunk-new-london"] for identity in cities)
    dates = [rows[identity] for identity in dynamic["dateMonthDependencyGroup"]["sourceIds"]]
    assert len(dates) == len({row["id"] for row in dates}) == 26
    examples = []
    for length in ("Long", "Short"):
        frame, = [row for row in dates if row["key"] == f"General/{length}Date"]
        months = [row for row in dates if row["key"].startswith(f"General/{length}MonthNames/")]
        assert len(months) == len({row["key"] for row in months}) == 12
        assert frame["role"] == "preserve-exactly" and frame["target"] == frame["source"]
        for row in months:
            for day in (1, 21):
                month = row["target"]
                rendered = frame["target"].format(Day=day, Year=1886, **{f"{length}MonthName": month})
                assert rendered == f"{day} {month} 1886"
                examples.append([row["id"], day, rendered])
    prototype = dynamic["prototypeIntroDependencyGroup"]["sourceIds"]
    assert len(prototype) == 3
    angles = re.compile(r"<[^<>]+>")
    annotations = []
    for identity in prototype:
        row = rows[identity]
        expected = angles.findall(row["source"])
        assert angles.findall(row["target"]) == expected
        annotations.extend(expected)
    assert len(annotations) == 4
    fallback, = [row for row in ledger["rows"] if row["id"] == "native.__ustring:20365682"]
    assert len(fallback["reviewDisposition"]["references"]) == 9
    reveals = rows["native.__ustring:20364802"]["target"]
    assert reveals.endswith(": ")
    assert rows["native.__ustring:20365028"]["target"].isupper()
    assert rows["native.__ustring:20365152"]["target"] == "24h"
    assert re.fullmatch(r"\(.+\)", rows["native.__ustring:20365682"]["target"])
    return {
        "cityLabels": {"count": len(cities), "idsSha256": ids_hash(cities)},
        "monthLabels": len(dates) - 2,
        "detachedDateSubstitutions": {"count": len(examples), "sha256": sha256(json_lines(examples))},
        "prototypeAnnotations": annotations,
        "revealedSiteCountExamples": [f"{reveals}{count}" for count in (1, 21)],
        "nativeFallbackReferenceCount": len(fallback["reviewDisposition"]["references"]),
        "nativeCapacities": {entry["id"]: {"capacity": entry["capacityUtf16Units"],
                                         "used": entry["afterUnits"]} for entry in fit["decisions"]},
        "scope": "Text and source contracts. Engine dispatch, substitutions and rendering remain unrun.",
    }


def main():
    if not __debug__:
        raise RuntimeError("Closure generation requires validation assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    dist = ROOT / "dist"
    if output.exists() or output == dist or not output.is_relative_to(dist):
        raise ValueError("Use a fresh output directory below dist/")

    frozen = {}

    def read_bytes(path, expected=None):
        path = ROOT / path
        if path not in frozen:
            frozen[path] = pinned_bytes(path, expected) if expected else path.read_bytes()
        if expected and sha256(frozen[path]) != expected:
            raise ValueError(f"Input hash differs: {path}")
        return frozen[path]

    def read(path, expected=None):
        return decode(read_bytes(path, expected))

    def file_ref(path):
        path = ROOT / path
        display = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        raw = read_bytes(path)
        return {"path": str(display), "sha256": sha256(raw), "bytes": len(raw)}

    # Read the authoritative state, but do not hash the changing checkpoint as
    # an output dependency. The actual locale inputs and their hashes are below.
    checkpoint_raw = CHECKPOINT.read_bytes()
    locale = decode(checkpoint_raw)["locales"]["af"]
    application_ref = locale["semanticAudit"]["application"]
    application = read(application_ref["path"], application_ref["sha256"])
    fit_ref = locale["semanticAudit"]["nativeSlotFit"]
    fit = read(fit_ref["path"], fit_ref["sha256"])
    assert fit["application"] == application_ref
    assert sha256(read_bytes(application["replayTool"]["path"])) == application["replayTool"]["sha256"]
    pin = locale["sharedSource"]
    recovery = ROOT / pin["recoveryRoot"]
    original_path = recovery / "localization/assets/localizations/english.lang"
    inventory_path = recovery / "localization/source/english-occurrences.jsonl"
    read_bytes(original_path, pin["englishLangSha256"])
    read_bytes(recovery / "localization/source/preserve-exactly.json", pin["preserveExactlySha256"])
    inventory = [json.loads(line) for line in read_bytes(inventory_path, pin["inventorySha256"]).splitlines()]
    native = read(NATIVE_LEDGER, pin["nativeRoleLedgerSha256"])
    special_path = SOURCE / "special-scenes.json"
    special = read(special_path, pin["specialScenesSha256"])
    assert special["sourceInventorySha256"] == pin["inventorySha256"]
    scope = read(SCOPE)
    inherited_path = scope["sharedSourceRegressions"]["path"]
    inherited = read(inherited_path)
    assert inherited["inventory"]["sha256"] == pin["inventorySha256"]
    assert inherited["specialScenes"]["sha256"] == pin["specialScenesSha256"]
    glossary = locale["glossary"]
    target_glossary = read(glossary["candidate"], glossary["candidateRawSha256"])
    glossary_review = read(glossary["reviewStatus"])
    english_glossary = read(SOURCE_GLOSSARY, glossary_review["sourceRawSha256"])
    order = [term["id"] for term in english_glossary]
    assert len(order) == len(set(order)) == 328 == glossary_review["entryCount"]
    assert order == [term["id"] for term in target_glossary["entries"]]
    assert target_glossary["sourceRawSha256"] == glossary_review["sourceRawSha256"]
    assert glossary_review["candidateRawSha256"] == glossary["candidateRawSha256"]
    glossary_editorial = glossary_review["editorialReview"]
    assert ids_hash(order) == glossary_editorial["orderedIdsSha256"]
    assert glossary_editorial["cleanLayers"] == 2
    glossary_closure = glossary_editorial["finalClosure"]
    assert glossary_closure["candidateRawSha256"] == glossary["candidateRawSha256"]
    assert set(glossary_closure["dimensionCoverage"].values()) == {328} and not glossary_closure["remainingFindings"]

    assert fit["nativeRoleLedgerSha256"] == pin["nativeRoleLedgerSha256"]
    previous, current = paired_corpora(locale, application, inventory, native, fit, frozen)
    receipts, observations = replay_semantic_coverage(locale, previous, frozen)
    changed_ids = [*application["changedIds"], *fit["changedIds"]]
    changed = set(changed_ids)
    assert len(changed_ids) == len(changed)
    by_id = {row["id"]: row for row in current}
    old_by_id = {row["id"]: row for row in previous}
    unit_order = list(by_id)
    contexts, standalone, members = closure_context(current, changed)
    native_context = [identity for receipt in receipts for packet in receipt["packets"] if "ids" in packet
                      and packet["ids"] == pin["verifiedNativeDisplayIds"] for identity in packet["contextIds"]]
    assert native_context and len(native_context) == len(set(native_context))
    native_context = [identity for identity in unit_order if identity in native_context]
    regressions = mandatory_regressions(scope, current, special, inherited, native_context)
    static = static_regressions(by_id, special, target_glossary, native, fit)
    affected_cases = [case for case in special["cases"] if changed.intersection(case["sourceIds"])]
    runtime = set(pin["verifiedNativeDisplayIds"]) | set(native_context)
    runtime.update(identity for case in affected_cases for identity in case["sourceIds"])
    special_state = locale["specialScenePreparation"]
    special_decision = read(special_state["decisions"], special_state["decisionsSha256"])
    assert special_decision["sourceInventorySha256"] == pin["inventorySha256"]
    assert special_decision["glossarySha256"] == glossary["candidateRawSha256"]
    assert special_decision["specialRegistrySha256"] == pin["specialScenesSha256"]
    assert not special_decision["pending"] and set(special_decision["decisions"]) == {case["id"] for case in special["cases"]}
    refs = {
        special_path: "Shared source grouping, original cue timings, markers and non-text references.",
        SOURCE / "consumer-coverage.json": "Established text consumers and explicitly unresolved source boundaries.",
        SOURCE / "cinematic-structure.json": "Serialized cinematic order, slot joins and alternate captions.",
        SOURCE / "credits-contract.json": "Editable credit spans with their protected neighbours.",
        ROOT / NATIVE_LEDGER: "Confirmed native display and fallback consumer context.",
        ROSTER: "Versioned actor selection and agreement boundaries.",
        ROOT / special_state["decisions"]: "Reviewed locale wording and decisions for all special scenes.",
    }
    graph = special_decision["cinematicSource"]
    read_bytes(graph["assemblyGraph"], graph["graphSha256"])
    credit_contract = special_decision["creditsHeadings"]
    read_bytes(SOURCE / "credits-contract.json", credit_contract["contractSha256"])
    processes = read(ROOT / "localization/project.json")["processReferences"]
    manual_refs = [item for item in processes if Path(item["path"]).name in
                   {"game-localization-prompt.md", "game-localization-audit-workflow.md"}]
    assert len(manual_refs) == 2
    for item in manual_refs:
        read_bytes(item["path"], item["sha256"])
    audit_ref, = [item for item in manual_refs if item["path"].endswith("audit-workflow.md")]
    prompt_ref, = [item for item in manual_refs if item["path"].endswith("localization-prompt.md")]
    assert all(r["auditWorkflowSha256"] == audit_ref["sha256"]
               and r["localizationPromptSha256"] == prompt_ref["sha256"] for r in receipts)
    supplement = read(CONSISTENCY, application["supplementalDecisionsSha256"])
    selectors = [
        *scope["sourceLinkedSelectors"],
        *glossary_dependencies(english_glossary, target_glossary["entries"], previous, current, changed),
    ]
    for rule in supplement["requiredAbsences"]:
        selectors.append({
            "id": "consistency-" + rule["id"],
            "reason": "All source-bound companion decisions from the consistency pass.",
            "sourceIds": rule["sourceIds"],
        })
    for identity in changed_ids:
        notes = observations[identity]
        references = set()
        for note in notes:
            explicit = set(ABSOLUTE_ID.findall(note["text"]))
            assert explicit <= by_id.keys()
            references.update(referenced_units(note["text"], by_id))
        if references - {identity}:
            selectors.append({
                "id": "referenced-by-" + identity,
                "reason": "Source observations in the complete semantic pass link these occurrences.",
                "sourceIds": [unit for unit in unit_order if unit == identity or unit in references],
            })
    plan = {
        "cycle": scope["cycle"],
        "contextIds": [unit for unit in unit_order if unit in contexts],
        "contextMembership": members,
        "standaloneReasons": standalone,
        "runtimeIds": [unit for unit in unit_order if unit in runtime],
        "cycleCorrectedIds": changed_ids,
        "selectors": selectors,
        "contextFiles": [dict(file_ref(path), reason=why) for path, why in refs.items()],
        "nativeContext": {
            identity: {"unitIds": native_context, "files": [NATIVE_LEDGER]}
            for identity in fit["changedIds"]
        },
    }
    closure = build_closure(previous, current, plan, regressions["sourceIds"])
    assert closure["changedIds"] == changed_ids
    assert closure["changedIdsSha256"] == ids_hash(changed_ids)
    assert set(regressions["sourceIds"]) <= set(closure["closureIds"])
    rows = [dict(by_id[identity], baselineTarget=old_by_id[identity]["target"],
                 baselineTargetUtf16Sha256=old_by_id[identity]["targetUtf16Sha256"],
                 sourceObservations=observations[identity])
            for identity in closure["closureIds"]]
    # The consumer structures can contain surrogateescaped legacy key bytes.
    # JSON evidence uses explicit escapes so those bytes are reproducible.
    def escaped_json(value):
        return (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode()

    outputs = {
        "changed-ids.txt": "".join(f"{unit}\n" for unit in closure["changedIds"]).encode(),
        "closure-ids.txt": "".join(f"{unit}\n" for unit in closure["closureIds"]).encode(),
        "closure-plan.json": escaped_json(plan),
        "closure.json": escaped_json(closure),
        "mandatory-regressions.json": escaped_json(regressions),
        "static-regressions.json": escaped_json(static),
        "review-rows.jsonl": json_lines(rows),
    }
    assert sha256(outputs["changed-ids.txt"]) == closure["changedIdsSha256"]
    assert sha256(outputs["closure-ids.txt"]) == closure["closureIdsSha256"]
    for path in (
        Path(__file__), ROOT / "localization/locales/af/verify_text.py",
        ROOT / "tools/prepare_es419_editorial_closure.py", ROOT / "tools/prepare_vi_editorial_closure.py",
        ROOT / "tools/ru_editorial_review_sets.py", ROOT / "tools/ru_regression_catalog.py",
        ROOT / "tools/rebind_source_classification.py",
    ):
        read_bytes(path)
    for ref in locale["semanticAudit"]["adjudication"]["receipts"]:
        read_bytes(ref["path"], ref["sha256"])
    manifest = {
        "schemaVersion": 1, "locale": "af", "cycle": scope["cycle"],
        "application": application_ref, "nativeSlotFit": fit_ref,
        "orderedDecisionValuesSha256": fit["orderedDecisionValuesSha256"],
        "baselineCoverageIdsSha256": locale["semanticAudit"]["baselineCoverageIdsSha256"],
        "units": {"semanticCoverage": len(current), "changed": len(changed),
                  "closure": len(rows), "mandatoryRegressions": regressions["count"]},
        "components": {key: {k: v for k, v in item.items() if k != "ids"}
                       for key, item in closure["components"].items()},
        "changedIdsSha256": closure["changedIdsSha256"], "closureIdsSha256": closure["closureIdsSha256"],
        "mandatoryIdsSha256": regressions["idsSha256"],
        "affectedSpecialCases": [case["id"] for case in affected_cases],
        "nonTextContext": {case["id"]: case["nonTextDependencies"] for case in affected_cases},
        "imageTextScope": "Text-only. No modified image-text plan or independent coverage credit for original textures.",
        "inputs": [file_ref(path) for path in sorted(frozen)],
        "outputs": {name: {"sha256": sha256(raw), "bytes": len(raw)} for name, raw in outputs.items()},
        "independentEditorialReview": "pending",
        "runtime": "not run",
        "visual": "not run",
    }
    assert CHECKPOINT.read_bytes() == checkpoint_raw
    output.mkdir()
    write_rebind_outputs({output / name: raw for name, raw in outputs.items()}, frozen,
                         output / "manifest.json", encode(manifest))
    print(json.dumps(manifest["units"]))


if __name__ == "__main__":
    main()
