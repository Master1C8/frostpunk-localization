#!/usr/bin/env python3
"""Replay the Serbian draft, reviewed corrections and logical text closure."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import unicodedata

import ordinary_text as ordinary
import semantic_text as audit
import verify_text as v
from build_es419_draft import case_values_sha256

EDIT_PATH = v.LOCALE / "semantic/closure-edits.json"
OUTPUTS = {
    "editableCoverage": "semantic/editable-coverage.json",
    "semanticCoverage": "semantic/semantic-coverage.json",
    "finalArtifact": "final-text.json",
    "closureReceipt": "semantic/closure.json",
}


def stable_id(entry):
    entry = str(entry)
    return f"english.lang:{entry}" if entry.isdecimal() else entry


def collect_reviews(state, manifest, originals, before, inventory, locks):
    ids = manifest["orderedIds"]
    regressions = audit.read_ref(manifest["mandatoryRegressions"])
    catalog = audit.read_ref(regressions["catalog"])
    scopes = regressions["components"]
    assert len(set(catalog["sourceIds"])) == 4284
    assert all(scopes[item["id"]] == item["sourceIds"] for item in catalog["components"])
    required = set().union(*map(set, scopes.values()))
    assert regressions["ids"] == [identity for identity in ids if identity in required]
    coverage = {}
    contexts = defaultdict(list)
    findings = {}
    proofs = {}
    packets = manifest["packets"]
    receipts = state["semanticReviewReceipts"]
    assert len(packets) == len(receipts) == 403
    for index, (packet_ref, review_ref) in enumerate(zip(packets, receipts), 1):
        assert review_ref["path"] == f"semantic/review-{index:03d}.json"
        packet = audit.read_ref(packet_ref)
        review = audit.read_ref(review_ref)
        proofs[review_ref["path"]] = review_ref
        assert review["packetSha256"] == packet_ref["sha256"]
        assert review["model"] == audit.MODEL and review["baseline"] == state["semanticBaseline"]
        assert review["packet"] == packet_ref and review["notes"].strip()
        selected = packet["reviewedIds"]
        assert selected == review["reviewedIds"] and len(selected) == packet_ref["idCount"]
        assert len(selected) == len(set(selected)) and not coverage.keys() & set(selected)
        assert review["mandatoryRegressionReviewedIds"] == [i for i in selected if i in required]
        assert review["nestedReviewedIds"] == packet["nestedReviewedIds"]
        rows = {row["id"]: row for row in packet["rows"]}
        assert len(rows) == len(packet["rows"]) and selected[0] == packet_ref["firstId"]
        assert selected == [i for i in rows if i not in coverage]
        for identity, row in rows.items():
            assert row["source"] == originals[identity] and row["target"] == before[identity]
            assert row["sourceUtf16Sha256"] == audit.fingerprint(originals[identity])
            assert row["targetUtf16Sha256"] == audit.fingerprint(before[identity])
            assert row["key"] == inventory.get(identity, {}).get("key")
            assert row["wholeValueLock"] == (identity in locks)
            contexts[identity].append(index)
        coverage.update(dict.fromkeys(selected, index))
        assert review["findings"].keys() <= set(selected) - locks.keys()
        for identity, finding in review["findings"].items():
            assert finding["beforeUtf16Sha256"] == rows[identity]["targetUtf16Sha256"]
            assert finding["reason"].strip() and finding["replacement"] != before[identity]
            findings[identity] = finding
    assert coverage.keys() == set(ids)
    return coverage, contexts, findings, proofs, regressions


def resolve_edits(state, originals, before, findings, proofs):
    edits = v.read_json(EDIT_PATH)
    after = before.copy()
    reasons = defaultdict(list)

    def apply(identity, value, reason):
        assert reason.strip() and identity in after
        after[identity] = value
        reasons[identity].append(reason)

    for identity, finding in findings.items():
        apply(identity, finding["replacement"], finding["reason"])
    for pin in state["semanticFindingAdjudications"]:
        review = audit.read_ref(pin)
        assert review["receipt"] == proofs[review["receipt"]["path"]]
        original_review = audit.read_ref(review["receipt"])
        for identity, item in review["findings"].items():
            assert original_review["findings"][identity] == findings[identity]
            assert item["previousProposalUtf16Sha256"] == audit.fingerprint(after[identity])
            assert item["beforeUtf16Sha256"] == audit.fingerprint(before[identity])
            apply(identity, item["replacement"], item["reason"])
    for ordinals, expected, replacement, reason in edits["edits"]:
        for index in ordinals:
            identity = stable_id(index)
            assert after[identity].count(expected) == 1 and expected != replacement, identity
            apply(identity, after[identity].replace(expected, replacement), reason)
    exact_source_groups = {}
    for source, (wording, count) in edits["exactSourceWording"].items():
        ids = [identity for identity, value in originals.items() if value == source]
        assert len(ids) == count, source
        for identity in ids:
            apply(identity, wording, edits["exactSourceReason"])
        exact_source_groups[source] = ids
    for key, reason in edits["keepBaseline"].items():
        identity = stable_id(key)
        assert after[identity] == before[identity], identity
        apply(identity, before[identity], reason)

    historical = {}
    for path, digest in state["pendingSemanticFindingReceipts"].items():
        items = audit.read_ref({"path": path, "sha256": digest})
        dispositions = []
        for item in items:
            packet = v.LOCALE / item["packet"]
            if "packetSha256" in item:
                v.verify(packet, item["packetSha256"])
            if "receiptSha256Prefix" in item:
                index = packet.stem.removeprefix("dynamic-packet-")
                prefix = item["receiptSha256Prefix"]
                historical_proof = (v.LOCALE / path).parent / f"dynamic-{index}" / f"text-verification-{prefix}.json"
                assert v.file_sha(historical_proof).startswith(prefix), historical_proof
                historical_build = v.read_json(historical_proof)
                v.verify(packet, historical_build["authoredFileSha256"][item["packet"]])
            ids = [stable_id(identity) for identity in item["ids"]]
            assert set(ids) <= reasons.keys(), (path, ids, set(ids) - reasons.keys())
            dispositions.append(ids)
        historical[path] = {"sha256": digest, "dispositions": dispositions}
    for identity, item in state["semanticCorrectionCandidates"].items():
        path = v.LOCALE / item["path"]
        v.verify(path, item["packetSha256"])
        assert v.read_json(path)["translations"][identity] == before[identity] == item["expected"]
        assert after[identity] == item["proposed"], identity
        apply(identity, after[identity], item["reason"])
    for identity in state["pendingSemanticChecks"]:
        if identity == "reconquest-frostland-resource-outcome":
            assert len(exact_source_groups) == 3
        else:
            assert identity in reasons, identity
    links = {stable_id(key): [stable_id(i) for i in ids] for key, ids in edits["linkedIds"].items()}
    assert links.keys() <= reasons.keys() and all(set(ids) <= before.keys() for ids in links.values())
    return after, reasons, links, exact_source_groups, historical


def build_closure(state, output):
    captured, draft, _ = audit.replay(state, output / "draft-replay")
    manifest = audit.read_ref(state["semanticBaseline"])
    assert manifest["source"] == state["pinnedSource"] and manifest["glossary"] == state["pinnedGlossary"]
    assert manifest["locale"] == "sr" and manifest["model"] == audit.MODEL
    for binding in ("adapter", "draftReplay", "cinematicGraph"):
        item = manifest[binding]
        v.verify(v.LOCALE / item["path"], item["sha256"])
    assert manifest["draft"] == state["currentVerification"]
    inventory = {row["id"]: row for row in captured["inventory"]}
    initial = captured["target"]
    locks = captured["locks"]
    native = draft["nativeSourceValues"]
    before = {identity: row["value"] for identity, row in zip(inventory, initial)}
    native_before = v.read_json(v.LOCALE / "native-text.json")
    before.update({identity: native_before[identity] for identity in native})
    originals = {identity: row["value"] for identity, row in inventory.items()} | native
    ordered = list(originals)
    editable = [identity for identity in inventory if identity not in locks]
    assert ordered == manifest["orderedIds"] and len(ordered) == 23479
    assert editable == manifest["editableIds"] and len(editable) == 22671 and len(locks) == 804
    assert set(before) == set(ordered)
    exact = draft["intentionallySourceEqualEditableIds"]
    assert exact == manifest["editableIntentionalExact"]
    assert [i for i in editable if before[i] == originals[i]] == exact
    exact_set = set(exact)
    assert [i for i in editable if i not in exact_set] == draft["authoredChangedLangIds"]
    coverage, contexts, findings, proofs, regressions = collect_reviews(
        state, manifest, originals, before, inventory, locks
    )
    after, reasons, links, exact_groups, historical = resolve_edits(state, originals, before, findings, proofs)
    changes = {i: after[i] for i in ordered if before[i] != after[i]}
    assert set(changes) <= reasons.keys()
    assert reasons.keys() <= set(editable) | native.keys()
    assert not changes.keys() & locks.keys()
    for identity in changes:
        value = after[identity]
        assert unicodedata.is_normalized("NFC", value), identity
        assert not any(unicodedata.category(c).startswith("C")
                       for c in set(value) - set(originals[identity])), identity
    newly_exact = {i: reasons[i][-1] for i in changes if i in inventory and after[i] == originals[i]}
    exact_final = [i for i in editable if after[i] == originals[i]]
    assert set(exact_final) == (set(exact) - changes.keys()) | newly_exact.keys()
    raw = (v.ROOT / "localization/assets/localizations/english.lang").read_bytes()
    assert v.sha(raw) == state["englishLangSha256"] == draft["englishLangSha256"]
    source = v.parse_lang(raw)
    target = [row.copy() for row in initial]
    spans = {i: row["protectedSpans"] for i, row in inventory.items() if row["protectedSpans"]}
    lang_changes = {i: value for i, value in changes.items() if i in inventory}
    v.apply_values(lang_changes, newly_exact, source, target, spans, locks)
    v.validate_target(source, target)
    compiled = v.build_lang(target)
    decoded = v.parse_lang(compiled)
    fields = ("ordinal", "key", "value")
    assert [[row[k] for k in fields] for row in decoded] == [
        [row[k] for k in fields] for row in target
    ]
    assert all(target[v.ordinal(i)]["value"] == value == originals[i] for i, value in locks.items())

    final_native = {i: after[i] for i in native}
    for identity, value in final_native.items():
        original = originals[identity]
        assert value.strip() and "\0" not in value and "\n" not in value
        assert re.search(r"\s*\Z", original)[0] == re.search(r"\s*\Z", value)[0]
        assert re.findall(r"\d+", original) == re.findall(r"\d+", value)
    assert re.fullmatch(r"\([^()]+\)", final_native["native.__ustring:20365682"])
    assert final_native["native.__ustring:20365152"] == after["english.lang:13416"]

    credit = v.read_json(v.SOURCE / "credits-contract.json")
    credit_id = credit["sourceId"]
    assert len(credit["editableSpans"]) == manifest["creditEditableSpans"] == 201
    assert before[credit_id] == after[credit_id]
    subtitle_ids = [f"english.lang:{index}" for index in v.TRACKS]
    count = 0
    changed_cues = {}
    for identity, (_, expected) in zip(subtitle_ids, v.TRACKS.values()):
        previous = audit.cues(before[identity])
        final = audit.cues(after[identity])
        assert len(previous) == len(final) == expected
        wording = {str(cue["index"]): cue["text"] for cue in final}
        assert v.apply_authored_cues(originals[identity], wording) == after[identity]
        revised = [new["index"] for old, new in zip(previous, final)
                   if old["text"] != new["text"]]
        if revised:
            changed_cues[identity] = revised
        count += expected
    assert count == manifest["subtitleCues"] == 59
    assert changed_cues == {"english.lang:22049": [1]}
    structured = [*draft["authoredNativeIds"], credit_id, *subtitle_ids]
    assert regressions["components"]["serbian-native-and-structured-text"] == structured
    for identity in [credit_id, *subtitle_ids]:
        packet = audit.read_ref(manifest["packets"][coverage[identity] - 1])
        expected = ([span["id"] for span in credit["editableSpans"]] if identity == credit_id else
                    list(range(1, len(audit.cues(after[identity])) + 1)))
        assert packet["nestedReviewedIds"] == expected

    special_ref = state["specialDecisions"]
    special_path = v.ROOT / special_ref["path"]
    v.verify(special_path, special_ref["sha256"])
    special = v.read_json(special_path)["cases"]
    special_receipts = {}
    for case in captured["registry"]["cases"]:
        key = case["id"]
        reviewed = special[key]
        ids = case["sourceIds"]
        digest = case_values_sha256(case, initial)
        assert digest == reviewed["targetValuesSha256"] and set(ids) <= coverage.keys()
        special_receipts[key] = {
            "baselineValuesSha256": digest, "finalValuesSha256": case_values_sha256(case, target),
            "changedIds": [identity for identity in ids if identity in changes],
            "deferred": reviewed["pending"],
        }

    related = set(reasons).union(*(set(ids) for ids in links.values()))
    ordinary_context = [part for part in draft["ordinaryPacketReceipts"]
                        if set(part["sourceIds"]) & related]
    relevant = sorted({index for identity in related for index in contexts[identity]})
    dispositions = {
        identity: {"beforeUtf16Sha256": audit.fingerprint(before[identity]),
                   "afterUtf16Sha256": audit.fingerprint(after[identity]),
                   "changed": identity in changes, "reasons": reasons[identity],
                   "reviewReceipt": coverage[identity], "contextReviewReceipts": contexts[identity],
                   "linkedIds": links.get(identity, [])}
        for identity in ordered if identity in reasons
    }
    logical = {
        "locale": "sr", "lang": [
            {"id": i, **{key: row[key] for key in fields}} for i, row in zip(inventory, target)
        ],
        "native": final_native,
    }
    payload = v.encode(logical, errors="backslashreplace")
    restored = v.load(payload)
    assert restored == logical and v.build_lang(restored["lang"]) == compiled
    receipt = {
        "locale": "sr", "scope": "Reviewed logical text", "model": audit.MODEL,
        "adapter": audit.ref(Path(__file__).resolve()), "authoredClosureEdits": audit.ref(EDIT_PATH),
        "inputPins": state["pinnedSource"], "glossary": state["pinnedGlossary"],
        "draft": state["currentVerification"], "semanticBaseline": state["semanticBaseline"],
        "semanticReviewReceipts": state["semanticReviewReceipts"],
        "adjudications": state["semanticFindingAdjudications"],
        "historicalFindings": historical, "historicalChecks": state["pendingSemanticChecks"],
        "historicalCandidates": state["semanticCorrectionCandidates"],
        "baselineFindings": len(findings), "changedLang": len(lang_changes),
        "changedNative": len(changes) - len(lang_changes), "dispositions": dispositions,
        "sourceEqualEditableIds": exact_final, "newSourceEqualReasons": newly_exact,
        "authoredPacketClosure": [
            {key: packet[key] for key in ("path", "sha256", "groups")} for packet in ordinary_context
        ],
        "reviewPacketClosure": relevant, "exactSourceWordingGroups": exact_groups,
        "specialSceneDecision": special_ref, "specialCases": special_receipts,
        "mandatoryRegressions": manifest["mandatoryRegressions"],
        "mandatoryRegressionCount": len(regressions["ids"]),
        "wholeValueLocks": len(locks), "subtitleCues": count, "creditSpans": len(credit["editableSpans"]),
        "changedSubtitleCues": changed_cues,
        "logicalSha256": v.sha(payload), "compiledLangInMemorySha256": v.sha(compiled),
        "editableCoverageSha256": v.sha(v.encode(editable)),
        "semanticCoverageSha256": v.sha(v.encode(ordered)),
        "acceptance": state["acceptance"] | {"semanticAudit": "complete"},
    }
    return dict(editableCoverage=editable, semanticCoverage=ordered, finalArtifact=logical,
                closureReceipt=receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    # Keep replays relocatable across successive authorized diagnostic roots.
    dist = v.ROOT / "dist/cli-continue-20261125/sr"
    assert output.parent.parent == dist and not output.exists()
    raw = ordinary.STATE.read_bytes()
    state = v.load(raw)
    assert (state["status"], state["phase"]) in {
        ("continue", "semantic-corrections"), ("text-complete", "text-complete")
    }
    assert state["coverage"]["verifiedSemanticUnits"] == 23479
    output.mkdir()
    artifacts = build_closure(state, output)
    payloads = {k: v.encode(item, errors="backslashreplace") for k, item in artifacts.items()}
    hashes = {k: v.sha(payload) for k, payload in payloads.items()}
    if state["status"] == "text-complete":
        assert hashes == state["fileHashes"]
        for key, relative in OUTPUTS.items():
            assert state[key] == relative
            v.verify(v.LOCALE / relative, hashes[key])
    elif args.publish:
        # A matching partial output may be reused after an interrupted publish.
        for key, relative in OUTPUTS.items():
            path = v.LOCALE / relative
            assert not path.exists() or path.read_bytes() == payloads[key], path
        for key, relative in OUTPUTS.items():
            assert audit.emit(v.LOCALE / relative, artifacts[key])["sha256"] == hashes[key]
        state.update(OUTPUTS, fileHashes=hashes, status="text-complete", phase="text-complete",
                     nextPacket=None)
        state["acceptance"]["semanticAudit"] = "complete"
        ordinary.write_atomic(ordinary.STATE, v.encode(state), raw)
    else:
        for key, relative in OUTPUTS.items():
            audit.emit(output / Path(relative).name, artifacts[key])
    print(hashes)


if __name__ == "__main__":
    main()
