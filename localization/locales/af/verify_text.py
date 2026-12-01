#!/usr/bin/env python3
"""Verify Afrikaans text decisions against the pinned English and native inventories."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))

from build_ru_draft import unique_object, validate_authored_value
from frostpunk_assets import parse_lang
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import TRACKS, apply_authored_cues
from validate_source import validate_target

LOCALE = "af"
LANG_PREFIX = "english.lang:"
NATIVE_LEDGER = "localization/source/review/native-source-dispositions-20261101/role-ledger.json"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def pinned_bytes(path, digest):
    data = path.read_bytes()
    if sha256(data) != digest:
        raise ValueError(f"Input hash differs: {path}")
    return data


def load_source(checkpoint):
    pin = checkpoint["sharedSource"]
    recovery = ROOT / pin["recoveryRoot"]
    raw = pinned_bytes(
        recovery / "localization/assets/localizations/english.lang", pin["englishLangSha256"]
    )
    inventory = pinned_bytes(
        recovery / "localization/source/english-occurrences.jsonl", pin["inventorySha256"]
    )
    protection = json.loads(pinned_bytes(
        recovery / "localization/source/preserve-exactly.json", pin["preserveExactlySha256"]
    ))
    native_ledger = json.loads(pinned_bytes(ROOT / NATIVE_LEDGER, pin["nativeRoleLedgerSha256"]))
    scenes = json.loads(pinned_bytes(
        ROOT / "localization/source/special-scenes.json", pin["specialScenesSha256"]
    ))

    parsed = parse_lang(raw)
    rows = [json.loads(line) for line in inventory.splitlines()]
    expected_count = checkpoint["sourceDenominator"]["orderedLangRecords"]
    if len(parsed) != len(rows) or len(rows) != expected_count:
        raise ValueError("Unexpected LANG inventory length")
    ids = [f"{LANG_PREFIX}{index}" for index in range(expected_count)]
    for identity, row, original in zip(ids, rows, parsed):
        if row["id"] != identity or any(
            row[field] != original[field] for field in ("ordinal", "key", "value")
        ):
            raise ValueError(f"LANG inventory differs at {identity}")

    locks = {row["id"]: row["value"] for row in protection["wholeValueLocks"]}
    if len(locks) != len(protection["wholeValueLocks"]) or locks != {
        row["id"]: row["value"] for row in rows if row["role"] == "preserve-exactly"
    }:
        raise ValueError("Exact-value locks differ from the source inventory")
    native = {row["id"]: row["value"] for row in native_ledger["rows"]
              if row["id"] in pin["verifiedNativeDisplayIds"]}
    if list(native) != pin["verifiedNativeDisplayIds"] or (
        len(native) != checkpoint["sourceDenominator"]["confirmedNativeDisplayUnits"]
    ):
        raise ValueError("Native display identities differ")
    scope = {}
    valid_ids = set(ids)
    for case in scenes["cases"]:
        case_id = case["id"]
        members = case["sourceIds"]
        if case_id in scope or len(set(members)) != len(members) or set(members) - valid_ids:
            raise ValueError(f"Invalid special-scene scope: {case_id}")
        scope[case_id] = members
    return parsed, ids, locks, native, scope


def verify_packets(source, ids, locks, native, packet_paths, credits_path=None, subtitle_path=None):
    originals = {identity: row["value"] for identity, row in zip(ids, source)}
    originals.update(native)
    targets = {}
    packet_hashes = {}
    for path in packet_paths:
        data = path.read_bytes()
        authored = json.loads(data, object_pairs_hook=unique_object)
        if not isinstance(authored, dict):
            raise ValueError(f"Expected an ID-to-decision object in {path}")
        for identity, decision in authored.items():
            if identity not in originals or identity in targets:
                raise ValueError(f"Unknown or duplicate text decision: {identity}")
            if identity in locks:
                raise ValueError(f"Whole-value lock is supplied by the source: {identity}")
            if not isinstance(decision, dict) or set(decision) - {"value", "intentionalUnchanged"}:
                raise ValueError(f"Invalid target decision: {identity}")
            value = decision.get("value")
            original = originals[identity]
            reason = decision.get("intentionalUnchanged")
            validate_authored_value(identity, value, original, {identity: reason}, set())
            if value == original and (not isinstance(reason, str) or not reason.strip()):
                raise ValueError(f"Missing unchanged-text rationale: {identity}")
            if value != original and "intentionalUnchanged" in decision:
                raise ValueError(f"Stale unchanged-text rationale: {identity}")
            value_end = value[len(value.rstrip()):]
            original_end = original[len(original.rstrip()):]
            if Counter(re.findall(r"\r\n|[\r\n]", value)) != Counter(
                re.findall(r"\r\n|[\r\n]", original)
            ) or value_end != original_end:
                raise ValueError(f"Line breaks or trailing whitespace changed: {identity}")
            if "\0" in value:
                raise ValueError(f"NUL in text decision: {identity}")
            value.encode("utf-16le")
            if identity in native and Counter(re.findall(r"\d+", value)) != Counter(
                re.findall(r"\d+", original)
            ):
                raise ValueError(f"Native numeric literal changed: {identity}")
            targets[identity] = value
        packet_hashes[str(path)] = sha256(data)
    if credits_path is not None:
        preservation = json.loads((ROOT / "localization/source/preservation-validation.json").read_bytes())
        contract = json.loads(pinned_bytes(DEFAULT_CONTRACT, preservation["inputs"]["creditsContractSha256"]))
        identity = contract["sourceId"]
        if identity in targets or identity in locks or identity not in originals:
            raise ValueError(f"Conflicting credits source identity: {identity}")
        data = credits_path.read_bytes()
        headings = json.loads(data, object_pairs_hook=unique_object)
        spans = contract["editableSpans"]
        if not isinstance(headings, dict) or headings.keys() != {span["source"] for span in spans}:
            raise ValueError("Credits headings must cover exactly the reviewed source wording")
        targets[identity] = apply_authored_headings(
            originals[identity], {span["id"]: headings[span["source"]] for span in spans}, contract
        )
        packet_hashes[str(credits_path)] = sha256(data)
    if subtitle_path is not None:
        data = subtitle_path.read_bytes()
        tracks = json.loads(data, object_pairs_hook=unique_object)
        subtitle_ids = {f"{LANG_PREFIX}{ordinal}" for ordinal in TRACKS}
        if not isinstance(tracks, dict) or tracks.keys() != subtitle_ids:
            raise ValueError("Subtitle packet must cover all four source tracks")
        for identity, wording in tracks.items():
            if identity in targets or identity in locks or identity not in originals:
                raise ValueError(f"Conflicting subtitle source identity: {identity}")
            if not isinstance(wording, dict):
                raise ValueError(f"Expected cue-to-wording object: {identity}")
            targets[identity] = apply_authored_cues(originals[identity], wording)
        packet_hashes[str(subtitle_path)] = sha256(data)
    # Use source order and original key bytes. The temporary source fallback
    # lets the same preservation checks run before all packets are authored.
    ordered_target = [
        {**row, "value": targets.get(identity, row["value"])} for identity, row in zip(ids, source)
    ]
    validate_target(source, ordered_target)
    return targets, packet_hashes


def verify(checkpoint, packs, require_complete, credits_path=None, subtitle_path=None, *, require_special=False):
    source, ids, locks, native, scope = load_source(checkpoint)
    targets, hashes = verify_packets(source, ids, locks, native, packs, credits_path, subtitle_path)
    covered = set(locks) | set(targets)
    missing = (set(ids) | set(native)) - covered
    if require_complete and missing:
        raise ValueError(f"Missing {len(missing)} text decisions")
    special = set().union(*scope.values())
    missing_special = special - covered
    if require_special and missing_special:
        first = next(identity for identity in ids if identity in missing_special)
        raise ValueError(f"Missing {len(missing_special)} special-scene text decisions, including {first}")
    decisions = {**locks, **targets}
    ordered_decisions = [[key, decisions[key]] for key in [*ids, *native] if key in covered]
    decision_bytes = json.dumps(ordered_decisions, ensure_ascii=True, separators=(",", ":")).encode()
    return {
        "locale": LOCALE,
        "orderedLangRecords": len(ids),
        "nativeDisplayUnits": len(native),
        "exactSourceLocks": len(locks),
        "orderedLockIdsSha256": sha256("".join(f"{key}\n" for key in ids if key in locks).encode()),
        "orderedDecisionValuesSha256": sha256(decision_bytes),
        "authoredLangDecisions": sum(identity in targets for identity in ids),
        "authoredNativeDecisions": sum(identity in targets for identity in native),
        "pendingTextDecisions": len(missing),
        "specialSceneUnion": len(special),
        "specialSceneLockedRecords": len(special & set(locks)),
        "specialScenes": {case: {"sourceRecords": len(members),
                                 "exactSourceLocks": len(set(members) & locks.keys()),
                                 "authoredDecisions": len(set(members) & targets.keys())}
                          for case, members in scope.items()},
        "packetSha256": hashes,
        "editorialAcceptance": "not evaluated by this verifier",
        "runtime": "not run",
        "visual": "not run",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", action="append", type=Path, default=[])
    parser.add_argument("--credits-headings", type=Path)
    parser.add_argument("--subtitle-cues", type=Path)
    parser.add_argument("--require-special", action="store_true")
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    checkpoint = json.loads((ROOT / "localization/CHECKPOINT.json").read_bytes())["locales"][LOCALE]
    report = verify(checkpoint, args.packet, args.require_complete, args.credits_headings,
                    args.subtitle_cues, require_special=args.require_special)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
