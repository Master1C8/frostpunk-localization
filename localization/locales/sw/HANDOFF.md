# Frostpunk Swahili text handoff

GOG macOS x86_64 1.6.1, standard localization. Site slug `frostpunk`, source `en`, target `sw`, player-facing autonym **Kiswahili**. Canonical checkout `/Users/antonkrutov/Desktop/frostpunk`. The runtime language identity and display implementation are deferred under the owner's text-only authorization.

## State for coordinator integration

| Stage | State | Evidence |
| --- | --- | --- |
| Scope | Passed | Text-only authorization for this Swahili session. Effective OpenAI `gpt-6.2-sol`, medium reasoning, verified from the matching session journal's `session_meta` and `turn_context`. |
| Probe | Deferred by owner | Shared feasibility evidence remains historical. Swahili font, glyph, shaping, layout, bidi and renderer feasibility are unverified. |
| Source | Passed for the declared static text inventory | The full ordered inventory and English LANG bytes match. The manifest reconciles all 23,475 key identities, 804 whole-value locks and 2,002 span-bearing records. The native ledger identifies four additional display units. |
| Glossary | Existing accepted Swahili layer verified | `./vnrevival glossary guide`, `./vnrevival glossary work frostpunk sw` and `./vnrevival glossary check` passed. All 328 IDs, terms and meanings match the Frostpunk project snapshot in order. Retained two-layer evidence comprises the unchanged 316-entry candidate and the 12-entry extension. |
| Translate and edit | Partial | 1,050 explicit LANG dispositions, including 1,034 changed values and 16 intentionally unchanged values. All four native display strings are authored. 21,624 editable LANG records remain. Source-only whole locks are automatically preserved. |
| Editorial | Pending | Initial packet editing was performed. Full semantic review, corrections with reproducible dependency closure, mandatory editorial regressions and independent review remain pending. Current coverage receipts establish static state and bind wording to source IDs. |
| Resources, package, runtime, screenshot upload, screenshot review and delivery | Deferred | No game, installer, renderer, screenshot, font, texture, video or release work ran. No Git integration or external delivery ran. |

Machine-readable exact authored IDs, protected IDs, remaining IDs, native IDs and authored-file hashes are in `dist/cli-parallel-20261125/sw/text-validation.json`. Its ordered text projection retains English for all unfinished editable records and exists only in memory during verification. Two authored date-format dispositions overlap the 804 protected records. Count those IDs once when reconciling the denominator.

The game-text corpus is incomplete. The applicable glossary remains unchanged. The owner assigned canonical integration to the parent coordinator.

## Sources and version binding

[input-bindings.json](input-bindings.json) pins the English binary, inventory, protected manifest, special registry, credits contract, native source evidence, Swahili glossary layer, workflow and validator dependencies. The local source glossary and VN Revival source match byte for byte. The CLI's parsed English fingerprint is `eb81a152e9e07c75a3cd533def8b64025b8e005144b56f8405e7b85196de79aa`. The raw source-file fingerprint is `137dc08638889288c5a0ae22dd557b15034113ea394bf3ddd73dcd68b2541171`. The raw multilingual aggregate hashes differ between repositories. The complete scoped Swahili layer is identical and matches the original 316-entry reviewed candidate and the exact 12-entry Swahili extension.

The shared `localization/project.json` records older hashes for the universal prompt and audit workflow than the currently installed files. The handoff records both hashes and applies the current installed contracts to this fresh locale. No Swahili game-text acceptance carried over from an older revision. The coordinator owns reconciliation of the shared workflow pins. The repeated source QA bindings, ordered source export and lock manifest passed without a content mismatch.

The special-scene registry and extraction receipts agree for all named dependencies. The four intro videos, Shakespeare artifact texture and Photo Mode template are absent as local payloads. Their exact decoded hashes are attested by the existing extraction receipts, and the text is available in the ordered source with its existing frame and case evidence. Reuse that evidence for this text-only lane. Source archive recovery, playback and template rendering remain deferred. The declared corpus excludes the source's documented missing values and absent slides. No replacement wording was invented for them.

## Special scenes

