# Frostpunk Hebrew text handoff

2026-11-25 · `he` · עברית · VN Revival `frostpunk` · standard localization · GOG macOS x86_64 1.6.1

**In progress.** The source and glossary are bound. Hebrew wording has been authored and immediately edited for 405 visible LANG occurrences and the four confirmed native display units. Another 22,266 visible LANG occurrences remain. Ordinary translation has yet to start because the Hebrew special-scene wording gate remains open.

## Scope and inputs

- Canonical root `/Users/antonkrutov/Desktop/frostpunk`. Reference HEAD observed `2594b92fc27c14d2a07acda42c72502353787806`. The parent coordinator owns Git integration and the shared checkpoint. The runtime language ID is unset.
- Verified this CLI's `session_meta` and `turn_context` for thread `01a20f02-5b20-7410-8aaa-eaa2c9f0ce04`. Provider `openai`, model `gpt-6.2-sol`, reasoning `medium`. All Hebrew wording was authored in this session.
- Canonical ordered corpus contains 23,475 LANG rows, including 804 exact whole-value locks and 22,671 display/mixed rows, plus four native units. The original extracted English LANG, parsed stable IDs, order, physical spans, classification, and protection ledger reconciled exactly. The absent redundant `english.rows.jsonl` export was reconstructed in memory and matched its pinned bytes. The native ledger and all four literal values were verified against the pinned original executable bytes by static reads.
- The source, current registry, protection manifest, native ledger, exact stable-ID coverage lists, authored packet hashes, and validator identity are in the [static verification receipt](../../../dist/cli-parallel-20261125/he/verification-e0be2660f305c1ec.json). Receipt SHA-256 `e0be2660f305c1ec0ffc9b93fee2c0d11cc8b556ae7eabe4d4a0e65bee07db04`.
- The VN Revival `glossary guide`, `glossary work frostpunk he`, and `glossary check` commands passed. Verified identical English snapshot and canonical file bytes, raw SHA-256 `137dc08638889288c5a0ae22dd557b15034113ea394bf3ddd73dcd68b2541171`, and CLI parsed fingerprint `eb81a152e9e07c75a3cd533def8b64025b8e005144b56f8405e7b85196de79aa`. The Hebrew layer matched the reviewed 316-entry baseline and 12-entry extension exactly, with retained evidence from two self-review layers. Hebrew layer SHA-256 in the shared compiler's representation is `ad32d8004e1efb8e96c5d8ddad3cd46f75a3d35ab5e0eaac6133daca558d1eac`. Apply explicit speaker and kinship facts where evidenced, use neutral constructions when the referent is unestablished, and preserve approved names and terms.
- Eight registered nontext dependencies matched local bytes and extraction receipts. Four intro video files, the First Folio archive texture, and the Photo Mode panel template are absent locally. Their retained extraction receipts match all six registry fingerprints. This supports the extracted text scope. Any later work requiring those files must first recover and verify them.
- The retained cinematic graph was pinned to inventory `462108912a07339d271aed04b73c223bc42ece2af4c7163c0987e735639356eb`. A read-only in-memory rebuild from the pinned binary and current inventory `ab78e54cb50b095c8ef45cfe2e3cb4200dba2c00dc53bb8778b1e9aac9103230` matched the complete graph apart from its inventory fingerprint. The shared source graph and validation record still carry the historical pin. Preserve the original missing-slide and consumer boundaries.

## Process binding

Use the fixed stages in `~/.codex/skills/vn-game-localize/references/ROUTING.md` (`75fac761503c8cfdeee6281629fa158ce6661f8acaf02e225cee4a66861aa093`) and the SiteForMods `tools/codex-skills/shared/CHECKPOINT.md` (`fdb88111908321723457532f3e282ac71af8748723db955d6fd21cc3c6ea4712`). The installed universal prompt and audit workflow are byte-identical to their canonical recovery copies. Their current SHA-256 values are `d32a7f54b3a0634fb31b1c510249eb219e101076cd41cef140636b435e3bae4e` and `3fa62673e36744beab611c70ae3720ccbfc15ce39e7443db7cd97dbfeaa9a129`, respectively. These differ from the historical `localization/project.json` pins. The coordinator can reconcile that shared reference. This locale used the current verified documents under the owner's explicit display deferral. The shared execution contract has SHA-256 `12f02f44cd1b1ca9c04735fa4e3b0cb16a0983bc8accb61021ff89d637899c11`.

| Stage | Status |
| --- | --- |
| `scope` | Passed for the assigned text scope. |
| `probe` | Not run for Hebrew. The owner authorized proceeding with text and deferred display feasibility. |
| `source` | Passed for the declared extracted corpus. Out-of-scope asset dependencies retain the evidence bounds above. |
| `glossary` | Passed using the exact retained 328-entry Hebrew layer. |
| `translate-edit` | In progress. 405/22,671 visible LANG occurrences and 4/4 native units. 804 technical locks preserved. |
| `editorial` | Full coordinator semantic audit, corrections, regression closure, and independent review pending. |
| `resources`, `package`, `runtime` | Not run. Fonts, glyphs, bidi, shaping, layout, textures, video edits, installation, and runtime/visual validation are deferred. |
| `screenshot-upload`, `screenshot-review` | Not run. |
| `delivery` | Partial Hebrew source saved in canonical locale directory. Integration remains with the parent coordinator. Release, publication, and deployment are out of scope. |

