"""Offline filesystem regression tests. These fixtures contain no game binaries."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from build import HERE, LOCALES, ROOT, release_files


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    data = json.dumps(value).encode()
    path.write_bytes(data)
    return digest(data)


@unittest.skipUnless(sys.platform == "darwin", "requires macOS app signature verification")
class MacWorkerTest(unittest.TestCase):
    def test_pinned_install_repeat_and_foreign_file_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            app = root / "Frostpunk.app"
            executable = app / "Contents/MacOS/Frostpunk"
            executable.parent.mkdir(parents=True)
            (app / "Contents/Resources").mkdir()
            shutil.copyfile("/usr/bin/true", executable)
            executable.chmod(0o755)
            info = app / "Contents/Info.plist"
            info.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<plist version="1.0"><dict>'
                '<key>CFBundleExecutable</key><string>Frostpunk</string>'
                '<key>CFBundleIdentifier</key><string>org.vnrevival.fixture</string>'
                '<key>CFBundlePackageType</key><string>APPL</string></dict></plist>'
            )
            subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True, capture_output=True)
            data = b"locale data fixture"
            target = "Contents/Resources/vn-locales.txt"
            package = root / "package"
            (package / "payload").mkdir(parents=True)
            (package / "payload/data").write_bytes(data)
            manifest = {
                "game": "Frostpunk", "platform": "GOG macOS x86_64", "contentVersion": "1.6.1",
                "builtInSlotsReplaced": 0,
                "guards": {str(p.relative_to(app)): digest(p.read_bytes())
                           for p in app.rglob("*") if p.is_file()},
                "files": {target: {"source": None, "target": digest(data), "payload": "payload/data"}},
                "payloadHashes": {"payload/data": digest(data)},
            }
            pin = write_json(package / "manifest.json", manifest)
            compiled = os.environ.get("FROSTPUNK_MAC_WORKER")
            worker = ([compiled] if compiled else [sys.executable, "-B", str(HERE / "macos/worker.py")])
            env = {**os.environ, "PYTHONPATH": str(ROOT / "tools")}

            def run(manifest_pin=pin):
                return subprocess.run([*worker, str(package), manifest_pin, str(app)],
                                      capture_output=True, text=True, env=env)

            self.assertIn("manifest differs", run("0" * 64).stderr)
            self.assertFalse((app / target).exists())
            (app / target).write_bytes(b"owner file")
            rejected = run()
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("Unsupported or partial game state", rejected.stderr)
            self.assertEqual((app / target).read_bytes(), b"owner file")
            (app / target).unlink()
            installed = run()
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertEqual(json.loads(installed.stdout)["status"], "installed")
            self.assertEqual((app / target).read_bytes(), data)
            self.assertEqual(json.loads(run().stdout)["status"], "already installed")


class WindowsWorkerTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp).resolve()
        self.game = self.root / "Frostpunk fixture [VN]"
        self.game.mkdir()
        (self.game / "Frostpunk.exe").write_bytes(b"stock executable")
        (self.game / "archive.dat").write_bytes(b"original")
        self.package = self.root / "Localization"
        self.payload = self.package / "payload"
        self.payload.mkdir(parents=True)
        (self.payload / "archive").write_bytes(b"delta")
        (self.payload / "locale").write_bytes(b"new locale")
        self.manifest = {
            "game": "Frostpunk", "platform": "GOG Windows x64", "schemaVersion": 1,
            "contentVersion": "fixture", "gogProductId": "42", "builtInSlotsReplaced": 0,
            "executableSha256": digest(b"stock executable"),
            "locales": sorted(LOCALES),
            "files": [
                {"path": "archive.dat", "sourceSha256": digest(b"original"),
                 "targetSha256": digest(b"originaldelta"), "payload": "payload/archive",
                 "payloadSha256": digest(b"delta"), "append": True},
                {"path": "Localization/custom.bin", "sourceSha256": None,
                 "targetSha256": digest(b"new locale"), "payload": "payload/locale",
                 "payloadSha256": digest(b"new locale")},
            ],
        }
        self.manifest_path = self.package / "manifest.json"
        self.pin = write_json(self.manifest_path, self.manifest)

    def run_worker(self, pin, fail_after_first_write=False):
        pwsh = os.environ.get("FROSTPUNK_PWSH") or shutil.which("pwsh")
        if not pwsh:
            self.skipTest("PowerShell is unavailable")
        script = (HERE / "windows/install.ps1").read_text()
        script = script.replace("@MANIFEST_SHA256@", pin)
        if fail_after_first_write:
            last_write = "[IO.File]::Move($plan.Stage, $plan.Target)"
            self.assertEqual(script.count(last_write), 1)
            script = script.replace(last_write, "throw 'fixture interruption after the first file'")
        worker = self.root / "install.ps1"
        worker.write_text(script)
        status = self.root / "status"
        job = subprocess.run([pwsh, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(worker),
                              "-StatusFile", str(status)], capture_output=True, text=True,
                             env={**os.environ, "FROSTPUNK_INSTALL_GAME_PATH": str(self.game)})
        self.assertTrue(status.is_file(), job.stderr)
        return job.returncode, status.read_text()

    def test_package_gate(self):
        self.assertEqual(len(release_files(self.package, self.pin, "windows")), 3)
        self.manifest["locales"].remove("he")
        pin = write_json(self.manifest_path, self.manifest)
        with self.assertRaisesRegex(ValueError, "complete 20-language"):
            release_files(self.package, pin, "windows")

    def test_install_readback_repeat_and_backup(self):
        locale_payload = self.payload / "locale"
        locale_payload.chmod(stat.S_IREAD)
        self.addCleanup(locale_payload.chmod, stat.S_IREAD | stat.S_IWRITE)
        code, status = self.run_worker(self.pin)
        self.assertEqual(code, 0, status)
        self.assertFalse(locale_payload.stat().st_mode & stat.S_IWRITE)
        self.assertEqual(status, f"SUCCESS\n{self.game}")
        self.assertEqual((self.game / "archive.dat").read_bytes(), b"originaldelta")
        self.assertEqual((self.game / "Localization/custom.bin").read_bytes(), b"new locale")
        self.assertEqual((self.game / "Frostpunk.exe").read_bytes(), b"stock executable")
        backups = list(self.root.glob(".frostpunk-vn-*/0.original"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), b"original")
        self.assertEqual(self.run_worker(self.pin)[0], 0)
        self.assertEqual(list(self.root.glob(".frostpunk-vn-*/0.original")), backups)

    def test_reject_altered_game_and_payload(self):
        code, status = self.run_worker("@MANIFEST_SHA256@")
        self.assertEqual(code, 1)
        self.assertIn("no verified Windows localization package", status)
        (self.game / "archive.dat").write_bytes(b"other mod")
        code, status = self.run_worker(self.pin)
        self.assertEqual(code, 1)
        self.assertIn("Existing files were preserved", status)
        self.assertEqual((self.game / "archive.dat").read_bytes(), b"other mod")
        (self.game / "archive.dat").write_bytes(b"original")
        (self.payload / "locale").write_bytes(b"broken")
        code, status = self.run_worker(self.pin)
        self.assertEqual(code, 1)
        self.assertIn("Damaged package file", status)
        self.assertEqual((self.game / "archive.dat").read_bytes(), b"original")

    def test_restore_after_interrupted_write(self):
        code, status = self.run_worker(self.pin, fail_after_first_write=True)
        self.assertEqual(code, 1)
        self.assertIn("fixture interruption", status)
        self.assertEqual((self.game / "archive.dat").read_bytes(), b"original")
        self.assertFalse((self.game / "Localization").exists())


if __name__ == "__main__":
    unittest.main()
