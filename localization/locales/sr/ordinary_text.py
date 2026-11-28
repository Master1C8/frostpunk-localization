"""Verify reviewed Serbian ordinary text with the shared Frostpunk text builder."""
import argparse
import os
import tempfile
from pathlib import Path

import verify_text as v
from build_es419_draft import case_values_sha256, verify_special_decisions
from localization_review_scope import index_review_groups

STATE = v.LOCALE / "continuation.json"
PACKETS = v.LOCALE / "ordinary"
DECISIONS = v.LOCALE / "special-cases/review/ordinary-gate.json"


def pins_for(registry, glossary):
    return {
        "sourceInventorySha256": registry["sourceInventorySha256"],
        "sourceGlossaryRawSha256": glossary["sourceRawSha256"],
        "targetGlossaryLayerSha256": glossary["targetLayerSha256"],
    }


def resolve(groups, rows, index):
    _, members = v.batch_scope({"ordinaryGroups": groups}, {}, None, rows, review_group_index=index)
    return members


def ordered(ids):
    return sorted(ids, key=v.ordinal)


def select_next(pending, rows, index):
    groups = []
    members = set()
    templates = rows[v.ordinal(pending[0])]["key"].startswith("Generated/Templates/")
    limit = 120 if templates else 42
    for identity in pending:
        if identity in members:
            continue
        key = rows[v.ordinal(identity)]["key"]
        if "/Entries/" in key:
            base, suffix = key.split("/Entries/", 1)
            group = base + "/Entries/" + suffix.split("/")[0]
        elif key.startswith("Generated/DilemmasConfig/Categories/"):
            group = "Generated/DilemmasConfig/Categories"
        elif key.startswith("Generated/Templates/"):
            if not templates:
                break
            parts = key.split("/")
            # Start with an entity or site family and descend only where the
            # full stored subtree is large. Leaves with duplicate keys stay together.
            depth = min(len(parts), 5)
            group = "/".join(parts[:depth])
            while len(index[group]) > limit and depth < len(parts):
                depth += 1
                group = "/".join(parts[:depth])
        else:
            if templates:
                break
            group = "/".join(key.split("/")[:2] if not key.startswith("Blueprints/") else ["Blueprints"])
        if any(group.startswith(previous + "/") or previous.startswith(group + "/") for previous in groups):
            break
        added = resolve([group], rows, index)
        if groups and len(added | members) > limit:
            break
        groups.append(group)
        members.update(added)
    return {
        "ordinaryGroups": groups,
        "sourceIds": ordered(members),
        "uncoveredIds": ordered(members & set(pending)),
    }


def write_atomic(path, payload, expected):
    assert path.read_bytes() == expected
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(payload)
        os.fchmod(temporary.fileno(), path.stat().st_mode & 0o777)
        temporary.flush()
        os.fsync(temporary.fileno())
    os.replace(temporary.name, path)


