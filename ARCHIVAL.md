# Source-only archival

## December 2 release with 21 VN languages

The [delivery manifest](archival-deliveries-20261202.json) pins the macOS and
Windows GOG 1.6.1 downloads with Afrikaans (VN), the reviewed 328-entry glossary
workbook, and the original macOS launch evidence. It records their SHA-256
digests, sizes and member hashes. All four are in the existing unpublished
recovery draft. Restore them into a fresh project-local directory:

```sh
python3.12 -B Scripts/restore_archival_inputs.py \
  --manifest archival-deliveries-20261202.json \
  --rehearse dist/vn21-recovery
```

The exact original ZIP and XLSX files are in `.build/archival-recovery/`, in
the directory named by the first 16 characters of each digest. The macOS
launch evidence records a separate one-language test build. The owner
confirmed it worked. The evidence does not establish runtime coverage of the
cumulative ZIPs. The Windows build retains 37 build-specific English rows.

### Rebuild the Afrikaans update

Use Python 3.12, MinGW-w64 GCC 16.2.0 and the macOS signing tools. Supply the
exact owned macOS GOG 1.6.1 app from build 1927 (46330) and the Windows GOG
build `59827525015101244`. Restore the original editing data and the two
pinned VN20 packages. The latter are required predecessor inputs.

```sh
stage=dist/vn21-rebuild
mac_stock=/path/to/owned/Frostpunk.app
windows_common=/path/to/owned/Windows/Frostpunk/common.dat
mkdir -p "$stage/windows-stock"
python3.12 -B Scripts/restore_private_sources.py --group build-context \
  --rehearse dist/af-source-recovery-20261201
python3.12 -B Scripts/restore_archival_inputs.py \
  --manifest archival-deliveries-20261130.json --rehearse "$stage/predecessor"
cp .build/archival-recovery/a3ab472ea0afe583/frostpunk-gog-macos-1.6.1-vn-20.zip "$stage/base-macos.zip"
cp .build/archival-recovery/270887ec0a3c87c6/frostpunk-gog-windows-1.6.1-vn-20.zip "$stage/base-windows.zip"
ditto "$mac_stock" "$stage/Frostpunk.app"
python3.12 -B "$stage/predecessor/.build/accepted-delivery-20261130/macos/install.py" \
  --apply "$stage/Frostpunk.app"
cp "$windows_common" "$stage/windows-stock/common.dat"
python3.12 -B Scripts/build_afrikaans_release.py macos --work "$stage" --mac-stock "$mac_stock"
python3.12 -B Scripts/build_afrikaans_release.py windows --work "$stage" --mac-stock "$mac_stock"
```

Verify the rebuilt ZIP members against the delivery manifest. The rebuild
uses the current ZIP timestamps. Recover the exact distributed ZIPs from the
draft when their original archive-level digests are required. The installer
preparation and both builds operate on disposable files without launching
the game.

The December 2 recovery rehearsal restored all four deliverables and both
predecessor packages from GitHub. The rebuilt ZIPs matched every archived
member byte for byte. Repacking those members with the archived ZIP
metadata reproduced both original SHA-256 digests. The verification record
is included in the delivery manifest.

## November 30 release with 20 VN languages

VN Revival serves both GOG 1.6.1 ZIPs with 20 independent VN languages.
The [delivery pins](archival-deliveries-20261130.json) identify the ZIPs in the
unpublished recovery draft and bind every member. The
[verification record](archival-delivery-verification-20261130.json) binds the
public download bytes, each decoded pack, and preservation of the built-in
languages.

Restore both ZIPs from the draft and verify their members:

```sh
python3.12 -B Scripts/restore_archival_inputs.py \
  --manifest archival-deliveries-20261130.json \
  --rehearse dist/vn20-remote-recovery
```

Rebuild the retained release ZIPs from the verified inputs. The Windows
recipe rebuilds the Win32 installer with MinGW-w64 GCC 16.2.0 and the pinned
build timestamp. For macOS, supply the owned, exact GOG 1.6.1 app from
offline installer build 1927 (46330), with The Last Autumn, On The Edge and
The Rifts metadata. The macOS recipe applies the installer to a disposable
copy, refreshes the ad-hoc signature and verifies the installed tree against
the manifest. Both builds must reproduce the original ZIP SHA-256.

