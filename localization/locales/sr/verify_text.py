#!/usr/bin/env python3
"""Verify pinned Serbian text inputs and authored special-scene packets."""
import json
import sys
from collections import Counter
from pathlib import Path

LOCALE = Path(__file__).resolve().parent
ROOT = LOCALE.parents[2]
SOURCE = ROOT / "localization/source"
SITE = ROOT.parent / "SiteForMods/data/games/frostpunk"
OUTPUT = ROOT / "dist/cli-parallel-20261125/sr"
sys.path.insert(0, str(ROOT / "tools"))

from build_es419_draft import apply_values, batch_scope, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from validate_source import validate_target

BASELINE_PROOF = ROOT / "dist/partial-text-recheck-20261125/sr/text-verification-f9aff6accf5948d4.json"
BASELINE_SHA256 = "f9aff6accf5948d442b9f4b5c2c2db32801bb5e83438b85c61ca64a1e0c3afd8"


def read_json(path):
    return load(path.read_bytes())


def file_sha(path):
    return sha(path.read_bytes())


def verify(path, expected):
    actual = file_sha(path)
    assert actual == expected, (str(path), expected, actual)
    return actual


def verify_glossary(checkpoint):
    source_path = SITE / "glossary.json"
    source_hash = checkpoint["glossary"]["rawSha256"]
    verify(source_path, source_hash)
    verify(ROOT / checkpoint["glossary"]["snapshotPath"], source_hash)
    source = read_json(source_path)
    layer = read_json(SITE / "glossary-translations.json")["sr"]
    assert layer == read_json(ROOT / "localization/glossary/glossary-translations.json")["sr"]
    assert [entry["id"] for entry in source] == list(layer) and len(layer) == 328

    reviews = SITE / "glossary-translation-reviews"
    baseline = reviews / "sr"
    coverage_path = baseline / "review/final-coverage.json"
    coverage = read_json(coverage_path)
    assert coverage["status"] == "complete-clean-self-review"
    assert coverage["entryCount"] == 316 and len(coverage["layers"]) == 2
    assert not any(coverage[key] for key in ("unreadIds", "truncationGaps", "remainingFindings"))
    for layer_receipt in coverage["layers"]:
        verify(baseline / layer_receipt["path"], layer_receipt["sha256"])
    candidate = baseline / coverage["identities"]["target"]["path"]
    verify(candidate, coverage["identities"]["target"]["sha256"])
    baseline_entries = {
        entry["id"]: {key: entry[key] for key in ("term", "meaning")}
        for entry in read_json(candidate)["entries"]
    }
    extension = reviews / "source-extension-20261029"
    integration = read_json(extension / "locale-extension-integration.json")["locales"]["sr"]
    extension_path = extension / "locale-extensions/sr.json"
    extension_receipt = extension / "locale-extensions/reviews/sr.json"
    verify(extension_path, integration["extensionRawSha256"])
    verify(extension_receipt, integration["reviewRawSha256"])
    extension_review = read_json(extension_receipt)
    added = read_json(extension_path)
    assert extension_review["sourceRawSha256"] == source_hash
    assert extension_review["targetExtensionRawSha256"] == file_sha(extension_path)
    assert [item["layer"] for item in extension_review["layers"]] == [1, 2]
    assert all(item["status"] == "clean" and item["ids"] == list(added)
               for item in extension_review["layers"])
    assert not baseline_entries.keys() & added.keys()
    assert list(baseline_entries) + list(added) == list(layer)
    assert baseline_entries | added == layer
    return layer, {
        "entries": len(layer), "sourceRawSha256": source_hash,
        "sourceCliFingerprint": checkpoint["glossary"]["cliParsedSourceFingerprint"],
        "targetLayerSha256": sha(encode(layer)),
        "baselineCoverage": {"path": str(coverage_path), "sha256": file_sha(coverage_path)},
        "extensionReview": {"path": str(extension_receipt), "sha256": file_sha(extension_receipt)},
    }


