#!/usr/bin/env python3
"""Stage coordinator-adjudicated Afrikaans text corrections for static review."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from replay_review import CHECKPOINT, decode, encode, packet_paths
from ru_editorial_review_sets import ids_hash
from verify_text import NATIVE_LEDGER, ROOT, load_source, pinned_bytes, sha256, verify_packets

from frostpunk_credits import DEFAULT_CONTRACT
from frostpunk_subtitles import cues


def numeric_values(value):
    return Counter(re.findall(r"\d+", value))


def ordered_digest(order, values):
    rows = [[identity, values[identity]] for identity in order]
    return sha256(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode())


def reserve(existing, identity, value):
    if identity in existing and existing[identity] != value:
        raise ValueError(f"Incompatible corrections for {identity}")
    existing[identity] = value


def revision_paths(paths, directory, hashes):
    if set(map(str, paths)) != hashes.keys():
        raise ValueError("Staged revision does not cover exactly the authored text packets")
    result = {}
    for path in paths:
        candidate = directory / path
        result[path] = candidate if candidate.exists() else ROOT / path
        pinned_bytes(result[path], hashes[str(path)])
    return result


def stage(locale, decisions, preceding=None):
    source, ids, locks, native, special = load_source(locale)
    ordinary, credits, subtitles = packet_paths(locale)
    paths = [*ordinary, credits, subtitles]
    canonical = {path: (ROOT / path).read_bytes() for path in paths}
    initial = {path: ROOT / path for path in paths}
    expected_digest = locale["textCompletion"]["orderedDecisionValuesSha256"]
    if preceding is not None:
        directory, previous = preceding
        initial = revision_paths(paths, directory, previous["packetSha256"])
        expected_digest = previous["orderedDecisionValuesSha256"]
    snapshot = {path: file.read_bytes() for path, file in initial.items()}
    authors = {path: decode(raw) for path, raw in snapshot.items()}
    owner = {identity: path for path in ordinary for identity in authors[path]}
    originals = {identity: row["value"] for identity, row in zip(ids, source)}
    originals.update(native)
    order = list(originals)

    def parse(paths):
        checked, _ = verify_packets(source, ids, locks, native, [paths[path] for path in ordinary],
                                    paths[credits], paths[subtitles])
        if checked.keys() & locks.keys() or set(order) != checked.keys() | locks.keys():
            raise ValueError("Correction staging requires the complete Afrikaans corpus")
        return {**checked, **locks}

    before = parse(initial)
    old_digest = ordered_digest(order, before)
    if old_digest != expected_digest:
        raise ValueError("Afrikaans text differs from the pinned before-revision")

    pin = locale["sharedSource"]
    ledger = decode(pinned_bytes(ROOT / NATIVE_LEDGER, pin["nativeRoleLedgerSha256"]))
    capacity = {row["id"]: (row["sourceSpan"][1] - row["sourceSpan"][0]) // 2
                for row in ledger["rows"] if row["id"] in native}
    spec = locale["specialScenePreparation"]
    special_decisions = decode(pinned_bytes(ROOT / spec["decisions"], spec["decisionsSha256"]))
    credits_contract = decode(pinned_bytes(DEFAULT_CONTRACT,
                                            special_decisions["creditsHeadings"]["contractSha256"]))
    headings = {span["id"]: span["source"] for span in credits_contract["editableSpans"]}

    full_edits, credit_edits, subtitle_edits = {}, {}, {}
    for edit in decisions:
        identity = edit["id"]
        if identity not in before or identity in locks or not edit["reason"].strip():
            raise ValueError(f"Unknown, locked or unjustified correction: {identity}")
        if "proposedReplacement" in edit and "proposedSpans" not in edit:
            if (identity not in owner
                    or (edit["source"], edit["target"]) != (originals[identity], before[identity])):
                raise ValueError(f"Full replacement has no exact source and before-value: {identity}")
            target = edit["proposedReplacement"]
            if (not isinstance(target, str) or not target.strip() or target == before[identity]
                    or numeric_values(target) != numeric_values(originals[identity])):
                raise ValueError(f"Correction changed protected numeric values or has no new text: {identity}")
            if identity in capacity and len(target.encode("utf-16le")) // 2 > capacity[identity]:
                raise ValueError(f"Native correction exceeds its UTF-16 slot: {identity}")
            reserve(full_edits, identity, target)
            continue
        if "proposedReplacement" in edit or not edit.get("proposedSpans"):
            raise ValueError(f"Expected one valid full value or typed span correction: {identity}")
        for span in edit["proposedSpans"]:
            span_id = span["id"]
            if not span_id.startswith(identity + "/"):
                raise ValueError(f"Span belongs to a different review unit: {span_id}")
            target = span["replacement"]
            if not isinstance(target, str) or not target.strip() or target == span["target"]:
                raise ValueError(f"No new text for the reviewed span: {span_id}")
            if numeric_values(target) != numeric_values(span["target"]):
                raise ValueError(f"Span replacement changes protected numbers: {span_id}")
            if identity == credits_contract["sourceId"]:
                heading = headings[span_id]
                if (span["source"], span["target"]) != (heading, authors[credits][heading]):
                    raise ValueError(f"Credits heading no longer matches its review: {span_id}")
                reserve(credit_edits, heading, target)
            elif identity in authors[subtitles]:
                match = re.fullmatch(re.escape(identity) + r"/cue:(\d+)", span_id)
                source_cues = {str(cue["index"]): cue["text"] for cue in cues(originals[identity])}
                if not match or (source_cues.get(match[1]), authors[subtitles][identity].get(match[1])) != (
                    span["source"], span["target"]
                ):
                    raise ValueError(f"Subtitle cue no longer matches its review: {span_id}")
                reserve(subtitle_edits, (identity, match[1]), target)
            else:
                raise ValueError(f"Unit does not have a typed span adapter: {identity}")

    changed_paths = {owner[identity] for identity in full_edits}
    for identity, target in full_edits.items():
        decision = {"value": target}
        if target == originals[identity]:
            rationale = next(edit.get("intentionalUnchanged") for edit in decisions if edit["id"] == identity)
            if not rationale or not rationale.strip():
                raise ValueError(f"Correction to exact original needs a rationale: {identity}")
            decision["intentionalUnchanged"] = rationale
        authors[owner[identity]][identity] = decision
    if credit_edits:
        authors[credits].update(credit_edits)
        changed_paths.add(credits)
    if subtitle_edits:
        for (identity, cue), target in subtitle_edits.items():
            authors[subtitles][identity][cue] = target
        changed_paths.add(subtitles)

    after_bytes = {path: encode(authors[path]) if path in changed_paths else snapshot[path] for path in paths}
    changed = {path: raw for path, raw in after_bytes.items() if raw != canonical[path]}
    with TemporaryDirectory(prefix="frostpunk-af-review-corrections-") as tmp:
        files = {path: ROOT / path for path in paths}
        for index, (path, raw) in enumerate(changed.items()):
            target = Path(tmp) / f"packet-{index}.json"
            target.write_bytes(raw)
            files[path] = target
        after = parse(files)
    if (any((ROOT / path).read_bytes() != raw for path, raw in canonical.items())
            or any(initial[path].read_bytes() != raw for path, raw in snapshot.items())):
        raise ValueError("Afrikaans inputs changed during correction staging")
    changed_ids = [identity for identity in order if before[identity] != after[identity]]
    expected = set(full_edits) | {identity for identity, _ in subtitle_edits}
    if credit_edits:
        expected.add(credits_contract["sourceId"])
    if not changed_ids or set(changed_ids) != expected:
        raise ValueError("Staged changes differ from the adjudicated identities")
    return {
        "locale": "af", "beforeDecisionValuesSha256": old_digest,
        "orderedDecisionValuesSha256": ordered_digest(order, after),
        "changedIds": changed_ids, "changedIdsSha256": ids_hash(changed_ids),
        "changedSpecialCases": [name for name, members in special.items() if expected.intersection(members)],
        "packetSha256": {str(path): sha256(raw) for path, raw in after_bytes.items()},
        "inputPacketSha256": {str(path): sha256(raw) for path, raw in snapshot.items()},
        "runtime": "not run", "visual": "not run",
    }, changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-staged", type=Path)
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    if output == ROOT / "dist" or not output.is_relative_to(ROOT / "dist") or output.exists():
        raise ValueError("Use a fresh directory below dist/")
    locale = decode(CHECKPOINT.read_bytes())["locales"]["af"]
    receipt = decode(args.decisions.read_bytes())
    verification = receipt["independentVerification"]
    audit = decode(pinned_bytes(ROOT / verification["path"], verification["sha256"]))
    preceding = None
    expected = locale["textCompletion"]["orderedDecisionValuesSha256"]
    if args.previous_staged:
        directory = (ROOT / args.previous_staged).resolve()
        if not directory.is_dir() or not directory.is_relative_to(ROOT / "dist"):
            raise ValueError("Use a preceding staged revision below dist/")
        previous_raw = (directory / "manifest.json").read_bytes()
        previous = decode(previous_raw)
        preceding = (directory, previous)
        expected = previous["orderedDecisionValuesSha256"]
    if not audit["coverageComplete"] or audit["orderedDecisionValuesSha256"] != expected:
        raise ValueError("Adjudication requires a full independent review on the exact before-revision")
    found = {finding["id"] for finding in audit["findings"]}
    edited = {decision["id"] for decision in receipt["corrections"]}
    rejected = receipt.get("rejectedFindings", {})
    if (not set(rejected) <= found or edited.intersection(rejected)
            or not found <= edited | set(rejected)
            or not all(isinstance(reason, str) and reason.strip() for reason in rejected.values())):
        raise ValueError("Every independent finding needs an exact correction or a documented rejection")
    manifest, changed = stage(locale, receipt["corrections"], preceding)
    if preceding is not None:
        manifest["previousStaged"] = {"path": str((directory / "manifest.json").relative_to(ROOT)),
                                      "sha256": sha256(previous_raw)}
    manifest["independentVerification"] = verification
    manifest["adjudicationSha256"] = sha256(args.decisions.read_bytes())
    output.mkdir()
    for path, raw in changed.items():
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (output / "manifest.json").write_bytes(encode(manifest))
    print(f"{len(manifest['changedIds'])} corrections staged across {len(changed)} text packets")


if __name__ == "__main__":
    main()
