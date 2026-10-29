# Frostpunk localization project

Standard-localization asset research for Frostpunk, GOG macOS x86_64 content version
1.6.1 (the app bundle separately reports 1.1.1 / 20201216.0).

- Current assessment: [ASSESSMENT.md](localization/assessment/2026-10-29/ASSESSMENT.md).
- Extraction handoff: [ASSET_HANDOFF.md](localization/ASSET_HANDOFF.md).
- Current status: [CHECKPOINT.json](localization/CHECKPOINT.json).
- English glossary: [glossary.json](localization/glossary/glossary.json), with [review report](localization/glossary/REPORT.md).
- Runtime checkpoint: [REPORT.md](localization/probe/runtime-control-20261029/REPORT.md).
- Hidden VN Revival card: record 22, slug `frostpunk`.

The isolated English title screen was confirmed on 2026-10-29. The owner then
requested skipping the remaining package-loading and font-rendering checks.
Those checks remain unverified; the original installation and saves are unchanged.
The stopped test copy and native evidence remain in ignored `localization/runtime/`.

The installation and saves remain unchanged. All 31,354 indexed resources were
exported into `localization/assets/`. Large bitmap fonts and textures use lossless
`.zst` storage; they can be decoded with `zstd -d --stdout <file.zst> > <new-file>`.
Original decoded and stored-file hashes are recorded separately in the receipts.
Three representative DXT5 resources also have DDS/PNG conversions under
`localization/converted/`; conversion is not visual acceptance.

Extracted proprietary resources, large byte ledgers and generated probe archives
remain in the canonical project but are excluded from Git. Committed manifests,
hashes, tools and reports reproduce them from the owner's installation. No model,
third-party translation service or downloaded mod was used to generate translations.

## Reproduce the verified extraction

Requirements: Python 3.9+, Pillow, zstd 1.5.7 with its existing macOS library at
`/opt/homebrew/lib/libzstd.dylib`. Token counting separately uses the installed
`js-tiktoken` 1.0.21 in canonical SiteForMods; no model request is involved.

```sh
python3 -B tools/frostpunk_assets.py inventory --output localization/discovery
python3 -B tools/frostpunk_assets.py extract --output localization/assets --archives localizations
python3 -B tools/frostpunk_assets.py extract --output localization/assets --archives templates archives scenes sequences
python3 -B tools/frostpunk_assets.py extract --output localization/assets --archives common textures-s3 animations sounds videos custom_localizations voices --compact
python3 -B tools/inspect_fonts.py
python3 -B tools/prepare_source_handoff.py
python3 -B tools/trace_consumers.py
python3 -B tools/register_special_cases.py
python3 -B tools/build_feasibility_matrix.py
python3 -B tools/convert_texture_samples.py
python3 -B tools/probe_roundtrip.py
node tools/count_source_tokens.mjs
python3 -B tools/validate_source.py
```

Reconcile current input hashes and preserve prior accepted snapshots before reusing
these commands. Existing differing extracted files are rejected, not overwritten.
The initial investigation extracted six small fonts before the compact export;
those six remain raw. A fresh compact export may instead store them as `.zst`.
Decoded bytes and counts must match; actual receipt storage paths/hashes can differ.
The source formatter and consumer maps are partial research, and the scripts do not
produce a translation-ready whole-game handoff or a playable localization.

## Independent Russian text localization

The owner requested an independent Russian localization from English, excluding
video and texture editing. This specific local task is authorized despite the
existing official Russian localization. It does not change the game's official
language facts or authorize site publication. Scope and native language identity
are recorded in `localization/locales/ru/config.json`; current progress remains in
the shared checkpoint. Standalone subtitle text inside LANG is included; no video
bytes will be edited. Official Russian wording is not a translation source.

Source preparation is not yet accepted. The proposed twelve source-glossary roster
additions are in `localization/glossary/readiness/2026-10-29/ru-source-proposal/`.
They are unapplied drafts: existing 316 entries and all nineteen locale layers
remain unchanged. The exact patch and impact plan require protected-source
authorization. Census reconciliation, credits classification and text-consumer
completeness remain separate open requirements; this proposal alone closes none
of those gates.

The following bounded diagnostic checks the extracted English table, the L10n
name-pool/ID prefix and the recorded serialized-reference ledger:

```sh
python3 -B tools/audit_text_catalog.py --self-test
python3 -B tools/audit_text_catalog.py --output localization/source
```

The report finds 23,820 metadata identities, 546 absent from English, of which
358 have recorded byte references (2,640 occurrences). It does not establish
runtime reachability or permission to invent missing English wording. It also
records 201 English keys absent from this metadata pool and 632 Russian-only
keys; none of the latter has a recorded reference under the existing bounded
scanner. That absence is not proof they are unused.

Of the metadata-only keys, 336 occur in current `common` resources; the references
are not confined to versioned `archives`. Current resource presence still does
not establish whether a particular field or branch is displayed.

The large gap ledger stays local and is addressed by its content hash. The report
is committed by replacing its summary only after the immutable ledger exists;
failure between writes can leave an unreferenced ledger, while the prior report
remains valid. The regression injects failure before summary replacement and
checks preservation and retry. It does not exercise a game loader or power-loss
durability. The original installation is currently absent; this diagnostic uses
receipt-verified extracted assets and does not refresh installation-integrity
claims or runtime acceptance.
