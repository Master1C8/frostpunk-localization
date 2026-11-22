#!/usr/bin/env python3
"""Verify reading coverage and adjudication receipts for the frozen Czech draft."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from build_es419_draft import apply_values
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT
from frostpunk_subtitles import TRACKS, apply_authored_cues, cues
from validate_source import validate_target

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pinned(ref):
    data = (ROOT / ref["path"]).read_bytes()
    assert digest(data) == ref["sha256"], ref["path"]
    return data


def verify(locale, adjudications=None):
    audit = locale["semanticAudit"]
    baseline = json.loads(pinned(audit["baseline"]))
    model = locale["modelGate"]["approved"]
    assert baseline["model"] == model
    glossary = locale["glossary"]
    terms = json.loads((ROOT / glossary["snapshotPath"]).read_bytes())["cs"]
    glossary_bytes = json.dumps(terms, ensure_ascii=False, separators=(",", ":")).encode()
    assert len(terms) == glossary["entries"] == 328
    assert digest(glossary_bytes) == glossary["localeSha256"]
    corpus = {r["id"]: r for r in map(json.loads, pinned(audit["pairedCorpus"]).splitlines())}
    index = json.loads(pinned(audit["packetIndex"]))
    readings = audit["receipts"]
    packets_dir = (ROOT / audit["packetIndex"]["path"]).parent
    covered, mandatory, all_findings, per_reading = set(), set(), {}, []
    next_packet = 1
    for ref in readings:
        reading = json.loads(pinned(ref))
        assert reading["baseline"] == audit["baseline"] and reading["target"] == baseline["target"]
        assert reading["model"] == model and reading["locale"] == "cs"
        findings = {}
        for packet in reading["packets"]:
            entry = index[next_packet - 1]
            assert packet["id"] == entry["id"] == next_packet
            next_packet += 1
            data = (packets_dir / entry["path"]).read_bytes()
            assert digest(data) == entry["sha256"] == packet["inputSha256"]
            rows = list(map(json.loads, data.splitlines()))
            ids = [row["id"] for row in rows]
            assert ids == entry["ids"] == packet["reviewedIds"] and covered.isdisjoint(ids)
            assert all(row["targetUtf16Sha256"] == corpus[row["id"]]["targetUtf16Sha256"] for row in rows)
            assert packet["targetUtf16Sha256"] == {row["id"]: row["targetUtf16Sha256"] for row in rows}
            covered.update(ids)
            regressions = packet["mandatoryRegressionIds"]
            assert regressions == entry["mandatoryIds"] and set(regressions) <= set(ids)
            assert mandatory.isdisjoint(regressions)
            mandatory.update(regressions)
            for finding in packet["findings"]:
                identity = finding["id"]
                assert identity in ids and identity not in all_findings
                all_findings[identity] = findings[identity] = finding
        per_reading.append(findings)
    assert next_packet - 1 == len(index) == audit["reviewedPackets"] == audit["packets"]
    assert covered == set(corpus) and len(covered) == audit["reviewedUnits"] == audit["records"]
    assert len(mandatory) == audit["reviewedRegressionUnits"] == audit["regressionUnits"]
    assert len(all_findings) == audit["pendingFindings"]

    scenes = json.loads(pinned(baseline["specialScenes"]))["cases"]
    source = parse_lang(pinned(baseline["source"]))
    target_before = parse_lang(pinned(baseline["target"]))
    target_after = [row.copy() for row in target_before]
    protection = json.loads(pinned(baseline["protection"]))
    locks = {row["id"]: row["value"] for row in protection["wholeValueLocks"]}
    spans = {row["id"]: row["spans"] for row in protection["spans"]}
    credit_id = json.loads(DEFAULT_CONTRACT.read_bytes())["sourceId"]
    adjudication = audit.get("adjudication", {})
    receipts = adjudication.get("receipts", []) if adjudications is None else adjudications
    decided, counts = set(), Counter()
    next_reading = 1
    for receipt_input in receipts:
        receipt = json.loads(pinned(receipt_input)) if "path" in receipt_input else receipt_input
        assert receipt["locale"] == "cs" and receipt["model"] == model
        assert receipt["baseline"] == audit["baseline"] and receipt["target"] == baseline["target"]
        assert receipt["glossarySha256"] == glossary["localeSha256"]
        start, end = receipt["readingReceiptRange"]
        assert next_reading == start <= end <= len(readings)
        assert receipt["readingReceipts"] == readings[start - 1:end]
        expected = {identity for findings in per_reading[start - 1:end] for identity in findings}
        observed = set()
        for decision in receipt["decisions"]:
            identity = decision["id"]
            row = corpus[identity]
            mode = decision["decision"]
            assert identity not in decided and identity in covered
            assert mode in {"accept", "revise", "reject", "supplemental"}
            assert (identity in expected) == (mode != "supplemental")
            assert decision["sourceUtf16Sha256"] == row["sourceUtf16Sha256"]
            assert decision["reviewedTargetUtf16Sha256"] == row["targetUtf16Sha256"]
            deps = decision["dependencies"]
            assert identity not in deps["relatedIds"] and set(deps["relatedIds"]) <= covered
            assert deps["specialScenes"] == [case["id"] for case in scenes if identity in case["sourceIds"]]
            assert decision["reason"].strip() and deps["context"].strip()
            if mode == "reject":
                assert "target" not in decision
            else:
                target = decision["target"]
                assert target != row["target"]
                if mode in {"accept", "revise"}:
                    assert (target == all_findings[identity]["proposedTarget"]) == (mode == "accept")
                assert identity.startswith("english.lang:"), identity
                i = row["ordinal"]
                assert row["source"] == source[i]["value"] and row["target"] == target_before[i]["value"]
                assert identity not in locks, identity
                if i in TRACKS:
                    old = {str(cue["index"]): cue["text"] for cue in cues(row["target"])}
                    edits = decision["cueEdits"]
                    assert set(edits) <= old.keys() and all(old[k] != v for k, v in edits.items())
                    assert target == apply_authored_cues(row["source"], old | edits)
                    assert decision["changedCues"] == sorted(map(int, edits))
                    target_after[i]["value"] = target
                elif identity == credit_id:
                    assert decision["headingEdits"]
                    target_after[i]["value"] = target
                else:
                    assert re.match(r"[ \t]*", target)[0] == re.match(r"[ \t]*", row["target"])[0], identity
                    assert re.findall(r"[ \t]*\n", target) == re.findall(r"[ \t]*\n", row["target"]), identity
                    apply_values({identity: target}, {}, source, target_after, spans, locks)
            counts[mode] += 1
            decided.add(identity)
            observed.add(identity)
        assert expected <= observed
        next_reading = end + 1
    results = {
        "readingReceipts": len(readings), "nextReadingReceipt": next_reading,
        "findingsDecided": len(decided & all_findings.keys()), "decisionsByType": dict(counts),
    }
    if adjudications is None and receipts:
        assert all(adjudication[key] == value for key, value in results.items())
    validate_target(source, target_after)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "localization/CHECKPOINT.json")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run with validation assertions enabled")
    locale = json.loads(args.checkpoint.read_bytes())["locales"]["cs"]
    print(json.dumps(verify(locale), indent=2))
