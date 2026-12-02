#!/usr/bin/env python3
"""Reconcile independent Afrikaans review receipts with the pinned packet plan."""

import argparse
from pathlib import Path
import re

from read_review_packet import build_packets
from replay_review import CHECKPOINT, decode, encode
from frostpunk_subtitles import cues
from ru_editorial_review_sets import ids_hash
from verify_text import ROOT, pinned_bytes, sha256


def verify_review(locale, receipt_dir, require_complete):
    plan, packets = build_packets(locale)
    binding = locale["semanticAudit"]["closure"]["reviewPacketPlan"]
    if encode(plan) != pinned_bytes(ROOT / binding["path"], binding["sha256"]):
        raise ValueError("Current Afrikaans text differs from the recorded review plan")
    closure = locale["semanticAudit"]["closure"]
    ordered = pinned_bytes(ROOT / closure["closureIds"], closure["closureIdsSha256"]).decode().splitlines()
    catalog = locale["semanticAudit"]["regressionCatalog"]
    mandatory = set(decode(pinned_bytes(ROOT / catalog["path"], catalog["sha256"]))["sourceIds"])
    return verify_receipts(plan, packets, binding["sha256"], ordered, mandatory, receipt_dir, require_complete)


def receipt_records(source):
    if source.is_dir():
        for path in source.glob("packet-*.json"):
            yield path.name, str(path.relative_to(ROOT)), path.read_bytes()
        return
    path = str(source.relative_to(ROOT))
    for line in source.read_bytes().splitlines():
        row = decode(line)
        name = f"packet-{row['receipt']['number']:03d}.json"
        raw = encode(row["receipt"])
        if sha256(raw) != row["sha256"]:
            raise ValueError(f"Packed receipt differs from the reviewer's original bytes: {name}")
        yield name, f"{path}#{name}", raw


def verify_receipts(plan, packets, plan_hash, ordered, mandatory, receipt_source, require_complete):
    if ids_hash(ordered) != plan["reviewIdsSha256"] or len(ordered) != plan["reviewCount"]:
        raise ValueError("Ordered review IDs differ from the packet plan")
    if plan["packets"] != [meta for meta, _ in packets]:
        raise ValueError("Packet metadata differs from the review plan")

    by_number = {}
    for name, path, raw in receipt_records(receipt_source):
        match = re.fullmatch(r"packet-(\d{3})\.json", name)
        if not match or not 1 <= int(match[1]) <= len(packets) or int(match[1]) in by_number:
            raise ValueError(f"Unknown review packet receipt: {path}")
        by_number[int(match[1])] = (path, raw)
    omissions = [meta["number"] for meta, _ in packets if meta["number"] not in by_number]
    if require_complete and omissions:
        raise ValueError(f"{len(omissions)} packets still need review, starting at {omissions[0]}")

    reviewed = set()
    records = []
    findings = []
    source_issues = []
    for number, (path, raw) in sorted(by_number.items()):
        receipt = decode(raw)
        meta, payload = packets[number - 1]
        if sha256(payload) != meta["displaySha256"]:
            raise ValueError(f"Packet display hash differs: {number}")
        if (receipt["number"], receipt["displaySha256"]) != (number, meta["displaySha256"]):
            raise ValueError(f"Receipt does not match the pinned packet: {path}")
        rows = [decode(line) for line in payload.splitlines()]
        review_rows = {row["id"]: row for row in rows if row.get("role") == "review"}
        ids = receipt["reviewedIds"]
        if (ids != list(review_rows) or reviewed.intersection(ids)
                or ids_hash(ids) != receipt["reviewedIdsSha256"]
                or receipt["reviewedIdsSha256"] != meta["reviewIdsSha256"]):
            raise ValueError(f"Receipt does not cover the exact review IDs: {path}")
        reviewed.update(ids)
        credit_spans = {row["span"]: row for row in rows if "span" in row}
        for finding in receipt["findings"]:
            identity = finding["id"]
            if (identity not in review_rows or not isinstance(finding["reason"], str)
                    or not finding["reason"].strip()):
                raise ValueError(f"Finding is outside the packet or has no reason: {identity}")
            if "proposedReplacement" in finding:
                row = review_rows[identity]
                replacement = finding["proposedReplacement"]
                if ("en" not in row or (finding["source"], finding["target"]) != (row["en"], row["af"])
                        or not isinstance(replacement, str) or not replacement.strip()
                        or replacement == row["af"] or "proposedSpans" in finding):
                    raise ValueError(f"Full replacement is missing or mismatched: {identity}")
            elif "proposedSpans" in finding:
                spans = finding["proposedSpans"]
                if not isinstance(spans, list) or not spans:
                    raise ValueError(f"No typed span replacements in finding: {identity}")
                span_ids = set()
                for span in spans:
                    span_id = span["id"]
                    if not span_id.startswith(identity + "/") or span_id in span_ids:
                        raise ValueError(f"Incorrect or duplicate span binding: {span_id}")
                    span_ids.add(span_id)
                    if not isinstance(span["replacement"], str) or not span["replacement"].strip():
                        raise ValueError(f"No replacement text for span: {span_id}")
                    if span_id in credit_spans:
                        current = credit_spans[span_id]
                        if (span["source"], span["target"]) != (current["en"], current["af"]):
                            raise ValueError(f"Credit span evidence differs: {span_id}")
                    elif credit_spans:
                        raise ValueError(f"Unknown editable credits span: {span_id}")
                    else:
                        match = re.fullmatch(re.escape(identity) + r"/cue:(\d+)", span_id)
                        if match is None:
                            raise ValueError(f"Unknown subtitle cue: {span_id}")
                        row = review_rows[identity]
                        source = {cue["index"]: cue["text"] for cue in cues(row["en"])}
                        target = {cue["index"]: cue["text"] for cue in cues(row["af"])}
                        index = int(match[1])
                        if (index not in source or index not in target
                                or (span["source"], span["target"]) != (source[index], target[index])):
                            raise ValueError(f"Subtitle cue evidence differs: {span_id}")
            else:
                raise ValueError(f"No proposed correction for finding: {identity}")
            findings.append(dict(finding, packet=number))
        source_issues.extend(dict(issue, packet=number) for issue in receipt["sourceOnlyIssues"])
        records.append({"packet": number, "path": path,
                        "sha256": sha256(raw), "reviewed": len(ids)})

    if not reviewed <= set(ordered) or (not omissions and reviewed != set(ordered)):
        raise ValueError("Receipt coverage differs from the canonical closure IDs")
    return {
        "locale": "af",
        "cycle": plan["cycle"],
        "closureManifestSha256": plan["closureManifestSha256"],
        "packetPlanSha256": plan_hash,
        "orderedDecisionValuesSha256": plan["orderedDecisionValuesSha256"],
        "reviewedUnits": len(reviewed),
        "reviewedIdsSha256": ids_hash([identity for identity in ordered if identity in reviewed]),
        "mandatoryRegressionsReviewed": len(reviewed & mandatory),
        "missingPackets": omissions,
        "receipts": records,
        "findings": findings,
        "sourceOnlyIssues": source_issues,
        "coverageComplete": not omissions,
    }


