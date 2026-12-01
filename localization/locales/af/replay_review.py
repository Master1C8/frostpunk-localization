#!/usr/bin/env python3
"""Reproduce the Afrikaans text correction cycle from the frozen Git baseline."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shlex
import subprocess
from tempfile import TemporaryDirectory

from verify_text import ROOT, load_source, pinned_bytes, sha256, unique_object, verify, verify_packets

CHECKPOINT = ROOT / "localization/CHECKPOINT.json"
CONSISTENCY = ROOT / "localization/locales/af/audit/consistency-1.json"


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def packet_paths(locale):
    args = shlex.split(locale["ordinaryText"]["verificationCommand"])
    options = list(zip(args, args[1:]))
    ordinary = [Path(path) for flag, path in options if flag == "--packet"]
    credits, = [Path(path) for flag, path in options if flag == "--credits-headings"]
    subtitles, = [Path(path) for flag, path in options if flag == "--subtitle-cues"]
    paths = [*ordinary, credits, subtitles]
    if len(paths) != len(set(paths)) or any(
        not (ROOT / path).resolve().is_relative_to(ROOT / "localization/locales/af")
        for path in paths
    ):
        raise ValueError("Conflicting or out-of-scope packet paths")
    return ordinary, credits, subtitles


def reference(ref):
    return decode(pinned_bytes(ROOT / ref["path"], ref["sha256"]))


def reviewed_proposals(locale):
    audit = locale["semanticAudit"]
    assert audit["baselineReadComplete"] and audit["pendingUnits"] == 0
    semantic = {}
    expected = set()
    for ref in audit["reviewReceipts"]:
        receipt = reference(ref)
        assert receipt["baselineCommit"] == audit["baselineCommit"]
        assert receipt["baselineOrderedDecisionValuesSha256"] == audit["baselineOrderedDecisionValuesSha256"]
        assert receipt["sourceInventorySha256"] == locale["sharedSource"]["inventorySha256"]
        assert receipt["glossarySha256"] == locale["glossary"]["candidateRawSha256"]
        proposals = {entry["id"]: entry for entry in receipt["findings"]}
        assert len(proposals) == len(receipt["findings"]) and expected.isdisjoint(proposals)
        expected.update(proposals)
        semantic[ref["path"]] = (ref, proposals)

    accepted = {}
    seen = set()
    counts = Counter()
    adjudication = audit["adjudication"]
    assert adjudication["findingsRemaining"] == 0
    for ref in adjudication["receipts"]:
        receipt = reference(ref)
        original_ref = receipt["semanticReceipt"]
        registered_ref, proposals = semantic[original_ref["path"]]
        assert original_ref == registered_ref
        assert receipt["baselineCommit"] == audit["baselineCommit"]
        assert receipt["baselineOrderedDecisionValuesSha256"] == audit["baselineOrderedDecisionValuesSha256"]
        assert receipt["sourceInventorySha256"] == locale["sharedSource"]["inventorySha256"]
        assert receipt["glossarySha256"] == locale["glossary"]["candidateRawSha256"]
        assert len(proposals) == ref["decisions"] == len(receipt["decisions"])
        assert set(proposals) == {entry["id"] for entry in receipt["decisions"]}
        for entry in receipt["decisions"]:
            identity = entry["id"]
            assert identity not in seen
            seen.add(identity)
            decision = entry["decision"]
            counts[decision] += 1
            if decision != "accept":
                assert decision in {"reject", "revise"} and entry["reason"].strip()
            if decision != "reject":
                accepted[identity] = (decision, proposals[identity] if decision == "accept" else entry)
    assert seen == expected
    proposal_count = audit.get("proposalCount", audit["pendingFindings"])
    assert len(seen) == adjudication["findingsAdjudicated"] == proposal_count
    assert counts == {
        "accept": adjudication["acceptedAsProposed"],
        "revise": adjudication["revised"],
        "reject": adjudication["rejected"],
    }
    return accepted, dict(counts)


def corrections(locale):
    baseline_commit = locale["semanticAudit"]["baselineCommit"]
    ordinary, credits, subtitles = packet_paths(locale)
    paths = [*ordinary, credits, subtitles]
    baseline = {
        path: subprocess.check_output(["git", "show", f"{baseline_commit}:{path}"], cwd=ROOT)
        for path in paths
    }
    packets = {path: decode(raw) for path, raw in baseline.items()}
    owner = {identity: path for path in ordinary for identity in packets[path]}
    assert len(owner) == sum(len(packets[path]) for path in ordinary)
    source, ids, locks, native, _ = load_source(locale)
    originals = {identity: row["value"] for identity, row in zip(ids, source)}
    originals.update(native)
    glossary = locale["glossary"]
    pinned_bytes(ROOT / glossary["candidate"], glossary["candidateRawSha256"])
    approved, counts = reviewed_proposals(locale)
    touched = set()
    retained = []

    def set_text(identity, value, reason):
        original = originals[identity]
        unit = packets[owner[identity]][identity]
        if value == unit["value"]:
            return False
        if Counter(re.findall(r"\d+", original)) != Counter(re.findall(r"\d+", value)):
            raise ValueError(f"Numeric literals changed at {identity}")
        unit["value"] = value
        if value != original:
            unit.pop("intentionalUnchanged", None)
        elif not unit.get("intentionalUnchanged"):
            unit["intentionalUnchanged"] = reason
        touched.add(owner[identity])
        return True

    for identity, (decision, proposal) in approved.items():
        kind, = proposal.keys() & {"proposedText", "proposedHeadings", "proposedCues"}
        if kind == "proposedText":
            if not set_text(identity, proposal[kind], proposal["reason"]):
                assert decision == "revise", identity
                retained.append(identity)
        else:
            path = credits if kind == "proposedHeadings" else subtitles
            combined = packets[path] if path == credits else packets[path][identity]
            for field, replacement in proposal[kind].items():
                assert combined[field] != replacement["proposedText"], (identity, field)
                combined[field] = replacement["proposedText"]
            touched.add(path)

    consistency_raw = CONSISTENCY.read_bytes()
    consistency = decode(consistency_raw)
    assert consistency["baselineCommit"] == baseline_commit
    assert consistency["sourceInventorySha256"] == locale["sharedSource"]["inventorySha256"]
    review_entries = consistency["decisions"]
    review_ids = {entry["id"] for entry in review_entries}
    assert len(review_entries) == len(review_ids)
    rules = [(entry, re.compile(entry["regex"])) for entry in consistency["requiredAbsences"]]
    for entry, pattern in rules:
        selected = [identity for identity in ids
                    if identity in owner and pattern.search(packets[owner[identity]][identity]["value"])]
        assert selected == entry["sourceIds"] and set(selected) <= review_ids, entry["id"]
    for entry in review_entries:
        identity = entry["id"]
        assert entry["reason"].strip() and identity not in locks
        assert packets[owner[identity]][identity]["value"] == entry["before"], identity
        assert set_text(identity, entry["after"], entry["reason"]), identity
    for entry, pattern in rules:
        for identity, path in owner.items():
            if pattern.search(packets[path][identity]["value"]):
                raise ValueError(f"Unresolved consistency rule {entry['id']}: {identity}")

    corrections = {path: encode(packets[path]) for path in paths if path in touched}
    with TemporaryDirectory(prefix="frostpunk-af-review-") as tmp:
        folder = Path(tmp)
        original_files = {}
        for i, path in enumerate(paths):
            original_files[path] = folder / f"before-{i}.json"
            original_files[path].write_bytes(baseline[path])
        before_report = verify(locale, [original_files[path] for path in ordinary], True,
                               original_files[credits], original_files[subtitles], require_special=True)
        assert before_report["orderedDecisionValuesSha256"] == locale["semanticAudit"]["baselineOrderedDecisionValuesSha256"]
        old_values, _ = verify_packets(source, ids, locks, native, [original_files[p] for p in ordinary],
                                       original_files[credits], original_files[subtitles])
        corrected_files = dict(original_files)
        for i, (path, raw) in enumerate(corrections.items()):
            corrected_files[path] = folder / f"after-{i}.json"
            corrected_files[path].write_bytes(raw)
        resolved, _ = verify_packets(source, ids, locks, native, [corrected_files[p] for p in ordinary],
                                     corrected_files[credits], corrected_files[subtitles])
        after_report = verify(locale, [corrected_files[path] for path in ordinary], True,
                              corrected_files[credits], corrected_files[subtitles], require_special=True)
    assert set(old_values) == set(resolved)
    for identity in owner:
        if Counter(re.findall(r"\d+", originals[identity])) != Counter(re.findall(r"\d+", resolved[identity])):
            raise ValueError(f"Numeric literals differ at {identity}")
    changed = [identity for identity in [*ids, *native]
               if identity in resolved and resolved[identity] != old_values[identity]]
    expected_changes = (set(approved) - set(retained)) | {entry["id"] for entry in review_entries}
    assert set(changed) == expected_changes
    after_report["packetSha256"] = {
        str(path): sha256(corrections.get(path, raw)) for path, raw in baseline.items()
    }
    report = {
        "baselineCommit": baseline_commit,
        "baselineOrderedDecisionValuesSha256": before_report["orderedDecisionValuesSha256"],
        "adjudicationCounts": counts,
        "supplementalDecisions": len(review_entries),
        "supplementalDecisionsSha256": sha256(consistency_raw),
        "baselineWordingRetainedByRevision": [identity for identity in [*ids, *native] if identity in retained],
        "changedIds": changed,
        "changedIdsSha256": sha256("".join(f"{identity}\n" for identity in changed).encode()),
        "changedPackets": [str(path) for path in corrections],
        "numericParityDirectDecisions": len(owner),
        "verification": after_report,
    }
    return report, corrections, baseline


def main():
    if not __debug__:
        raise RuntimeError("Review replay requires validation assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--output", type=Path)
    modes.add_argument("--verify-integrated", action="store_true")
    args = parser.parse_args()
    locale = decode(CHECKPOINT.read_bytes())["locales"]["af"]
    report, changed, baseline = corrections(locale)
    if args.verify_integrated:
        for path, raw in baseline.items():
            if (ROOT / path).read_bytes() != changed.get(path, raw):
                raise ValueError(f"Integrated packet differs from replay: {path}")
    else:
        output = (ROOT / args.output).resolve()
        dist = ROOT / "dist"
        if output == dist or not output.is_relative_to(dist):
            raise ValueError("Use a fresh output directory below dist/")
        output.mkdir(parents=True, exist_ok=False)
        for path, raw in changed.items():
            target = output / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        (output / "review.json").write_bytes(encode(report))
    print(json.dumps({
        "changedIds": len(report["changedIds"]),
        "changedIdsSha256": report["changedIdsSha256"],
        "changedPackets": len(changed),
        "supplementalDecisions": report["supplementalDecisions"],
        "orderedDecisionValuesSha256": report["verification"]["orderedDecisionValuesSha256"],
    }))


if __name__ == "__main__":
    main()