## Authored packets and decision evidence

| Case or scope | Wording and editorial decision |
| --- | --- |
| `FP-COND` | [Conditional packet](special-cases/conditional.json) covers all 99 IDs. Strike modality, scenario terms, propaganda variants and static branch boundaries were checked. Retain the literal `\|else\|` at `8473` and the source nested/unclosed branch at `22371`. |
| `FP-FOLIO`, `FP-TRAIN` | [Literary packet](special-cases/literary-and-allusions.json) keeps the two Shakespeare blocks, signed letter, and winter/hope contrast. The French name stays recognizable without a gloss revealing the scouts' misunderstanding. |
| `FP-AUNT-BERTHA`, `FP-PLACEHOLDER-VERSE` | Same packet. Keeps the four examples of alleged code, the three responses, and the letter's uncertain status. Preserves the two-line rhyming developer placeholder and independent death-count choice. |
| `FP-REACTION-ALLUSIONS`, `FP-CN-GREETINGS` | Same packet. Keeps Johnny as a mentioned person, the machine sound and the animal metaphor distinct, and both studio greetings tied to their original historical year references. |
| `FP-SUBTITLE` | [Intro subtitle cues](special-cases/intro-subtitles.json), four tracks and all 59 cue texts, edited in track order. Source indices and timestamps match in read-back. Subtitle reading-time, visual fit, and playback are deferred. |
| `FP-CREDITS` | [Credits captions](special-cases/credits-headings.tsv), 139 authored headings bound to all 201 editable spans of one LANG occurrence. Protected names, legal lines, styles and padding remain exact. |
| `FP-DYNAMIC` | [Calendar, city, prototype](special-cases/dynamic-companions.json) binds all 26 calendar fields, 40 city references and the entire three-field prototype intro. Date templates keep the locked source ordering and use standalone Hebrew month names. Comparison labels use the approved city wording. Prototype annotations stay exact. [Systems](special-cases/dynamic-building-and-system.json) and [population and weather](special-cases/dynamic-population-and-weather.json) cover 113 additional entries, using count and resource labels that can take uninflected injected values. 872 visible case IDs remain. Actual formatter, city comparison, and mixed-direction display are deferred. |
| `FP-CINEMATIC` | [On the Edge ending](special-cases/cinematic-on-the-edge.json) covers all eight DLC3 baskets in serialized narrative order. Reviewed 93 display fields and 12 exact year fields across the alternatives. Retains city versus refugee outcomes, cooperation versus imposed order, and A/B population conditions. Other endings remain open with 713 visible case IDs outstanding. |
| Native display | [Native text map](special-cases/native-text.json), four logical Hebrew strings. Keeps the revealed-sites separator, 24-hour value, feedback fallback, and generic parenthesized invalid-value marker. Consumer rendering and implementation remain deferred. |

In total the receipt records 408 authored LANG dispositions, including 404 changed visible values, one source-equal visible convict identifier, and three explicitly addressed whole-value locks. The count of 405 visible LANG occurrences includes the credits field and four subtitle fields once each. Exact translated, intentional, and pending IDs are reproducible from the authored files and receipt. No full semantic audit or independent diff cycle was completed.

## Verification and continuation

From this locale directory run `python3 -B verify_text.py`. It uses the shared Frostpunk parser, preservation validator, subtitle and credits adapters, cinematic codec, and batch-application rules. It validates in-memory read-back and writes only a content-addressed receipt to this run's dist directory. The matching positive Hebrew read-back passed. Separate negative controls rejected a changed scenario predicate, status prefix, protected credit name, subtitle timestamp, and locked date template for the expected reasons. This is limited to static extracted text. The source contract's distinct main-menu loading, formatter execution, rendering, and visual behavior remain untested.

At the next packet boundary, continue `FP-DYNAMIC` with its registered `Expeditions` fields. Use each complete expedition exchange and relevant resource/name consumers as context. Continue `FP-CINEMATIC` with complete scenario baskets in serialized order. Preserve the current receipts while resolving authored case gaps. Then author ordinary contextual groups, run the full coordinator semantic pass and corrections, and generate the immutable closure and regression evidence. Independent review requires a separate authorized reviewer and stays pending here.

The current CLI crossed the shared bounded-execution working-context threshold. A supported context reset was unavailable in this turn, and the assignment expressly precludes a fresh session. This checkpoint is the safe packet boundary. At the last recorded milestone, 2026-11-24 19:36:29 UTC, the CLI reported 5,371,239 input tokens including 5,198,592 cached, and 38,041 output including 2,408 reasoning, for 5,409,280 total. The latest request then carried 181,504 input tokens. These cumulative counters mix all work up to that point, including verification. Later reporting and unexposed usage are outside the measurement.
