# Independent GUID language delivery — 2026-11-01

The owner requires `Русский (VN)` in addition to every original language and plans
at least fifteen further locales. No built-in identity is available for substitution.
The accepted Russian wording remains the fed0491edc82 LANG; official Russian wording
was not used for authoring. Only a new selector autonym is added to the accepted LANG
and the shared English fallback. The other nineteen original archive entries remain
byte exact. Their names and payload hashes are in independent-guid-v2/build.json.

## Failing boundary and repair

The GOG x86_64 1.6.1 executable is pinned by SHA-256
`0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca`.
Its custom-localizations mount iterator returns null on macOS. Loose files or a
custom archive in that mount therefore do not establish language registration.
The iterable localizations archive accepts a native `.lngp` pack, provided its IDX
and STR entries remain sorted by numeric filename hash (MurmurHash2, seed0).

Registration is insufficient. The settings setter at0x100bcc880 clamps indexes
at16. Applying the registered custom language reaches a null metadata pointer at
0x1010d1f66. Crash receipts72359 and72794 preserve that actual failing boundary.
Previewing a language does not execute this setter; tests must click Apply.
The bridge redirects three source-hash/prologue-guarded functions in private process
memory: index setter0x100bcc880, NameString→GUID0x100e59400, GUID→LanguageInfo0x100e59580.
For every built-in index/name/GUID it calls the unchanged original through relocated
trampolines. For additional entries it resolves explicit descriptors against the
manager's raw GUID and loaded LANG and creates persistent metadata. Dynamic indexes
use the original GUID setter0x100bcc810. Unconfigured indexes are refused.

RussianVN has raw GUID9ec3af356d50f95ba76987a94fb4b852. Its four explicit font rules
reuse the existing Russian fonts. All37 original mappings and twelve enabled
built-in names are exact; four mappings and one enabled name are appended. A static
regression exercises sixteen independent custom identities without consuming a
built-in slot. This does not certify fonts or runtime behavior for future locales.

## Ordinary entry point and native labels

Contents/MacOS/Frostpunk is the local ad-hoc signed bootstrap. It starts
Contents/MacOS/Frostpunk.vn-engine with the guarded bridge. The original executable
is retained byte exactly as Resources/VNLocalizations/Frostpunk.original.
The runtime engine differs only in derived signing metadata: source040b → runtime
e0998be72b476dcae6c562a90a7fcb2d6b136a7723e41128dbe449b9a3ad1adb.
All pre-signature bytes except the three declared signature/linkedit header spans
are exact. Empty entitlements remove vendor team/application claims; the runtime
uses the local vn.revival.frostpunk.runtime identifier. The bridge pins both exact
supported file identities and refuses any other executable before installing hooks.

Fresh installation exposed a boundary hidden by earlier cached executions: AMFI
rejects the vendor-signed original with “No matching profile found”. Retaining its
matching Info.plist in a nested bundle passes static code validation but still fails
AMFI. Those layouts are rejected. An external-folder preflight of the signing-only
runtime reached dyld but could not resolve executable-relative bundled libraries;
that is not a game initialization pass. Its final sibling MacOS location retains the
original library paths and normal outer-app bundle recognition. Versions v1–v3 are
historical failed candidates, not current deliverables. v4 was never assembled.

The four already accepted native text slots are changed only in private process
memory, keyed to the applied core language NameString rather than the picker preview.
Every transition preflights all four expected old byte ranges before any write. An
unexpected state or OS protection failure exits only that game process. Original
executable bytes and all undeclared data remain exact. File slots are20364802:32,
20365028:16,20365152:6 and20365682:18. Target bytes are identical to the accepted
revision-3 artifact; no new native wording was authored in this repair.

## Reproduction and evidence

Build/test native code with a new output folder:

```
python3 -B native/locale-bridge/build.py --output <new-project-local-build-folder>
```

The immutable source snapshot and build receipt bind actual clang version, source
hashes and binaries. The rebuilt signed bridge is byte-identical to the shipped DLL;
the unsigned bootstrap matches its final pre-bundle-signing build. Fixtures execute
real x86_64 redirects, original callbacks, RIP-relative relocation, positive/negative
byte guards and conditional data restoration on this workstation through Rosetta.
They do not replace the actual game-selection tests.

Data preparation uses tools/frostpunk_custom_locales.py and the narrow LNGP/archive
codec in tools/frostpunk_language_pack.py. The original DAT prefixes are retained;
only the English fallback payload is extended, a new pack is inserted in hash order,
and project.configbin appends the independent identity and explicit font rules.
independent-guid-v1/build.json binds the current common archive; independent-guid-v2/
build.json binds the final localization archive. Historical slot-borrowing candidates
are rejected evidence and must never be used as active recipes.

Freeze a verified task app with tools/build_ru_vn_package.py. It independently checks
all untouched files and symlinks, original DAT prefixes and accepted data hashes.
The current package is frostpunk-russian-vn-1.6.1-independent-v5.zip. Its manifest,
ZIP hash, native build receipt, installer rollback/reinstall evidence and scoped
runtime receipt live in binding-vn-20261101/delivery-v5/.

The delivered installer stages every file, checks exact source/target hashes and
modes, journals successive replacements and retains a sibling checksummed backup.
The verification harness uses the actual ZIP installer and task-owned app, resets
only its known files to verified originals, fails immediately before replacement11
(after10 real writes), checks the complete rollback and primary signature, then checks
first installation and an unchanged repeat. This is exception rollback, not an
atomic filesystem transaction: process/power loss can require backup recovery.

Stock SDL2/hidapi framework layout already fails modern strict bundle validation.
No vendor framework is repaired. Signature verification checks primary code using
--ignore-resources; manifest guards separately check every bundle file and symlink,
including the preserved original executable. The runtime engine additionally passes
strict standalone-code verification and a signing-metadata-only byte comparison. The local ad-hoc identity makes no
publisher or notarization claim. Full campaign/DLC/layout QA remains unrun.
