"""Verify a Swahili packet's exact coverage delta and advance the locale handoff."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

locale = Path(__file__).resolve().parent
root = locale.parents[2]
continuation = locale / "continuation.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return os.path.relpath(path, locale)


def resolve(path):
    return (locale / path).resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch")
    parser.add_argument("receipt")
    parser.add_argument("next_prefix", help="English key prefix for the next complete packet")
    parser.add_argument("--case", default="FP-DYNAMIC")
    parser.add_argument("--ordinary", action="store_true",
                        help="Select the next ordinary packet after all special cases are covered")
    args = parser.parse_args()

    saved = read(continuation) if continuation.exists() else None
    previous_pin = saved["verification"] if saved else {
        "path": "../../../dist/partial-text-recheck-20261125/sw-current-pins/text-validation.json",
        "sha256": "8347dcd5587442716ccc8c26c1f4ba926c1b1d1a10d1f08f6768f6a611d959cf",
    }
    previous_path = resolve(previous_pin["path"])
    assert sha(previous_path) == previous_pin["sha256"], "previous proof hash"
    prior = read(previous_path)
    current_path = resolve(args.receipt)
    current = read(current_path)
    batch_path = resolve(args.batch)
    batch = read(batch_path)
    claimed = set(batch["translations"])
    assert claimed and (saved is None or claimed == set(saved["nextPacket"]["stableIds"]))

    old_missing = set(prior["untranslatedEditableLangIds"])
    missing = set(current["untranslatedEditableLangIds"])
    assert old_missing - missing == claimed and missing < old_missing
    assert set(current["authoredLangIds"]) - set(prior["authoredLangIds"]) == claimed
    for key in ("protectedLangIds", "nativeDisplayIds", "sourceLangDispositions", "subtitleCues", "creditsHeadings"):
        assert current[key] == prior[key], key
    old_files = prior["authoredFilesSha256"]
    authored_files = current["authoredFilesSha256"]
    assert all(authored_files[key] == value for key, value in old_files.items())
    new_files = authored_files.keys() - old_files.keys()
    assert len(new_files) == 1
    assert authored_files[next(iter(new_files))] == sha(batch_path)

    bindings_path = locale / "input-bindings.json"
    bindings = read(bindings_path)
    scenes_path = root / "localization/source/special-scenes.json"
    cases = {case["id"]: case for case in read(scenes_path)["cases"]}
    if args.ordinary:
        special_ids = {identity for case in cases.values() for identity in case["sourceIds"]}
        assert not (missing & special_ids), "special cases still have pending IDs"
        eligible = missing
    else:
        eligible = missing & set(cases[args.case]["sourceIds"])
    inventory = root / "localization/source/english-occurrences.jsonl"
    ordinary_complete = args.ordinary and not missing
    assert bool(args.next_prefix) != ordinary_complete, (
        "use an empty next prefix only at the end of ordinary authoring"
    )
    with inventory.open(encoding="utf-8") as source:
        rows = list(map(json.loads, source))
    eligible_rows = [row for row in rows if row["id"] in eligible]
    if ordinary_complete:
        first_parent = rows[0]["key"].split("/", 1)[0]
        next_prefix = first_parent + "/"
        next_ids = [
            row["id"] for row in rows
            if row["key"] == first_parent or row["key"].startswith(next_prefix)
        ]
        assert rows[0]["id"] in next_ids
    else:
        next_prefix = args.next_prefix
        next_ids = [row["id"] for row in eligible_rows if row["key"].startswith(next_prefix)]
    if args.ordinary and not ordinary_complete:
        assert eligible_rows and eligible_rows[0]["key"].startswith(args.next_prefix), (
            "next ordinary packet must start at the first remaining occurrence"
        )
    assert next_ids, "next packet must cover eligible IDs"
    next_packet = {"keyPrefix": next_prefix, "stableIds": next_ids}
    if not args.ordinary:
        next_packet["specialCase"] = args.case

    phase = "special-scenes"
    if args.ordinary:
        phase = "semantic-audit" if ordinary_complete else "ordinary-text"
    result = {
        "status": "continue",
        "locale": "sw",
        "phase": phase,
        "model": {"provider": "openai", "name": "gpt-6.2-sol", "reasoning": "medium"},
        "sourceBindings": {
            "path": relative(bindings_path),
            "sha256": sha(bindings_path),
            "sourceInventorySha256": bindings["files"]["localization/source/english-occurrences.jsonl"],
            "specialScenesSha256": bindings["files"]["localization/source/special-scenes.json"],
            "targetGlossaryLayerSha256": bindings["glossaryLayerSha256"],
        },
        "lastPacket": {
            "path": relative(batch_path),
            "sha256": sha(batch_path),
            "stableIds": list(batch["translations"]),
        },
        "verification": {
            "path": relative(current_path),
            "sha256": sha(current_path),
            "authoredInputsPointer": "/authoredFilesSha256",
            "authoredCoveragePointer": "/authoredLangIds",
            "pendingEditableCoveragePointer": "/untranslatedEditableLangIds",
            "lockedCoveragePointer": "/protectedLangIds",
            "nativeCoveragePointer": "/nativeDisplayIds",
        },
        "coverage": {
            "lang": current["sourceLangDispositions"],
            "editableAuthored": current["explicitLangDispositions"] - len(
                set(current["authoredLangIds"]) & set(current["protectedLangIds"])
            ),
            "editablePending": len(missing),
            "nativeAuthored": current["nativeDisplayUnitsAuthored"],
        },
        "nextPacket": next_packet,
        "acceptance": {
            "coordinatorSemanticAudit": "pending", "independentEditorialReview": "pending",
            "runtime": "not run", "rendering": "not run", "package": "not built",
        },
    }
    if saved and "semanticAuditFollowUps" in saved:
        result["semanticAuditFollowUps"] = saved["semanticAuditFollowUps"]
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=locale, prefix=".continuation-", delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
        json.dump(result, temporary, ensure_ascii=False, indent=2)
        temporary.write("\n")
        temporary.flush()
        os.fsync(temporary.fileno())
    os.replace(temporary_path, continuation)
    print(f"Verified {len(claimed)} IDs. {len(missing)} editable LANG IDs pending.")
    print(f"Next packet: {next_prefix} ({len(next_ids)} eligible IDs).")


if __name__ == "__main__":
    main()
