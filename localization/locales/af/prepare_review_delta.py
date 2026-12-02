#!/usr/bin/env python3
"""Prepare the exact independent reread after staged Afrikaans text corrections."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from prepare_review_closure import SOURCE_GLOSSARY, glossary_dependencies, json_lines, value_hash
from read_review_packet import group_key, paginate, review_groups
from replay_review import CHECKPOINT, decode, encode, packet_paths
from stage_review_corrections import ordered_digest, revision_paths
from verify_text import NATIVE_LEDGER, ROOT, load_source, pinned_bytes, sha256, verify_packets

from frostpunk_credits import DEFAULT_CONTRACT
from prepare_vi_editorial_closure import closure_context
from ru_editorial_review_sets import build_closure, delta_review, ids_hash


def review_packet_outputs(rows, selected, values, mandatory, special, credits, glossary, delta, staged):
    review = {row["id"]: row for row in selected}
    source = {row["id"]: row for row in rows}
    members, tags = defaultdict(list), defaultdict(list)
    for identity, row in source.items():
        members[group_key(row)].append(identity)
    for item in mandatory["components"]:
        for identity in item["sourceIds"]:
            tags[identity].append(item["id"])
    for case, identities in special.items():
        for identity in identities:
            tags[identity].append(case)
    bundle = (review, source, members, values, tags, credits, None)
    files = {}
    entries = []
    seen = set()
    for number, packet in enumerate(paginate(review_groups(bundle)), 1):
        active = [identity for ids, _, _ in packet for identity in ids]
        context = [identity for _, ids, _ in packet for identity in ids if identity not in review]
        if len(active) != len(set(active)) or seen.intersection(active):
            raise ValueError("Duplicate review ID in the delta packets")
        seen.update(active)
        body = b"".join(data for _, _, data in packet)
        name = f"review-packet-{number:03d}.jsonl"
        files[name] = body
        entries.append({"number": number, "path": name, "reviewCount": len(active),
                        "contextOnlyCount": len(context), "reviewIdsSha256": ids_hash(active),
                        "contextOnlyIdsSha256": ids_hash(context), "displayBytes": len(body),
                        "displaySha256": sha256(body)})
    if seen != review.keys():
        raise ValueError("Packet coverage differs from the exact delta")
    files["review-packet-plan.json"] = encode({
        "locale": "af", "cycle": delta["cycle"],
        "closureSha256": delta["closureSha256"],
        "orderedDecisionValuesSha256": staged["orderedDecisionValuesSha256"],
        "glossary": {"path": glossary["candidate"], "sha256": glossary["candidateRawSha256"]},
        "reviewCount": len(selected), "reviewIdsSha256": delta["reviewIdsSha256"], "packets": entries,
    })
    return files


def prepare(locale, stage_dir, manifest, adjudication, previous_dir, previous_ref):
    prior_raw = pinned_bytes(ROOT / previous_ref["path"], previous_ref["sha256"])
    if (previous_dir / "manifest.json").read_bytes() != prior_raw:
        raise ValueError("Prior closure directory differs from its accepted manifest")
    prior = decode(prior_raw)

    def prior_output(name):
        return decode(pinned_bytes(previous_dir / name, prior["outputs"][name]["sha256"]))

    old_closure = prior_output("closure.json")
    old_plan = prior_output("closure-plan.json")
    mandatory = prior_output("mandatory-regressions.json")
    assert mandatory["sourceIds"] == old_closure["components"]["mandatory-regressions"]["ids"]
    assert ids_hash(mandatory["sourceIds"]) == prior["mandatoryIdsSha256"]
    verification = manifest["independentVerification"]
    review = decode(pinned_bytes(ROOT / verification["path"], verification["sha256"]))
    if (not review["coverageComplete"] or review["closureManifestSha256"] != previous_ref["sha256"]
            or review["orderedDecisionValuesSha256"] != manifest["beforeDecisionValuesSha256"]):
        raise ValueError("The corrections do not start from a fully reviewed revision")

    source, ids, locks, native, special = load_source(locale)
    ordinary, credits, subtitles = packet_paths(locale)
    all_paths = [*ordinary, credits, subtitles]
    source_order = [*ids, *native]
    before_dir = ROOT
    if "previousStaged" in manifest:
        ref = manifest["previousStaged"]
        before_manifest = ROOT / ref["path"]
        preceding = decode(pinned_bytes(before_manifest, ref["sha256"]))
        if preceding["packetSha256"] != manifest["inputPacketSha256"]:
            raise ValueError("Current corrections do not start from the preceding staged revision")
        before_dir = before_manifest.parent
    before_paths = revision_paths(all_paths, before_dir, manifest["inputPacketSha256"])
    after_paths = revision_paths(all_paths, stage_dir, manifest["packetSha256"])

    def values(paths):
        targets, _ = verify_packets(source, ids, locks, native, [paths[path] for path in ordinary],
                                    paths[credits], paths[subtitles])
        assert not locks.keys() & targets.keys()
        result = {**targets, **locks}
        assert set(source_order) == result.keys()
        return result

    old_values, new_values = map(values, (before_paths, after_paths))
    assert ordered_digest(source_order, old_values) == manifest["beforeDecisionValuesSha256"]
    assert ordered_digest(source_order, new_values) == manifest["orderedDecisionValuesSha256"]
    pin = locale["sharedSource"]
    inventory_path = ROOT / pin["recoveryRoot"] / "localization/source/english-occurrences.jsonl"
    inventory = [decode(line) for line in pinned_bytes(inventory_path, pin["inventorySha256"]).splitlines()]
    assert [row["id"] for row in inventory] == ids
    ledger = decode(pinned_bytes(ROOT / NATIVE_LEDGER, pin["nativeRoleLedgerSha256"]))
    native_rows = {row["id"]: row for row in ledger["rows"] if row["id"] in native}
    assert list(native_rows) == list(native)
    rows = [{"id": row["id"], "key": row["key"], "role": row["role"], "source": row["value"],
             "sourceSpan": row["sourceSpan"], "sourceUtf16Sha256": value_hash(row["value"])}
            for row in inventory]
    for identity, value in native.items():
        row = native_rows[identity]
        assert row["value"] == value
        rows.append({"id": identity, "key": None, "role": "display", "source": value,
                     "sourceSpan": row["sourceSpan"], "sourceUtf16Sha256": value_hash(value),
                     "consumerContext": {"reason": row["reason"],
                                         "sourceDisposition": row.get("reviewDisposition")}})

    def paired(targets):
        return [dict(row, target=targets[row["id"]], targetUtf16Sha256=value_hash(targets[row["id"]]))
                for row in rows]

    previous, current = paired(old_values), paired(new_values)
    changed_ids = manifest["changedIds"]
    changed = set(changed_ids)
    invalidations = adjudication.get("invalidations", {})
    if not set(invalidations) <= set(old_closure["closureIds"]) or not all(
        isinstance(reason, str) and reason.strip() for reason in invalidations.values()
    ):
        raise ValueError("Only previously reviewed IDs with an objective reason can be invalidated")
    contexts, standalone, membership = closure_context(current, changed)
    glossary = locale["glossary"]
    localized = decode(pinned_bytes(ROOT / glossary["candidate"], glossary["candidateRawSha256"]))
    glossary_review = decode((ROOT / glossary["reviewStatus"]).read_bytes())
    english = decode(pinned_bytes(SOURCE_GLOSSARY, glossary_review["sourceRawSha256"]))
    selectors = list(glossary_dependencies(english, localized["entries"], previous, current, changed))
    deps = adjudication.get("dependencies", [])
    for item in deps:
        if not item["reason"].strip() or not item["ids"]:
            raise ValueError("A semantic dependency requires a reason and at least one affected ID")
    selectors.extend({"id": f"adjudication-{index}", "reason": item["reason"], "sourceIds": item["ids"]}
                     for index, item in enumerate(deps, 1))
    runtime_ids = {identity for case in manifest["changedSpecialCases"] for identity in special[case]}
    native_changes = changed & native.keys()
    native_context = {identity: {"unitIds": [identity], "files": [NATIVE_LEDGER]}
                      for identity in source_order if identity in native_changes}
    for item in old_plan["contextFiles"]:
        pinned_bytes(ROOT / item["path"], item["sha256"])
    plan = {
        "cycle": prior["cycle"] + 1,
        "contextIds": [identity for identity in source_order if identity in contexts],
        "contextMembership": membership,
        "standaloneReasons": standalone,
        "runtimeIds": [identity for identity in source_order if identity in runtime_ids],
        "cycleCorrectedIds": changed_ids,
        "invalidatedIds": list(invalidations),
        "selectors": selectors,
        "contextFiles": old_plan["contextFiles"],
        "nativeContext": native_context,
    }
    closure = build_closure(previous, current, plan, mandatory["sourceIds"])
    if closure["changedIds"] != changed_ids or closure["changedIdsSha256"] != manifest["changedIdsSha256"]:
        raise ValueError("Actual corrected IDs differ from their staged manifest")
    retired = set(old_closure["closureIds"]) - set(closure["closureIds"])
    retirements = {identity: "Unchanged value outside the recomputed correction closure."
                   for identity in source_order if identity in retired}
    delta = delta_review(source_order, old_closure, closure, changed, invalidations, retirements)
    closure_raw = json.dumps(closure, ensure_ascii=True, indent=2).encode() + b"\n"
    delta.update(cycle=plan["cycle"], closureSha256=sha256(closure_raw),
                 invalidationReasons={identity: invalidations[identity]
                                      for identity in delta["explicitlyInvalidatedIds"]})
    by_id = {row["id"]: row for row in current}
    review_rows = [dict(by_id[identity], baselineTarget=old_values[identity],
                        baselineTargetUtf16Sha256=value_hash(old_values[identity]))
                   for identity in delta["reviewIds"]]
    spec = locale["specialScenePreparation"]
    decisions = decode(pinned_bytes(ROOT / spec["decisions"], spec["decisionsSha256"]))
    contract = decode(pinned_bytes(DEFAULT_CONTRACT, decisions["creditsHeadings"]["contractSha256"]))
    headings = decode(after_paths[credits].read_bytes())
    packet_outputs = review_packet_outputs(
        current, review_rows, new_values, mandatory, special,
        (contract["sourceId"], contract["editableSpans"], headings), glossary, delta, manifest,
    )
    outputs = {
        "closure.json": closure_raw,
        "closure-ids.txt": "".join(f"{identity}\n" for identity in closure["closureIds"]).encode(),
        "changed-ids.txt": "".join(f"{identity}\n" for identity in changed_ids).encode(),
        "review-ids.txt": "".join(f"{identity}\n" for identity in delta["reviewIds"]).encode(),
        "closure-plan.json": json.dumps(plan, ensure_ascii=True, indent=2).encode() + b"\n",
        "review-delta.json": encode(delta),
        "review-rows.jsonl": json_lines(review_rows),
        "mandatory-regressions.json": encode(mandatory),
        **packet_outputs,
    }
    # The current scope retains all fixed regression units. Unchanged prior
    # coverage is carried forward and the exact invalidated subset is reread.
    mandatory_coverage = len(set(delta["reviewIds"]) & set(mandatory["sourceIds"]))
    return {
        "locale": "af", "cycle": plan["cycle"], "previousClosure": previous_ref,
        "independentVerification": verification,
        "source": {key: pin[key] for key in ("englishLangSha256", "inventorySha256", "preserveExactlySha256",
                                              "nativeRoleLedgerSha256", "specialScenesSha256")},
        "glossary": {"path": glossary["candidate"], "sha256": glossary["candidateRawSha256"],
                     "sourceSha256": glossary_review["sourceRawSha256"]},
        "beforeDecisionValuesSha256": manifest["beforeDecisionValuesSha256"],
        "orderedDecisionValuesSha256": manifest["orderedDecisionValuesSha256"],
        "closureIdsSha256": closure["closureIdsSha256"],
        "reviewIdsSha256": delta["reviewIdsSha256"],
        "mandatoryIdsSha256": prior["mandatoryIdsSha256"],
        "units": {"closure": len(closure["closureIds"]), "review": len(review_rows),
                  "changed": len(changed), "mandatoryRegressions": len(mandatory["sourceIds"]),
                  "mandatoryRegressionsForReread": mandatory_coverage},
        "outputs": {name: {"bytes": len(raw), "sha256": sha256(raw)} for name, raw in outputs.items()},
        "imageTextScope": "Text-only. Original textures are outside independent review coverage.",
        "runtime": "not run", "visual": "not run",
    }, outputs


def main():
    if not __debug__:
        raise RuntimeError("Correction delta verification requires enabled assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--adjudication", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-delta", type=Path)
    args = parser.parse_args()
    location = (ROOT / args.staged).resolve()
    output = (ROOT / args.output).resolve()
    if output == ROOT / "dist" or not output.is_relative_to(ROOT / "dist") or output.exists():
        raise ValueError("Use a fresh directory below dist/")
    staged_manifest = location / "manifest.json"
    staged_raw = staged_manifest.read_bytes()
    manifest = decode(staged_raw)
    adjudication = decode(pinned_bytes(args.adjudication, manifest["adjudicationSha256"]))
    locale = decode(CHECKPOINT.read_bytes())["locales"]["af"]
    if args.previous_delta:
        old_dir = (ROOT / args.previous_delta).resolve()
        if not old_dir.is_dir() or not old_dir.is_relative_to(ROOT / "dist"):
            raise ValueError("Use the preceding delta below dist/")
        prior_manifest = old_dir / "manifest.json"
        previous_ref = {"path": str(prior_manifest.relative_to(ROOT)),
                        "sha256": sha256(prior_manifest.read_bytes())}
    else:
        prior = locale["semanticAudit"]["closure"]
        old_dir = ROOT / prior["outputDirectory"]
        previous_ref = {"path": prior["manifest"], "sha256": prior["manifestSha256"]}
    result, outputs = prepare(locale, location, manifest, adjudication, old_dir, previous_ref)
    result["stagedRevision"] = {"path": str(staged_manifest.relative_to(ROOT)), "sha256": sha256(staged_raw)}
    output.mkdir()
    for name, raw in outputs.items():
        (output / name).write_bytes(raw)
    (output / "manifest.json").write_bytes(encode(result))
    print(json.dumps(result["units"]))


if __name__ == "__main__":
    main()