def authored_packets(registry, rows, glossary, contract, locks):
    packets = LOCALE / "special-cases"
    cases = {case["id"]: case for case in registry["cases"]}
    groups = read_json(packets / "short-scenes.json")
    groups["FP-COND"] = read_json(packets / "conditional.json")
    for case_id, values in groups.items():
        assert set(values) == set(cases[case_id]["sourceIds"]), case_id

    dynamic = read_json(packets / "dynamic-groups.json")
    case = cases["FP-DYNAMIC"]
    groups["FP-DYNAMIC"] = {}
    for group_id, entries in dynamic.items():
        ids = case[group_id]["sourceIds"]
        if group_id == "cityRenameDependencyGroup":
            name = glossary[entries["glossaryId"]]["term"]
            assert name == entries["wording"]
            assert set(ids) == {f"english.lang:{r['ordinal']}" for r in rows
                                if r["value"] == "New London"}
            entries = dict.fromkeys(ids, name)
        assert set(entries) == set(ids), group_id
        assert not groups["FP-DYNAMIC"].keys() & entries.keys()
        groups["FP-DYNAMIC"].update(entries)

    graph = read_json(SOURCE / "cinematic-structure.json")
    varied = {}
    selected_names = set()
    basket_order = {basket["name"]: index for index, basket in enumerate(graph["baskets"])}
    baseline_cinematics = packets / "cinematic-baskets.json"
    continued = [(path, read_json(path)) for path in packets.glob("cinematic-basket-*.json")]
    continued.sort(key=lambda pair: basket_order[pair[1]["baskets"][0]])
    for path, packet in [(baseline_cinematics, read_json(baseline_cinematics)), *continued]:
        names = packet["baskets"]
        assert not selected_names.intersection(names), path
        selected_names.update(names)
        selected = [basket for basket in graph["baskets"] if basket["name"] in names]
        assert len(selected) == len(names), path
        expected = {line["sourceId"] for basket in selected for entry in basket["entries"]
                    for part in entry["parts"] for line in part["lines"]}
        packet_values = {}
        for ordinals, value in packet["wordingByOrdinals"].items():
            ids = {f"english.lang:{int(i)}" for i in ordinals.split()}
            assert len(ids) == len(ordinals.split()) and not packet_values.keys() & ids, path
            packet_values.update(dict.fromkeys(ids, value))
        for target_ordinal, reference_ordinal in packet.get("reuseByOrdinal", {}).items():
            identity = f"english.lang:{int(target_ordinal)}"
            reference = f"english.lang:{reference_ordinal}"
            assert identity not in packet_values and reference in varied, (path, identity, reference)
            assert rows[ordinal(identity)]["value"] == rows[ordinal(reference)]["value"], (path, identity, reference)
            packet_values[identity] = varied[reference]
        assert packet_values.keys() == expected, path
        for identity, value in packet_values.items():
            assert varied.get(identity, value) == value, (path, identity)
        varied.update(packet_values)
    assert varied.keys() <= set(cases["FP-CINEMATIC"]["sourceIds"])
    groups["FP-CINEMATIC"] = varied

    subtitles = read_json(packets / "subtitle-cues.json")
    assert set(subtitles) == set(cases["FP-SUBTITLE"]["sourceIds"])
    groups["FP-SUBTITLE"] = {}
    for identity, wording in subtitles.items():
        source = rows[ordinal(identity)]
        key, count = TRACKS[source["ordinal"]]
        assert source["key"] == "UI/IntroSubtitles/" + key and len(wording) == count
        groups["FP-SUBTITLE"][identity] = apply_authored_cues(
            source["value"], {str(i): cue for i, cue in enumerate(wording, 1)})

    headings = {}
    for line in (packets / "credits-headings.tsv").read_text().splitlines():
        original, target = line.split("\t")
        assert original not in headings
        headings[original] = target
    spans = contract["editableSpans"]
    assert len(spans) == 201 and set(headings) == {span["source"] for span in spans}
    identity = contract["sourceId"]
    assert [identity] == cases["FP-CREDITS"]["sourceIds"]
    groups["FP-CREDITS"] = {identity: apply_authored_headings(
        rows[ordinal(identity)]["value"], {s["id"]: headings[s["source"]] for s in spans}, contract)}

    exact_dynamic = {}
    dynamic_scoped = set()
    for path in sorted(packets.glob("dynamic-packet-*.json")):
        packet = read_json(path)
        assert packet["review"].strip(), path
        _, expected = batch_scope(packet, cases, graph, rows)
        assert not expected & dynamic_scoped, path
        dynamic_scoped.update(expected)
        prior = {i: value for group in groups.values() for i, value in group.items()}
        exact_ids = packet["exactLockedIds"]
        reuse_ids = packet["reusePriorIds"]
        wording = packet["wording"]
        assert len(set(exact_ids)) == len(exact_ids) and len(set(reuse_ids)) == len(reuse_ids)
        assert expected & prior.keys() == set(reuse_ids), path
        assert expected & locks.keys() - prior.keys() == set(exact_ids), path
        assert wording.keys() == expected - set(reuse_ids) - set(exact_ids), path
        exact_dynamic.update({i: "Registered dynamic field has a pinned whole-value lock."
                              for i in exact_ids})
        groups["FP-DYNAMIC"].update(wording)
        groups["FP-DYNAMIC"].update({i: prior[i] for i in reuse_ids})
        groups["FP-DYNAMIC"].update({i: locks[i] for i in exact_ids})
    return groups, exact_dynamic


