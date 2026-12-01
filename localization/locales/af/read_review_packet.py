#!/usr/bin/env python3
"""Plan and read bounded, source-bound packets for the first Afrikaans closure."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from replay_review import CHECKPOINT, decode, encode, packet_paths
from verify_text import ROOT, load_source, pinned_bytes, sha256, verify_packets

from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from prepare_es419_editorial_closure import source_parent
from ru_editorial_review_sets import ids_hash

DISPLAY_BUDGET_BYTES = 18000


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "backslashreplace")


def group_key(row):
    key = row["key"]
    if key is None:
        return row["id"]
    fields = key.split("/")
    if fields[0] == "Oneliners" and len(fields) == 4:
        return "/".join(fields[:3])
    return source_parent(key)


def load_bundle(locale):
    summary = locale["semanticAudit"]["closure"]
    manifest_path = ROOT / summary["manifest"]
    manifest = decode(pinned_bytes(manifest_path, summary["manifestSha256"]))
    digest = locale["textCompletion"]["orderedDecisionValuesSha256"]
    assert manifest["orderedDecisionValuesSha256"] == digest
    output = ROOT / summary["outputDirectory"]
    assert (output / "manifest.json").read_bytes() == manifest_path.read_bytes()

    def read(name):
        return pinned_bytes(output / name, manifest["outputs"][name]["sha256"])

    review_order = read("closure-ids.txt").decode().splitlines()
    assert read("closure-ids.txt") == pinned_bytes(ROOT / summary["closureIds"], summary["closureIdsSha256"])
    review = {row["id"]: row for row in (decode(line) for line in read("review-rows.jsonl").splitlines())}
    assert list(review) == review_order and len(review) == manifest["units"]["closure"]
    mandatory = decode(read("mandatory-regressions.json"))
    assert set(mandatory["sourceIds"]) <= review.keys()
    assert ids_hash(mandatory["sourceIds"]) == manifest["mandatoryIdsSha256"]

    source, ids, locks, native, cases = load_source(locale)
    ordinary, credits, subtitles = packet_paths(locale)
    targets, _ = verify_packets(source, ids, locks, native, [ROOT / path for path in ordinary],
                                ROOT / credits, ROOT / subtitles)
    values = {**locks, **targets}
    all_ids = [*ids, *native]
    assert len(values) == len(all_ids) and values.keys() == set(all_ids)
    ordered_values = [[identity, values[identity]] for identity in all_ids]
    assert sha256(json.dumps(ordered_values, ensure_ascii=True, separators=(",", ":")).encode()) == digest
    source_rows = {identity: {"id": identity, "key": row["key"], "source": row["value"]}
                   for identity, row in zip(ids, source)}
    source_rows.update({identity: {"id": identity, "key": None, "source": value}
                        for identity, value in native.items()})
    members = defaultdict(list)
    for identity, row in source_rows.items():
        if identity in review:
            saved = review[identity]
            assert (saved["source"], saved["target"], saved["key"]) == (row["source"], values[identity], row["key"])
        members[group_key(row)].append(identity)
    assert [identity for identity in all_ids if identity in review] == review_order

    decisions = decode((ROOT / credits).read_bytes())
    credit_hash = decode(pinned_bytes(
        ROOT / locale["specialScenePreparation"]["decisions"],
        locale["specialScenePreparation"]["decisionsSha256"],
    ))["creditsHeadings"]["contractSha256"]
    contract = decode(pinned_bytes(DEFAULT_CONTRACT, credit_hash))
    credit = contract["sourceId"]
    spans = contract["editableSpans"]
    assert len(spans) == 201 and len(decisions) == 139 and credit in review
    assert apply_authored_headings(
        source_rows[credit]["source"], {span["id"]: decisions[span["source"]] for span in spans}, contract
    ) == values[credit]

    tags = defaultdict(list)
    for item in mandatory["components"]:
        for identity in item["sourceIds"]:
            tags[identity].append(item["id"])
    for case, identities in cases.items():
        for identity in identities:
            tags[identity].append(case)
    return review, source_rows, members, values, tags, (credit, spans, decisions), manifest


def review_groups(bundle):
    review, source, members, values, tags, credits, _ = bundle
    credit, spans, headings = credits
    for key in dict.fromkeys(group_key(row) for row in review.values()):
        context = members[key]
        active = [identity for identity in context if identity in review]
        lines = [compact({"parent": key, "scope": sorted({tag for identity in active for tag in tags[identity]})})]
        if active == [credit]:
            lines.append(compact({"id": credit, "role": "review", "context": "All editable credits spans. "
                                  "Protected names, legal lines and markup are bound by the credits source contract."}))
            for span in spans:
                lines.append(compact({"span": span["id"], "en": span["source"], "af": headings[span["source"]]}))
        else:
            for identity in context:
                row = source[identity]
                field = row["key"]
                if field and field.startswith(key + "/"):
                    field = field[len(key) + 1:]
                pair = {"id": identity, "role": "review" if identity in review else "context", "field": field,
                        "en": row["source"], "af": values[identity]}
                if identity in review:
                    saved = review[identity]
                    if saved["baselineTarget"] != values[identity]:
                        pair["earlierAf"] = saved["baselineTarget"]
                    if saved.get("consumerContext"):
                        pair["consumerContext"] = saved["consumerContext"]
                lines.append(compact(pair))
        yield active, context, b"\n".join(lines) + b"\n"


def paginate(groups):
    packet = []
    size = 0
    for group in groups:
        group_size = len(group[2])
        if packet and size + group_size > DISPLAY_BUDGET_BYTES:
            yield packet
            packet, size = [], 0
        packet.append(group)
        size += group_size
    if packet:
        yield packet


def build_packets(locale):
    bundle = load_bundle(locale)
    review, _, _, _, _, _, manifest = bundle
    seen = set()
    packets = []
    for number, items in enumerate(paginate(review_groups(bundle)), start=1):
        active = [identity for active, _, _ in items for identity in active]
        context = [identity for _, group, _ in items for identity in group if identity not in review]
        assert len(set(active)) == len(active) and seen.isdisjoint(active)
        seen.update(active)
        data = b"".join(group[2] for group in items)
        index = {"number": number, "reviewCount": len(active), "contextOnlyCount": len(context),
                 "reviewIdsSha256": ids_hash(active), "contextOnlyIdsSha256": ids_hash(context),
                 "displayBytes": len(data), "displaySha256": sha256(data)}
        if len(data) > DISPLAY_BUDGET_BYTES:
            assert len(items) == 1
            index["sizeException"] = "Single complete source context."
        packets.append((index, data))
    assert seen == review.keys()
    glossary = locale["glossary"]
    plan = {
        "locale": "af", "cycle": manifest["cycle"],
        "closureManifest": locale["semanticAudit"]["closure"]["manifest"],
        "closureManifestSha256": locale["semanticAudit"]["closure"]["manifestSha256"],
        "orderedDecisionValuesSha256": manifest["orderedDecisionValuesSha256"],
        "sourceInventorySha256": locale["sharedSource"]["inventorySha256"],
        "glossary": {"path": glossary["candidate"], "sha256": glossary["candidateRawSha256"]},
        "reviewIdsSha256": ids_hash(list(review)), "reviewCount": len(review),
        "displayBudgetBytes": DISPLAY_BUDGET_BYTES,
        "packets": [index for index, _ in packets],
    }
    return plan, packets


def main():
    if not __debug__:
        raise RuntimeError("Review packet preparation requires validation assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--write-plan", type=Path)
    modes.add_argument("--packet", type=int)
    args = parser.parse_args()
    locale = decode(CHECKPOINT.read_bytes())["locales"]["af"]
    plan, packets = build_packets(locale)
    encoded = encode(plan)
    if args.write_plan:
        output = (ROOT / args.write_plan).resolve()
        if not output.is_relative_to(ROOT / "dist"):
            raise ValueError("Use a fresh plan path below dist/")
        with output.open("xb") as stream:
            stream.write(encoded)
        print(json.dumps({"packets": len(packets), "reviewCount": plan["reviewCount"],
                          "planSha256": sha256(encoded),
                          "largestPacketBytes": max(index["displayBytes"] for index, _ in packets)}))
    else:
        binding = locale["semanticAudit"]["closure"]["reviewPacketPlan"]
        if pinned_bytes(ROOT / binding["path"], binding["sha256"]) != encoded:
            raise ValueError("Packet plan differs from the recorded scope")
        if not 1 <= args.packet <= len(packets):
            raise ValueError("Packet number is outside the recorded review scope")
        index, payload = packets[args.packet - 1]
        header = dict(index, orderedDecisionValuesSha256=plan["orderedDecisionValuesSha256"],
                      sourceInventorySha256=plan["sourceInventorySha256"],
                      glossary=plan["glossary"], closureManifest=plan["closureManifest"],
                      closureManifestSha256=plan["closureManifestSha256"],
                      planSha256=sha256(encoded))
        sys.stdout.buffer.write(compact(header) + b"\n" + payload)


if __name__ == "__main__":
    main()
