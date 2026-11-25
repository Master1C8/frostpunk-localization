# Frostpunk Serbian text handoff

**Current state (2026-11-25)**\
Serbian Cyrillic, Ekavian · `sr` · Српски · VN Revival slug `frostpunk`\
Source English · GOG macOS x86_64 content 1.6.1 · standard localization · partial special-scene preparation

This fresh CLI session was verified as OpenAI `gpt-6.2-sol`, medium reasoning, from its own rollout's `session_meta` and `turn_context`. Session ID `01a20f02-5b20-7a01-872c-5343a0bf80ac`, turn ID `01a20f02-6298-7251-9fe5-319ffd7394ba`. Serbian wording was authored directly here from the source and approved glossary. There was no pre-existing authored Serbian game-text batch in this locale directory.

## Coverage and restore point

| Stage | Status |
| --- | --- |
| scope | Pinned to the owner's Serbian text-only authorization and canonical checkout. |
| probe | Owner-deferred. Renderer feasibility remains unverified. |
| source | Verified for the declared text inventory of 23,475 ordered LANG records and four native display units. |
| glossary | Existing approved Serbian layer verified against English and its current 328-ID source order. The saved evidence covers two clean historical self-review layers for 316 retained entries plus two clean bounded self-review layers for the 12 additions. |
| translate-edit | In progress at special-scene preparation. 364 changed visible LANG records, 15 exact-value dispositions within prepared groups, and four authored native display values. 22,307 visible LANG records remain. Ordinary contextual packets await complete special-scene decisions. |
| editorial | Full semantic audit, adjudication, mandatory regression review, immutable correction closure and independent review pending. The special-scene author edits do not count toward that full audit. |
| resources | Font, glyph, shaping, layout, bidi, texture and video work deferred. |
| package | Final language resources and release packaging deferred. |
| runtime | Not run. |
| screenshot-upload | Not run. |
| screenshot-review | Not run. |
| delivery | Partial source handoff. Canonical integration is owned by the parent coordinator. |

- Source protection checks cover 804 whole-value locks. The visible source denominator is 22,671 LANG records plus four native units. Credits and each subtitle track are LANG records within that denominator. Their nested spans and cues have separate coverage.
- The registered special-scene union has 2,283 distinct LANG IDs. Prepared and mechanically checked are 379 dispositions, including the exact-value dispositions above. The remaining 1,904 IDs are in `FP-DYNAMIC` and `FP-CINEMATIC`. The receipt lists pending IDs in source order, including any special-case context whose value is protected.
- The complete pending and authored ID lists, per-case memberships, native IDs, source hashes, glossary evidence, authored-file hashes and in-memory LANG hash are in [the verification receipt](../../../dist/cli-parallel-20261125/sr/text-verification-f9aff6accf5948d4.json). SHA-256 `f9aff6accf5948d442b9f4b5c2c2db32801bb5e83438b85c61ca64a1e0c3afd8`.
- Run `python3 -B verify_text.py` from this directory. It reuses the shared parser, preservation, credits and subtitle validators, checks the exact packet memberships and compiles and reads back the partial LANG in memory. Two consecutive final verification runs produced identical receipt bytes. This evidence establishes deterministic text preservation only.

## Prepared wording and author decisions

| Case | Authored coverage and decision |
| --- | --- |
| FP-COND | All 99 registered records. Preserve predicate and branch identity, including the original malformed condition at `english.lang:22371` and literal `\|else\|` at `english.lang:8473`. Maintain differences between optional, likely and certain strikes. Use branch-local endings for scenario nouns. Read the ordinary parent fields alongside these records when their contextual packets are authored. |
| FP-DYNAMIC | All 26 date/month records, all 40 exact New London uses including the expected city name, and the three-field prototype intro. Long month names use lowercase date genitives. Exact date format records and the four source angle annotations stay in place. Standalone month use, unknown annotation substitution types and actual user-input normalization remain unchecked. |
| FP-CINEMATIC | Five complete baskets, General, FaithGeneral, OrderGeneral, NeutralGeneral and DLC3. 177 dispositions, including 12 exact historical years. Reused wording has explicit stable-ID bindings. The On the Edge lesson joins in typed order 1379, 1378, 1377. Where `{cityname}` may inject a free-form name, use a nominative label with a separator or a grammatical head noun. Remaining baskets require review before ordinary work. |
| FP-SUBTITLE | All four tracks and 59 cue bodies. Preserve source pairing, cue order and timestamps. Keep Euphemia's identity and company attribution and retain the distinct retrospective voices. Subtitle fit and playback are deferred. |
| FP-CREDITS | All 139 unique editable source captions authored across 201 spans. Names, legal text, formatting and padding stay source-exact. Credit fitting is deferred. |
| FP-FOLIO | All three records. Keep the historical quantities, distinct quotations, first-person closing quote and the signed letter. Henry Wetherby's wording uses forms that establish no gender. |
| FP-TRAIN | All five records. Use the approved Крев-неж and keep the scouts' uncertainty and their suspicion of a joke. The site-name placeholder is exact. |
| FP-AUNT-BERTHA | All eight records. Retain two plausible mechanical phrases, two absurd phrases and the conditional possibility of a code. The underlying letters are unspecified, so there is no claim of Serbian cryptographic equivalence. |
| FP-PLACEHOLDER-VERSE | All six records. Maintain the missing-text marker in verse, tonal incongruity, counter and Roundups gate. |
| FP-REACTION-ALLUSIONS | All five records. Preserve the beep, question, collective imperatives and first-person animal metaphor without adding an attribution. |
| FP-CN-GREETINGS | Both records. Distinguish the earth-pig and metal-rat years and preserve 11 bit studio attribution. The Photo Mode template is receipt-bound; its physical bytes and display are unverified here. |

