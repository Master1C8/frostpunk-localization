# Frostpunk localization installer

The macOS SwiftUI window and Windows Win32 window adapt the VN Revival installer
for The Murder of Sonic the Hedgehog at revision
`d9213cfbc4b650f73be80e46c54a340f26fd941a`. The installer finds a GOG copy
or accepts a manually chosen game folder, checks its files, and offers
**Launch game** after a verified installation. Players choose a VN language in
Frostpunk settings.

## Development build

On macOS, use Xcode Command Line Tools and the MinGW-w64 x64 compiler.

```sh
python3 -B installer/build.py both --output dist/installer-development
```

The build produces an Apple Silicon and Intel macOS app and an x64 Windows
installer. Keep the Windows EXE and its PowerShell worker together. Development
builds stop when you choose **Install localization** because they contain no
approved platform payload.

To test filesystem operations with disposable fixtures, use Python 3.12 and
PowerShell 7 on the development Mac. Set `FROSTPUNK_PWSH` if `pwsh` is outside
`PATH`.

```sh
python3.12 -B installer/test_worker.py -v
python3 -B -m unittest discover -s tools -p test_ru_vn_installer.py -v
```

The macOS fixture uses a signed dummy app. The Windows fixture checks the
PowerShell worker on the development host and injects a failure after one
replacement. The Windows 11 Parallels check also exercised PowerShell 5.1 and
GOG registry discovery. See the Windows probe below for game runtime coverage.

## Package a reviewed release

Build each platform separately. Supply the extracted package and its approved
manifest SHA-256. The builder expects the complete set of 20 VN locales, verifies
the referenced payloads, and caps each archive at 200 MB. It prints the archive
size and SHA-256. No game installation or launch is part of the build.

- **macOS** uses the existing GOG 1.6.1 bundle manifest and checked Python
  installer. Supply `--python-arm64` and `--python-x86-64` with PyInstaller
  6.16.0 installed for each architecture. The worker is bundled so players
  do not need Python. Local builds use ad-hoc signing. Distribution signing
  and notarization need separate verification.
- **Windows** targets the x64 GOG edition. The installer uses the registered
  GOG product path where available and also accepts a manual folder. The
  Windows worker uses Windows PowerShell. It stages checked replacements,
  keeps a backup and a file inventory next to the game folder, and attempts
  to restore files after a handled error. A forced interruption can leave
  a mixed state for manual recovery. A later run rejects that state.

The Windows manifest uses `schemaVersion: 1`, `game: "Frostpunk"`,
`platform: "GOG Windows x64"`, a decimal string `gogProductId`, the exact
`contentVersion`, `builtInSlotsReplaced: 0`, the stock
`executableSha256`, the `locales` array, and the `files` array.
Each file rule contains a game-relative `path`, `sourceSha256` (null for a
new file), `targetSha256`, a `payload` path under `payload/`, and
`payloadSha256`. Omit `append` for a full replacement. Set it to true for a
delta appended to the verified original. The original `Frostpunk.exe` is
used as a read-only identity check. The Windows payload must supply its own
compatible localization data and loader.

The historical Russian-only macOS package and isolated screenshot builds are
insufficient for a unified release. The package must bind the accepted fixes
for each locale to the same game build.

### Windows GOG source binding probe

`tools/build_windows_locale_probe.py` targets GOG build `59827525015101244`.
It verifies the executable and language archives, then binds reviewed Mac LNGP
text to the Windows key order. It carries over a translation only when the
entire ordered source group matches exactly, including repeated keys. The
report lists 24 Windows-only rows, 13 changed rows and 14 Mac-only rows. Probe
builds retain English for the Windows-only and changed rows.

```sh
python3 -B tools/build_windows_locale_probe.py \
  --windows /path/to/windows-reference \
  --mac-resources /path/to/original-mac-resources \
  --pack /path/to/reviewed.lngp --pack-sha256 PACK_SHA256 \
  --output dist/windows-locale-probe
```

The default probe uses the custom localization archive. Use `--mount main`
to append the added language to the main archive while preserving every
original payload. These probes exercise discovery. Applying and rendering the
added language requires separate verification before release.

In Windows 11 ARM64 under Parallels, the custom archive probe left 16
registered entries. The main archive probe registered `RussianVN` at index
16, with the original English GUID still selected. The Windows saved-language
name lookup at RVA `0xF1A400` searches only the 16 built-in descriptors.
Registration therefore does not establish selection, persistence, or rendering.

On Windows PowerShell 5.1, files copied from Parallels Shared Folders could
inherit the read-only attribute. The worker clears it on the staging copy
before replacement. A disposable NTFS test reproduced the failed replacement
and passed after clearing only that attribute, and the main archive probe
installed successfully directly from the shared folder.
