# Frostpunk extraction handoff

Date: 2026-10-29. Canonical folder: `/Users/antonkrutov/Desktop/frostpunk`.
Scope: every record in the installed GOG macOS build's 12 archive indexes, plus
localized string-table parsing, source classification and bounded static probes.
Game content version: **1.6.1**. Bundle metadata: **1.1.1 / 20201216.0**, x86_64.
The Last Autumn, On The Edge and The Rifts metadata and text are present.

## Verified delivery

- All **31,354 archive records** exported with original names, hash identities,
  offsets, sizes and compression flags preserved in the source inventory.
- **25,333,984,165 decoded bytes** represented by **10,195,653,401 stored bytes**.
  Fonts/textures use lossless zstd where indicated; other files remain raw.
- Every stored output hash verified against its extraction receipt. All **49**
  inventoried original resource files were rehashed and remain unchanged.
- All **16 LANG files**, including incomplete legacy languages, parsed completely
  and rebuilt byte-for-byte. Ordered row JSON preserves IDs, duplicate occurrence
  capability, source byte spans, UTF-16 code-unit lengths and 17 English legacy keys.
- All **20 bitmap fonts** structurally parsed: version-9 headers, 4096-wide atlas
  pages, all 32-byte glyph records and the exact tail. Per-role/script sample
  coverage excludes page-255 sentinels and empty ink rectangles.
- All **4,149 texture resources**, **1,981 Ogg sounds**, **30 Ogg videos**,
  **929 animation records**, **6,327 template records**, **10,616 archive/cache
  records**, **152 scene resources**, **1 sequence resource**, **7,149 common
  resources** and **20 localization resources** are exported. Two archives are empty.
- Three representative single-mip DXT5 textures converted to editable DDS and PNG;
  their compressed pixel payloads and decoded dimensions verified. Other custom
  texture formats retain exact raw bytes; no visual review is claimed.
- Isolated no-op and synthetic localization archives rebuilt and read back across
  all 20 payloads. The synthetic sample changed one menu label, preserved every key
  and every unrelated value, and exercised multiple scripts in UTF-16.

The main extraction receipt consists of these three files under `localization/assets/`:
`extraction-localizations.json`, `extraction-templates-archives-scenes-sequences.json`,
and `extraction-common-textures-s3-animations-sounds-videos-custom_localizations-voices.json`.
Earlier `*-selected.json` receipts describe preliminary subsets, not additional assets.
Never sum those preliminary subsets into the final resource denominator.

## Source and exact preservation

`localization/source/english-occurrences.jsonl` supplies all 23,475 original records,
with stable `english.lang:<ordinal>` IDs, original key/value byte spans, roles and
protected control spans. `preserve-exactly.json` supplies the ordered technical keys,
whole-value locks and formatting spans. Keys are immutable, including legacy 0x92
and 0x96 bytes. Every non-LANG binary is currently opaque/preserve-exactly for
text-only editing; translating strings discovered inside a binary is prohibited.

Historical roles at the initial extraction handoff: 20,942 display candidates; 1,476 mixed display/control candidates;
571 preserve-exactly records; 485 held legacy/demo/display records; one held credits
block. "Display candidate" describes a typed localization value, not demonstrated
runtime reachability or final editorial acceptance. Deprecated markers do not prove
an entry is unreachable. Credits need a dedicated fine-grained names/legal parser.

Current October 31 classification supersedes those historical role totals:
**20,955 display**, **1,716 mixed**, and **804 preserve-exactly** records.
All 485 previously held values were read: 240 status/layout placeholders stay
exact; 245 prose values are editable with 239 exact status prefixes. These
245 values now have Russian drafts under `legacyProseDecision` in the checkpoint.
No original source content changed,
and no runtime visibility or whole-source acceptance follows. Credits use
their existing 201-span names/legal preservation contract. Reproduce with
`python3 -B tools/prepare_source_handoff.py --source-only`; current evidence is
`localization/source/classification-delta-20261031.json`.

