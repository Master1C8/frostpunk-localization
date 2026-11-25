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

from build_es419_draft import apply_values, encode, load, ordinal, sha
from frostpunk_assets import build_lang, parse_lang
from frostpunk_credits import apply_authored_headings
from frostpunk_native_strings import decode_macho, extract_strings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from validate_source import RECEIPTS, validate_target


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


def verify_dependencies(registry):
    assets = ROOT / "localization/assets"
    entries = {item["output"]: item for name in RECEIPTS
               for item in read_json(assets / name)["resources"]}
    verified = {}
    for case in registry["cases"]:
        for dependency in case["nonTextDependencies"]:
            name = dependency["resource"]
            item = entries[name]
            assert item["sha256"] == dependency["decodedSha256"], name
            path = ROOT / name
            if path.is_file():
                verify(path, item.get("storedSha256", item["sha256"]))
                verified[name] = "stored bytes and historical decoded digest"
            else:
                verified[name] = "historical extraction receipt only, asset absent locally"
    return verified


def authored_packets(registry, rows, glossary, contract):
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

    cinematics = read_json(packets / "cinematic-baskets.json")
    graph = read_json(SOURCE / "cinematic-structure.json")
    selected = [basket for basket in graph["baskets"] if basket["name"] in cinematics["baskets"]]
    assert len(selected) == len(cinematics["baskets"])
    expected = {line["sourceId"] for basket in selected for entry in basket["entries"]
                for part in entry["parts"] for line in part["lines"]}
    varied = {}
    for ordinals, value in cinematics["wordingByOrdinals"].items():
        ids = {f"english.lang:{int(i)}" for i in ordinals.split()}
        assert len(ids) == len(ordinals.split()) and not varied.keys() & ids
        varied.update(dict.fromkeys(ids, value))
    assert varied.keys() == expected <= set(cases["FP-CINEMATIC"]["sourceIds"])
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
    return groups


def main():
    if not __debug__:
        raise RuntimeError("Text verification requires assertions")
    checkpoint = read_json(ROOT / "localization/CHECKPOINT.json")
    readiness = read_json(ROOT / checkpoint["sourceGate"]["readiness"])
    pins = {name: verify(ROOT / name, digest) for name, digest in readiness["bindings"].items()
            if name.startswith("localization/source/")}
    glossary, glossary_evidence = verify_glossary(checkpoint)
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
    original = ROOT / readiness["nativeOriginal"]
    verify(original, readiness["nativeOriginalSha256"])
    native = read_json(LOCALE / "native-text.json")
    expected_native = {
        "native.__ustring:20364802": "Revealed sites: ",
        "native.__ustring:20365028": "FEEDBACK",
        "native.__ustring:20365682": "(Invalid)",
        "native.__ustring:20365152": "24h",
    }
    data = original.read_bytes()
    native_source = {r["id"]: r["value"] for r in extract_strings(data, decode_macho(data))
                     if r["encoding"] == "utf-16le" and r["id"] in expected_native}
    assert native_source == expected_native and native.keys() == expected_native.keys()
    for key, value in native.items():
        assert isinstance(value, str) and value and "\0" not in value
        assert value.endswith(" ") == expected_native[key].endswith(" ")
        assert [c for c in value if c.isdigit()] == [c for c in expected_native[key] if c.isdigit()]
    assert native["native.__ustring:20365682"].startswith("(")
    assert native["native.__ustring:20365682"].endswith(")")

    dependencies = verify_dependencies(registry)
    contract = read_json(SOURCE / "credits-contract.json")
    assert file_sha(SOURCE / "credits-contract.json") == protection["creditsContract"]["sha256"]
    groups = authored_packets(registry, rows, glossary, contract)
    values = {}
    for group in groups.values():
        assert not values.keys() & group.keys()
        values.update(group)
    locks = {r["id"]: r["value"] for r in protection["wholeValueLocks"]}
    spans = {r["id"]: r["spans"] for r in protection["spans"]}
    unchanged_reasons = {
        "english.lang:3569": "Whole value is an exact site name placeholder.",
        "english.lang:688": "Whole value is the protected long date template.",
        "english.lang:705": "Whole value is the protected short date template.",
    }
    for identity, value in locks.items():
        if identity in groups["FP-CINEMATIC"]:
            assert value in ("1887", "1916"), identity
            unchanged_reasons[identity] = "Protected historical year within a cinematic basket."
    target = [row.copy() for row in rows]
    apply_values(values, unchanged_reasons, rows, target, spans, locks)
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
        "inputPins": pins, "englishLangSha256": sha(raw), "reconstructedRawRowsSha256": raw_rows_digest,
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
