"""App-bundle entry point for Frostpunk's checked GOG installer."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import sys

from ru_vn_installer import apply, sha, state


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("game", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    game = args.game.resolve(strict=True)
    if not game.is_dir() or game.suffix.lower() != ".app":
        raise ValueError("Choose the Frostpunk application.")
    manifest_path = args.package / "manifest.json"
    if sha(manifest_path) != args.manifest_sha256:
        raise ValueError("The localization manifest differs from the bundled release.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (manifest["game"], manifest["platform"], manifest["contentVersion"],
            manifest["builtInSlotsReplaced"]) != ("Frostpunk", "GOG macOS x86_64", "1.6.1", 0):
        raise ValueError("This package does not match Frostpunk GOG for macOS.")
    descriptor = os.open(game, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = {"status": state(game, manifest)} if args.check else apply(game, args.package, manifest)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        os.close(descriptor)


if __name__ == "__main__":
    try:
        main()
    except BlockingIOError:
        sys.exit("Another Frostpunk installer is working on this application.")
    except Exception as error:
        sys.exit(str(error))
