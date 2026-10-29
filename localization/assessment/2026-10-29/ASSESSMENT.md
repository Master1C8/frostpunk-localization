# Frostpunk standard-localization assessment

Assessed on 2026-10-29. Status: **complete scoped preliminary assessment; whole-game
feasibility and effort remain conditional**. Canonical folder:
`/Users/antonkrutov/Desktop/frostpunk`.
Actual model: **GPT-6.1 Sol / OpenAI / high**, verified from current session/turn metadata
and explicit configuration. No workers, model pilots or translation services were used.

Standard localization has a credible resource path: this build's text tables are
editable, all original tables round-trip exactly, and rebuilt localization archives
read back correctly. The principal unresolved gate is the real game loader/renderer.
A complete 19-language release is **high-complexity work**; a first language using
already supported Latin characters has **moderate technical complexity**, with a
large editorial workload. These are evidence-based judgments, not calibrated hours.

## Scope and evidence

The owner selected standard localization. The installed GOG macOS x86_64 build has
content version **1.6.1**, confirmed in `version.bin` and `project.configbin`. The app
bundle separately reports **1.1.1 / 20201216.0**. Assets include the three DLCs.
Windows is not installed/tested and must not inherit the macOS findings.
The source is the installed **English** LANG table, not another locale's translation.

The extraction handoff is `localization/ASSET_HANDOFF.md`. Its accepted scope is all
31,354 indexed resources and exact conversion/classification of the stored LANG table.
That is sufficient for this scoped volume/engineering assessment. It does **not** pass
the whole-game source gate: live consumer reachability, text-bearing media and certain
mixed credits/engine fields remain open. A complete priced localization commitment
would require that repaired handoff (`asset-handoff-required` for that broader scope).

### Measured resource coverage

| Family | Delivered scope | Remaining uncertainty |
| --- | --- | --- |
| Archive resources | 31,354/31,354 entries, 25.334 GB decoded; exact hashes and mappings | Complete archive export does not prove complete translatable-text coverage |
| Localizations | 20 resources, including 16 complete stored LANG tables | Legacy language completeness and active locale selection differ |
| Common/font resources | 7,149 resources; all 20 binfonts structurally parsed | Actual fallback, glyph identity, shaping, layout and loading |
| Templates/cache/scenes/sequences | 17,096 resources, original bytes exported | Full typed consumer graph and live-versus-stale content |
| Textures | 4,149 logical resources; three verified DDS/PNG sample conversions | Number of unique text-bearing designs is unknown; not visually reviewed |
| Sound/video | 1,981 Ogg sounds and 30 Ogg videos exported | Burned-in text, voice/transcript scope and actual timing not reviewed |
| Animations | 929 exported records | No separate prose volume inferred |
| Native bundle files | Original resource hashes retained | `Assets.car`/code-owned visible text not exhaustively decoded |

The archive-family totals reconcile to the single 31,354 denominator. Historical
archive/cache versions are not additional independent text units. No words were
inferred from file sizes, filenames, game duration or a sample.

### English-table volume

| View | Records | Exact distinct values | Words | Characters |
| --- | ---: | ---: | ---: | ---: |
| All stored records | 23,475 (23,445 nonempty) | 14,383 | 212,743 raw whitespace words | 1,236,864 |
| Working display/mixed candidates | 22,418 | 13,792 | 202,815 prose words; 203,948 with controls | 1,150,831 prose characters |
| Held legacy/demo/credits records | 486 | 380 | 5,403 prose words | 34,357 prose characters |
| Preserve-exactly values | 571 | Included only in all-stored view | Not charged as candidate translation | Exact source locks |

The 22,418 occurrences remain context-distinct review units. Their 13,792 exact-text
values permit candidate wording reuse, but the same spelling in different choices,
scenarios or speakers must remain separately reviewable. Repetition is **38.48%**
by candidate occurrence count; it is not a 38.48% discount on every project stage.
The exact-distinct candidate raw-word view is **166,621 words**, separate from the
occurrence-weighted total. Held records need reachability/name/legal decisions and
are neither silently discarded nor mixed into an accepted translation denominator.