`consumer-references.jsonl` records exact byte matches of serialized `01 @key NUL`
references. Known keys bind to 19,339 English IDs. This is supporting consumer evidence,
not a complete grammar parser. Unmatched IDs are not declared unused. Marker-like
binary noise is excluded from candidate missing keys by the owning scanner recipe.

The catalog metadata addendum now decodes all 23,820 records through EOF and
reconstructs the complete 4,647,239-byte `l10n.bin` exactly. Metadata binds by
numeric identity; name-table ordinal pairing is incorrect. All 46 custom
annotations and their corresponding English/Russian fields were read. They
supply contextual notes, tags and unit hints; the 546 catalog-only identities
still have no stored English LANG value, and none has a custom annotation.
The two fixed metadata blocks remain uninterpreted and exact. Their sole
nonzero byte is enumerated in the scan. Optional date-shaped metadata does not
resolve the gameplay calendar formatter. No source IDs, roles, original values
or source inventory fingerprint changed. See
`localization/source/review/catalog-metadata-20261031/current-decision.json`.

The native source companion is now recorded in
`localization/source/native-text-inventory.json`, bound to the original executable
fingerprint retained in clone-preflight. It enumerates 26,968 nonempty UTF-8
physical pool segments and 131 UTF-16 segments; these counts include identifiers,
paths, formatting and diagnostics and are not translation-unit counts. The saved
name format `Saved game %3d`, `FEEDBACK`, ordinal suffixes and other native values
need consumer/role adjudication before whole-text acceptance. Nine shared suffix
views with 27 direct LEA byte candidates are separate context components. Indirect
pointers and complete runtime visibility remain unverified. All 2,640 selected
catalog-only references were checked against 198 resource hashes and byte spans:
353 keys have current-resource matches, five historical-only matches, and 188 no
such match. Their absent English values are not invented or taken from another
locale. The existing 23,475 LANG records and source fingerprint are unchanged.
No executable text patch has been produced. See
`localization/source/review/native-source-inventory-20261101/current-decision.json`.

## Handoff entry gates

| Gate | Status | Meaning |
| --- | --- | --- |
| Archive extraction and provenance | passed | Every indexed resource is exported and hash-verified |
| Complete stored LANG-table conversion | passed | Counts, spans, keys and original byte identity verified |
| Scoped table-volume assessment | passed | Counts refer only to the declared stored/candidate scopes |
| Whole-game source/consumer completeness | needs-review | Reachability, hardcoded text, embedded image/video text and full consumer semantics remain open |
| Special-scene discovery | partial | Eleven risk groups registered; no exhaustive absence claim |
| Rebuilt archive game-loader acceptance | not-run | Local read-back is not the real game loader |
| Script/font/layout runtime feasibility | not-run | Static coverage is not shaping or visual acceptance |
| Ready for source glossary or mass translation | no | Resolve the applicable source and renderer gates first |

## Precise remaining source work

1. Decode the relevant template/config consumer fields sufficiently to settle live
   versus legacy records and complete reachable cinematic/conditional groups. Preserve
   every unrelated operand, state flag and resource identity.
2. Review exported UI/tutorial/environment artwork and videos for embedded text;
   count actual unique text designs and variants. All textures are extracted, but
   no complete text-bearing-image inventory or video visual review exists.
3. Resolve code-owned lookups, the six Lua resources and native `Assets.car` content
   relevant to visible text. Shader/renderer bytes are exported but not a prose corpus.
4. Establish a safe new-language selection path and perform owner-authorized real
   loader/rendering probes, including representative small UI and progression.
5. Reconcile a Windows installation separately before claiming Windows compatibility.

## Reproduction and tools

Use `README.md` and the scripts under `tools/`. The vendored Frostract, Frostlang and
Frostexture sources are pinned MIT-licensed format references; they were not executed.
The new parser uses this build's `.str` name maps rather than an unrelated FPHook log.
The public binfont converter was read for format research only; its source is kept
outside Git because redistribution permission has not been established.

`tools/validate_source.py` exercises output/input hashes and positive/negative
preservation cases. Its exact boundary is recorded in `localization/source/validation.json`.
No game launch, mod installation, translation, glossary, publication or deployment
was performed. The separate assessment reuses this delivered handoff without
re-extracting assets.