def apply(args):
    state_raw = STATE.read_bytes()
    state = v.load(state_raw)
    assert state["status"] == "continue" and state["phase"] == "translate-edit/ordinary"
    old_info = state["currentVerification"]
    old_path = v.LOCALE / old_info["path"]
    v.verify(old_path, old_info["sha256"])
    old = v.read_json(old_path)
    assert old["specialCasePendingIds"] == []
    source_info = state["specialSceneVerification"]
    source_path = v.LOCALE / source_info["path"]
    v.verify(source_path, source_info["sha256"])
    special = v.read_json(source_path)
    assert not special["specialCasePendingIds"]
    saved = state["nextPacket"]
    identity = saved["uncoveredIds"][0]
    assert identity == old["pendingVisibleLangIds"][0]
    packet_path = PACKETS / f"packet-{v.ordinal(identity):05d}.json"
    registry_path = v.SOURCE / "special-scenes.json"
    assembly = {}

    def load_ordinary(registry, rows, inventory, glossary, gloss_evidence, target, authored, spans, locks):
        cases = {case["id"]: case for case in registry["cases"]}
        fingerprints = pins_for(registry, gloss_evidence)
        registry_hash = v.file_sha(registry_path)
        index = index_review_groups(rows)
        assert special["inputPins"] == state["pinnedSource"]
        assert {i for case in cases.values() for i in case["sourceIds"]} <= authored.keys()
        assert ordered(resolve(saved["ordinaryGroups"], rows, index)) == saved["sourceIds"]
        assert ordered(set(saved["sourceIds"]) & set(old["pendingVisibleLangIds"])) == saved["uncoveredIds"]
        if args.prepare:
            reviewed = v.read_json(args.prepare)
            assert reviewed.keys() == cases.keys()
            for case in reviewed.values():
                assert all(case[k] for k in ("decision", "positiveCheck", "negativeCheck", "pending"))
            document = {
                "locale": "sr", "status": "passed for ordinary translation",
                "registrySha256": registry_hash, **fingerprints, "verification": source_info,
                "cases": {
                    i: {**reviewed[i], "targetValuesSha256": case_values_sha256(case, target)}
                    for i, case in cases.items()
                },
            }
            DECISIONS.parent.mkdir(exist_ok=True)
            with DECISIONS.open("xb") as handle:
                handle.write(v.encode(document))
        binding = {"path": str(DECISIONS.relative_to(v.ROOT)), "sha256": v.file_sha(DECISIONS)}
        verify_special_decisions(
            {"siteLocale": "sr", "pretranslation": {"specialSceneDecisions": binding}},
            cases, target, authored, fingerprints, registry_hash, v.LOCALE,
        )
        decisions = v.read_json(DECISIONS)
        assert decisions["verification"] == source_info
        assembly.update(rows=rows, index=index, binding=binding)
        if args.prepare:
            return {}, {}, {}
        packets = sorted(PACKETS.glob("packet-*.json"))
        assert packet_path in packets
        previous = set(authored) | set(locks)
        all_values = {}
        unchanged = {}
        receipts = []
        for path in packets:
            raw = path.read_bytes()
            packet = v.load(raw)
            assert (packet["locale"], packet["sourceLocale"]) == ("sr", "en")
            assert all(packet[k] == value for k, value in fingerprints.items())
            ids = packet["glossaryIds"]
            assert len(ids) == len(set(ids)) and set(ids) <= glossary.keys()
            assert packet["editorialReview"].strip()
            scope = resolve(packet["ordinaryGroups"], rows, index)
            values = packet["translations"]
            expected = scope - previous
            assert values and values.keys() == expected, path
            assert path.stem == f"packet-{v.ordinal(ordered(expected)[0]):05d}"
            if path == packet_path:
                assert packet["ordinaryGroups"] == saved["ordinaryGroups"]
                assert ordered(expected) == saved["uncoveredIds"]
            exact = packet.get("intentionalUnchanged", {})
            assert exact.keys() <= values.keys()
            all_values.update(values)
            unchanged.update(exact)
            previous.update(values)
            evidence = {"path": str(path.relative_to(v.LOCALE)), "sha256": v.sha(raw)}
            receipts.append({**evidence, "groups": packet["ordinaryGroups"], "sourceIds": ordered(scope),
                             "newEditableIds": ordered(values)})
        assert [r["path"] for r in receipts] == [
            *[r["path"] for r in old.get("ordinaryPacketReceipts", [])],
            str(packet_path.relative_to(v.LOCALE)),
        ]
        assert receipts[:-1] == old.get("ordinaryPacketReceipts", [])
        return all_values, unchanged, {"ordinaryPacketReceipts": receipts, "specialDecisions": binding}

    v.OUTPUT = args.output.resolve()
    v.OUTPUT.mkdir(parents=True, exist_ok=True)
    v.main(load_ordinary)
    if args.prepare:
        state["specialDecisions"] = assembly["binding"]
        state["ordinaryVerifier"] = {
            "path": "ordinary_text.py", "sha256": v.file_sha(Path(__file__)),
        }
        state["verifier"]["sha256"] = v.file_sha(v.LOCALE / state["verifier"]["path"])
        write_atomic(STATE, v.encode(state), state_raw)
        return
    report_path, = v.OUTPUT.glob("text-verification-*.json")
    report = v.read_json(report_path)
    report_sha = v.file_sha(report_path)
    assert report_path.stem.endswith(report_sha[:16])
    pending = report["pendingVisibleLangIds"]
    assert set(pending) == set(old["pendingVisibleLangIds"]) - set(saved["uncoveredIds"])
    assert all(report["authoredFileSha256"][p] == digest for p, digest in old["authoredFileSha256"].items())
    assert report["inputPins"] == old["inputPins"] and report["glossary"] == old["glossary"]
    info = {"path": os.path.relpath(report_path, v.LOCALE), "sha256": report_sha}
    state["authoredInputs"] = report["authoredFileSha256"] | {
        r["path"]: r["sha256"] for r in report["ordinaryPacketReceipts"]
    }
    state["authoredInputs"][str(DECISIONS.relative_to(v.LOCALE))] = assembly["binding"]["sha256"]
    state["previousVerification"] = old_info
    state["currentVerification"] = info
    state["lastPacket"] = report["ordinaryPacketReceipts"][-1]
    state["coverage"].update(verifiedEditableLang=22671 - len(pending), pendingEditableLang=len(pending))
    if pending:
        state["nextPacket"] = select_next(pending, assembly["rows"], assembly["index"])
        assert state["nextPacket"]["uncoveredIds"][0] == pending[0]
    else:
        state["phase"] = "semantic-audit"
        state["nextPacket"] = {"action": "Start full coordinator semantic audit", "draftVerification": info}
    write_atomic(STATE, v.encode(state), state_raw)
    print(state["nextPacket"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prepare", type=Path, help="Reviewed special-scene decision text")
    apply(parser.parse_args())