Word algorithm: Python Unicode whitespace splitting. "Prose" removes recorded
placeholder/format/icon spans and subtitle cue indices/timestamps. This is an English
workload measure, not a universal linguistic word tokenizer. Counts include stored
conditional variants; no generated Cartesian combinations are billed as new text.

`js-tiktoken` **1.0.21**, **o200k_base**, decoded values joined by one LF:
**291,895** tokens for all stored values; **272,602** for candidate values;
**218,266** for exact-distinct candidate values. These are local source-volume counts,
not model-request usage, cost or a forecast of the required review traffic.
For 19 locales, 272,602 × 19 = **5,179,438 source-volume tokens** before glossary,
context, target text, editing, audits and repair work. Do not price that as the project.

The candidate prose volume exceeds 200,000 words. The source glossary therefore needs
an individual scope plan under current VN Revival rules; the usual 100–600-entry range
for smaller games must not be extrapolated automatically.

## Existing localization and reuse

The [official Steam listing](https://store.steampowered.com/app/323190/Frostpunk/?l=english)
and this build's enabled-languages table identify 12 official languages: English,
French, German, Spain Spanish, Polish, Russian, Simplified Chinese, Brazilian
Portuguese, Turkish, Italian, Japanese and Korean. They are excluded from new VN
Revival translations. Spain Spanish does not exclude Latin American Spanish.

The eligible catalog set is **es-419, zh-TW, th, vi, id, uk, ar, cs, hu, nl, fa, ro,
hi, fil, el, bg, sr, sw, he**. Runtime identifiers for added languages are not yet
assigned. Native locale selection is preferable if its custom-pack path can be proven.

All installed official LANG files are exported, but exact ID matching reveals missing
and extra keys versus English. For example, German lacks 883 English keys, Russian
881 and Brazilian 1,523. This does not prove visible untranslated content: fallback,
legacy/versioned IDs and reachability need investigation. Another locale's text is a
technical reference, never the semantic source for new wording.

| Existing work | Verified evidence | Reuse/remaining decision |
| --- | --- | --- |
| Installed Arabic table | 9,771 rows; 9,734 matching English keys; 13,741 English keys absent | Disabled in the 12-language project table; incomplete legacy technical reference, not an official completed localization |
| Installed Farsi table | 10,659 rows; 10,618 matching English keys; 12,857 English keys absent | Same limitation; script data/engine strings do not prove runtime RTL support |
| [Traditional Chinese project](https://github.com/ksp-amosa/Frostpunk_CHT) | Author documents replacement DAT/IDX files and conversion from official Simplified Chinese | Technical precedent only; this build, coverage, current quality and wording reuse rights unverified |
| [Ukrainian project](https://steamcommunity.com/sharedfiles/filedetails/?id=2858456688) | Authors describe a game/DLC patch with Steam/Epic variants and English selection | Primary project claim, not our artifact/runtime verification; no target wording credited as reusable |
| [Czech project](https://hernipreklady.cz/seznam-prekladu/frostpunk) | Team reports translation v1.18 for game 1.6.2, Steam/GOG, with completed additional content | Newer game-version claim than the installed macOS 1.6.1; compatibility, rights and editorial evidence not verified locally |

This is targeted research, not an exhaustive census of every community language.
No community patch was installed or executed; no existing translation was imported.
The card/copy work is already completed and separate from the remaining localization.
No matched accepted-throughput history was established for this build and workflow;
historical genre or published-project counts are not a calibration rate.

## Literary and linguistic difficulty

A reproducible sample was read in full: **162 records / 5,127 raw words**, or **0.69%**
of stored records and **2.41%** of raw words. Selection covers catalog families,
first/last/longest candidate values, complete identified quotation/encounter groups,
timed intros and the credits block. Exact IDs and hashes are in
`localization/source/statistics.json` and `literary-sample.jsonl`. Unread source is
not treated as editorially reviewed or free of special mechanics.

| Dimension | Difficulty | Source evidence and resulting work |
| --- | --- | --- |
| Syntax/context | Moderate–high | IDs 4411 and 12706 combine scenario conditions, narrative claims, quantitative consequences and warnings; reconstruct context and check each branch |
| Voice/register | Moderate–high | ID 18755 uses a wry first-person expedition voice; ID 20297 uses rhetorical contrast; preserve the difference from administrative UI |
| Terminology | High consistency burden | Heating, work safety, medical states, law/faith/order, buildings and DLC-specific production recur across tooltips, quests and events; requires a shared source/locale glossary |
| Literary form | High for identified groups; full extent unknown | IDs 18777–18779 combine First Folio quotations and a signed letter; four intros use deliberate rhythm and rhetorical fragments |
| Wordplay/culture | Moderate–high where present | IDs 3569–3573 stage an unfamiliar French term and misunderstanding; adapt the encounter as a group without explaining it early |
| Text mechanics | High validation burden | 99 conditional-text records, 1,243 records containing placeholders, 840 cinematic fragments, 59 timed cues and inline icon/spacing instructions |
| Locale grammar | Varies; substantial | ID 19125 uses person(s), and many values inject names/counts/lists; natural inflection/agreement needs per-locale complete-phrase checks |

Seven registered risk groups cover conditional prose, dynamic grammar/icons,
conditioned cinematic fragments, timed subtitles, First Folio, the station encounter
and credits. `special-scenes.json` records exact IDs, dependencies, invariants,
positive/negative scenarios and gaps. It is a **partial discovery registry**, not a
claim that no riddles, hidden clues or further literary groups exist. Locale adaptation
decisions have not been authored; those follow the approved glossary later.

## Technical feasibility

### What passed

- Every stored LANG parses/builds to the original bytes, including legacy key bytes.
- Local no-op and synthetic archives preserve the original 20 resource identities and
  read back exactly. The multilingual synthetic label survives UTF-16 encoding and
  larger payload sizes. This exercises our writer/reader, not Frostpunk's loader.
- Glyph tables, atlas-page boundaries and trailing metrics account for every byte in
  all 20 binfonts. Page-255 sentinels are excluded from drawable coverage.
- Real texture samples can be converted to ordinary DDS/PNG without changing their
  DXT5 payload. Unknown layouts are refused, not guessed.

The game uses LiquidEngine, custom bitmap fonts and serialized language-pack data.
Its executable exposes language-pack font fields including TrueType binary, scaling,
offsets and line spacing, plus Arabic/Persian formatter strings. This is a promising
native integration lead, not proof that a usable pack can be loaded or that its RTL
implementation works. Existing active Chinese/Japanese/Korean configurations also
show font replacement is language-specific; a filename alone is not fallback proof.

| Target group | Static evidence | Current gate/remaining work |
| --- | --- | --- |
| Basic Latin: es-419, id, nl, fil, sw | Sample ink available somewhere in shipped fonts | Moderate integration risk; verify the actual small-text/title roles, long text and native language selection |
| Added Latin: cs, hu, ro, vi | Czech/Hungarian samples covered somewhere; Romanian lacks 4 sample characters and Vietnamese 27 | Verify role bindings for cs/hu; repair ro/vi fonts and test Vietnamese marks at actual size |
| Cyrillic: uk, bg, sr | Russian provides a related path, but Ukrainian/Serbian additions have gaps | Bulgarian sample is covered; Ukrainian/Serbian need added glyphs and correct role bindings |
| Traditional Chinese: zh-TW | Tested Traditional Han sample has ink in CJK-capable fonts | Verify final corpus coverage and chosen font roles; Simplified support is not a Traditional-language pass |
| Arabic/Persian: ar, fa | Partial legacy tables, Arabic glyph data and formatter hooks exist | RTL, joining, punctuation, numerals, placeholders and small fields remain unverified; tested Arabic/Persian ink exists but is not a shaping pass |
| Hebrew: he | Tested Hebrew letters absent across all shipped fonts | New font data plus bidi/layout proof required |
| Greek: el | Tested Greek letters absent across all shipped fonts | New glyph data and role integration required |
| Hindi: hi | Tested Devanagari letters/marks absent | Font data plus shaping/reordering/line-layout proof required; high engineering uncertainty |
| Thai: th | Tested Thai letters/marks absent | Font data plus combining-mark placement and wrapping proof required; high engineering uncertainty |

Exact per-locale samples and per-role missing-codepoint lists are in
`localization/probe/feasibility-matrix.json`. Samples are not final corpus coverage.
A drawable record can still contain the wrong image; actual glyph identity and
readability remain visual checks. No language is declared impossible, dropped,
transliterated or cleared for mass translation on this static evidence.

No game, installer or mod was launched. No archive was installed and no saves changed.
The real loader, language selector, shaping/bidi, wrapping, clipping and next-state
progression are **not-run**. Consequently, the shared renderer-feasibility gate has
**not passed for any of the 19 locales**. Windows and newer Steam/GOG versions need
separate source identities and probes.

## Remaining effort, time and cost

| Stage | Measured scope / dependency | Estimate status |
| --- | --- | --- |
| Shared extraction | 31,354 indexed records exported and verified | Completed/sunk; not charged again per language |
| Shared source/consumer completion | 23,475 table records; 4,136 IDs lack the inspected reference form; 1,401 unresolved plausible reference-key candidates | Unestimated; byte matches are not complete runtime reachability |
| Shared glossary/character preparation | >200k candidate prose words; roster and recurring concepts not yet fully analyzed | Individual glossary plan required; no invented entry count or rate |
| Shared native pack/renderer tooling | 20 font roles/assets, 19 locale configurations, multiple script requirements | Conditional; resolve one bounded native loading probe first |
| Per-locale translation/editing | 22,418 context-distinct candidate occurrences; final source scope still pending | Large workload; no matched accepted units/hour evidence |
| Per-locale special adaptation | Seven known groups; includes 99 conditional records and 59 cues | Incomplete discovery; do not count the same words twice in ordinary/adaptation work |
| Editorial acceptance | Standard source/locale glossaries each require two complete clean coverage layers; game text requires one full semantic audit and independent dependency/delta review | Exact process required; no extra fictional audit passes or throughput assumptions |
| Fonts, artwork, QA and packaging | Shared script work once; final font coverage, text-bearing designs and platform scenarios separately | Unpriced; image-design count, runtime path and Windows build missing |

No defensible low/base/high **hours, calendar duration or money total** can be computed
from the present evidence: accepted-throughput calibration, a finished source/media
scope and renderer repair measurements are absent. Unknown stages are not zero.
No universal words/hour, RTL multiplier, cache-hit percentage or arbitrary contingency
was applied. API rates were not needed for this complexity-only assessment, and no
actual charges were inferred from tokens. A source-volume total is not an API invoice.

The remaining-work formula is shared source/tooling once + incremental locale
translation/adaptation/review + shared script/font work once for its beneficiaries +
nonoverlapping platform QA/packaging. Calendar time follows those dependencies and
currently authorized execution, not an assumed number of parallel agents.

## Finite next actions

1. Use the existing isolated synthetic archive to establish a safe actual loader and
   language-selection probe on macOS. Runtime installation/launch needs its applicable
   owner authorization and save protections. Verify the ordinary Latin UI path first,
   then the hardest sample for each different renderer requirement; do not infer all
   script support from one successful label.
2. Test one concrete font-generation/native-pack route for missing glyphs. Validate
   Greek/Hebrew/Thai/Hindi separately and test Arabic/Persian joining/bidi, not only cmap.
3. Close the named source gaps: live consumer graph, the held credits block, image/video
   text inventory and language-dependent assembly groups. Keep the current exports.
4. Obtain and pin the Windows build before offering Windows compatibility or a shared
   cross-platform installer design.
5. After source and feasibility gates, measure a separately authorized bounded pilot
   using a short UI family, one full dilemma group, one long artifact/verse group and
   one subtitle group. Use actual stage time/usage and accepted IDs to calibrate any
   later schedule/cost range. No pilot or mass translation has been started here.

The assessment is finished for its declared preliminary scope. Mass glossary or game
translation should wait for the applicable source and in-game rendering gates.

## Measured task usage

`usage.json` records the nonoverlapping cumulative telemetry delta for this research
request through **2026-10-29 04:23:52 UTC**: input **13,663,462**, including cached
input **13,516,416**; output **59,967**, including reasoning **21,282**; total
**13,723,429**. This is mixed coordinator research/tooling/assessment/reporting usage,
not translation throughput or a monetary charge. No subagents were used. The later
reporting, Git delivery and final-answer tail are explicitly unmeasured.