def verify_delta(delta_dir, receipt_dir, require_complete):
    manifest_raw = (delta_dir / "manifest.json").read_bytes()
    manifest = decode(manifest_raw)

    def read_output(name):
        return pinned_bytes(delta_dir / name, manifest["outputs"][name]["sha256"])

    plan_raw = read_output("review-packet-plan.json")
    plan = decode(plan_raw)
    expected = read_output("review-ids.txt").decode().splitlines()
    if (plan["locale"] != manifest["locale"] or plan["cycle"] != manifest["cycle"]
            or plan["orderedDecisionValuesSha256"] != manifest["orderedDecisionValuesSha256"]
            or plan["reviewIdsSha256"] != manifest["reviewIdsSha256"]
            or plan["closureSha256"] != manifest["outputs"]["closure.json"]["sha256"]):
        raise ValueError("Review packet plan does not bind the staged correction delta")
    packets = []
    for number, meta in enumerate(plan["packets"], 1):
        name = f"review-packet-{number:03d}.jsonl"
        if (meta["number"], meta["path"]) != (number, name):
            raise ValueError("Delta packet is missing or out of order")
        packets.append((meta, read_output(name)))
    mandatory = set(decode(read_output("mandatory-regressions.json"))["sourceIds"])
    plan["closureManifestSha256"] = sha256(manifest_raw)
    return verify_receipts(plan, packets, sha256(plan_raw), expected, mandatory, receipt_dir, require_complete)


def main():
    if not __debug__:
        raise RuntimeError("Independent receipt verification requires enabled assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--delta", type=Path, help="Verify the reread of this staged delta directory")
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args()
    receipts = (ROOT / args.receipts).resolve()
    output = (ROOT / args.output).resolve()
    if not receipts.exists() or not any(receipts.is_relative_to(base) for base in (
        ROOT / "dist", ROOT / "localization/locales/af/audit"
    )):
        raise ValueError("Use the project review receipts or their archived text bundle")
    if not output.is_relative_to(ROOT / "dist") or output.exists():
        raise ValueError("Use a fresh verification receipt under dist/")
    if args.delta:
        delta = (ROOT / args.delta).resolve()
        if not delta.is_dir() or not delta.is_relative_to(ROOT / "dist"):
            raise ValueError("Use a staged delta directory below dist/")
        result = verify_delta(delta, receipts, not args.allow_incomplete)
    else:
        locale = decode(CHECKPOINT.read_bytes())["locales"]["af"]
        result = verify_review(locale, receipts, not args.allow_incomplete)
    with output.open("xb") as stream:
        stream.write(encode(result))
    print(f"{result['reviewedUnits']} reviewed IDs, {len(result['findings'])} findings, "
          f"{len(result['missingPackets'])} missing packets")


if __name__ == "__main__":
    main()
