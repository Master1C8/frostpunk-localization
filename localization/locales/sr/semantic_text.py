"""Freeze the verified Serbian logical draft and record exact semantic packet coverage."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import unicodedata

import ordinary_text as ordinary
import verify_text as v
from build_es419_draft import verify_special_decisions
from frostpunk_subtitles import cues, frame
from prepare_cs_semantic_baseline import fingerprint, pack
from read_vi_editorial_packet import parent
from ru_editorial_review_sets import ids_hash

MODEL = {"provider": "openai", "name": "gpt-6.2-sol", "reasoning": "medium"}
CATALOG = v.ROOT / "localization/locales/ru/audit/regressions-20261101-v3/catalog.json"
ATTEMPT = v.ROOT / "dist/cli-continue-20261125/sr/attempt-0023"


def ref(path):
    return {"path": os.path.relpath(path, v.LOCALE), "sha256": v.file_sha(path)}


def read_ref(record):
    path = v.LOCALE / record["path"]
    v.verify(path, record["sha256"])
    return v.read_json(path)


def emit(path, item):
    payload = v.encode(item, errors="backslashreplace")
    if path.exists():
        assert path.read_bytes() == payload, path
    else:
        with path.open("xb") as writer:
            writer.write(payload)
    return ref(path)


def replay(state, output):
    """Use the same verified build and compare its full receipt byte for byte."""
    draft = read_ref(state["currentVerification"])
    assert not draft["pendingVisibleLangIds"] and not draft["specialCasePendingIds"]
    assert draft["inputPins"] == state["pinnedSource"]
    assert all(draft["glossary"][k] == state["pinnedGlossary"][k] for k in (
        "sourceRawSha256", "targetLayerSha256"))
    for path, digest in state["authoredInputs"].items():
        v.verify(v.LOCALE / path, digest)
    for field in ("verifier", "ordinaryVerifier"):
        pin = state[field]
        v.verify(v.LOCALE / pin["path"], pin["sha256"])
    captured = {}

    def load_ordinary(registry, rows, inventory, glossary, evidence, special, authored, spans, locks):
        fingerprints = ordinary.pins_for(registry, evidence)
        cases = {case["id"]: case for case in registry["cases"]}
        assert draft["specialDecisions"] == state["specialDecisions"]
        verify_special_decisions(
            {"siteLocale": "sr", "pretranslation": {"specialSceneDecisions": draft["specialDecisions"]}},
            cases, special, authored, fingerprints, v.file_sha(v.SOURCE / "special-scenes.json"), v.LOCALE,
        )
        index = ordinary.index_review_groups(rows)
        values = {}
        exact = {}
        previous = authored.keys() | locks.keys()
        receipts = draft["ordinaryPacketReceipts"]
        assert [item["path"] for item in receipts] == [
            str(path.relative_to(v.LOCALE)) for path in sorted(ordinary.PACKETS.glob("packet-*.json"))
        ]
        for receipt in receipts:
            packet = read_ref(receipt)
            assert (packet["locale"], packet["sourceLocale"]) == ("sr", "en")
            assert all(packet[k] == value for k, value in fingerprints.items())
            assert packet["editorialReview"].strip()
            ids = packet["glossaryIds"]
            assert len(ids) == len(set(ids)) and set(ids) <= glossary.keys()
            scope = ordinary.resolve(packet["ordinaryGroups"], rows, index)
            assert packet["ordinaryGroups"] == receipt["groups"]
            assert ordinary.ordered(scope) == receipt["sourceIds"]
            wording = packet["translations"]
            assert ordinary.ordered(scope - previous) == receipt["newEditableIds"]
            assert ordinary.ordered(wording) == receipt["newEditableIds"] and wording
            reasons = packet.get("intentionalUnchanged", {})
            assert reasons.keys() <= wording.keys()
            values.update(wording)
            exact.update(reasons)
            previous.update(wording)
        assert len(previous) == len(inventory) == 23475 and len(locks) == 804
        target = [row.copy() for row in special]
        v.apply_values(values, exact, rows, target, spans, locks)
        assert v.sha(v.build_lang(target)) == draft["partialLangInMemorySha256"]
        captured.update(inventory=inventory, target=target, locks=locks, registry=registry)
        return values, exact, {"ordinaryPacketReceipts": receipts, "specialDecisions": draft["specialDecisions"]}

    output.mkdir(exist_ok=True)
    v.OUTPUT = output
    v.main(load_ordinary)
    rebuilt = output / Path(state["currentVerification"]["path"]).name
    v.verify(rebuilt, state["currentVerification"]["sha256"])
    return captured, draft, ref(rebuilt)


def prepare(output):
    state_raw = ordinary.STATE.read_bytes()
    state = v.load(state_raw)
    assert state["status"] == "continue" and state["phase"] == "semantic-audit"
    assert "semanticBaseline" not in state
    assert output.parent == ATTEMPT and output.name.startswith("semantic-baseline")
    output.mkdir(exist_ok=True)
    captured, draft, rebuild = replay(state, output / "rebuild")
    locks = captured["locks"]
    corpus = {}
    assert len(captured["inventory"]) == len(captured["target"]) == 23475
    for source, target in zip(captured["inventory"], captured["target"]):
        identity = source["id"]
        value = target["value"]
        assert (source["ordinal"], source["key"]) == (target["ordinal"], target["key"])
        if identity in locks:
            assert value == locks[identity]
        elif value != source["value"]:
            assert unicodedata.is_normalized("NFC", value), identity
            assert not any(unicodedata.category(c).startswith("C")
                           for c in set(value) - set(source["value"])), identity
        corpus[identity] = {
            "id": identity, "key": source["key"], "role": source["role"],
            "source": source["value"], "target": value,
            "wholeValueLock": identity in locks,
            "sourceUtf16Sha256": fingerprint(source["value"]),
            "targetUtf16Sha256": fingerprint(value),
        }
    native = v.read_json(v.LOCALE / "native-text.json")
    for identity, source in draft["nativeSourceValues"].items():
        corpus[identity] = {
            "id": identity, "key": None, "role": "native-display", "wholeValueLock": False,
            "source": source, "target": native[identity],
            "sourceUtf16Sha256": fingerprint(source), "targetUtf16Sha256": fingerprint(native[identity]),
        }
    assert len(corpus) == 23479
    assert sum(len(cues(corpus[f"english.lang:{index}"]["source"])) for index in v.TRACKS) == 59
    for index, (_, count) in v.TRACKS.items():
        row = corpus[f"english.lang:{index}"]
        assert len(cues(row["target"])) == count and frame(row["source"]) == frame(row["target"])
    credit_contract = v.read_json(v.SOURCE / "credits-contract.json")
    assert len(credit_contract["editableSpans"]) == draft["creditsEditableSpansTranslated"] == 201
    credit = credit_contract["sourceId"]
    catalog = v.read_json(CATALOG)
    assert ids_hash(catalog["sourceIds"]) == catalog["idsSha256"]
    components = {item["id"]: item["sourceIds"] for item in catalog["components"]}
    assert set(catalog["sourceIds"]) == set().union(*map(set, components.values())) <= corpus.keys()
    assert len(catalog["sourceIds"]) == 4284
    components["serbian-native-and-structured-text"] = [
        *draft["authoredNativeIds"], credit, *(f"english.lang:{i}" for i in v.TRACKS),
    ]
    required = set().union(*map(set, components.values()))
    regressions = emit(output / "mandatory-regressions.json", {
        "catalog": ref(CATALOG), "components": components, "ids": [i for i in corpus if i in required],
    })

    registry = captured["registry"]
    case_scope = {case["id"]: case["sourceIds"] for case in registry["cases"]}
    graph_path = v.SOURCE / "cinematic-structure.json"
    graph = v.read_json(graph_path)
    graph_index = []
    cinematic_ids = set()
    for basket in graph["baskets"]:
        ids = list(dict.fromkeys(line["sourceId"] for entry in basket["entries"]
                                 for part in entry["parts"] for line in part["lines"]))
        if not ids:
            assert basket["name"] in {"Builders - servitude [placeholder]",
                                      "Builders - terror [placeholder]"}
            continue
        assert set(ids) <= set(case_scope["FP-CINEMATIC"])
        graph_index.append((basket["name"], ids))
        cinematic_ids.update(ids)
    assert cinematic_ids == set(case_scope["FP-CINEMATIC"])

    packet_dir = output / "packets"
    packet_dir.mkdir(exist_ok=True)
    seen = set()
    packets = []

    def packet(groups, context, scene=None, nested_ids=()):
        ids = [i for i in context if i not in seen]
        assert ids and len(set(context)) == len(context)
        data = {"groups": groups, "scene": scene, "reviewedIds": ids,
                "nestedReviewedIds": list(nested_ids),
                "rows": [corpus[i] for i in context]}
        item = emit(packet_dir / f"packet-{len(packets)+1:03d}.json", data)
        packets.append({**item, "idCount": len(ids), "firstId": ids[0], "groups": groups})
        seen.update(ids)

    for identity in draft["authoredNativeIds"]:
        packet([identity], [identity], "native text")
    for index, (scene, count) in v.TRACKS.items():
        identity = f"english.lang:{index}"
        packet([identity], [identity], f"{scene} intro in timed cue order", range(1, count + 1))
    packet([credit], [credit], "credits", [span["id"] for span in credit_contract["editableSpans"]])
    for name, context in graph_index:
        if set(context) - seen:
            packet([name], context, "cinematic typed basket")
    ordinary_groups = defaultdict(list)
    for identity, row in corpus.items():
        if row["key"] is not None:
            ordinary_groups[parent(row["key"], identity)].append(row)
    complete_groups = {
        group: rows for group, rows in ordinary_groups.items() if any(row["id"] not in seen for row in rows)
    }
    for rows in pack(complete_groups, set()):
        packet(list(dict.fromkeys(parent(row["key"], row["id"]) for row in rows)),
               [row["id"] for row in rows])
    assert seen == corpus.keys()

    manifest = emit(output / "manifest.json", {
        "locale": "sr", "model": MODEL, "draft": state["currentVerification"], "draftReplay": rebuild,
        "source": state["pinnedSource"], "glossary": state["pinnedGlossary"],
        "adapter": ref(Path(__file__).resolve()), "cinematicGraph": ref(graph_path),
        "orderedIds": list(corpus), "editableIds": [i for i in corpus if i not in locks and i not in native],
        "editableIntentionalExact": draft["intentionallySourceEqualEditableIds"],
        "mandatoryRegressions": regressions, "packets": packets,
        "subtitleCues": 59, "creditEditableSpans": 201,
    })
    state["semanticBaseline"] = manifest
    state["semanticReviewReceipts"] = []
    state["coverage"]["verifiedSemanticUnits"] = 0
    state["nextPacket"] = packets[0]
    ordinary.write_atomic(ordinary.STATE, v.encode(state), state_raw)
    print(f"Frozen {len(corpus)} source/target units in {len(packets)} packets; {len(required)} regression units")


def record(review_path):
    state_raw = ordinary.STATE.read_bytes()
    state = v.load(state_raw)
    assert state["status"] == "continue" and state["phase"] == "semantic-audit"
    baseline = read_ref(state["semanticBaseline"])
    receipts = state["semanticReviewReceipts"]
    index = len(receipts)
    next_packet = baseline["packets"][index]
    assert state["nextPacket"] == next_packet
    packet = read_ref(next_packet)
    review = v.read_json(review_path)
    assert review["packetSha256"] == next_packet["sha256"]
    assert review["reviewedIds"] == packet["reviewedIds"]
    assert review["nestedReviewedIds"] == packet["nestedReviewedIds"]
    assert review["notes"].strip()
    reviewed = set(packet["reviewedIds"])
    rows = {row["id"]: row for row in packet["rows"]}
    corrections = review["findings"]
    assert isinstance(corrections, dict) and corrections.keys() <= reviewed
    for identity, finding in corrections.items():
        row = rows[identity]
        assert not row["wholeValueLock"]
        assert finding["reason"].strip() and finding["replacement"] != row["target"]
        assert finding["beforeUtf16Sha256"] == row["targetUtf16Sha256"]
    regressions = set(read_ref(baseline["mandatoryRegressions"])["ids"])
    new_receipt = {
        **review, "model": MODEL, "baseline": state["semanticBaseline"], "packet": next_packet,
        "mandatoryRegressionReviewedIds": [i for i in packet["reviewedIds"] if i in regressions],
    }
    directory = v.LOCALE / "semantic"
    directory.mkdir(exist_ok=True)
    receipts.append(emit(directory / f"review-{index+1:03d}.json", new_receipt))
    completed = sum(item["idCount"] for item in baseline["packets"][:index+1])
    state["coverage"]["verifiedSemanticUnits"] = completed
    if index + 1 == len(baseline["packets"]):
        assert completed == 23479
        state["phase"] = "semantic-corrections"
        state["nextPacket"] = {"action": "Adjudicate findings and build the reproducible correction closure"}
    else:
        state["nextPacket"] = baseline["packets"][index+1]
    ordinary.write_atomic(ordinary.STATE, v.encode(state), state_raw)
    print(f"Verified semantic packet {index+1}/{len(baseline['packets'])}; {completed}/23479 units")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--prepare", type=Path)
    modes.add_argument("--record", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    if args.prepare:
        prepare(args.prepare.resolve())
    else:
        record(args.record)