def main(ordinary_loader=None):
    if not __debug__:
        raise RuntimeError("Text verification requires assertions")
    checkpoint = read_json(ROOT / "localization/CHECKPOINT.json")
    readiness = read_json(ROOT / checkpoint["sourceGate"]["readiness"])
    pins = {name: verify(ROOT / name, digest) for name, digest in readiness["bindings"].items()
            if name.startswith("localization/source/")}
    verify(BASELINE_PROOF, BASELINE_SHA256)
    baseline = read_json(BASELINE_PROOF)
    assert pins == baseline["inputPins"]
    for name, digest in baseline["authoredFileSha256"].items():
        verify(LOCALE / name, digest)
    glossary, glossary_evidence = verify_glossary(checkpoint)
    assert glossary_evidence["targetLayerSha256"] == baseline["glossary"]["targetLayerSha256"]
    registry = read_json(SOURCE / "special-scenes.json")
    protection = read_json(SOURCE / "preserve-exactly.json")
    inventory_path = SOURCE / "english-occurrences.jsonl"
    assert file_sha(inventory_path) == registry["sourceInventorySha256"]
    inventory = [load(line) for line in inventory_path.read_bytes().splitlines()]
    lang = ROOT / "localization/assets/localizations/english.lang"
    verify(lang, protection["sourceSha256"])
    raw = lang.read_bytes()
    rows = parse_lang(raw)
    assert build_lang(rows) == raw and len(rows) == len(inventory) == 23475
    assert [(f"english.lang:{r['ordinal']}", r["key"], r["value"]) for r in rows] == [
        (r["id"], r["key"], r["value"]) for r in inventory]
    assert [(r["id"], r["key"], r["keySpan"]) for r in inventory] == [
        (r["id"], r["key"], r["sourceKeySpan"]) for r in protection["orderedKeys"]]
    raw_rows_digest = sha("".join(
        json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n" for row in rows
    ).encode("ascii"))
    assert raw_rows_digest == protection["sourceRowsSha256"], raw_rows_digest
    assert {r["id"]: r["spans"] for r in protection["spans"]} == {
        r["id"]: r["protectedSpans"] for r in inventory if r["protectedSpans"]}
    assert readiness["nativeOriginalSha256"] == baseline["nativeSourceExecutableSha256"]
    native = read_json(LOCALE / "native-text.json")
    expected_native = {
        "native.__ustring:20364802": "Revealed sites: ",
        "native.__ustring:20365028": "FEEDBACK",
        "native.__ustring:20365682": "(Invalid)",
        "native.__ustring:20365152": "24h",
    }
    native_source = baseline["nativeSourceValues"]
    assert native_source == expected_native and native.keys() == expected_native.keys()
    for key, value in native.items():
        assert isinstance(value, str) and value and "\0" not in value
        assert value.endswith(" ") == expected_native[key].endswith(" ")
        assert [c for c in value if c.isdigit()] == [c for c in expected_native[key] if c.isdigit()]
    assert native["native.__ustring:20365682"].startswith("(")
    assert native["native.__ustring:20365682"].endswith(")")

    dependencies = baseline["specialSceneDependencies"]
    contract = read_json(SOURCE / "credits-contract.json")
    assert file_sha(SOURCE / "credits-contract.json") == protection["creditsContract"]["sha256"]
    locks = {r["id"]: r["value"] for r in protection["wholeValueLocks"]}
    groups, exact_dynamic = authored_packets(registry, rows, glossary, contract, locks)
    values = {}
    for group in groups.values():
        for identity in values.keys() & group.keys():
            assert values[identity] == group[identity], identity
        values.update(group)
    spans = {r["id"]: r["spans"] for r in protection["spans"]}
    unchanged_reasons = {
        "english.lang:3569": "Whole value is an exact site name placeholder.",
        "english.lang:688": "Whole value is the protected long date template.",
        "english.lang:705": "Whole value is the protected short date template.",
        **exact_dynamic,
    }
    exact_cinematic = {
        "1887": "Protected historical year within a cinematic basket.",
        "1894": "Protected historical year within a cinematic basket.",
        "1916": "Protected historical year within a cinematic basket.",
        "{endlogtemperature}": "Protected whole temperature formatter within a cinematic basket.",
    }
    for identity, value in locks.items():
        if identity in groups["FP-CINEMATIC"]:
            assert value in exact_cinematic, identity
            unchanged_reasons[identity] = exact_cinematic[value]
    target = [row.copy() for row in rows]
    apply_values(values, unchanged_reasons, rows, target, spans, locks)
    ordinary_evidence = {}
    if ordinary_loader is not None:
        ordinary_values, ordinary_exact, ordinary_evidence = ordinary_loader(
            registry, rows, inventory, glossary, glossary_evidence, target, values, spans, locks
        )
        assert not (ordinary_values.keys() & (values.keys() | locks.keys()))
        apply_values(ordinary_values, ordinary_exact, rows, target, spans, locks)
        values.update(ordinary_values)
        unchanged_reasons.update(ordinary_exact)
    validate_target(rows, target)
    compiled = build_lang(target)
    decoded = parse_lang(compiled)
    assert [(r["key"], r["value"]) for r in decoded] == [(r["key"], r["value"]) for r in target]
    assert all(decoded[ordinal(i)]["value"] == v == rows[ordinal(i)]["value"] for i, v in locks.items())
    changed = [r["id"] for r in inventory if r["id"] in values and r["id"] not in unchanged_reasons]
    display = [r["id"] for r in inventory if r["role"] in ("display", "mixed")]
    assert set(changed) <= set(display)
    registry_ids = {i for case in registry["cases"] for i in case["sourceIds"]}
    pending = [r["id"] for r in inventory if r["id"] not in values and r["id"] not in locks]
    receipt = {
        "scope": "Partial Serbian logical Unicode text. Binary round-trip in memory only.",
        "inputPins": pins, "baselineProofSha256": BASELINE_SHA256,
        "englishLangSha256": sha(raw), "reconstructedRawRowsSha256": raw_rows_digest,
        "glossary": glossary_evidence,
        "nativeSourceExecutableSha256": readiness["nativeOriginalSha256"],
        "nativeSourceValues": native_source, "specialSceneDependencies": dependencies,
        "sourceRoles": Counter(r["role"] for r in inventory),
        "sourceLangRecords": len(rows), "sourceNativeDisplayUnits": len(native_source),
        "protectedLangWholeValuesVerified": len(locks),
        "authoredChangedLangIds": changed, "authoredNativeIds": list(native),
        "intentionalExactSpecialCases": unchanged_reasons,
        "specialCaseCoveredIds": {k: sorted(v, key=ordinal) for k, v in groups.items()},
        "specialCasePendingIds": [r["id"] for r in inventory if r["id"] in registry_ids - values.keys()],
        "pendingVisibleLangIds": pending,
        "subtitleCuesTranslated": 59, "creditsEditableSpansTranslated": len(contract["editableSpans"]),
        "partialLangInMemorySha256": sha(compiled),
        "authoredFileSha256": {str(p.relative_to(LOCALE)): file_sha(p) for p in sorted(
            [LOCALE / "native-text.json", *LOCALE.joinpath("special-cases").glob("*")]) if p.is_file()},
    }
    if ordinary_loader is not None:
        receipt.update(ordinary_evidence)
        receipt["intentionallySourceEqualEditableIds"] = [
            row["id"] for row in inventory
            if row["id"] in unchanged_reasons and row["id"] not in locks
        ]
    payload = encode(receipt)
    report = OUTPUT / ("text-verification-" + sha(payload)[:16] + ".json")
    if report.is_file():
        assert report.read_bytes() == payload, report
    else:
        with report.open("xb") as handle:
            handle.write(payload)
    print(json.dumps({"receipt": str(report), "changedLang": len(changed),
                      "native": len(native), "pendingVisibleLang": len(pending),
                      "pendingSpecial": len(receipt["specialCasePendingIds"])}, indent=2))


if __name__ == "__main__":
    main()
