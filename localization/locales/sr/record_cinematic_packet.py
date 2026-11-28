#!/usr/bin/env python3
"""Record a verified Serbian special-scene packet and identify the next one."""
import argparse
import os
from json import loads
from pathlib import Path
from tempfile import NamedTemporaryFile

from verify_text import BASELINE_PROOF, BASELINE_SHA256, LOCALE, ROOT, SOURCE, batch_scope, encode, file_sha, ordinal, read_json, verify


def dynamic_prefix(key):
    parts = key.split("/")
    if parts[:3] == ["Generated", "DilemmasConfig", "Dilemmas"] and parts[4:5] == ["Entries"]:
        return "/".join(parts[:6]) + "/"
    if parts[:2] == ["Generated", "AbilitiesConfig"]:
        return "/".join(parts[:4]) + "/"
    if parts[0] == "Buildings":
        return "/".join(parts[:2]) + "/"
    return "/".join(parts[:-1]) + "/"


def next_dynamic(pending, cases, graph, source):
    assert pending <= set(cases["FP-DYNAMIC"]["sourceIds"])
    prefixes = []
    expected = set()
    for identity in sorted(pending, key=ordinal):
        if identity in expected:
            continue
        prefix = dynamic_prefix(source[ordinal(identity)]["key"])
        _, group = batch_scope({"dynamicPrefixes": [prefix]}, cases, graph, source)
        if not prefix.strip("/") or expected & group:
            raise ValueError(f"Overlapping or root-level dynamic prefix: {prefix!r}")
        if prefixes and (len(expected) + len(group) > 24 or len(prefixes) >= 5):
            break
        prefixes.append(prefix)
        expected.update(group)
    return {
        "case": "FP-DYNAMIC", "dynamicPrefixes": prefixes,
        "sourceIds": sorted(expected, key=ordinal),
        "uncoveredIds": sorted(expected & pending, key=ordinal),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    work = ROOT / "dist/cli-continue-20261125/sr/attempt-0001"
    packet = args.packet.resolve()
    receipt = args.receipt.resolve()
    assert packet.parent == LOCALE / "special-cases"
    assert receipt.is_relative_to(work)
    checkpoint = LOCALE / "continuation.json"

    def pin(path):
        return {"path": os.path.relpath(path, LOCALE), "sha256": file_sha(path)}

    previous_state = read_json(checkpoint) if checkpoint.exists() else {}
    previous = previous_state.get("currentVerification", {
        "path": os.path.relpath(BASELINE_PROOF, LOCALE), "sha256": BASELINE_SHA256,
    })
    previous_receipt = LOCALE / previous["path"]
    verify(previous_receipt, previous["sha256"])
    old, new = read_json(previous_receipt), read_json(receipt)
    for field in ("inputPins", "englishLangSha256", "authoredNativeIds"):
        assert old[field] == new[field], field
    assert old["glossary"]["targetLayerSha256"] == new["glossary"]["targetLayerSha256"]
    assert old["authoredFileSha256"].items() <= new["authoredFileSha256"].items()
    assert new["authoredFileSha256"][str(packet.relative_to(LOCALE))] == file_sha(packet)
    packet_data = read_json(packet)
    assert packet_data["review"].strip()
    graph = read_json(SOURCE / "cinematic-structure.json")
    registry = read_json(SOURCE / "special-scenes.json")
    cases = {case["id"]: case for case in registry["cases"]}
    with (SOURCE / "english-occurrences.jsonl").open() as inventory:
        source = [loads(line) for line in inventory]
    is_cinematic = "baskets" in packet_data
    case_id = "FP-CINEMATIC" if is_cinematic else "FP-DYNAMIC"
    covered = set(new["specialCaseCoveredIds"][case_id])
    old_covered = set(old["specialCaseCoveredIds"][case_id])
    pending = set(new["pendingVisibleLangIds"])
    old_pending = set(old["pendingVisibleLangIds"])
    baskets = {}
    for basket in graph["baskets"]:
        baskets[basket["name"]] = list(dict.fromkeys(
            line["sourceId"] for entry in basket["entries"]
            for part in entry["parts"] for line in part["lines"]
        ))
    if is_cinematic:
        packet_ids = {identity for name in packet_data["baskets"] for identity in baskets[name]}
    else:
        assert previous_state["nextPacket"]["dynamicPrefixes"] == packet_data["dynamicPrefixes"]
        _, packet_ids = batch_scope(packet_data, cases, graph, source)
        assert packet_ids == set(previous_state["nextPacket"]["sourceIds"])
    assert packet_ids - old_covered == covered - old_covered
    assert old_covered <= covered and pending == old_pending - packet_ids
    next_packet = None
    cinematic_covered = set(new["specialCaseCoveredIds"]["FP-CINEMATIC"])
    for name, ids in baskets.items():
        if set(ids) - cinematic_covered:
            next_packet = {
                "case": "FP-CINEMATIC", "basket": name, "sourceIdsInPlaybackOrder": ids,
                "uncoveredIds": [i for i in ids if i not in cinematic_covered],
            }
            break
    if next_packet is None:
        assert cinematic_covered == set(cases["FP-CINEMATIC"]["sourceIds"])
        next_packet = next_dynamic(set(new["specialCasePendingIds"]), cases, graph, source)
    payload = {
        "status": "continue", "phase": "translate-edit/special-scenes",
        "checkpoint": pin(ROOT / "localization/CHECKPOINT.json"),
        "historicalHandoff": pin(LOCALE / "HANDOFF.md"),
        "baselineVerification": pin(BASELINE_PROOF),
        "currentVerification": pin(receipt), "previousVerification": previous,
        "pinnedSource": new["inputPins"], "englishLangSha256": new["englishLangSha256"],
        "pinnedGlossary": {key: new["glossary"][key] for key in
                           ("entries", "sourceRawSha256", "targetLayerSha256")},
        "authoredInputs": new["authoredFileSha256"], "verifier": pin(LOCALE / "verify_text.py"),
        "coverage": {
            "verifiedEditableLang": len(new["authoredChangedLangIds"]),
            "pendingEditableLang": len(pending),
            "verifiedNative": len(new["authoredNativeIds"]),
            "verifiedWholeValueLocks": new["protectedLangWholeValuesVerified"],
            "pendingSpecial": len(new["specialCasePendingIds"]),
            "receiptFields": ["authoredChangedLangIds", "authoredNativeIds", "pendingVisibleLangIds",
                              "intentionalExactSpecialCases", "specialCaseCoveredIds", "specialCasePendingIds"],
        },
        "lastPacket": {
            **pin(packet), "case": case_id,
            **{k: packet_data[k] for k in ("baskets", "dynamicPrefixes") if k in packet_data},
            "newIds": sorted(covered - old_covered, key=ordinal),
            "newEditableIds": sorted(old_pending - pending, key=ordinal),
        },
        "nextPacket": next_packet,
        "acceptance": {
            "semanticAudit": "pending", "independentEditorialReview": "pending separate authorization",
            "runtime": "deferred", "rendering": "deferred", "package": "deferred",
        },
    }
    with NamedTemporaryFile(dir=LOCALE, prefix=".continuation-", delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(encode(payload))
            output.flush()
            os.fsync(output.fileno())
            os.replace(temporary, checkpoint)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