Native wording is in `native-text.json`. The four IDs and values were rechecked by statically decoding the byte-pinned original executable. The game and installer were never started. Native slot capacity, fallback selection and presentation remain deferred.

## Shared prerequisites and integration notes

- SiteForMods read-only CLI commands `glossary guide`, `glossary work frostpunk sr` and `glossary check` verified current glossary structure. The English parsed fingerprint is `eb81a152e9e07c75a3cd533def8b64025b8e005144b56f8405e7b85196de79aa`. The Serbian layer fingerprint is `15d3e3ddc2201bb5b42a5d391eaddb754143e044ef41c8cb18a124af67a63ba5` using the project compiler's UTF-8 JSON encoding. It matches the local project snapshot and the exact accepted baseline plus extension.
- The protection manifest's `sourceRowsSha256` refers to the unclassified `english.rows.jsonl` representation. That generated file is absent locally. The canonical parser and extraction serialization reproduced its exact SHA-256 in memory from the pinned English LANG. The classified `english-occurrences.jsonl` has its own pin.
- Six shared dependencies are absent from the working checkout: four intro movie files, the Folio illustration and the Photo Mode template. Their hashes and paths match historical extraction receipts, which are reused for the bounded text work. The serialized subtitles and the original English greeting fields are present. The detailed report identifies which dependencies were verified from physical bytes and which remain receipt-only.
- Current `localization/project.json` SHA-256 `a5ef0a536d8e5c5006a3d83fad2937cfb202e38300fe1cb092949f2056f03f5a` matches Git HEAD at the check and differs from the historical Russian readiness receipt's project hash. The installed prompt and audit workflow revisions also differ from the historical hashes recorded in `project.json`. The current revisions were read and are listed below. These differences are metadata drift; the canonical source inventory, registry, preservation manifest and applicable source-role evidence match the pinned bytes.
- An initial direct call to `tools/validate_source.py --preservation-only` ran its text regressions and a static legacy bitmap census assertion, then failed when it attempted to write its default report under shared source. The census check was outside the owner-authorized text scope. The shared report's timestamp predates this run. The locale-local verifier uses the text validators directly and writes its report within the Serbian output directory.
- Existing historical source defects and consumer uncertainties remain in the shared source evidence. No canonical project file, SiteForMods layer, Git metadata or other locale was changed by this handoff.

| Current process reference | SHA-256 |
| --- | --- |
| `~/.codex/instructions/game-localization-prompt.md` | `d32a7f54b3a0634fb31b1c510249eb219e101076cd41cef140636b435e3bae4e` |
| `~/.codex/instructions/game-localization-audit-workflow.md` | `3fa62673e36744beab611c70ae3720ccbfc15ce39e7443db7cd97dbfeaa9a129` |
| SiteForMods shared `ROUTING.md` | `75fac761503c8cfdeee6281629fa158ce6661f8acaf02e225cee4a66861aa093` |
| SiteForMods shared `CHECKPOINT.md` | `fdb88111908321723457532f3e282ac71af8748723db955d6fd21cc3c6ea4712` |
| SiteForMods shared `EXECUTION.md` | `12f02f44cd1b1ca9c04735fa4e3b0cb16a0983bc8accb61021ff89d637899c11` |
| SiteForMods shared `SPECIAL-SCENES.md` | `905db2df1eaf945ec3a7c45e45c2478e2496bd98618464f5d9bcb0495861cc60` |

## Continuation

The measured input per request reached 160,456 tokens at the five-basket checkpoint, above the shared workflow's roughly 80,000-token context continuation boundary. No explicit supported context-compaction control was exposed in this active exec session. Another session is outside the owner's authorization. This is the saved boundary for incomplete work.

At continuation, reconcile the receipt and resume the `Faith` cinematic basket using the complete typed basket order, then the remaining cinematic baskets and dynamic groups. A complete compact working glossary should include the approved terms, meanings and shared speaker rules once per fresh context. Then complete the ordinary contextual packets, run the full semantic pass and generate the dependency closure. Independent editorial acceptance awaits a distinct authorized reviewer after coordinator work is complete.

Measured active-session usage through 2026-11-24T19:33:42.249Z was 3,907,330 input tokens, including 3,756,544 cached, and 30,381 output tokens, including 1,257 reasoning, for 3,937,711 total. Subsequent handoff and final verification calls are outside that cutoff.
