#!/usr/bin/env python3
"""Replay a partial locale's text verification into a new directory under dist."""
import argparse
from contextlib import redirect_stdout
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ("fil", "el", "bg", "sr", "sw", "he")


def main():
    if not __debug__:
        raise RuntimeError("Run with validation assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("locale", choices=LOCALES)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / "dist" not in output.parents or output.exists():
        parser.error("--output must be a new directory under the project's dist directory")

    name = "validate_text.py" if args.locale == "bg" else "verify_text.py"
    script = ROOT / "localization" / "locales" / args.locale / name
    spec = importlib.util.spec_from_file_location("partial_locale_verifier", script)
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)

    output.mkdir(parents=True)
    validator.OUTPUT = output
    cli_options = {
        "el": ["--locale", "el"],
        "fil": ["--output", str(output / "verification")],
    }
    sys.argv = [str(script), *cli_options.get(args.locale, [])]
    if args.locale == "sw":
        with (output / "text-validation.json").open("x", encoding="utf-8") as report:
            with redirect_stdout(report):
                validator.main()
    else:
        validator.main()


if __name__ == "__main__":
    main()