| Case | Swahili text state | Decisions and checks |
| --- | --- | --- |
| FP-COND | 99 of 99 authored | Preserve each original control token and its branch. Check the site nouns, subject agreement, strike forecasts, generator alternatives and scenario-specific captions. Retain the source's anomalous conditional syntax at `english.lang:22371` and the literal `\|else\|` at `english.lang:8473`. Static branch signatures passed. |
| FP-DYNAMIC | 138 authored, 281 separately locked, 932 editable pending | The full date and month group uses day–month–year, Swahili month forms and distinct compact labels. The 40 bare city references share `London Mpya`, including the expected-name text. The three prototype-intro fields keep all four angle-tag annotations. Native numeric and fallback strings retain their parameter boundaries. Runtime formatter, comparison, substitution, casing and normalization remain pending. |
| FP-CINEMATIC | 812 authored, 28 separately locked, 840 accounted for | The authoring packets use the shared serialized order and variants, including DLC3 Basket 7 order 1379, 1378, 1377. Reuse is limited to the explicit IDs with equivalent meaning and role. The Arks narrator uses a finite first-person clause at `1924`; the Winterhome prayer uses the compatible human or city object marker. Runtime playback and predicate reachability remain pending. |
| FP-SUBTITLE | 4 tracks, 59 cues | Preserves track IDs, cue numbers, exact timing lines and framing. Read continuous clauses across cue breaks and retained the distinct narrators. Playback speed, layout and clipping are deferred. |
| FP-FOLIO | 3 of 3 | `Folio ya Kwanza`, distinct letter and quotations, William Shakespeare and Henry Wetherby retained, winter and spring imagery, acceptance of death. |
| FP-TRAIN | 5 of 5 | `Crève-neige` and the unanswered term remain French. The scouts' confusion and stationmaster's reaction carry the joke. The site-name-only field is exact. |
| FP-CREDITS | 201 editable spans | Existing protected names, studio brands, legal text, control styles and padding are preserved. Identical reviewed role headings reuse authored wording. |
| FP-AUNT-BERTHA | 8 of 8 | `Shangazi Bertha` retains the German-sounding-name cue. The four proposed reassembly results preserve the technical/absurd distinction. The correspondence and genuine code remain unproven. |
| FP-PLACEHOLDER-VERSE | 6 of 6 | Translates the missing-text joke as a two-line uppercase placeholder. It preserves the separately supplied death count. The draft uses repetition and comic voice, and a closer end rhyme remains an editorial item. |
| FP-REACTION-ALLUSIONS | 5 of 5 | Keep the machine beep, anonymous pool voices, Johnny's name and the animal metaphor. |
| FP-CN-GREETINGS | 2 of 2 | The English source table stores these two messages in Chinese. The wording retains the studio attribution, two separate festivals, and the historical Earth Pig and Metal Rat year references. |

Use the stable IDs and source context in `localization/source/special-scenes.json` for assembly. `batches/001-004` contains the cinematic authored maps and `005` the edited dynamic system and travel fields. Editorial status here concerns packet authoring and immediate editing. Full source-to-target semantic acceptance, adapter gates and runtime outcomes remain open.

## Deterministic verification and continuation

Run `python3 -B localization/locales/sw/verify_text.py` from the canonical checkout. It uses the existing LANG parser and validator, subtitle adapter and credits adapter. It checks ordered source and manifested values, scoped placeholders and controls, exact subtitle framing, credits protection, numeric tokens, line counts and trailing whitespace, native stable IDs and full in-memory LANG read-back. The generated receipt records hashes and coverage. The source's native executable remains untouched.

Continue at the pending `FP-DYNAMIC` source IDs, which are the intersection of the registry case's `sourceIds` and the receipt's `untranslatedEditableLangIds`. Read full surrounding context for each dynamic group and apply the existing glossary by concept. Ordinary translation is pending the remaining special-scene text decisions. Once complete, run deterministic preflight on the full draft, then the complete coordinator semantic audit, adjudicated corrections and immutable dependency closure. Keep independent review pending under the current authorization.

The assigned session crossed the workflow's measured context planning boundary. The available tools offered no supported explicit in-session compaction operation, and the owner excluded launching a replacement session. The partial wordings and exact coverage here are the continuation point. No additional model session or job was created.
