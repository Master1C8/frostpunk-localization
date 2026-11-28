#!/usr/bin/env python3
"""Build the Frostpunk native installers from reviewed, pinned local inputs."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOCALES = set("ru es-419 zh-TW th vi id uk ar cs hu nl fa ro hi fil el bg sr sw he".split())
MAX_BYTES = 200_000_000
ARCHITECTURES = ("arm64", "x86_64")


def sha(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def require(predicate, message):
    if not predicate:
        raise ValueError(message)


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def relative_path(name, windows=False):
    parts = PurePosixPath(name).parts
    require(parts and "/".join(parts) == name and all(x not in {"/", ".."} for x in parts)
            and "\\" not in name and ":" not in name, f"Unsafe path: {name}")
    if windows:
        for part in parts:
            require(re.fullmatch(r"[A-Za-z0-9._ -]+", part) and not part.endswith((".", " "))
                    and not re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", part, re.I),
                    f"Unsafe Windows path: {name}")
    return Path(*parts)


def package_file(package, name, pinned, windows=False):
    relative = relative_path(name, windows)
    path = package / relative
    require(path.resolve() == path and path.is_file() and digest(pinned) and sha(path) == pinned,
            f"Missing or changed release file: {name}")
    return path


def release_files(package, pin, platform):
    manifest_file = package_file(package, "manifest.json", pin)
    model = json.loads(manifest_file.read_bytes())
    require(model.get("schemaVersion") == 1 and model.get("game") == "Frostpunk"
            and model.get("builtInSlotsReplaced") == 0, "Unsupported Frostpunk manifest.")
    if platform == "macos":
        require((model.get("platform"), model.get("contentVersion")) == ("GOG macOS x86_64", "1.6.1"),
                "The macOS package must be for GOG 1.6.1.")
        pins = model["payloadHashes"]
        filenames = set(pins)
        registry_path = "payload/locales.json"
        registry = json.loads(package_file(package, registry_path, pins[registry_path]).read_bytes())["languages"]
        languages = {item["isoCode"] for item in registry.values()}
        require(len(registry) == len(LOCALES) and languages == LOCALES,
                f"The macOS package must contain exactly 20 locales. Missing: {sorted(LOCALES - languages)}")
        require(model["files"]["Contents/Resources/VNLocalizations/locales.json"]["target"] == pins[registry_path],
                "The installed language registry must match the reviewed package.")
        for name, rule in model["files"].items():
            require(relative_path(name).parts[0] == "Contents"
                    and digest(rule["target"]) and (rule["source"] is None or digest(rule["source"])),
                    f"Invalid macOS file rule: {name}")
            if "copySource" in rule:
                require(relative_path(rule["copySource"]).parts[0] == "Contents", f"Unsafe source: {name}")
                if "append" in rule:
                    require(rule["append"] in pins, f"Unpinned delta: {name}")
                if "appendPickerFont" in rule:
                    require(rule["appendPickerFont"]["supplement"] in pins, f"Unpinned picker payload: {name}")
            else:
                require(rule["payload"] in pins, f"Unpinned payload: {name}")
    else:
        require(model.get("platform") == "GOG Windows x64"
                and isinstance(model.get("gogProductId"), str) and model["gogProductId"].isdigit()
                and isinstance(model.get("contentVersion"), str) and model["contentVersion"]
                and digest(model.get("executableSha256")), "The Windows package must pin the GOG x64 build.")
        require(len(model["locales"]) == len(LOCALES) and set(model["locales"]) == LOCALES,
                "The Windows package must contain the complete 20-language release.")
        files = model["files"]
        require(isinstance(files, list) and files, "The Windows package has no installation rules.")
        pins = {}
        seen = set()
        for rule in files:
            name = relative_path(rule["path"], windows=True).as_posix().casefold()
            source = rule["sourceSha256"]
            target = rule["targetSha256"]
            payload = rule["payloadSha256"]
            append = rule.get("append", False)
            require(name not in seen and name != "frostpunk.exe" and digest(target)
                    and (source is None or digest(source)) and source != target
                    and digest(payload) and isinstance(append, bool)
                    and (digest(source) if append else target == payload),
                    f"Invalid Windows file rule: {name}")
            seen.add(name)
            payload_name = rule["payload"]
            require(payload_name.startswith("payload/") and pins.setdefault(payload_name, payload) == payload,
                    f"Invalid or conflicting Windows payload: {payload_name}")
        require(not any(other.startswith(name + "/") for name in seen for other in seen),
                "Windows package includes conflicting file and directory rules.")
        filenames = set(pins)
    require(all(name.startswith("payload/") for name in filenames), "Payload files must be under payload/.")
    result = {"manifest.json": manifest_file}
    for name in sorted(filenames):
        result[name] = package_file(package, name, pins[name], platform == "windows")
    return result


def run(*command):
    subprocess.run(command, check=True, cwd=ROOT)


def build_mac(output, pin, interpreters, work):
    app = output / "Frostpunk Localization Installer.app"
    contents = app / "Contents"
    binary = contents / "MacOS/FrostpunkInstaller"
    binary.parent.mkdir(parents=True)
    resources = contents / "Resources"
    resources.mkdir()
    sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True).strip()
    slices = []
    for arch in ARCHITECTURES:
        slice_path = work / ("installer-" + arch)
        run("swiftc", "-O", "-parse-as-library", "-target", f"{arch}-apple-macos13.0", "-sdk", sdk,
            str(HERE / "macos/InstallerApp.swift"), "-o", str(slice_path))
        slices.append(str(slice_path))
    run("lipo", "-create", *slices, "-output", str(binary))
    plist = {
        "CFBundleIdentifier": "org.vnrevival.frostpunk.installer",
        "CFBundleExecutable": binary.name,
        "CFBundleName": "Frostpunk Localization Installer",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0",
        "CFBundleVersion": "1",
        "LSMinimumSystemVersion": "13.0",
        "VNManifestSHA256": pin or "",
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(plist))
    if pin:
        for arch, interpreter in zip(ARCHITECTURES, interpreters):
            target = resources / "Workers" / arch
            temporary = work / arch
            run("/usr/bin/arch", "-" + arch, interpreter, "-m", "PyInstaller",
                "--onefile", "--clean", "--name", "FrostpunkInstallWorker", "--target-arch", arch,
                "--paths", str(ROOT / "tools"), "--workpath", str(temporary / "work"),
                "--specpath", str(temporary), "--distpath", str(target), str(HERE / "macos/worker.py"))
    return app, resources


def build_windows(output, pin):
    exe = output / "Frostpunk Localization Installer.exe"
    run("x86_64-w64-mingw32-gcc", "-municode", "-mwindows", "-Wall", "-Wextra", "-Werror", "-O2", "-s",
        str(HERE / "windows/Installer.c"), "-o", str(exe), "-lcomctl32", "-lshell32", "-lole32", "-lgdi32")
    source = (HERE / "windows/install.ps1").read_text(encoding="utf-8")
    if pin:
        source = source.replace("@MANIFEST_SHA256@", pin)
    (output / "install.ps1").write_text(source, encoding="utf-8")
    return exe, output


def build(args):
    output = args.output.resolve()
    require(not output.exists(), f"Output already exists: {output}")
    require(bool(args.package) == bool(args.manifest_sha256), "Provide both --package and --manifest-sha256.")
    require(not args.package or args.platform != "both", "Build release packages one platform at a time.")
    if args.package and args.platform == "macos":
        require(args.python_arm64 and args.python_x86_64, "Provide both macOS PyInstaller interpreter paths.")
    inputs = release_files(args.package.resolve(), args.manifest_sha256, args.platform) if args.package else {}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".frostpunk-installer-", dir=output.parent) as folder:
        folder = Path(folder)
        result = folder / "result"
        result.mkdir()
        platforms = ("macos", "windows") if args.platform == "both" else (args.platform,)
        for platform in platforms:
            artifact = result / platform
            artifact.mkdir()
            if platform == "macos":
                app, resources = build_mac(artifact, args.manifest_sha256,
                                           (args.python_arm64, args.python_x86_64), folder)
            else:
                _, resources = build_windows(artifact, args.manifest_sha256)
            for name, source in inputs.items():
                target = resources / "Localization" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            if inputs:
                release_files(resources / "Localization", args.manifest_sha256, platform)
            archive = result / f"frostpunk-installer-{platform}-{'release' if inputs else 'development'}.zip"
            if platform == "macos":
                run("codesign", "--force", "--sign", "-", str(app))
                run("codesign", "--verify", "--strict", str(app))
                run("ditto", "-c", "-k", "--keepParent", str(app), str(archive))
            else:
                with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
                    for file in sorted(artifact.rglob("*")):
                        if file.is_file():
                            zipped.write(file, file.relative_to(artifact))
            require(archive.stat().st_size <= MAX_BYTES, f"{archive.name} exceeds 200 MB.")
            print(f"{archive.name}  {archive.stat().st_size} bytes  sha256 {sha(archive)}", flush=True)
        result.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("macos", "windows", "both"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--package", type=Path, help="Directory of a reviewed platform package")
    parser.add_argument("--manifest-sha256", help="SHA-256 from the approved release handoff")
    parser.add_argument("--python-arm64", help="Path to arm64 Python with PyInstaller")
    parser.add_argument("--python-x86-64", dest="python_x86_64", help="Path to x86_64 Python with PyInstaller")
    args = parser.parse_args()
    try:
        build(args)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