```sh
stage=dist/vn20-remote-recovery
python3.12 -B Scripts/rebuild_vn20_delivery.py windows \
  --archive .build/archival-recovery/270887ec0a3c87c6/frostpunk-gog-windows-1.6.1-vn-20.zip \
  --output "$stage/rebuilt-windows.zip"
python3.12 -B Scripts/rebuild_vn20_delivery.py macos \
  --archive .build/archival-recovery/a3ab472ea0afe583/frostpunk-gog-macos-1.6.1-vn-20.zip \
  --stock /path/to/exact/GOG/Frostpunk.app \
  --output "$stage/rebuilt-macos.zip"
```

The [installer guide](installer/README.md#rebuild-the-20-language-macos-gog-161-bridge)
pins the editable source for the signed release bridge.

To regenerate the resource payloads, use the exact Windows stock resources
listed in the [installer guide](installer/README.md#multilingual-windows-catalog),
the same Mac stock app, and the retained QA and predecessor inputs. Place the
following named ZIPs in one generated input directory under `dist/`:

- The two November 28 delivery ZIPs in
  [the predecessor pins](archival-deliveries-20261129.json).
- The build-context ZIP named in [the source pins](archival-sources.json).
- The exact-copy index and the four variant block ZIPs named in
  [the exact-copy pins](archival-exact-copies-20261129.json).
- `frostpunk-he-qa-overlay.zip` and `frostpunk-sr-qa-layout-and-law-v3.zip`
  recovered through [the historical inputs](archival-history-20261129.json).

```sh
python3.12 -B Scripts/rebuild_vn20_resources.py \
  --output dist/vn20-source-resources \
  --macos-release .build/archival-recovery/a3ab472ea0afe583/frostpunk-gog-macos-1.6.1-vn-20.zip \
  --macos-stock /path/to/exact/GOG/Frostpunk.app \
  --windows-stock /path/to/exact/Windows/GOG/Frostpunk \
  --archives dist/vn20-source-inputs
```

Compare the generated Windows payloads and macOS resource triplets to the
hashes in the verification record. The source recipe pins the native font
data and pack inputs for this delivery. Use a fresh generated directory and
review new inputs when preparing a later release.

## November 29 source-only closeout

The checkout retains editable source for all 20 languages, Git metadata, and
protected local saves and profiles. The owner authorized removing superseded
builds, intermediate reports and QA frames after required recovery was verified.
The [closeout receipt](archival-source-only-finalization-20261129.json) records
the cleanup and the checks against the unpublished GitHub recovery draft.

The final editorial receipts reference a small set of exact evidence files.
Restore those files into a fresh project-local directory with:

```sh
python3 -B Scripts/restore_private_sources.py \
  --manifest archival-editorial-evidence-20261129.json \
  --rehearse dist/editorial-evidence-restore
```

The accepted original QA captures, their native capture metadata and the
normal build inputs use the recovery manifests below.

## November 29 archive update

The canonical `main` contains editable text source for all 20 VN locales. The
[November 28 acceptance index](localization/qa/acceptance-2026-11-28/index.json)
preserves the existing QA records for those locales and binds them to the exact
artifacts used during review. The two November 28 downloads each package 14
VN languages.

The configured repository, `Master1C8/frostpunk-localization`, is public. The
owner authorized syncing source to `origin/main` on November 29. The recovery
release `working-source-snapshot-2026-11-03` remains an unpublished draft. Its
new delivery ZIPs total 314,709,487 bytes. Restore the delivery payloads into
a fresh project-local directory and check every member against the
[delivery manifest](archival-deliveries-20261129.json):

```sh
python3 -B Scripts/restore_archival_inputs.py \
  --manifest archival-deliveries-20261129.json \
  --rehearse dist/delivery-restore-new
```

Run the macOS build from the [Hindi local installer recipe](README.md#hindi-local-installer)
and the Windows catalog build from the [installer guide](installer/README.md#multilingual-windows-catalog).
Use the owned, pinned GOG base builds and the acceptance inputs referenced from
the checkpoint. Restore the macOS build inputs at their checkpoint paths before
running the release recipe:

```sh
python3 -B Scripts/restore_private_sources.py --group build-context
python3 -B Scripts/restore_private_sources.py \
  --manifest archival-build-context-20261129.json --group macos-release
gh release download working-source-snapshot-2026-11-03 \
  --repo Master1C8/frostpunk-localization \
  --pattern frostpunk-fa-vn-1.6.1.zip --dir dist/fa-release-hud-numbers-20261124
```

Verify the predecessor ZIP SHA-256
`c3ffca82c08c1f6daee073a7648312796e2329018f4d2896b9a5d7cc8411af42`.
Its build and readback receipts identify the expected original GOG app and the
predecessor installation paths. Use the exact owned macOS GOG 1.6.1 app for
the original, then apply the verified Persian package in a disposable project
copy at the predecessor path. The builder checks the original and installed
trees against the predecessor manifest. Keep the original GOG installation
and saves outside this operation.

The byte-exact Windows repeat used MinGW with `SOURCE_DATE_EPOCH=1795852842`
for the installer EXE, the documented catalog and DLL build, and ZIP deflate
level 2 with the archived member order, timestamps, permissions and README.
The stock Windows `common.dat` has 600,338,633 bytes and SHA-256
`ab0219b82434bd48b2aecd363c89faea19e30d68282e5438d3f119981261bb9e`.
When recovering it from an append-only installed copy, check those exact
prefix bytes before extracting the picker or measuring the rebuilt append.

See the [November 29 verification and cleanup receipt](archival-verification-20261129.json)
for the byte-exact source restore, both reproduced release ZIPs, and the paths
removed after verification.

## Older builds and original QA files

The [historical recovery manifest](archival-history-20261129.json) pins the
accepted November 28 QA captures, their supporting receipts and the older
package artifacts identified by the acceptance ledgers and release checkpoints.
Archives keep one object per SHA-256 and restore every recorded path. The four
QA save fixtures and other profiles remain local and protected.
`qa-editable-01` retains the QA entry-point scripts and per-locale recipes.

Select an archive ID from the manifest. To verify a fresh restore, run:

```sh
python3 -B Scripts/restore_private_sources.py \
  --manifest archival-history-20261129.json --archive qa-originals-01 \
  --rehearse dist/history-restore-new
```

For `qa-evidence-01`, also supply `--stock-resources` pointing to the exact
owned macOS GOG `Contents/Resources` directory. The Arabic QA `templates.dat`
is restored from its verified stock prefix and the retained 142,262-byte
append. Omitting `--rehearse` restores the original project-relative paths
and refuses to replace changed files. The Hindi, Persian and Windows ZIPs
already have dedicated assets in the same draft.

The [stock copy index](archival-stock-copies-20261129.json) records byte-exact
game resource copies from disposable app trees. Restore the paths needed for
the selected tree before using it. For a `common.dat` with an `append` pin,
first restore the named installer ZIP from its history archive or dedicated
draft asset. The helper checks the stock prefix, package and combined result.

```sh
python3 -B Scripts/restore_stock_copies.py \
  --stock-resources /path/to/Frostpunk.app/Contents/Resources \
  'PROJECT_RELATIVE_PATH_FROM_STOCK_INDEX'
```

The [alias index](archival-history-aliases-20261129.json) names the archive and
original path for each extra byte-identical screenshot or package copy. Restore
the original first, then pass the alternate path to
`python3 -B Scripts/restore_history_aliases.py`. Both helpers can stage their
output using `--rehearse`.

For PNGs listed in `qa-native-metadata`, restore that archive to get the
capture attribute index. After restoring the PNG bytes and aliases, pass the
paths to `python3 -B Scripts/restore_qa_metadata.py`. It verifies the PNG hash
and refuses to replace conflicting attributes.

The original GOG installation and protected saves were excluded from cleanup.
The [historical recovery receipt](archival-history-verification-20261129.json)
records the verified round trip and the scope of that pass.

The historical Russian v5 installer ZIP was restored and repacked exactly
using its archived native binaries. A clean source build at the historical
revision reproduced all 23,475 LANG records and passed the native hook fixture.
The installed Apple Clang build produced different native binary hashes. A
byte-exact native rebuild still requires the recorded `clang-2100.3.34.2`
toolchain. The retired built-in-slot replacement ZIP was already absent.

## Remaining build variants and QA copies

The [exact-copy manifest](archival-exact-copies-20261129.json) locates the
primary recovery index and the historical duplicate index. Restore the indexes
into the checkout before choosing a path or subtree to recover.

```sh
python3 -B Scripts/restore_private_sources.py \
  --manifest archival-exact-copies-20261129.json --group indexes
```

The primary index uses the exact owned macOS GOG app, immutable Git blobs,
and members of pinned installer or variant block archives. Download assigned
variant blocks from the unpublished draft when a path's recipe lists them.
Each variant archive contains only deduplicated payload blocks and companion
indexes. The checkpoint blocks also retain the raw segments of older ZIPs and
other checkpoint-pinned evidence. The restore helper verifies the entire
resulting file before placing it.

```sh
gh release download working-source-snapshot-2026-11-03 \
  --repo Master1C8/frostpunk-localization \
  --pattern 'Frostpunk-Variant-Blocks-*-20261129.zip' \
  --dir .build/frostpunk-variant-blocks
gh release download working-source-snapshot-2026-11-03 \
  --repo Master1C8/frostpunk-localization \
  --pattern 'Frostpunk-Checkpoint-Blocks-*-20261129.zip' \
  --dir .build/frostpunk-checkpoint-blocks
python3 -B Scripts/restore_exact_copies.py \
  --index .build/frostpunk-primary-copies-20261129.jsonl.gz \
  --stock-app /path/to/Frostpunk.app 'PROJECT_RELATIVE_PATH_FROM_INDEX'
```

The [historical recovery manifest](archival-history-20261129.json) locates the
Hindi installer and the Hebrew QA overlay when a primary recipe names them.
The historical duplicate index names the local donors used during its cleanup
pass. The source-only closeout retired intermediate donors. Use the primary
index for the paths that have independent recovery recipes.
Use `--rehearse` for a fresh test location. The helpers refuse conflicting
existing files, and no save or profile paths participate in cleanup.

The [exact-copy verification receipt](archival-exact-copies-verification-20261129.json)
records the cold recovery of the variant and checkpoint archives, the six file
recovery checks and the removal of 635,467 verified copies in the earlier pass.

## Historical November 3 archive

The owner marked Frostpunk completed for archival on 2026-11-03. Canonical project:
/Users/antonkrutov/Desktop/frostpunk. Repository: Master1C8/frostpunk-localization,
main. Keep editable tooling/native code, all236 authored Russian batches,
special-case maps, approved glossary layers, source contracts/decisions, compact
review/acceptance receipts and dependency/recovery pins. Existing Git history stays.
Generated paired-row/mechanical snapshots remain recoverable from their historical
Git revisions, rather than duplicated in the current source tree.

## Normal cold rebuild

Requires Python3.9+, macOS Command Line Tools (Apple clang21.0.0), codesign and
Rosetta for the real x86_64 hook fixture. No third-party Python modules or model
service is required by this build. Use the canonical Master1C8 gh authentication.

```sh
python3 -B Scripts/build-package.py --output dist/rebuild-new
```

The builder restores checksummed minimal inputs and current v5 delivery, compiles
all23,475 authored LANG records, reproduces the independent GUID archive and shared
font/language configuration, compiles/tests the native bridge and bootstrap, derives
the signing-metadata-only runtime, and packages the current installer with complete
ZIP readback. It uses no installed game, full game copy, old QA output or hidden
compiler cache. Native production binary hashes and all authored/input pins bind
this reproduction to v5. The test executable's UUID may vary; its actual real hook
fixture must pass. It is not shipped. The original executable is never executed.

A changed LANG/native component is compiled but refused as a stale v5 package until
new source-bound integration/review records are prepared. To compile new wording:

```sh
python3 -B Scripts/restore_private_sources.py --group build-context
python3 -B tools/build_ru_draft.py
python3 -B -m unittest discover -s tools -p 'test_*.py'
python3 -B native/locale-bridge/build.py --output dist/native-development-new
```

The full development factory remains tools/build_ru_vn_package.py, accepting a new
verified signed task app and an exact owned source app. Use the language/archive
codecs and current independent-guid-v1/v2 build records to prepare new integration
inputs. No built-in language may be replaced. Changes still require their normal
source-bound technical/editorial/runtime gates; archival does not authorize game
launch, external models, agents, publication or deployment.

## Asset preservation and recovery

archival-sources.json pins Frostpunk-Editing-Inputs-20261103.zip. Its14 build-context
files include the exact English LANG, source/protection inventories, prior inventory
used by regression tests, native original executable, original localization archive
triplet and the small source config/catalog/cinematic/unlock inputs. Four complete
extraction receipts are also retained in the asset-provenance group. Restore them:

```sh
python3 -B Scripts/restore_private_sources.py --group asset-provenance
```

Before cleanup, every one of31,353 physical extracted asset files matched its
original-derived stored hash. All16 additional LANG row ledgers exactly reproduced
the original parser. No unique edited texture, font, video, audio or other asset
was found. The shared extraction inventory contains31,354 resource occurrences;
physical output names can coincide. No authored asset is discarded.

Large unedited base-game textures/fonts/audio/video are reproducible licensed game
data, not Git source. Reinstall the exact owned GOG macOS content1.6.1 build
(app1.1.1/20201216.0); its archive hashes are in localization/discovery/installation.json.
Use tools/frostpunk_assets.py extract --install /path/to/Frostpunk.app/Contents/Resources
with the original README extraction arguments and a new project-local output.
Verify decoded/stored SHA-256 against the restored extraction receipts; compact
fonts/textures use lossless zstd1.5.7. This recovers the original game assets; they
do not automatically appear from git pull. The minimal build inputs above restore
from private GitHub and suffice for the normal rebuild without that full game.
Never run historical mutation/QA launch commands simply to restore an asset.

archival-inputs.json pins the current separate-language v5 ZIP. ARCHIVAL-EVIDENCE.json
pins only available representative source-original selector/built-in-switch and v5
title/menu evidence with original metadata. All raw images remain byte exact; no
new visual review is claimed. The existing unpublished recovery draft retains these
three archives; do not publish it or change visibility. Superseded built-in-slot
replacement packages and whole-working-folder snapshots were retired after current
source was pushed, cold recovery and the normal build passed.

## Acceptance and protected owner data

Accepted Russian wording remains fed0491edc82f2f3a6ab8cf9af17e9d27f83b3302a0962ccbebf7ee9ff83f510:
23,475 authored dispositions,22,613 changed values and four separate native labels.
The current independent v5 ZIP passed historical installer exception rollback after
ten writes, first installation and unchanged repeat. Its later process reached a
visible localized title and exited normally; the cause was not established. Earlier
selector/official-Russian/English switching/persistence evidence is scoped to its
actual earlier artifact. Do not transfer those judgments into full v5 gameplay,
DLC, native-slot restoration or visual acceptance. Existing limits remain explicit.
The local ad hoc mod is not notarized; stock framework layout is preserved exactly.

Historical isolated homes, profiles and the autosave are preserved in the verified
local-only PreservedSaves/historical-runtime-profiles-20261103.zip. Never upload it
or restore it over an owner's live profile. Actual owner saves outside this project
are untouched. After successful restoration/build, remove recovered inputs, partial
original fixture tree, all task game copies/backups, dist output, caches and retired
helper/queue/model-stream intermediates. Leave only source, normal .git and protected
owner data. Final verification is recorded separately after those gates pass.


## Final verification, 2026-11-03

Source-only finalization passed. After full game copies, extracted assets and caches
were removed, the normal builder cold-restored its14 inputs and current v5 package,
compiled all authored text/native components, verified the signing-only derivative,
and reproduced exact v5 ZIP SHA-25690c950610449015af0f7ece990503e4cf5214d2204bfab3869ec1bf815683f1f
in23.01s. All124 tests passed from restored minimal inputs (13.11s). The independent
x86_64 hook fixture also passed. No game/installer was launched.

Two obsolete test assumptions were repaired: reviewed FP-DYNAMIC data now uses an
explicit unreviewed copy only for the matching fixture, and the signing fixture
reconstructs its exact historical unsigned bytes from original+authored source,
checks the recorded intent hash and invokes codesign on a disposable temporary
copy. Production guards and all accepted wording are unchanged. The complete
original/rooted application is not needed for these tests.

All recovered inputs, compiler/native output and ZIPs were removed again after
verification. The only local non-source exception is the protected7,063,702-byte
PreservedSaves ZIP. GitHub retains three pinned archives totaling75,394,905bytes
plus331bytes of checksums, in the existing private unpublished recovery draft.
Current source is on canonical main; Git history and visibility are unchanged.
See archival-verification.json and the workstation ProjectStorageAudit frostpunk run
for exact receipts, including the earlier test failures and their bounded repairs.
