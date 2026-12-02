#!/usr/bin/env python3
"""Replay the accepted Afrikaans text-only revision from canonical inputs."""

from pathlib import Path

from prepare_review_closure import SOURCE_GLOSSARY
from replay_review import CHECKPOINT, decode, encode, packet_paths
from stage_review_corrections import numeric_values
from verify_text import NATIVE_LEDGER, ROOT, load_source, pinned_bytes, sha256, verify
from frostpunk_subtitles import TRACKS


def static_receipt(locale, paths):
    ordinary, credits, subtitles = packet_paths(locale)
    report = verify(
        locale, [paths[path] for path in ordinary], True, paths[credits], paths[subtitles],
        require_special=True,
    )
    report["packetSha256"] = {str(path): report["packetSha256"][str(file)]
                              for path, file in paths.items()}

    source, ids, _, native, _ = load_source(locale)
    originals = {i: row["value"] for i, row in zip(ids, source)}
    originals.update(native)
    checked = 0
    for path in ordinary:
        for identity, decision in decode(paths[path].read_bytes()).items():
            if numeric_values(decision["value"]) != numeric_values(originals[identity]):
                raise ValueError(f"Display numerals changed: {identity}")
            checked += 1
    structured_values = 1 + len(TRACKS)
    if checked != report["authoredLangDecisions"] + report["authoredNativeDecisions"] - structured_values:
        raise ValueError("Numeric verification must cover every directly authored decision")
    report["numericParityDecisions"] = checked

    pin = locale["sharedSource"]
    native_ledger = decode(pinned_bytes(ROOT / NATIVE_LEDGER, pin["nativeRoleLedgerSha256"]))
    native_path = Path(locale["ordinaryText"]["nativePacket"])
    values = decode(paths[native_path].read_bytes())
    native_units = {}
    for row in native_ledger["rows"]:
        identity = row["id"]
        if identity not in native:
            continue
        first, last = row["sourceSpan"]
        size = len(values[identity]["value"].encode("utf-16le")) // 2
        capacity = (last - first) // 2
        if row["value"] != native[identity] or size > capacity:
            raise ValueError(f"Native display slot overflow or source mismatch: {identity}")
        native_units[identity] = {"targetUnits": size, "sourceCapacity": capacity}
    if list(native_units) != list(native):
        raise ValueError("Native display inventory is incomplete")
    report["nativeUtf16Slots"] = native_units
    return report


def glossary_receipt(locale):
    pin = locale["glossary"]
    status = decode((ROOT / pin["reviewStatus"]).read_bytes())
    source = decode(pinned_bytes(SOURCE_GLOSSARY, status["sourceRawSha256"]))
    target = decode(pinned_bytes(ROOT / pin["candidate"], pin["candidateRawSha256"]))["entries"]
    coverage = status["editorialReview"]
    if (status["candidateRawSha256"] != pin["candidateRawSha256"]
            or coverage["finalClosure"]["candidateRawSha256"] != pin["candidateRawSha256"]
            or coverage["cleanLayers"] != 2 or coverage["finalClosure"]["remainingFindings"]
            or len(source) != 328 or [row["id"] for row in source] != [row["id"] for row in target]):
        raise ValueError("The final text must retain both verified glossary layers")
    if next(row["term"] for row in target if row["id"] == "frostpunk-craven") != "lord Craven":
        raise ValueError("The approved Afrikaans Lord Craven form changed")
    return {"entries": len(target), "cleanLayers": coverage["cleanLayers"],
            "candidateSha256": pin["candidateRawSha256"], "sourceSha256": status["sourceRawSha256"]}


def scene_packet_references(value):
    if isinstance(value, dict):
        if isinstance(value.get("path"), str) and isinstance(value.get("sha256"), str):
            yield value
        for child in value.values():
            yield from scene_packet_references(child)
    if isinstance(value, list):
        for child in value:
            yield from scene_packet_references(child)


def verify_final(locale):
    audit = locale["semanticAudit"]["independentAcceptance"]
    acceptance = decode(pinned_bytes(ROOT / audit["path"], audit["sha256"]))
    review = acceptance["independentReview"]
    if (not review["initial"]["coverageComplete"] or not review["finalDelta"]["coverageComplete"]
            or review["finalDelta"]["pendingFindings"] != 0
            or review["finalDelta"]["orderedDecisionValuesSha256"]
            != acceptance["staticVerification"]["orderedDecisionValuesSha256"]):
        raise ValueError("The accepted text must have a clean independent result for its exact revision")
    ordinary, credits, subtitles = packet_paths(locale)
    paths = {path: ROOT / path for path in [*ordinary, credits, subtitles]}
    report = static_receipt(locale, paths)
    glossary = glossary_receipt(locale)
    if (report != acceptance["staticVerification"] or glossary != acceptance["glossary"]
            or report["orderedDecisionValuesSha256"] != locale["textCompletion"]["orderedDecisionValuesSha256"]):
        raise ValueError("Current Afrikaans text or glossary differs from its accepted revision")

    pins = locale["specialScenePreparation"]
    decisions = decode(pinned_bytes(ROOT / pins["decisions"], pins["decisionsSha256"]))
    bound = [entry for entry in scene_packet_references(decisions) if entry["path"] in report["packetSha256"]]
    expected = {str(path) for path in paths if "special-cases" in path.parts}
    if ({entry["path"] for entry in bound} != expected
            or any(entry["sha256"] != report["packetSha256"][entry["path"]] for entry in bound)
            or decisions["verification"]["currentTextReview"]["orderedDecisionValuesSha256"]
            != report["orderedDecisionValuesSha256"]):
        raise ValueError("Special-scene decisions do not bind the accepted text packets")
    for reference in acceptance["evidence"]:
        pinned_bytes(ROOT / reference["path"], reference["sha256"])
    return {"staticVerification": report, "glossary": glossary,
            "acceptanceSha256": audit["sha256"], "independentReview": review}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Text preservation verification requires enabled assertions")
    locale = decode(CHECKPOINT.read_bytes())["locales"]["af"]
    print(encode(verify_final(locale)).decode(), end="")
