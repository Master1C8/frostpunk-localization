#!/usr/bin/env python3
"""Add the accepted Afrikaans pack to the pinned Frostpunk VN20 releases."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "localization/locales/af"), str(ROOT / "tools")]
from build_windows_locale_catalog import COMMON_SOURCE_BYTES, decoded_data, locale_header, read_index
from build_windows_locale_probe import LANGUAGE_LABEL_PREFIX, WINDOWS_BASE, english, rebind
from frostpunk_archive_overlay import append_overrides, engine_gzip, records_from_bytes
from frostpunk_assets import RECORD, build_lang, parse_lang, read_payload
from frostpunk_custom_locales import add_autonyms, check_locale
from frostpunk_language_pack import add_pack_to_localizations, build_pack, filename_hash, parse_pack
from replay_review import CHECKPOINT, decode, encode, packet_paths
from ru_vn_installer import sha as file_sha, state, verify_signature
from verify_final_text import verify_final
from verify_text import NATIVE_LEDGER, load_source, pinned_bytes, sha256, verify_packets

LOCALE = {
    "name": "AfrikaansVN", "runtimeName": "AfrikaansVN", "nativeName": "Afrikaans (VN)",
    "isoCode": "af", "filename": "afrikaans-vn.lngp",
    "referenceLanguage": "English", "fontReferenceLanguage": "English",
    "guidHex": "b958fe824900ae5fa9bc7ec544283811",
}
PROJECT = filename_hash("project.configbin")
BASE_MANIFEST = ROOT / "archival-deliveries-20261130.json"


def archive_files(root):
    return {f"localizations.{ext}": (root / f"localizations.{ext}").read_bytes()
            for ext in ("dat", "idx", "str")}


def pack_map(archive):
    with io.BytesIO(archive["localizations.dat"]) as stream:
        return {row["name"]: read_payload(stream, row) for row in records_from_bytes(archive, "localizations")
                if row["name"].endswith(".lngp")}


def localized_archive(before, translated):
    baseline = pack_map(before)
    assert len(baseline) == 20
    fallback = add_autonyms(english(before), [LOCALE])
    pack = build_pack(translated, guid=check_locale(LOCALE), name=LOCALE["name"], native_name=LOCALE["nativeName"])
    after = add_pack_to_localizations(
        append_overrides(before, "localizations", {"english.lang": fallback}), pack, LOCALE["filename"]
    )
    assert after["localizations.dat"].startswith(before["localizations.dat"])
    assert pack_map(after) == {**baseline, LOCALE["filename"]: pack}
    assert parse_pack(pack)["lang"] == translated
    return after, sha256(pack)


def extend_project(raw):
    def name_at(pos):
        assert raw[pos] == 1
        end = raw.index(0, pos + 1)
        return raw[pos + 1:end].decode("ascii"), end + 1

    count, = struct.unpack_from("<I", raw, 35)
    assert count == 32
    pos = 39
    previous_names = []
    for _ in range(count):
        name, pos = name_at(pos)
        previous_names.append(name)
    assert len(set(previous_names)) == count and LOCALE["name"] not in previous_names
    name_end = pos
    font_count, = struct.unpack_from("<I", raw, name_end + 13)
    pos = first_font = name_end + 17
    inherited = []
    addition = b"\1" + LOCALE["name"].encode("ascii") + b"\0"
    for _ in range(font_count):
        lang, end = name_at(pos)
        _, pos = name_at(end)
        _, pos = name_at(pos)
        pos += 32
        if lang == LOCALE["fontReferenceLanguage"]:
            inherited.append(addition + raw[end:pos])
    assert inherited and pos < len(raw)
    return (raw[:35] + struct.pack("<I", count + 1) + raw[39:name_end] + addition
            + raw[name_end:name_end + 13] + struct.pack("<I", font_count + len(inherited))
            + raw[first_font:pos] + b"".join(inherited) + raw[pos:])


def common_overlay(index, tail, stock_size):
    records = read_index(index)
    entry = records[PROJECT]
    offset = entry[3] - stock_size
    assert offset >= 0 and entry[4] == 1
    project = extend_project(decoded_data(io.BytesIO(tail), (*entry[:3], offset, entry[4])))
    packed = engine_gzip(project)
    idx = bytearray(index)
    ordinal = list(records).index(PROJECT)
    struct.pack_into("<QQQ", idx, 11 + ordinal * RECORD.size + 4, len(packed), len(project), stock_size + len(tail))
    verified = read_index(idx)
    assert [r for k, r in verified.items() if k != PROJECT] == [r for k, r in records.items() if k != PROJECT]
    extended = tail + packed
    assert decoded_data(io.BytesIO(extended), (*verified[PROJECT][:3], len(tail), 1)) == project
    return bytes(idx), extended


def load_release(work, platform):
    path = work / f"base-{platform}.zip"
    pin, = [r for r in decode(BASE_MANIFEST.read_bytes())["inputs"] if r["id"].startswith(platform)]
    assert path.stat().st_size == pin["bytes"] and file_sha(path) == pin["archiveSha256"]
    with ZipFile(path) as archive:
        assert len(set(archive.namelist())) == len(archive.namelist()) and set(archive.namelist()) == pin["files"].keys()
        files = {name: archive.read(name) for name in archive.namelist()}
    assert {name: sha256(value) for name, value in files.items()} == pin["files"]
    return files


def accepted_text():
    locale = decode(CHECKPOINT.read_bytes())["locales"]["af"]
    status = verify_final(locale)["staticVerification"]
    rows, identities, locks, native, _ = load_source(locale)
    ordinary, credits, subtitles = packet_paths(locale)
    text, _ = verify_packets(rows, identities, locks, native, [ROOT / path for path in ordinary],
                             ROOT / credits, ROOT / subtitles)
    compiled = build_lang([dict(row, value=text.get(identity, row["value"])) for row, identity in zip(rows, identities)])
    return locale, status, compiled, text, native


def picker_labels(original):
    return {row["key"][len(LANGUAGE_LABEL_PREFIX):]: row["value"] for row in parse_lang(original)
            if row["key"].startswith(LANGUAGE_LABEL_PREFIX)}


def all_labels(descriptors, fallback):
    return [dict(name=name, guidHex=rule["guidHex"], nativeName=fallback[name])
            for name, rule in descriptors.items()]


def macos(work, stock_app, files, compiled, locale, authored, native):
    app = work / "Frostpunk.app"
    resources = app / "Contents/Resources"
    stock = stock_app / "Contents/Resources"
    manifest = decode(files["manifest.json"])
    assert state(app, manifest) == "installed"
    descriptor_path = "payload/locales.json"
    descriptor = decode(files[descriptor_path])
    descriptors = descriptor["languages"]
    before = archive_files(resources)
    prior_labels = all_labels(descriptors, picker_labels(english(before)))
    target = add_autonyms(compiled, [*prior_labels, LOCALE])
    after, pack_hash = localized_archive(before, target)
    before_common = files["payload/common.dat.append"]
    idx, tail = common_overlay(files["payload/common.idx"], before_common,
                               (stock / "common.dat").stat().st_size)
    executable = app / "Contents/Resources/VNLocalizations/Frostpunk.original"
    original = pinned_bytes(executable, manifest["originalExecutableSha256"])
    ledger = decode(pinned_bytes(ROOT / NATIVE_LEDGER, locale["sharedSource"]["nativeRoleLedgerSha256"]))
    bindings = []
    for row in ledger["rows"]:
        if row["id"] in native:
            first, last = row["sourceSpan"]
            source = native[row["id"]].encode("utf-16le")
            value = authored[row["id"]].encode("utf-16le")
            assert original[first:last] == source and len(value) <= len(source)
            bindings.append({"address": hex(0x100000000 + first), "sourceHex": source.hex(),
                             "targetHex": value.ljust(len(source), b"\0").hex()})
    assert len(bindings) == 4
    descriptors[LOCALE["name"]] = {k: LOCALE[k] for k in ("guidHex", "isoCode", "referenceLanguage")}
    descriptors[LOCALE["name"]]["nativeText"] = bindings
    manifest["customLocales"].insert(0, {k: LOCALE[k] for k in ("filename", "guidHex", "isoCode", "runtimeName")})
    files[descriptor_path] = encode(descriptor)
    files["payload/common.idx"], files["payload/common.dat.append"] = idx, tail
    for name, data in after.items():
        if name.endswith(".dat"):
            files["payload/" + name + ".append"] = data[(stock / name).stat().st_size:]
        else:
            files["payload/" + name] = data
        (resources / name).write_bytes(data)
    (resources / "common.idx").write_bytes(idx)
    with (resources / "common.dat").open("ab") as output:
        output.write(tail[len(before_common):])
    (resources / "VNLocalizations/locales.json").write_bytes(files[descriptor_path])
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", str(app)], check=True)
    verify_signature(app)
    for name, rule in manifest["files"].items():
        payload = rule.get("payload")
        if payload in ("payload/FrostpunkVNLauncher", "payload/CodeResources"):
            files[payload] = (app / name).read_bytes()
        if payload or rule.get("append"):
            rule["target"] = file_sha(app / name)
    manifest["payloadHashes"] = {name: sha256(files[name]) for name in manifest["payloadHashes"]}
    manifest["releaseStatus"] = "release"
    files["manifest.json"] = encode(manifest)
    files["README.txt"] = files["README.txt"].replace(b"20 separate VN languages", b"21 separate VN languages")
    assert state(app, manifest) == "installed"
    return files, {"packSha256": pack_hash, "stockRows": 23475, "nativeBindings": len(bindings)}


def windows_common_digest(path, tail, expected_source):
    with path.open("rb") as stream:
        d = hashlib.sha256()
        remaining = COMMON_SOURCE_BYTES
        while remaining:
            block = stream.read(min(remaining, 1024 * 1024))
            if not block:
                raise ValueError("Windows common archive is shorter than the stock prefix")
            d.update(block)
            remaining -= len(block)
    if d.hexdigest() != expected_source:
        raise ValueError("Windows common archive stock prefix differs")
    d.update(tail)
    return d.hexdigest()


def stock_windows_english(before, descriptors):
    data = before["localizations.dat"]
    records = records_from_bytes(before, "localizations")
    vendor = [r for r in records if r["name"] != "english.lang" and not r["name"].endswith(".lngp")]
    prefix_end = min(r["offset"] for r in records if r not in vendor)
    prefix = data[:prefix_end]
    assert sha256(prefix) == WINDOWS_BASE["localizations.dat"]
    rows = parse_lang(english(before))
    count = len(descriptors)
    assert {r["key"] for r in rows[-count:]} == {LANGUAGE_LABEL_PREFIX + key for key in descriptors}
    stock = build_lang(rows[:-count])
    found = 0
    pos = 0
    for start, end in sorted((r["offset"], r["offset"] + r["compressedBytes"]) for r in vendor):
        gap = prefix[pos:start]
        if gap.startswith(b"\x1f\x8b"):
            decoder = zlib.decompressobj(31)
            found += (decoder.decompress(gap) + decoder.flush() == stock)
        pos = end
    gap = prefix[pos:]
    if gap.startswith(b"\x1f\x8b"):
        decoder = zlib.decompressobj(31)
        found += (decoder.decompress(gap) + decoder.flush() == stock)
    assert found == 1
    return stock


def windows(work, stock_app, files, mac_files, compiled):
    prefix = "Localization/"
    manifest = decode(files[prefix + "manifest.json"])
    assert len(manifest["locales"]) == 20
    stock = work / "windows-stock"
    rules = {r["path"]: r for r in manifest["files"]}
    refs = decode(mac_files["payload/locales.json"])["languages"]
    mac_archive = archive_files(stock_app / "Contents/Resources")
    mac_source = english(mac_archive)
    before = {f"localizations.{ext}": files[prefix + f"payload/localizations.{ext}"] for ext in ("dat", "idx", "str")}
    rebound, analysis = rebind(mac_source, stock_windows_english(before, refs), compiled, LOCALE)
    labels = picker_labels(english(before))
    rebound = add_autonyms(rebound, all_labels(refs, labels))
    after, pack_hash = localized_archive(before, rebound)
    for name, data in after.items():
        files[prefix + "payload/" + name] = data
    idx, tail = common_overlay(files[prefix + "payload/common.idx"], files[prefix + "payload/common.dat.append"],
                               COMMON_SOURCE_BYTES)
    files[prefix + "payload/common.idx"], files[prefix + "payload/common.dat.append"] = idx, tail
    registry = {}
    for name, pack in pack_map(after).items():
        parsed = parse_pack(pack)
        runtime = parsed["name"]
        rule = LOCALE if runtime == LOCALE["name"] else refs[runtime]
        assert rule["guidHex"] == parsed["guid"]
        registry[runtime] = dict(rule, name=runtime, nativeName=parsed["nativeName"], filename=name,
                                 fallback=labels.get(runtime, LOCALE["nativeName"]))
    header = work / "locale-registry.inc"
    header.write_text(locale_header(registry), encoding="utf-8")
    bridge = work / "dinput8.dll"
    source = ROOT / "native/locale-bridge/windows"
    subprocess.run(["x86_64-w64-mingw32-gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-shared", "-I", str(work), '-DFROSTPUNK_LOCALE_REGISTRY_HEADER="locale-registry.inc"',
                    str(source / "locale_bridge.c"), str(source / "dinput8.def"),
                    "-Wl,--no-insert-timestamp,--image-base=0x27e5f0000", "-o", str(bridge)], check=True)
    files[prefix + "payload/dinput8.dll"] = bridge.read_bytes()
    manifest["locales"].insert(0, "af")
    rule = rules["common.dat"]
    common_installed = windows_common_digest(stock / "common.dat", tail, rule["sourceSha256"])
    for row in manifest["files"]:
        payload = files[prefix + row["payload"]]
        row["payloadSha256"] = sha256(payload)
        row["targetSha256"] = common_installed if row.get("append") else sha256(payload)
    files[prefix + "manifest.json"] = encode(manifest)
    installer = (ROOT / "installer/windows/install.ps1").read_text()
    assert installer.count("@MANIFEST_SHA256@") == 1
    files["install.ps1"] = installer.replace("@MANIFEST_SHA256@", sha256(files[prefix + "manifest.json"])).encode()
    return files, {"packSha256": pack_hash, "stockRows": analysis["windowsRows"],
                   "englishFallbackRows": len(analysis["windowsOnlyRows"]) + len(analysis["changedWindowsRows"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("macos", "windows"))
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--mac-stock", required=True, type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    assert work.is_relative_to(ROOT / "dist")
    output = work / f"frostpunk-gog-{args.platform}-1.6.1-vn-21.zip"
    if output.exists():
        raise ValueError("Use a fresh release ZIP path")
    files = load_release(work, args.platform)
    locale, receipt, compiled, authored, native = accepted_text()
    if args.platform == "macos":
        files, info = macos(work, args.mac_stock, files, compiled, locale, authored, native)
    else:
        files, info = windows(work, args.mac_stock, files, load_release(work, "macos"), compiled)
    with ZipFile(output, "x", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, value in files.items():
            archive.writestr(name, value)
    with ZipFile(output) as archive:
        assert set(archive.namelist()) == files.keys() and all(archive.read(k) == v for k, v in files.items())
    assert output.stat().st_size <= 200_000_000
    data = {"archive": output.name, "sha256": file_sha(output), "bytes": output.stat().st_size,
            "locale": LOCALE, "existingPacksExact": 20,
            "reviewedTextSha256": receipt["orderedDecisionValuesSha256"], **info}
    (work / f"{args.platform}-release.json").write_bytes(encode(data))
    print(json.dumps(data), flush=True)


if __name__ == "__main__":
    main()
