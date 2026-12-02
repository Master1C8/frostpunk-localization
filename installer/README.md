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

## Rebuild the 20-language macOS GOG 1.6.1 bridge

Restore the release bridge source into a fresh directory under `dist/`. This
recipe pins the source revision used to produce the signed bridge.

```sh
stage=dist/macos-vn20-bridge-source
mkdir "$stage"
git archive 8ae56e64e319e0c88a7a8170080d143a57abe29f native/locale-bridge | tar -x -C "$stage"
git apply --directory="$stage" native/locale-bridge/gog-1.6.1-vn20.patch
python3 -B "$stage/native/locale-bridge/build.py" --output "$stage/build"
codesign --verify --strict "$stage/build/VNFrostpunkLanguages.dylib"
shasum -a 256 "$stage/build/VNFrostpunkLanguages.dylib"
```

Apple Clang `clang-2100.4.1.1` reproduced the signed bridge with SHA-256
`fcb72172abd24c80d14c073b1fb5b24bec6e59e163b6ddfb01e60bde1e42be02`.
The build runs the bridge fixture. The macOS release still needs the
independent installer check against the complete stock GOG app.

## Add Afrikaans to the 20-language GOG packages

Use the two verified November 30 ZIPs from
`archival-deliveries-20261130.json` as `base-macos.zip` and
`base-windows.zip` in a new project-local `dist/` directory. Put a disposable
`Frostpunk.app` there and apply the exact base macOS installer to that copy.
Place the Windows `common.dat` in the same directory under `windows-stock/`.
The builder verifies the original Windows archive prefix, including when the
file already has an append from the previous VN installer.

```sh
python3 -B Scripts/build_afrikaans_release.py macos --work dist/afrikaans-release --mac-stock /path/to/stock/Frostpunk.app
python3 -B Scripts/build_afrikaans_release.py windows --work dist/afrikaans-release --mac-stock /path/to/stock/Frostpunk.app
```

Both ZIPs add the independent `AfrikaansVN` GUID and preserve the 20 previous
language payloads byte for byte. macOS includes the four verified native
display bindings. The Windows recipe carries forward the stock English text
where the Windows source differs from or has no exact match in macOS.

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
to append the added language and its picker label to the main archive. The
original DAT bytes remain intact. The index points English to an appended
version with one extra autonym. The prior English records and each other
original language payload remain byte-for-byte intact.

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

### Windows RussianVN runtime bridge

The x64 bridge under `native/locale-bridge/windows` is specific to the pinned
GOG executable. It adds a descriptor for the existing `RussianVN` GUID and
uses the game's own GUID setter for that locale. It binds the executable and
checks the original instruction prefixes before changing its private memory.
The game continues to use the system DirectInput implementation. The bridge
does not rewrite `Frostpunk.exe` on disk.

```sh
x86_64-w64-mingw32-gcc -std=c11 -O2 -Wall -Wextra -Werror -shared \
  native/locale-bridge/windows/locale_bridge.c \
  native/locale-bridge/windows/dinput8.def \
  -Wl,--no-insert-timestamp,--image-base=0x27e5f0000 \
  -o dist/dinput8.dll
```

The runtime package combines the main language archive with the added
descriptor and a Windows project-config append. GOG reports 1.6.1, while the
exact internal Windows project config uses 1.6.3. The Windows layout is explicit in
`frostpunk_custom_locales.py`. The Mac parser keeps its existing default.

The first Parallels probe called the index setter from a test hook on the
Windows message loop. Windows recorded an access violation at RVA
`0xF46192` for the process that ran the hook. Its error dialog remained
visible over a later process after the original one exited. The crash caller
and cause remain unresolved. The installable DLL contains neither the
forced-selection hook nor the crash tracer.

The Windows picker obtains its label through the active localization table.
The first actual menu test reached the new row from Default, but the label was
blank. Apply through the game's UI still saved `RussianVN` and rendered
distinctive RussianVN strings such as «Титры» in the main menu. The corrected
data build adds «Русский (VN)» to the English fallback, and the compiled
descriptor keeps its label in process-lifetime storage.

The corrected one-language package passed the November 28 Parallels check
on the installed GOG build. Settings showed «Русский (VN)» as a separate
choice. Apply saved the runtime name `RussianVN` and the main menu displayed
«Титры», which the built-in Russian pack renders as «Авторы». A fresh
Frostpunk process loaded the same saved name and displayed the VN wording
again. This check covered the picker, Apply, and the main menu. The 37
Windows-only or changed source rows still use English.

The local package uses manifest SHA-256
`5c8c18d235079f1a13d5eae6887b3f88f2fc334b1008d6e844e3c002d0ead696`.
See the `windowsGogRussianVN` entry in the [checkpoint](../localization/CHECKPOINT.json).

### Multilingual Windows catalog

`tools/build_windows_locale_catalog.py` ports the text and font assets
from a pinned cumulative macOS package. The generated registry binds each
independent GUID and runtime name to one built-in metadata reference.
The Windows bridge uses this registry for picking a language and loading
its saved name. The catalog built from the accepted Hindi package adds
14 VN languages to the 16 stock entries.

```sh
python3 -B tools/build_windows_locale_catalog.py \
  --windows WINDOWS_REFERENCE --mac-stock MAC_STOCK_RESOURCES \
  --mac-compiled MAC_INSTALLED_RESOURCES --mac-package MAC_PACKAGE_ZIP \
  --mac-manifest-sha256 MAC_MANIFEST_SHA256 --windows-picker WINDOWS_PICKER_GZIP \
  --output dist/windows-catalog-build

x86_64-w64-mingw32-gcc -std=c11 -O2 -Wall -Wextra -Werror -shared \
  -I "$PWD/dist/windows-catalog-build" '-DFROSTPUNK_LOCALE_REGISTRY_HEADER="locale-registry.inc"' \
  native/locale-bridge/windows/locale_bridge.c native/locale-bridge/windows/dinput8.def \
  -Wl,--no-insert-timestamp,--image-base=0x27e5f0000 \
  -o dist/windows-catalog-build/payload/dinput8.dll
```

For the pinned Windows build, `WINDOWS_PICKER_GZIP` consists of 134,415,719
bytes from offset 15,628,968 of the stock `common.dat`. The builder extends
this atlas for the language labels, retaining the Windows glyph rows and
pixels. It adds the new locale-specific fonts and rules separately. The
compressed picker itself accounts for most of the package size.

On Windows, run `installer/windows/measure-catalog.ps1 -Stock STOCK_COMMON_DAT
-Catalog CATALOG_DIRECTORY -Output COMMON_RECEIPT.json` against the stock
archive. It validates the original atlas and hashes the resulting archive by
streaming the stock bytes and append. Seal with
`python3 -B tools/seal_windows_locale_catalog.py --catalog CATALOG_DIRECTORY
--common-receipt COMMON_RECEIPT.json --output OUTPUT_DIRECTORY`.

The 14-language catalog and the complete 20-language installer have separate
scope. The Windows build retains English for 37 unmatched or changed source
rows per VN language. macOS-specific executable patches, including native
labels and renderer hooks, require separate Windows adaptation and testing.

The 158,128,353-byte local package was installed and hash-checked on the
real GOG copy in Parallels. Frostpunk registered 30 entries and loaded all
14 additional language tables. A fresh game process reopened the saved
RussianVN setting. Its language picker displayed «Română (VN)». Applying
that row saved `RomanianVN` and switched the visible main menu to Romanian,
including «Genericul». The check covers registration and this menu route.
See the `windowsGogThirtyLanguageEntries` checkpoint for build identities and
evidence hashes.
