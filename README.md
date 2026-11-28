# Frostpunk localization project

Independent Russian text localization and extraction tooling for Frostpunk, GOG
macOS x86_64 content1.6.1 (the source app reports1.1.1 /20201216.0).

The owner marked this project completed for source-only archival on 2026-11-03.
Use [ARCHIVAL.md](ARCHIVAL.md) for canonical restoration and normal rebuild commands.
The current independent-language v5 package, minimal edit/build inputs and scoped
historical evidence are retained in private GitHub recovery. The linguistic audit
is unchanged. v5 has installer rollback/reinstall checks and a subsequent visible
title observation; full gameplay/visual QA and complete final delivery acceptance
remain unverified. Historical progress notes below retain their original limits.

- Current assessment: [ASSESSMENT.md](localization/assessment/2026-10-29/ASSESSMENT.md).
- Extraction handoff: [ASSET_HANDOFF.md](localization/ASSET_HANDOFF.md).
- Current status: [CHECKPOINT.json](localization/CHECKPOINT.json).
- English glossary: [glossary.json](localization/glossary/glossary.json), with [review report](localization/glossary/REPORT.md).
- Runtime checkpoint: [REPORT.md](localization/probe/runtime-control-20261029/REPORT.md).
- [13-frame screenshot workflow](localization/qa/SCREENSHOT-RUNBOOK.md) for in-game volume setup, per-slot evidence and save-based retakes. [Capture standard revision 4](localization/qa/screenshot-standard-v4.json).
- Hidden VN Revival card: record 22, slug `frostpunk`.

The current delivery adds **Русский (VN)** as an independent GUID language.
Every built-in identity remains available, including official Russian. The normal
game entry point loads a guarded bridge; the original executable is retained byte
exact alongside the loader. Only the task-owned game copy is installed for testing;
the owner's saves are isolated. Historical owner-skipped checks below describe the
2026-10-29 baseline, not the later scoped runtime checks.

All 31,354 indexed resources were
exported into `localization/assets/`. Large bitmap fonts and textures use lossless
`.zst` storage; they can be decoded with `zstd -d --stdout <file.zst> > <new-file>`.
Original decoded and stored-file hashes are recorded separately in the receipts.
Three representative DXT5 resources also have DDS/PNG conversions under
`localization/converted/`; conversion is not visual acceptance.

Extracted proprietary resources, large byte ledgers and generated probe archives
remain in the canonical project but are excluded from Git. Committed manifests,
hashes, tools and reports reproduce them from the owner's installation. Extraction
does not use a translation service. Russian wording is authored independently from
the original English, using the approved model and glossary; no downloaded mod or
official Russian wording is used as a translation source.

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

## macOS and Windows localization installers

See the [installer build and verification guide](installer/README.md) for the
GOG installer source, development builds, and platform release inputs.

## Hindi local installer

The Hindi pack adds **हिन्दी (VN)** to GOG macOS x86_64 content 1.6.1.
Its runtime name is `HindiVN`, site locale is `hi`, and GUID is
`a358cf31e7f64fc69f0ebba9336d90bc`. Editable Hindi text, special-scene
decisions, and audit records are in [localization/locales/hi](localization/locales/hi).
The [checkpoint](localization/CHECKPOINT.json) binds the accepted cycle, source,
atlas, predecessor installer, final ZIP, and scoped runtime evidence.

From the canonical checkout, with the pinned inputs in their checkpoint paths,
rebuild the accepted cycle into a fresh output directory:

```sh
PYTHONPATH=tools uv run --offline --no-project --python 3.12 \
  --with fonttools==4.68.0 --with pillow==13.0.0 --with numpy==2.5.5 \
  python -B tools/build_hi_vn_candidate.py --accepted --cycle 6 \
  --output dist/hi-local-rebuild
```

Follow the ZIP's README to install on an unmodified copy of the exact GOG
build. Select **हिन्दी (VN)** in Settings and click Apply.

## Independent Russian text localization

The owner requested an independent Russian localization from English, excluding
video and texture editing. This specific local task is authorized despite the
existing official Russian localization. It does not change the game's official
language facts or authorize site publication. Scope and native language identity
are recorded in `localization/locales/ru/config.json`; current progress remains in
the shared checkpoint. Standalone subtitle text inside LANG is included; no video
bytes will be edited. Official Russian wording is not a translation source.

The next package has not been built or accepted. Candidate v3 is retained only
as failed runtime evidence; do not install it as a completed delivery. The intended
installer interface is shown below.
Unpack it, close the selected Frostpunk app, and run:

```sh
python3 install.py "/path/to/Frostpunk.app"           # compatibility check
python3 install.py --apply "/path/to/Frostpunk.app"   # reversible local install
```

Open the game normally, choose **Русский (VN)** in Settings, then Apply. The
installer requires the exact GOG macOS x86_64 content1.6.1 base build and Python3.9+.
It checks the complete bundle, stages changes, and retains a checksummed backup.
Read the included README before restoring. The loader and language metadata allow
additional independent GUID packs; fifteen future locales consume no built-in
slots. Each still needs its own text, font and runtime validation.

The final LANG retains all23,475 accepted record bodies:22,613 changed values,
58 intentional source-equal display values and804 protected values. Packaging adds
one selector autonym. The semantic audit covered23,479 units including four native
labels. Independent review covered6,081 closure units and the27-unit correction
delta; the final6,104-unit closure and4,284 mandatory regressions were clean.
Accepted wording is unchanged. The four native labels now switch in private process
memory only when the independent VN language is applied. The original executable
file remains byte exact. Video, textures, font assets, voices and saves are unchanged.

The source-bound linguistic acceptance remains
`localization/locales/ru/review/final-deterministic-gate-20261101/release-acceptance.json`.
Current delivery verification is recorded under
`localization/locales/ru/binding-vn-20261101/` and in `localization/CHECKPOINT.json`.
The earlier `frostpunk-independent-ru-text-...-release.zip` is a superseded replacement
delivery and must not be installed for the separate-language request. Its receipts
remain historical. `tools/build_ru_text_package.py` refuses that retired delivery
when the current independent binding is selected.

The active data recipe is `tools/frostpunk_custom_locales.py`, the ordered archive
codec is `tools/frostpunk_language_pack.py`, and native source is in
`native/locale-bridge/`. `tools/build_ru_vn_package.py` freezes a verified signed
app into a compact package using append payloads, complete indexes and an exact
base-build manifest. Existing output paths must be reconciled before reuse.
The research report documents build commands and the runtime boundaries exercised.
Main-menu switching and saved selection are the scoped runtime checks; full
campaign, DLC, layout and visual QA are not claimed. Stock SDL2/hidapi framework
layout fails modern strict bundle checks unchanged. Primary-code signature and
complete-file integrity are checked independently; this local ad-hoc mod is not
notarized and makes no publisher-signature claim.

The canonical328-entry Russian glossary is integrated locally into SiteForMods
main at7ddc6c3ffdb9db1bdbdcf94c90abb63915cd2037, preserving the other19 layers and
unrelated owner files. No glossary/game publication or deployment occurred.

Exactly three owner-authorized read-only reviewers used `openai/gpt-6.1-sol/high`
with no inherited history or descendants. The coordinator authored every Russian
replacement. Immutable source, semantic, closure/delta reports and measured token
cutoffs remain in the locale audit/review folders. No further worker is active.

The retained regression recipe now binds Ice Crevasse objectives to their actual
accepted map label, distinguishes the approved Watchtower building from generic
scouting structures, and translates stored values despite misleading legacy keys
such as plural13513 and easy23289. Both Tech Tree and Technology Tree variants
are included. Current source-bound selectors are in
`localization/locales/ru/review/editorial-cycle-2-20261101/closure-plan.json` and
`localization/locales/ru/audit/regressions-20261101-v3/spec.json`.

Credits wording lives in `localization/locales/ru/special-cases/credits-headings.json`.
The credits batch invokes the existing span adapter at build time; edit the authored
map, not a generated full-field copy. All 201 captions are covered; names, brands,
legal strings, line count, markup and padding are protected. Retain the complete
execution result, including a yielded session handle, and wait for that same process
before reading its manifest. Do not discard the handle by emitting only output text.
An existing manifest can describe the previous build: require its authored-input
hashes to match current files before crediting a changed caption. If observation
is lost, reconcile the exact job, complete output report and current artifact hashes
before retrying; do not infer failure or a terminal exit code. Regression: batch 108
lost its observer handle but had a complete matching report and no surviving exact
builder process, so it was verified without launching a duplicate build.

All 59 cues in the four intro tracks are authored in
`localization/locales/ru/special-cases/intro-subtitles.json`. The compiler derives
the four LANG values from that map and preserves their original index, timing and
whitespace frames. Run `python3 -B tools/check_ru_subtitles.py` for compiled
read-back, intended timing/control rejection and full-builder input-binding checks.
The disposable fixture resolves its macOS temporary path before path containment
checks. Playback, subtitle width and video synchronization remain unverified;
no video assets are edited.

All 226 occurrences in the current `UI/Menu/` family have authored dispositions
in Russian batches 016–018, including complete historical patch notes, settings,
save captions and difficulty descriptions. Native-language endonyms, HiDPI and
placeholder-only values are deliberately retained with per-ID reasons. The linked
First Folio, Crève-neige, reaction and Chinese greeting groups are in batch 015.
Immediate author-read receipts remain bounded draft evidence; full semantic,
independent diff and rendered-layout acceptance are still pending.

All 376 current `UI/OtherPanels/` occurrences now have authored dispositions:
batches 019–021 cover 374 fields, and the two Chinese greetings reuse batch 015
unchanged. The author-read receipt records exact input hashes, 22 immediate edits,
their 66-field closure and 13 intentionally unchanged format values. Count and
opaque-name samples are linguistic previews, not renderer acceptance. The original
unclosed condition at `english.lang:22371` remains preserved and explicitly open.

Write Cyrillic batches and bilingual review data through structured UTF-8 file
patches with bounded lines. Long terminal heredoc source lines have been rejected
as invalid UTF-8 despite valid journaled input, including a later review receipt.
Keep verification/receipt-generator heredocs ASCII-only; copy existing authored
targets by occurrence ID instead of embedding Cyrillic literals in shell source.
Regression: reject a non-ASCII command before execution, allow its ASCII-only
counterpart, and strictly decode the resulting JSON with exact intended IDs and
unchanged before-input hashes. Compiled values must match the authored wording
before crediting delivery; a failed receipt write gives no verification credit.
Count reused wording against the current translated source literals, separately
from held/protected templates; testing a prior occurrence ID against the current
held-ID set does not classify the matching current value. Regression: an older
`{siteName}` template is retained exactly but cannot become a twelfth reused
resource wording pattern alongside eleven actual resource patterns.
Synthetic count fixtures must use role-appropriate sample names even when they
test only grammar. Regression: housing uses House and stay assignment Infirmary;
a generic Workshop fixture cannot establish those input semantics. Preserve and
bind corrected fixtures without claiming engine or zero-count acceptance.
Immutable before-input snapshots retain their original bytes and input hashes.
For snapshots 020 and 021, an original extra EOF newline is intentional evidence:
check their exact before-manifest hashes and run whitespace checks separately with
only `blank-at-eof` disabled for those two files. Other changed files use the normal
whitespace check; do not rewrite historical input bytes to satisfy formatting.

All 547 current `UI/SelectionPanel/` occurrences have authored dispositions in
batches 022–026. Two deprecated `[NOT USED]` fields remain unchanged and held for
final reachability/classification. The receipt records a complete paired/native
author read, eleven immediate corrections and their fifty-field closure. The two
older starvation captions now retain the glossary's severe dying-of-hunger state;
count-friendly wording must not reduce it to ordinary hunger. Dismiss aliases use
a provisional release/unassignment caption; patient/resident behavior is unverified.

`validate_source.py` also preserves numbered percent markers such as `%1/%2`.
Actual-field positive and negative checks reject a lost percent sign even when
the digits are unchanged, while ordinary `100%` remains valid. This lexical guard
does not prove an active engine consumer. Final inventory classification/spans
still need reconciliation for occurrence 23031 before source readiness is claimed.

Batches 027–029 cover the remaining 354 `UI/` occurrences. All 1507 occurrences
with that prefix now have authored dispositions; four `[NOT USED]` source values
remain unchanged and held. This prefix count does not cover other interface-visible
`Generated/` text. The receipt records complete paired/native author reads and an
84-field correction closure. A copied easy label in Hard/Society is corrected only
in Russian from its hard description/sibling context; original English is intact.
Historical placeholders, source conditions and twelve-hour clock numerals remain
explicit. Full corpus editorial, source-readiness and runtime acceptance are pending.

Batches 030–031 add the remaining 48 artifact fields as sixteen linked documents.
All 51 `WorldMapConfig/Artifacts` fields now have authored dispositions, with the
existing First Folio group unchanged. The author-edit receipt records complete
paired/native reads and six corrected fields. Document voices, uncertainty,
separate handwritten notes and original measurements remain explicit; this is
bounded draft evidence, not whole-corpus or runtime acceptance.

Batch 032 adds 139 WorldMapConfig dispositions: controls, categories and fifty
paired settlement upgrades. Twelve source-marked `[NOT USED]` fields remain exact
and held. Shipment quantities and return direction, Safe Route prerequisites,
source condition branches and the distinct control/partnership voices are covered
by the bounded author-edit receipt.

Batches 033–034 add the remaining 199 WorldMapConfig fields. The family now has
389 dispositions (376 display, one mixed condition and twelve held source fields).
The bounded paired/native author reads cover every new field and all six opposite-
upgrade references. A duplicated source reward sentence remains explicitly flagged;
actual resource-label assembly, full editorial acceptance and runtime remain pending.

Batch 035 covers all 91 `Generated/UIConfig` fields, including five mixed records.
The two economy variants, food-quality condition, difficulty levels, component
labels and exact modifier layouts have complete paired/native bounded author reads.
Overall corpus acceptance and loaded-game/rendering checks remain pending.

Batch 036 covers all 86 `Generated/HintsConfig` bodies, including lore and The Last
Autumn variants. Complete paired/native bounded author reads preserve temperature
and safety labels, medical/food progression, uncertain lore and eight duplicate
pairs. Five corrected fields have reread closure; full-corpus acceptance is pending.

Batch 037 adds 102 technology fields with complete linked-context paired/native
author reads. Unlocks and completion summaries retain separate limits, percentages,
component costs and safety/heat levels. The original time-reduction versus speed
discrepancy is flagged without numerical normalisation; remaining technologies and
full-corpus acceptance are pending.

Batch 038 adds the remaining 146 `Generated/TechnologiesConfig` fields; all 248
fields in that family now have authored dispositions. Complete paired/native
author reads cover costs, durations, range/heat effects and distinct repair abilities. The Advanced Docks
copy/paste wording is repaired in Russian from its linked description only;
original English, whole-corpus audit and runtime status remain unchanged.

Batches 039–040 cover all 231 `Technologies` fields, including ten mixed rows.
Both named technology families now have 479 dispositions. All new fields have
paired/native bounded author reads; twelve explicit conditional text views were
read in both modes. These are text expansions, not running-engine evidence.
Prototype-like source entries retain their own meaning and unverified reachability.

Batch 041 adds 100 SocietyConfig dispositions: Londoner opposition, law categories
and initial labour laws, with six held markers exact. Complete paired/native author
reads and a twenty-field correction closure preserve permanent/temporary effects,
workforce and shift limits, partial Dispensary recovery and outcome uncertainty.
The remainder of SocietyConfig and whole-corpus acceptance remain pending.

Batch 042 adds 124 SocietyConfig dispositions through TERROR and Gruel; nine held
markers remain exact. Complete paired/native author reads and a 28-field correction
closure preserve scope, social accusations, injury risk versus definite executions,
daily effects and source law consequences. The unusual Labour Union shift-building
label remains an explicit source follow-up, not a resolved consumer claim.

Batch 043 adds 126 SocietyConfig medical, housing and engineer-institution fields.
Complete paired/native author reads and a 33-field correction closure preserve
partial/no treatment, costs and capacities, victim/spectator roles, fictional
institutional claims, the wider repatriation effect and nearby-versus-global scope.
Complete corpus and runtime acceptance remain pending.

Batch 044 adds 126 SocietyConfig dispositions through Organ Transplants, keeping
six held markers exact. Full bounded paired/native author reads and 21 closure
fields preserve coercive-law conditions, injury versus death, exclusive Convict
staffing and the Adaptation Hope effects. After this batch, SocietyConfig had 476 dispositions;
its remaining fields, whole-corpus acceptance and runtime remained pending.

Batch 045 adds 123 fields: later Adaptation, all Faith laws and Order through
Morning Gathering. Complete bounded paired/native author reads and a 25-field
closure (nine Temple fields reread after an agreement correction) retain the
seven mixed conditional rows, exact Triage fractions and distinct Londoner
outcomes. This brought SocietyConfig to 599 dispositions, with 119 remaining.

Batch 046 completes all 718 SocietyConfig dispositions: 697 translated fields
and 21 exact held markers. The final 119 fields cover later Order, child labour,
apprenticeships and Adaptation work laws, with full bounded paired/native author
reads and 18 closure fields. The Labour Union source-label anomaly, complete
corpus editorial audits and runtime acceptance remain pending. Citizen needs
and status descriptions followed as the next draft scope.

Batch 047 translates all 132 CitizenNeedsConfig fields with complete bounded
paired/native author reads and 14 closure fields. It preserves work-safety and
cold-severity distinctions, compensation labels, multiplication signs and the
color marker. Two visible values disagree with their technical key labels
(2124 and 2186); their English meanings remain intact pending source adjudication.
Full-corpus editorial and runtime acceptance remain pending.

Batch 048 translates all 173 fields in seven generated families: ComponentSets,
EconomyConfig, EnvironmentConfig, GameConfig, GameErrorsConfig, InteractionConfig
and SettingsConfig. Complete bounded paired/native author reads and 11 closure
fields retain temperature levels, Generator stress terminology, state/range
conditions, stability limits and number-independent population wording. Every
placeholder/control and unrelated ordered value passes LANG read-back checks.
This text work does not modify video, textures or fonts. Full-corpus editorial
and runtime acceptance remain pending.

Batch 049 translates all 129 EndlessModeConfig fields with complete bounded
paired/native author reads and four closure fields. Construction sites remain
distinct from built Generators; map numbers, color controls, difficulty effects
and map constraints are retained. Complete corpus editorial and runtime acceptance
remain pending.

Batch 050 translates all 83 DiaryConfig fields: denunciations, worker proposals
and colored decision labels. Complete bounded paired/native author reads and
15 closure fields retain euphemisms, explicit kinship, worker political voice,
technical proposals, the Aunt Sally game and distinct vote outcomes. All 28
mixed rows preserve color/variable controls. These are journal records rather
than continuous first-person memoirs. Full-corpus editorial and runtime
acceptance remain pending.

Batch 051 adds 139 ModifiersConfig drafts through Selfless Sacrifice. Full bounded
paired/native author reads and 18 closure fields retain hazard percentages,
law-coverage quantities, building-specific insulation and ability effect scopes.
Twenty-four incomplete quantity fragments are literal provisional drafts; their
assembled case, agreement and predicate negation are not accepted. Source text
12828/12829 says halved under a 0.75 owner key and remains a source/effect follow-up.
The remaining modifiers, whole-corpus editorial and runtime acceptance remained
pending after this batch.

Batch 052 adds 149 modifier dispositions through early builder upgrades: 143
translated values and six exact held markers. Complete bounded paired/native
author reads and 15 closure fields preserve strike outcomes, safety promises,
Convict range/medical conditions and distinct security institutions. Thirty more
quantity fragments remain provisional (54 total). This brought ModifiersConfig
to 288 dispositions, with 255 fields remaining.

Batch 053 completes all 543 modifier dispositions: 537 changed draft fields,
including the earlier 54 provisional quantity fragments, and six exact held
markers. The final 255 fields have complete bounded paired/native author reads
and 27 closure fields. Past/ongoing actions, political agency, promise labels,
efficiency levels, freezing states and Generator malfunction effects remain
distinct. Description/name source discrepancies and debug visibility are recorded
for final adjudication. Whole-corpus editorial and runtime acceptance remain
pending.

Batch 054 covers all 70 PlaceActivityConfig and 78 PopulationConfig fields:
147 changed drafts and one exact protected clock range. Complete bounded
paired/native author reads and 20 closure fields retain work-risk levels,
inspection/repair states, nominal charges and distinct loss causes. Count/name
notifications use invariant person-category headers; 24 nonzero synthetic
examples were read. Six zero/empty examples remain needs-review for input bounds
and dangling separators. The explicit singular clerk field is corrected locally
without changing English source. Full-corpus and runtime acceptance remain
pending.

Batch 055 handles 233 quest dispositions through the custom-scenario settlement
tasks: 210 Russian changes, one exact held expected-rename value and 22 protected
empty descriptions. The compiler counts 211 new nonempty authored values;
preservedEmpty declarations account for the empty descriptions separately, and
LANG read-back proves they remain empty. Complete bounded paired/native author
reads cover all 211 nonempty values, with 24 closure fields. Relic retrieval,
storm/population goals, hazard numbers, Generator parts and settlement objectives
remain distinct. The expected-name predicate and achievement-label visibility
remain open; whole-corpus and runtime acceptance are pending.

Batch 056 adds 142 main-story, storm, law and promise objectives. Complete bounded
paired/native author reads and 27 closure fields retain resource targets,
staffing, law-plus-action requirements, distinct shift restrictions and strict
safety thresholds. Three Amount fields remain exact. Scoped rescue-place names
are based on English descriptions; singular Lens references use the existing
Russian technology title. QuestsConfig now has 375 dispositions, including the
22 preserved empties; 444 remain. Full-corpus and runtime acceptance are pending.

Batch 057 adds all 112 On the Edge quest fields through the safe-route tasks.
Complete paired/native author reads and 24 closure fields preserve shipment
quantities, working medical facilities, additional housing, the Cold-or-warmer
threshold and distinct settlement upgrades. QuestsConfig now has 487 dispositions,
including 22 protected empties; 332 remain. The draft has 6,055 authored nonempty
values and 5,922 Russian changes. Whole-corpus and runtime acceptance remain pending.

Batch 058 handles all 132 Last Autumn quest fields: 129 Russian changes and three
exact held deprecated values. Complete paired/native author reads and 24 closure
fields retain construction stages, activation requirements, food quality, law
references and the Safe-before-staffing condition. QuestsConfig now has 619
dispositions, including 22 protected empties; 200 remain. Whole-corpus and runtime
acceptance remain pending.

Batch 059 adds 110 Refugees, Arks and Winterhome quest fields. Complete paired/native
author reads and 27 closure fields preserve strict population/mood thresholds,
automaton staffing, three relief phases and mandatory/optional evacuation tasks.
Five literal count views cover the shared relief template without claiming runtime
substitution. QuestsConfig now has 729 dispositions; 90 recurring promises remain.
Whole-corpus and runtime acceptance remain pending.

Batch 060 adds the final 90 recurring promises. Complete paired/native author
reads and 24 closure fields preserve additional prepared food, treatment versus
Triage, housing tiers and distinct temperature thresholds. Conflicting half-of-
homeless versus half-of-citizens source wording is recorded without silently
choosing one. All 819 QuestsConfig dispositions are drafted: 793 Russian changes,
four held nonempty values and 22 protected empties. Whole-corpus and runtime
acceptance remain pending.

Batch 061 handles all 175 scenario-configuration fields: 169 Russian changes,
two held markers and four protected empties. Complete paired/native author reads
cover 171 nonempty fields, with 32 closure fields. Scenario narratives, custom
goals, law availability, starting resources and map presets retain their separate
meanings. Preset visibility remains unresolved. The draft now contains 6,558
nonempty authored values and 6,420 Russian changes. Whole-corpus and runtime
acceptance remain pending.

Batch 062 adds 103 Russian building-template values and records nineteen exact
held building-category markers. Complete paired/native author reads cover all
122 values, with 24 closure fields. Heating costs, colored construction limits,
production, fishing, docks, Generator parts and forager deliveries preserve their
source distinctions. BuildingsConfig now has all 23 dispositions. The partial
draft contains 6,680 authored nonempty values and 6,523 Russian changes; full-corpus
and runtime acceptance remain pending.

Batch 063 handles the remaining 143 Builders building-template fields: 140 Russian
changes, two held markers and one token-only effect label. Complete paired/native
author reads and 33 closure fields retain Generator components, resource handling,
medical effects, local/camp-wide scope, inspection limits and opposite Discontent
effects of ordinary versus armed Overseers. Five literal Agitator count views
were read. All 246 Builders template fields have bounded draft dispositions;
full-corpus and runtime acceptance remain pending.

Batch 064 handles the remaining 125 game-entity building fields: 118 Russian
changes, four held markers and three token-only labels. Complete paired/native
author reads and 26 closure fields retain cultural, expedition, settlement, Ark
and society meanings. Six literal Temple-count views retain colored markup.
Stockpiles' unexpected dining-capacity label remains a recorded source question.
All 371 game-entity building-template fields now have bounded draft dispositions;
whole-corpus and runtime acceptance remain pending.

Batch 065 adds all 176 game-entity resource-template values. Complete paired/native
author reads and 32 closure fields retain collection effort, material origins,
ruin types and distinct mining/smelting/building requirements. Five destroyed-
building groups displaying iron-ore wording remain a source/consumer question.
All 176 resource-template fields have bounded draft dispositions. The partial
draft contains 7,124 authored nonempty values and 6,957 Russian changes;
whole-corpus and runtime acceptance remain pending.

Batch 066 handles all 98 non-site world-map template fields: 62 Russian changes
and 36 exact held markers. Complete paired/native author reads and 22 closure
fields retain city narratives, distinct expedition/transport roles, survivor
groups and Liverpool's default-home display draft. The partial corpus now has
7,222 authored nonempty values and 7,019 Russian changes. Whole-corpus and runtime
acceptance remain pending.

Batch 067 adds 121 fields across eleven Last Autumn exploration sites. Complete
paired/native author reads and 27 closure fields retain wildlife evidence,
frozen/unfrozen fishing variants, delivery destinations, avalanche uncertainty,
Site 120 and the unresolved guilt of its fugitives. All 121 ordered values were
rebuilt/read back with no unrelated changes. Whole-corpus and runtime acceptance
remain pending.

Batch 068 handles 121 fields across fourteen Last Autumn landmark/railway sites:
118 Russian changes and three intentionally French Crève-neige names. Complete
paired/native author reads and 22 closure fields retain unknown grave identities,
bilingual sign text, scale imagery, food labels and water/ice variants. Repeated
grave paragraphs under two other site owners remain a recorded source question.
Scoped name spellings do not claim externally established identities or final
roster acceptance. Whole-corpus and runtime acceptance remain pending.

Batch 069 adds the final 58 Last Autumn site fields. Complete paired/native author
reads and 17 closure fields retain the herd, fugitives, crates, convoy, icy rails,
Site 107 and bear cave. Matching English dilemmas establish Effie's feminine
agreement and the missing lookout's masculine reference, without merging unrelated
roles or revealing a name early. All 300 Builders site fields now have bounded
draft dispositions: 297 Russian changes and three preserved French names.
Whole-corpus and runtime acceptance remain pending.

Batch 070 adds 91 On the Edge site fields across thirteen locations. Complete
paired/native author reads and 31 closure fields preserve the Nansen post's
uncertain occupant, the bear/cubs distinction, Hot Springs' two greenhouses,
Tesla's ruined city and ship, and the lake mirage. Three wording corrections
were applied before the isolated build. All 91 newly changed values were read
back with exact keys/order and no unrelated changes. This remains a partial
draft, without whole-corpus or runtime acceptance.

Batch 071 adds 106 fields for fifteen further On the Edge sites. Complete
paired/native author reads and 43 closure fields preserve the settlement names,
detention versus conviction, apparent versus inspected ruin condition, and
Winterhome's stated causes of destruction. Five wording corrections precede
the verified build. All 106 changes belong to this batch; keys, order and other
values remain exact. Full-corpus and runtime acceptance remain pending.

Batch 072 adds the final 121 On the Edge site fields. Complete paired/native
author reads and 45 closure fields cover the prison ship, destroyed Automaton,
springs, bones, rover, trailer, New London and nine Safe Route stages. Eleven
field corrections improve three wording patterns. The source's Rock Bridge
versus Rock Ridge state-name inconsistency is preserved and recorded. All 318
Reconquest site fields now have Russian drafts. The build changes exactly the
121 owned values; whole-corpus and runtime acceptance remain pending.

Batch 073 adds 108 fields for ten Refugees sites. Complete paired/native author
reads and 41 closure fields retain three distinct Lords camps, all mine/outpost
states, and Black Spire's live/dead branches. Three wording corrections were
applied. A pass description under the dead Black Spire variant remains an open
source inconsistency. Exactly 108 owned values changed; whole-corpus and runtime
acceptance remain pending.

Batch 074 adds the final 144 Refugees site fields. Complete paired/native author
reads and 50 closure fields retain rescue variants, stolen ships, radio-mast
geometry, salvage details, the hanged body, the novel flying machine and the
yellow Snowcat. Three wording corrections precede the build. All 252 Refugees
site fields now have Russian drafts. Exactly 144 owned values changed; full-corpus
and runtime acceptance remain pending.

Batch 075 adds 111 fields for twelve initial A New Home sites. Complete
paired/native author reads and 42 closure fields retain the lost caravan,
inscription, American camp, Hephaestus, Winterhome discovery and cave variants.
Five wording corrections restore pool-edge references, modal force and uncertain
observations. The build changes exactly 111 owned values and preserves all three
USS prefixes. Whole-corpus and runtime acceptance remain pending.

Batch 076 adds 120 fields for eleven further A New Home sites. Complete
paired/native author reads and 43 closure fields retain automated-mine pressure,
Tesla's city and cave, Prometheus, research-station damage, the 1887 bridge plaque
and Snow Cliff. Its own English dilemma establishes the scientist's male reference.
Five wording corrections precede the build. Fishing Village's inconsistent state
captions remain source questions. All 120 owned changes read back correctly;
whole-corpus and runtime acceptance remain pending.

Batch 077 adds the final 117 A New Home site fields. Complete paired/native
author reads and 42 closure fields retain Nansen's camps, meteor research,
unknown scientist fates, rescue shelters and abandoned structures. Four wording
corrections avoid assigned work or wounded-person posture and improve count
phrases. All 348 Story site fields now have Russian drafts. Exactly 117 owned
values changed; whole-corpus and runtime acceptance remain pending.

Batch 078 adds all 95 Arks/TechHaven expedition-site fields across eleven sites.
Complete paired/native author reads and 40 closure fields retain the Manchester
state-name variation, New Manchester's uncertain survival, the lost expedition
vehicles and the Factory-plan search. Three wording corrections precede the
verified build. Exactly 95 owned values changed; whole-corpus and runtime
acceptance remain pending.

Batch 079 adds all 155 Fall of Winterhome site fields across sixteen sites.
Complete paired/native author reads and 51 closure fields retain the three
Dreadnoughts, recalled engineers, bridge transport dependency, fish supplies,
burials and iron-ore outpost. Three wording corrections avoid an absolute weather
planning prerequisite and clarify the grave's probable occupants. Exactly 155
owned values changed. All 1468 scenario-specific expedition-site fields now have
bounded drafts; shared sites, whole-corpus and runtime acceptance remain pending.

Batch 080 adds 129 dispositions for thirteen shared sites: 115 Russian changes
and fourteen exact removal markers held for reachability review. Complete
paired/native author reads and 50 closure fields cover the settlements, Prometheus
and new coastal sites. Exact-English reuse has prior root batch/ID bindings;
three fresh wording corrections improve shelter and cliff descriptions. The build
changes only the 115 owned values. Shared-site completion, marker visibility,
whole-corpus and runtime acceptance remain pending.

Batch 081 adds 116 fields for sixteen further coastal and mountain sites:
111 Russian changes and five exact removal markers held for reachability review.
Complete paired/native author reads and 53 closure fields preserve the ice-boat
conversion, avalanche risks, empty sites, uncertain survivors and crossed skis.
Three corrections clarify exhausted supplies and improve native wording. Only
the 111 owned values change in the rebuilt LANG; 633 shared-site fields remain.
Whole-corpus editorial and runtime acceptance are still pending.

Batch 082 adds 241 Russian changes across fifteen repeated Dreadnought templates,
thirty landmark sites and two outposts. All occurrences received paired/native
author reads; an additional 53-field closure covers every distinct English
literal. Nineteen reused literals retain root batch/ID/hash bindings. No wording
correction was required in this bounded pass. The build changes exactly the 241
owned values; 392 shared-site fields remain. Full editorial/runtime acceptance
is pending.

Batch 083 adds 134 Russian changes for nine Steam Core sites and ten resource
or replacement sites. All paired/native fields and 57 post-edit description
fields were read. Four corrections remove an unsupported spatial detail, improve
Automaton wording and retain the definite value of supplies in both matching
templates. Binary comparison confirms exactly 134 owned value changes and no
other changes; 258 shared-site fields remain. Full editorial/runtime acceptance
is pending.

Batch 084 adds 128 Russian changes for sixteen further resource and replacement
sites. Complete paired/native reads and 48 post-edit description fields preserve
inferred causes, differing survivor states and uncertain site contents. Three
corrections improve tent wording, retain a possible landmark and avoid inferring
an organised unit from a generic group. Only the 128 owned values change;
130 shared-site fields remain. Full editorial/runtime acceptance is pending.

Batch 085 adds the final 130 shared-site fields, covering survivors and two
storm shelters. All paired/native fields and 48 post-edit descriptions were
read. Four corrections improve native phrasing and make starvation explicit.
The build changes exactly 130 owned values. All 878 shared-site fields now have
bounded dispositions: 859 Russian changes and nineteen held removal markers.
All 2346 expedition-site fields are drafted. The remaining 150 template fields
belong to Graphics text; no texture work is implied. Whole-corpus editorial,
source reachability and runtime acceptance remain pending.

Batch 086 adds the remaining 150 Graphics-template LANG fields. Complete
paired/native author reads and a nineteen-pattern closure preserve dock tiers,
square descriptions, prerequisites and map labels. Nine exact-English patterns
reuse prior root drafts with ID/hash bindings; no wording correction was needed.
Twenty-four level-2 fishing descriptions retain the source's level-one text and
remain an explicit source follow-up. All 3141 template fields now have bounded
dispositions. No textures changed; full editorial/runtime acceptance is pending.

Batch 087 adds 33 Russian resource changes and records 60 exact values separately:
48 held deprecated markers and twelve protected expedition templates. All 93
paired/native occurrences and 46 closure values were read. Two corrections avoid
an inflated workforce implication and an unsupported metal arrangement. All 114
Expeditions and 35 Resources fields now have bounded dispositions. FoodLeft 564
still has English prose after its removal marker and is explicitly unresolved;
full source/editorial/runtime acceptance remains pending.

Batch 088 adds 34 Russian changes for command confirmations and tutorials, plus
48 explicit held values and two preserved empty unlock fields. All 84 paired/native
dispositions and 34 post-edit targets were read. Three edits clarify completed
assignments. Forty synthetic count views and ten corrected housing/stay fixture
views were read; input domains and runtime assembly remain unverified. Environment,
Errors, Interaction, Tutorial, Upgrades and UnlocksConfig now all have bounded
dispositions, including earlier drafts. Held prose and identifier-shaped labels
remain source-classification follow-ups; no final exclusion is inferred.

Batch 089 adds all 78 base quest fields: 67 Russian changes and eleven exact
unused markers. All paired/native fields and 67 post-edit targets were read.
Five edits clarify labelled population members, maximum employment and item
references. Additional quantities, changes by/to a value and minimum conditions
remain distinct; placeholder counters are exact. Actual replacement contracts,
fraction/list formatting, UI widths and full editorial/runtime acceptance remain
pending. The English source and unrelated values are unchanged.

Batch 090 adds all 232 base Population fields: 153 Russian changes, 78 exact
unused values and one exact convict-number format. Complete paired/native reads
and 67 closure fields retain health/hunger severity, treatment distinctions,
activities and classes. One correction improves the cannibalism description.
Individual status and aggregate Dead labels deliberately differ; gendered status
predicates are avoided. Two source/state mismatches remain explicit follow-ups.
The rebuilt LANG changes exactly 153 owned values; full editorial, consumer and
runtime acceptance remains pending.

Batch 091 adds the first 62 base Messages fields: 33 core tutorial paragraphs
and 29 exact unused markers. Complete paired/native reads, six corrections and
fourteen closure paragraphs preserve quantities, time limits, medical-law
exceptions and control instructions. Both street-connection branches received
paired/native language previews. Ordered markup, predicates, source newline
counts and trailing whitespace are exact; only 33 owned values change. The
remaining 258 message fields, full editorial and runtime acceptance are pending.

Batch 092 adds 133 custom tutorial fields: 132 Russian changes and one exact
hunting-hours interval. Complete paired/native reads and 32 closure fields keep
resource figures, one-half ration use, strict absence thresholds, Chilly limits
and time units. Twenty-four exact-English patterns reuse root wording with
ID/hash bindings; scoped Overlay/steam-level references remain explicit. Two
corrections distinguish Wood cost from upkeep and improve perimeter access
wording. Only 132 owned values change; 125 base message fields remain. Widget
composition and full editorial/runtime acceptance are still pending.

Batch 093 completes draft dispositions for all 320 base Messages occurrences.
It adds 119 Russian changes for the remaining tutorials and world-map messages
and retains six unused markers exactly, pending visibility adjudication. All
125 fields received paired and separate native author reads; eight corrections
and a 30-field closure preserve medical distinctions, research bounds, resource
capacities and settlement-choice consequences. Quoted replacement names retain
their exact tokens; actual types, caption assembly and UI layout are unverified.
The rebuilt draft has 10,523 authored nonempty values and 10,064 Russian changes.
Whole-corpus semantic and independent audits remain pending.

Batch 094 adds 130 Russian changes for abilities, Builders promise outcomes
and Generator construction notices. All fields received paired and separate
native author reads; five corrections and a 33-field closure clarify the
averted explosion, frame enclosure, plural upgrades and variable accident count.
Actual source predicates, times, effects and upgrade names remain exact; source
owner/value discrepancies and literal placeholders remain pending adjudication.
The rebuilt draft has 10,653 authored nonempty values and 10,194 Russian changes.
Generated Messages has 130 draft dispositions, with 906 fields still to process.
Whole-corpus semantic and independent audits and runtime acceptance remain open.

Batch 095 adds 120 Russian changes for Builders law promises, safety, injuries
and toxic-gas notices. All fields received paired and separate native author
reads; three corrections and a 47-field closure retain law/building distinctions,
source deadlines, exact effect figures and present-versus-tomorrow gas states.
Ten paired/native synthetic health-count views exercise 0/1/2/5/21; actual
numeric domains and runtime composition remain unverified. Two malformed source
building/law phrases receive a recorded local Russian grammatical repair, while
the English source and the paired enactment-plus-building title are preserved.
The draft has 10,773 authored nonempty values and 10,314 Russian changes;
Generated Messages has 250 draft dispositions and 786 remaining fields.
Whole-corpus semantic and independent audits and runtime acceptance remain open.

Batch 096 adds 108 Russian changes for social-building outcomes and general
consequences. All fields received paired and separate native author reads; seven
corrections and a forty-field closure preserve indifference, medical outcomes,
completed strikes and an unidentified injured person without added gender.
Ten paired/native synthetic quantity views exercise ration and death labels;
actual numeric domains and runtime composition remain unverified. All 292
Builders Scenario and six Consequences fields now have draft dispositions.
The rebuilt draft has 10,881 authored nonempty values and 10,422 Russian changes;
Generated Messages has 358 dispositions and 678 remaining fields. Whole-corpus
semantic and independent audits and runtime acceptance remain open.

Batch 097 adds 99 Russian changes for all sixteen CustomScenario fields and
the first 83 Default notices. Every field received paired and separate native
author reads; ten corrections and a 47-field closure preserve future relic
finds, contact causality, organisation wording, narrative chronology and distinct
Hope effects. Victoria remains a ship-class label without a historical identity.
The rebuilt draft has 10,980 authored nonempty values and 10,521 Russian changes;
Generated Messages has 457 dispositions and 579 remaining fields. Whole-corpus
semantic and independent audits and runtime acceptance remain open.

Batch 098 adds 105 Russian changes for the remaining Default outcomes and
Londoner trends. Every field received paired and separate native author reads;
five corrections and a 45-field closure retain actual law-adoption states,
religious devotion and follower loss. All 184 Default and four Londoners fields
now have draft dispositions. The rebuilt draft has 11,085 authored nonempty
values and 10,626 Russian changes; Generated Messages has 562 dispositions and
474 remaining fields. Full semantic/independent audits and runtime remain open.

Near-duplicate recipe: check the scenario and every actual effect line before
reusing prose. Regression: 12266 describes generic encouragement and Hope in
the baseline scenario; copying the named TLA Motivation wording from 12073
would invent a different mechanic. Reuse exact-English patterns separately from
contextual counterparts and retain scenario-specific effect terms.

Batch 099 adds 42 Russian changes for the Londoner crisis and complete initial
Refugees rescue, defence, food and medical outcome groups. All fields received
paired and separate native author reads; two corrections and a 21-description
closure retain severe hunger, treatment/recovery distinctions, rescue scope,
supplies for less than two weeks and actual effect magnitudes. Six quest-title
patterns reuse authored names with exact bindings. The draft has 11,127 authored
nonempty values and 10,668 Russian changes; Generated Messages has 604 draft
dispositions and 432 remaining fields. Full audits and runtime remain open.

Batch 100 adds thirty Russian changes for the remaining Refugees conflict
and casualty notices. All fields received paired and separate native author
reads; four corrections, thirty-field closure and two supplemental reads
preserve eased unrest, health-state severity and agent-free amputation wording.
Five paired/native count views exercise 0/1/2/5/21 without accepting runtime
domains. All seventy Refugees Main Narrative fields have draft dispositions.
The draft has 11,157 authored nonempty values and 10,698 Russian changes;
Generated Messages has 634 dispositions and 402 remaining fields. Full semantic
and independent audits and runtime acceptance remain open.

Batch 101 adds forty Russian changes for all Arks automation and New
Manchester aid messages. All fields received paired and separate native author
reads; five corrections and bounded closure retain the total-three Automaton
target, distinct aid-abandonment decisions, estimated Coal need and uncertain
post-aid fate. All 112 scenario-specific Main Narrative fields now have draft
dispositions. The draft has 11,197 authored nonempty values and 10,738 Russian
changes; Generated Messages has 674 dispositions and 362 remaining fields.
Whole-corpus semantic and independent audits and runtime remain open.

Batch 102 adds 46 Russian changes for the base story and Great Storm endgame,
plus two exact held Polish prototype fields. All 48 fields received paired and
separate target reads; four corrections and a 25-field closure preserve rescue
scope, readiness variants, essential food reserves and the prayer for those left
behind. All fourteen base Main Narrative and thirty-four Endgame occurrences
have draft dispositions. The draft has 11,245 authored nonempty values and
10,784 Russian changes; Generated Messages has 722 dispositions and 314 remaining
fields. Full audits, prototype visibility and runtime remain open.

Prayer idiom regression: God help the rest in 12485 pleads for help for the
unrescued; rendering it as a Godspeed greeting changes the tone and situation.
Resolve the actual speech act before reusing a familiar religious idiom.

Batch 103 adds 47 Russian changes for all Reconquest/On the Edge messages.
Every field received paired and separate native reads; four corrections and a
28-field closure retain arrival-versus-dispatch, resource demands, group sizes,
approximations and the exact Cold threshold for twenty Bunkhouses. Prototype
visibility and Target substitution types remain unresolved. The draft has 11,292
authored nonempty values and 10,831 Russian changes; Generated Messages has
769 dispositions and 267 remaining fields. Full audits and runtime remain open.

Transport Depot usage recipe: use «на Транспортной базе» in location clauses.
Regression: the natural preposition already repaired in
19444 must also be retained in 12544 when forming a Construction Team. Reusing
the building term alone does not establish a grammatical surrounding clause.

Batch 104 adds 116 Russian changes for all Temperature and Tutorial messages,
plus four exact held unused markers. All 120 fields received paired and separate
target reads; nine corrected fields and a 25-field closure preserve strict
thresholds, safety grades, refuelling scope and evacuation button distinctions.
The draft has 11,412 authored nonempty values and 10,947 Russian changes.
Generated Messages has 889 draft dispositions and 147 remaining fields. Full
audits, marker visibility and runtime remain open.

Amputation wording recipe: when a citizen had to have a limb amputated, make
the citizen the patient in Russian. Regression: 12562/12563 must retain the
necessary, completed procedure and explicit limb without suggesting that the
citizen performed the amputation.

Batch 105 adds 76 Russian changes for every Winterhome Scenario message, plus
sixteen exact held DO NOT TRANSLATE values. All 92 fields received paired and
separate target reads; six corrections and a 27-field closure preserve temporary
repairs, accumulating heat losses and distinct evacuation promises. Ten count
fixtures received paired and separate target reads without claiming engine
execution. The draft has 11,504 authored nonempty values and 11,023 Russian
changes; Generated Messages has 981 dispositions and 55 remaining fields.
Full audits, held-text visibility and runtime remain open.

Operability wording recipe: distinguish a repaired machine that can be switched
on from one already running. Regression: 12700 must retain restored operability
and a separate safe-start instruction. A patch-up in 12686/12717 is a temporary
repair, not evidence that the Engineers worked carelessly.

Batch 106 adds 53 Russian changes for World Map reports, confirmations and
gameplay notifications, plus two exact held Weather Damage markers. All 55 fields
received paired and separate target reads; ten count fixtures received both
views. All 1,036 Generated Messages occurrences now have draft dispositions.
The draft has 11,559 authored nonempty values and 11,076 Russian changes. This
family-level coverage does not close source-wide semantic, independent, held-text
visibility or runtime gates. Generated Dilemmas is the next major text family.

Batch 107 adds 46 Russian changes for the Dilemma categories and the complete
four-part Alternative Food Source arc. Every field received paired and separate
target reads; two corrected descriptions received an eleven-field closure.
Twenty-five count fixtures received both reads. The draft has 11,605 authored
nonempty values and 11,122 Russian changes; 9,064 Generated Dilemma occurrences
remain without a draft disposition. Full source, semantic, independent and runtime
acceptance remain open. The project entry point now directs changing counts to
the authoritative checkpoint instead of retaining an obsolete numeric summary.

Cannibalism arc regression: cutting up an already dead body in 2328 is not a
murder; cooking the stolen body in 2339 must not acquire an invented cooking
method. Keep the final departing group distinct from the earlier cannibal families.

Batch 108 adds 67 Russian changes for every Builders health and food demand.
All fields received paired and separate target reads; one correction received
a 21-field closure. Ten count and ten conditional fixture views received both
reads, preserving medical admission versus cure, two/three/four-day deadlines,
local versus all-workplace strike risk and the two different food promises.
The draft has 11,672 authored nonempty values and 11,189 Russian changes;
8,997 Generated Dilemma occurrences remain without a draft disposition.
Full semantic/independent audits and runtime remain open.

Food-supply recipe: do not turn a generic increase in available food into a
required shipment. Regression: 2413 must remain compatible with the new Raw Food
source in 2412; it is distinct from the stockpile promises in 2410/2422.

Batch 109 adds 52 Russian changes for every Builders shelter and safety demand.
All fields received paired and separate target reads; one correction received
a sixteen-field closure. Thirty count and eight conditional fixtures received
both reads, preserving one/two-day shelter promises and the safety improvement
within twenty-four hours followed by one day of maintenance. The draft has
11,724 authored nonempty values and 11,241 Russian changes; 8,945 Generated
Dilemma occurrences remain without a draft disposition. Full semantic/independent
audits and runtime remain open.

Shelter-quantity regression: some shelter in 2460 does not prove that only a
strict subset of residents will be housed. Keep the generic choice separate from
the exact count effect in 2459 and the explicit everyone promise in 2462.

Batch 110 adds 80 Russian changes for every Builders home/workplace heating
demand. All fields received paired and separate target reads; two need labels
were reconciled with 2102/2104 and received a six-field closure. Twelve conditional
and ten representative count fixtures received both reads; actual count domains
remain unverified. All 199 basic-demand fields 2361-2559 have draft dispositions.
The draft has 11,804 authored nonempty values and 11,321 Russian changes;
8,865 Generated Dilemma occurrences remain without a draft disposition.
Full semantic/independent audits and runtime remain open.

Heating-label regression: Cold homes and Freezing homes titles 2520/2508 reuse
the two CitizenNeeds concepts 2102/2104. Check related need labels and severity
before inventing another name for the same problem.

Batch 111 adds all 66 Builders miniSNOPS policy/shift protest fields. Every
field received paired and separate target reads; two paragraphs received a
sixteen-field closure. Ten conditional and five count fixture views received
both reads. Three-day policy promises, standard Rations and the strict
safer-than-Deadly requirement remain distinct. The draft has 11,870 authored
nonempty values and 11,387 Russian changes; 8,799 Generated Dilemma fields
remain without draft dispositions. Full audits and runtime remain open.

Batch 112 adds 34 Russian changes for the six Builders accidents and the
toxic-gas completion scene. Every field received paired and separate target
reads; one reply received an eleven-field closure. Deaths, serious injuries,
explicit no-fatality outcomes and Deadly versus Dangerous warnings remain
distinct. The draft has 11,904 authored nonempty values and 11,421 Russian
changes; 8,765 Generated Dilemma fields remain without draft dispositions.
Full semantic/independent audits and runtime remain open.

Scenario-role regression: base Captain pronoun evidence does not identify every
scenario leader. The gender-neutral reply at 2657 preserves pleasure without
adding an unsupported masculine self-reference. Interpret the Captain shorthand
in earlier operational notes as generic player leader where the actual source
only says Sir; no historical receipt is rewritten.

Batch 113 adds 78 Russian changes for the complete Core fire and Tower Pumps
rescue arcs. Every field received paired and separate target reads; four
corrections received a 23-field closure. Resource costs, worker-loss variants,
construction setbacks and estimated power loss remain distinct. The visible
fire-damper wording is retained despite internal bulkheads owner names. The
draft has 11,982 authored nonempty values and 11,499 Russian changes; 8,687
Generated Dilemma fields remain without draft dispositions. Full semantic and
independent audits and runtime remain open.

Batch 114 adds 49 Russian changes for Dispensary events, Radical Treatment
choices and aftermath, and Short Shift manipulation. Every field received
paired and separate target reads; one orthographic fix received a one-field
closure. Medical uncertainty, family references, explicit limb variants and
anonymous role agreement remain bounded to the actual source. The draft has
12,031 authored nonempty values and 11,548 Russian changes; 8,638 Generated
Dilemma fields remain without draft dispositions. Full audits and runtime remain
open.

Batch 115 adds 76 Russian changes for Penal Colony riots, the militia coup and
all Abolition of Privileges conflicts. Every field received paired and separate
target reads; five corrections received a 25-field closure. Twenty casualty-count
component fixtures received both reads, including unequal role counts. The
female medic, unproved allegations, safety variants and separate victim groups
remain explicit. The draft has 12,107 authored nonempty values and 11,624 Russian
changes; 8,562 Generated Dilemma fields remain without draft dispositions.
Full semantic/independent audits and runtime remain open.

Pronoun regression: in 2861 name the manual in the tampering allegation after
the facial-expression aside. A bare feminine pronoun is ambiguous with the medic;
preserve the actual object allegedly altered.

Batch116 adds all 44 Bath House, Factory Inspectorate and House of Pleasure
fields (2863-2906). All received paired and separate native author reads; three
corrections received a ten-field dependency read in both forms. Treatment and
disability classification, forced-examination protests, tobacco reward scope and
three-day/two-day law promises remain distinct. The rebuilt draft has 12,151
authored nonempty values and 11,668 Russian changes; 8,518 Generated Dilemma
fields remain. Protected values and exact 44-field ordered read-back delta pass;
full semantic/independent audits and runtime remain open. Evidence:
`localization/locales/ru/review/builders-bath-inspectorate-pleasure-author-edit/`.

Speech-addition regression: every Russian utterance must have a source counterpart;
read full English and Russian fields, including quote boundaries and endings.
In 2884/2905, plausible extra exhortation/disaster warning is unsupported and must
not survive rebuilding. Disability classification in 2900 is not interchangeable
with generic inability to work, amputation or permanent injury.

Batch117 adds 48 Labour Union, Medical Repatriation, Morgue and first
Official Doctrine festival fields (2907-2954). All received paired and separate
native author reads; two corrections received a thirteen-field dependency read
in both forms. Five full-field food-count samples retain the exact placeholder
and consequence scopes; actual value domains/consumers remain unverified. The
draft has 12,199 authored nonempty values and 11,716 Russian changes; 8,470
Generated Dilemma fields remain. Exact 48-field delta, protected values and
binary read-back pass. Evidence:
`localization/locales/ru/review/builders-union-repatriation-morgue-doctrine-author-edit/`.
The locale config now points to CHECKPOINT ruDraft instead of stale draft counts;
full semantic/independent and runtime acceptance remain open.

Election-title regression: The game is up (2920) means exposed rigging, not a
gameplay-ending announcement. Cross-scene pronouns require an explicit link:
2933 identifies the earlier repatriation petitioner as a man and uses Boss/his;
occupation labels alone do not supply that evidence.

Batch118 covers 60 remaining Official Doctrine, On-Site Burials and Overseers
fields (2955-3014): 59 Russian changes and one visible description held exactly
in English. All received paired/target reads, including 59 Russian native reads;
four corrections received seventeen-field paired/native dependency reads. Five
full-field Ration-count samples are wording checks only. The draft has 12,259
authored nonempty values and 11,775 Russian changes; 8,410 Generated Dilemma
fields remain unprocessed, plus visible 2999 pending translation. Protected
values and exact 59-field read-back delta pass. Full editorial/runtime gates stay
open. Evidence:
`localization/locales/ru/review/builders-doctrine-burials-overseers-author-edit/`.

Unknown-gender regression: do not copy female PUNISH THE WORKER from 2860 into
the unrelated slap scene 3012; the complete scene must retain offender/recipient
direction. Threatening-note hangman in 2999 remains unresolved, not an invented
executioner, corpse or drawing. Ordinary frustration is not a Discontent stat
change, and might in 2990 is not guaranteed later law availability.

Batch119 adds all 64 Penal Colony arrival/control fields (3015-3078). All
received paired and separate native author reads; five corrected fields received
a twenty-one-field initial closure and a separate five-field numeric repair
closure. Eleven child-return branches retain exact counts without death/pardon
claims. Ten current count-paragraph samples include unequal guard/prisoner pairs;
full parents were separately read and runtime domains remain unverified. Two
successful builds differ only at the count-agreement correction 3070. The draft
has 12,323 authored nonempty values and 11,839 Russian changes; 8,346 Generated
Dilemma fields remain unprocessed, with visible 2999 still untranslated. Exact
64-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-penal-colony-arrivals-control-author-edit/`.

Count-agreement regression: a plural noun before a colon does not neutralize its
plural verb or later pronouns when the count is one. Read the complete parent
field as well as numeric components. For 3070, use the singular escape event,
count label and impersonal housing clause while preserving escaped-cohort cause,
reputation damage and the warning of another escape.

Batch120 adds 46 Peoples Militia and Propaganda fields (3079-3124). All
received paired and separate native author reads; three corrections received a
twelve-field paired/native dependency read. Five complete count samples keep
future Engineer deaths distinct from the already murdered individual and retain
uncertain runtime domains. The draft has 12,369 authored nonempty values and
11,885 Russian changes; 8,300 Generated Dilemma fields remain unprocessed,
with visible 2999 still untranslated. Exact 46-field delta, protected values and
binary read-back pass. Evidence:
`localization/locales/ru/review/builders-militia-propaganda-author-edit/`.

Speaker-boundary regression: correct names/gender are insufficient when dialogue
punctuation merges replies. In 3103 the woman makes the search complaint and
the militiaman denies it; close and attribute each utterance separately. Check
the complete conversation and side-with choices, not merely quote counts.

Batch121 adds 47 Prostheses Shipments, Pub teetotaler and Roundups fields
(3125-3171). All received paired and separate native author reads; two
corrections received a nine-field paired/native dependency read. Half pay,
30% less Pub effect, 24-hour reopening, possible injuries and conditional
court-release claims remain distinct. The draft has 12,416 authored nonempty
values and 11,932 Russian changes; 8,253 Generated Dilemma fields remain
unprocessed, with visible 2999 still untranslated. Exact 47-field delta,
protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-prostheses-temperance-roundups-author-edit/`.

Transaction/agency regression: serving alcohol in 3137 does not establish a sale.
Encouraging a writ request in 3144 does not mean demanding its grant, and the
conditional London-court assertion remains an in-game claim. Verify source
actions and conditions before choosing a more specific commercial/legal verb.

Batch122 adds 51 Security Outpost fields (3172-3222). All received paired
and separate native author reads; two corrections received a ten-field
paired/native dependency read. Actual fire casualties, suspect confessions,
five-death choices and two-day law-plus-building promises remain distinct. The
draft has 12,467 authored nonempty values and 11,983 Russian changes; 8,202
Generated Dilemma fields remain unprocessed, with visible 2999 untranslated.
Exact 51-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-security-outpost-author-edit/`.

Criminalization regression: the anonymous fitter feeling criminal in 3214 is
not a statement of actual imprisonment or a reason to guess gender. Retain a
hypothetical feeling of criminal suspicion. Guns in 3207 requires firearms,
while the source does not specify a gun type or an already executed shooting.

Batch123 adds 39 Servitude fields (3223-3261). All received paired and
separate native author reads. Three corrected fields received a six-field
urgency closure and a separate ten-field actor/purpose closure. Whole cryptic
quote/title wording is retained as a bounded literary group without assigning
a named identity. Two successful builds differ only in 3231/3260. The draft has
12,506 authored nonempty values and 12,022 Russian changes; 8,163 Generated
Dilemma fields remain unprocessed, with visible 2999 untranslated. Exact
39-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-servitude-deaths-penance-author-edit/`.

Purpose/urgency regression: in 3260 care of the daughter is the purpose of the
refused home return, not the purpose of the refusal. Restore explicit we-built
agency in 3231. This stops now (3240) orders immediate cessation; it is not only
a suggestion that the time has come. Keep probable versus direct death causes.

Batch124 adds 40 Short Shift and Cocaine Pills fields (3262-3301). All
received paired and separate native author reads; no wording correction was
required in this bounded pass. Three-day cessation is a duration, quest failure
uses title 14127 only in the quest branch, and presumed versus stated overdose
causes remain distinct. The draft has 12,546 authored nonempty values and
12,062 Russian changes; 8,123 Generated Dilemma fields remain unprocessed,
with visible 2999 untranslated. Exact 40-field delta, protected values and
binary read-back pass. Evidence:
`localization/locales/ru/review/builders-short-shift-cocaine-author-edit/`.
Full semantic/independent and runtime acceptance remain open.

Batch125 adds 43 Strike Busting and Terror fields (3302-3344). All received
paired and separate native author reads; two corrections received an eleven-field
paired/native dependency read. Search uncertainty, private confession, permanent
risk change, ideological execution reports and distinct father fates remain
separate. The draft has 12,589 authored nonempty values and 12,105 Russian
changes; 8,080 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. Exact 43-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-strike-busting-terror-author-edit/`.

Narrator-position regression: second-person privacy in 3316 must not insert an
unidentified narrator through we/us. Keep manipulative persuasion in 3335
distinct from direct compulsion. A near fire in 3339 is not an actual blaze,
and cartoon possession in 3343 does not prove authorship or distribution.

Batch126 adds 47 Workers Council fields (3345-3391). All received paired
and separate native author reads; two corrections received a fourteen-field
paired/native dependency read. Tea benefit scope, existing joint redesign,
three-day law-plus-building versus law-only promises and Aunt Sally game remain
distinct. The draft has 12,636 authored nonempty values and 12,152 Russian
changes; 8,033 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. Exact 47-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-workers-council-part1-author-edit/`.

Proposal-content regression: redesign 3357 already exists; it is not merely an
idea to start redesigning. Reassurance in 3385 does not specify a promise of
patronage. In 3390 Aunt Sally is a doll-target game and shot means a thrown
stick, while the foreman comparison must not become a real-person attack.

Batch127 adds 47 remaining Workers Council fields (3392-3438). All
received paired and separate native author reads; no wording correction was
required in this bounded pass. Exact source-prefix reconciliation confirms
all fourteen Builders Workers Councils events now have 94 draft dispositions
across 126/127. Day-end closure, Gruel versus standard/Hearty Meals, religious
services versus personal belief and one-day global efficiency stay distinct.
The draft has 12,683 authored nonempty values and 12,199 Russian changes;
7,986 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. Exact 47-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-workers-council-part2-author-edit/`.
Full semantic/independent and runtime acceptance remain open.

Batch128 adds 55 evacuation and failure fields (3439-3493). All received
paired and separate native author reads. Two corrections remove an unsupported
prior missed milestone and an over-specific claim about the Company hierarchy;
ten complete parent-event fields received paired/native closure. The exact
Builders Endings and Builders FAILS prefixes now have 33 and 22 draft
dispositions respectively, with no remaining fields in those prefixes.
The draft has 12,738 authored nonempty values and 12,254 Russian changes;
7,931 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. The exact 55-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-evacuation-failures-author-edit/`.
Full semantic/independent and runtime acceptance remain open.

Batch129 adds 54 world-map event fields (3494-3547): 45 Russian changes
and nine preserved dynamic site-name identities. All received paired and
separate target author reads; one unsupported facial detail was removed from
the tavern description, followed by six complete parent-field paired/target
closure reads. Hunting/fishing outcomes, winter conditions, inferred engineer
victims at Site 120 and the different certainty of fugitive predictions remain
distinct. The draft has 12,792 authored nonempty values and 12,299 Russian
changes; 7,877 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. The exact 45-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-worldmap-hunting-fishing-traces-author-edit/`.
Full semantic/independent and runtime acceptance remain open.

Batch130 adds 42 stores, books and rail-event fields (3548-3568 and
3574-3594): 34 Russian changes and eight preserved technical values. The
previous five-field station scene is retained unchanged. Seven sensitive
foreign/book/reveal fields received paired and separate target preparation,
with one uncertainty correction before ordinary drafting. All 42 new fields
received paired and separate target author reads; one supply-assessment
correction received fourteen-field parent closure. French clerk quotes and
sign remain exact, both full book titles are translated directly, and the
train reveal is not moved earlier. The draft has 12,834 authored nonempty
values and 12,333 Russian changes; 7,835 Generated Dilemma fields remain
unprocessed, with visible 2999 untranslated. The exact 34-field delta,
protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-worldmap-stores-books-rail-author-edit/`.
Full semantic/special-text/independent and runtime acceptance remain open.

Batch131 adds 64 winter/rescue/convoy fields (3595-3658): 55 Russian
changes and nine preserved technical values. All received paired and separate
target author reads. One slave-owner-status overstatement was replaced with
the source harsh-boss metaphor, followed by eleven-field parent closure.
Five complete literal count views of the worker-rescue outcome were read
with 0/1/2/5/21; actual engine domains and rendering remain unverified.
Both signed resource-return control streams remain exact. The Builders
Frostland prefix has 165 of 191 draft dispositions, with 26 remaining.
The draft has 12,898 authored nonempty values and 12,388 Russian changes;
7,771 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. The exact 55-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-worldmap-winter-rescue-convoy-author-edit/`.
Full semantic/independent and runtime acceptance remain open.

Batch132 adds 26 final Frostland dispositions (3659-3684): 19 Russian
changes, four technical identities and three fields held with their complete
deletion-marked dummy parent. All received paired and separate target author
reads. One fire/explosion timing clarification received ten-field parent
closure. Five literal survivor-count views of the engineer-rescue outcome
were read; their resource value is diagnostic, not a verified engine payload.
All 191 Builders Frostland fields now have draft dispositions, including
the three unaccepted dummy-source holds. The draft has 12,924 authored
nonempty values and 12,407 Russian changes; 7,745 Generated Dilemma fields
remain unprocessed, with visible 2999 untranslated. The exact 19-field delta,
protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-worldmap-effie-bears-stub-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch133 adds 55 intro, safety, storage, body-repatriation and strike
fields (3685-3739). All received paired and separate native author reads;
three corrections received complete 25-field parent closure. Twelve full
literal body-count/resource-cost views cover singular, zero and unequal
values; runtime domains and price/guard consumers remain unverified.
Hope in the Builders body-return descriptions and Wood in a Steel-branch
disabled message are preserved as source anomalies, not silently corrected.
The draft has 12,979 authored nonempty values and 12,462 Russian changes;
7,690 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. The exact 55-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-intro-safety-burials-strike-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch134 adds 68 health, Motivation, strike and Generator-completion
fields (3740-3807). All received paired and separate native author reads;
two new-batch edits received thirteen-field parent closure. Two earlier
housing-count descriptions in batch109 were repaired with an eleven-field
parent closure, preserving all unrelated values and historical receipts.
Regression: a plural event object/pronoun followed by a count label is not
made singular-safe merely by the label; the deadline now uses an impersonal
housing action and a count-of-people label. Twenty complete old/new literal
count views and three complete building-name grammar views were read;
real domains, names/guards, quest semantics and rendering remain unverified.
The draft has 13,047 authored nonempty values and 12,530 Russian changes;
7,622 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. The exact 70-field delta (68 new, two repaired), protected
values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-health-motivation-strikes-completion-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch135 adds 50 accident, new-law, cold-forecast and finished-Generator
departure fields (3808-3857). All received paired and separate native author
reads; two corrections received twelve-field parent closure. Safe/unsafe
rescue training and the alternate 40% construction setback stay distinct.
Relative telegram intervals (12/10/18 days) remain separate from absolute
shipment/completion days 37/45; runtime triggers are unverified. The draft
has 13,097 authored nonempty values and 12,580 Russian changes; 7,572
Generated Dilemma fields remain unprocessed, with visible 2999 untranslated.
The exact 50-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-accidents-laws-cold-forecast-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch136 adds 68 plea/sedition last-ship fields (3858-3925). All
received paired and separate native author reads. Sixteen full literal
conditional views were read; a late collective-agency correction in 3924
received thirteen-field parent closure and eight changed-view rereads.
Two successful builds are retained through immutable manifests; their exact
intermediate-to-final delta is only 3924. The six-event last-delivery prefix
now has all 75 draft dispositions. Observer none/both flag combinations
remain source-consumer questions, not demonstrated runtime states.
The draft has 13,165 authored nonempty values and 12,648 Russian changes;
7,504 Generated Dilemma fields remain unprocessed, with visible 2999
untranslated. The exact 68-field delta, protected values and binary read-back pass.
Evidence:
`localization/locales/ru/review/builders-last-ships-pleas-sedition-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch137 adds 38 docks, foragers, first-strike, shipment and safety-
promise fields (3926-3963). All received paired and separate native author
reads; two edits received eighteen-field parent closure. Fixed incoming
quantities and two days from request placement remain distinct. Carry on
uses work/dialogue continuation here, with an explicit exception for the
older expedition-travel context. The draft has 13,203 authored nonempty
values and 12,686 Russian changes; 7,466 Generated Dilemma fields remain
unprocessed, with visible 2999 untranslated. The exact 38-field delta,
protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-docks-foragers-shipments-safety-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch138 adds 65 complete round-two/collective negotiation fields
(3964-4028). All received paired and separate native author reads; forty
complete literal amount/count views cover signed costs, food, heating and
housing. No wording correction was needed in this bounded pass. Distinct
deadlines/durations, treatment admission versus cure, strict above-Dangerous
comparison, food-law versus meal promises and each risk direction remain.
Regular-shifts-everywhere body versus no-Extended-Shifts caption remains an
explicit source-consumer follow-up. The draft has 13,268 authored nonempty
values and 12,751 Russian changes; 7,401 Generated Dilemma fields remain
unprocessed, with visible 2999 untranslated. The exact 65-field delta,
protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-strike-round2-collective-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch139 adds 73 complete first-round negotiation, transport-arrival and
logistics-reminder fields (4029-4101). All received paired and separate native
author reads; thirty-five complete literal count/cost views cover seven hosts.
No wording correction was needed in this bounded pass. First-round rest,
medical, food and shelter promises retain their differences from round two.
All three negotiation parents now have draft dispositions across 123 fields.
Arrival text adds five Steam Cores while the earlier request specifies two;
both source quantities remain, with actual event linkage unverified. The draft
has 13,341 authored nonempty values and 12,824 Russian changes; 7,328 Generated
Dilemma fields remain unprocessed, with visible 2999 untranslated. The exact
73-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-first-negotiations-arrivals-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch140 adds 57 complete winter-event fields (4102-4158), covering ten
Builders Act III parents. All received paired and separate native author
reads; four edits received 22-field parent closure. Ten complete count views
and ten conditional views were read in both forms. Allegations, fatal versus
nonfatal outcomes, heating-break effects, conditional kiln research and the
lookout's uncertain fate remain distinct. None/both role flags and zero casualty
counts are diagnostic views, not accepted reachable game states. The draft has
13,398 authored nonempty values and 12,881 Russian changes; 7,271 Generated
Dilemma fields remain unprocessed, with visible 2999 untranslated. The exact
57-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-winter-warmth-amputations-lookout-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch141 adds 59 complete winter authority, hunger, heating and isolation
fields (4159-4171, 4178-4223). All received paired and separate native author
reads, alongside six unchanged literary-group context fields and eight complete
Boolean views. One trailing-newline correction received four-field parent
closure; immutable initial build and fixture evidence remain. The source export
matches all 23,475 parsed values; the extra newline was a target-authoring error.
All 122 fields in the exact Builders sB/S Act III event prefix now have draft
dispositions, including the six existing placeholder-verse fields. The draft has
13,457 authored nonempty values and 12,940 Russian changes; 7,212 Generated
Dilemma fields remain unprocessed, with visible 2999 untranslated. The exact
59-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-winter-authority-hunger-isolation-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch142 adds 74 complete Act II/Act I camp-event dispositions (4224-4297):
73 Russian changes and held literal placeholder 4246. All received paired and
separate native author reads; four edits received 24-field parent closure.
Owl variants, four-hour pause, stronger daily Motivation loss, Company digging
agency, class complaints and fistfight outcomes remain distinct. All 24 Act II
and 50 Act I fields in the exact Builders sB/S prefixes now have dispositions;
the placeholder remains unresolved, not an accepted exclusion. The draft has
13,531 authored nonempty values and 13,013 Russian changes; 7,138 Generated
Dilemma fields remain unprocessed, with visible 2999 untranslated. The exact
73-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-omens-early-camp-life-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch143 adds 61 complete crisis, shipping-cutoff and final-warning fields
(4298-4358). All received paired and separate native author reads; no wording
correction was needed in this bounded pass. Toxicity warning lead time,
one-level safety loss, three rescue-dependent strike accounts, security-building
deadlines, departure timing and employment termination remain distinct. Exact
Builders sB/S Crisis/Cut-off/Deadline prefixes have 24/34/3 draft dispositions.
The draft has 13,592 authored nonempty values and 13,074 Russian changes;
7,077 Generated Dilemma fields remain unprocessed, with visible 2999 untranslated
and placeholder 4246 held. The exact 61-field delta, protected values and binary
read-back pass. Evidence:
`localization/locales/ru/review/builders-crisis-shipping-cutoff-final-warning-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch144 adds 45 complete family-letter, parcel and photograph fields
(4359-4403). All received paired and separate native author reads; three edits
received 19-field parent closure. Four complete conditional mail-introduction
views were read in both forms. Father departure, child death versus reported
survival prognosis, treatment affordability, parcel quantity and uncertain
photograph ownership remain distinct. The draft has 13,637 authored nonempty
values and 13,119 Russian changes; 7,032 Generated Dilemma fields remain
unprocessed, with visible 2999 untranslated and placeholder 4246 held. The exact
45-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-family-letters-parcel-photograph-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch145 adds the remaining 39 letter fields (4404-4412, 4421-4450), covering
India, four suspected-Engineer variants and the war report. All received paired
and separate native author reads; two edits received 13-field parent closure.
Six complete Boolean views and eight unchanged Spy/Bertha context fields were
read in both forms. Suspicion, inferred innocence and police interpretation of
escape remain distinct. One documented same-English capitalization exception
keeps generic imprisonment separate from the older named Prison building.
All 92 fields in the exact Builders sB/S Letters prefix now have dispositions.
The draft has 13,676 authored nonempty values and 13,158 Russian changes;
6,993 Generated Dilemma fields remain unprocessed, with visible 2999 untranslated
and placeholder 4246 held. The exact 39-field delta, protected values and binary
read-back pass. Evidence:
`localization/locales/ru/review/builders-india-wanted-war-letters-author-edit/`.
Full semantic/independent, shared classification and runtime acceptance remain open.

Batch 146 adds 61 Russian fields for the Telegraph Station quest, London telegrams
and high-Discontent warning. All received paired and separate native reads; seven
edits received 28 complete-parent closure reads. Sixteen full Boolean views were
read in both forms. The draft now has 13,737 authored fields, 13,219 changed values,
and 2,197 of 9,129 Generated/DilemmasConfig dispositions. All 827 stored fields under
the exact Builders Scenario prefix have draft dispositions: 826 Russian changes
and held placeholder 4246. This does not certify all Last Autumn text or editorial
acceptance. Source uncertainty, company accusations, conditional evacuation,
lottery allegations and next-assignment wording remain distinct. Exact ordered
61-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/builders-telegraph-quest-london-telegrams-discontent-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 147 adds 80 Russian fields across four Builders TEMP and ten Consequences
parents: child accidents, Care House, Cemetery and Emergency Shifts. All received
paired and separate native reads; six edits received 33 complete-parent closure
reads. TEMP/TO DO and unfinished messages receive literal drafts, without being
declared unused or replaced by invented events. Death versus recovery uncertainty,
suspected heart attack, resource costs and timers remain distinct. The draft now
has 13,817 authored fields and 13,299 changed values; Generated/DilemmasConfig has
2,277 of 9,129 dispositions. Exact ordered 80-field delta, protected values and
binary read-back pass. Evidence:
`localization/locales/ru/review/temporary-builders-child-accidents-emergency-shifts-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 148 adds 70 Russian fields across eleven Consequences parents: coerced
House of Pleasure work, Child Shelter and labour, Moonshine, Radical Treatment
and snow-pit grief. All received paired and separate native reads; four edits
received 26 complete-parent closure reads. Source speaker claims, probable death,
limb versus leg, one-child exemptions and the five-day Prosthetics-law deadline
remain distinct. The draft now has 13,887 authored fields and 13,369 changed values;
Generated/DilemmasConfig has 2,347 of 9,129 dispositions. Exact ordered 70-field
delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/care-children-moonshine-amputation-consequences-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 149 adds 55 Russian fields: corpse-disposal advice and all ten Childrens
Mine diplomacy parents. All received paired and separate native reads; two edits
received six complete-parent closure reads. Generic healthcare/housing, colored
phrases, CITY_NAME, shipment promises and Favour decline versus exhaustion remain
distinct. All 137 exact Consequences-prefix fields and 51 Childrens Mine diplomacy
fields now have draft dispositions. The draft totals 13,942 authored fields and
13,424 changed values; Generated/DilemmasConfig has 2,402 of 9,129 dispositions.
Exact ordered 55-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/corpse-advice-childrens-mine-diplomacy-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 150 adds all 51 Russian Hot Springs diplomacy fields. All received paired
and separate native reads; one edit received three complete-parent closure reads.
Technical Seedling Farm keys stay unchanged while displayed names use approved
Hot Springs wording. Housing stages, pump repairs versus new pumps, Infirmary,
Raw Food and Favour states stay distinct. The draft totals 13,993 authored fields
and 13,475 changed values; Generated/DilemmasConfig has 2,453 of 9,129 dispositions.
Exact ordered 51-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/hot-springs-diplomacy-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 151 adds all 51 Russian Shipwreck Camp diplomacy fields. All received paired
and separate native reads; one edit received 18 complete-parent closure reads.
Requested Workers stay distinct from sent Engineers/materials; Favour exhaustion,
decline and slight decline remain separate. All 153 exact CustomScenario - Diplomacy
fields now have draft dispositions. The draft totals 14,044 authored fields and
13,526 changed values; Generated/DilemmasConfig has 2,504 of 9,129 dispositions.
Exact ordered 51-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/shipwreck-camp-diplomacy-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 152 accounts for 73 CustomScenario fields: 72 Russian translations and one
unresolved English Intro hold, 4820, with four protected angle-bracket parameters.
All received paired and separate target reads, including 72 Russian native fields;
five edits received 20 complete-parent paired/native closure reads. Endless-mode
voices, horizon forecasts, compromised construction, profanity, generator outcomes
and safety risks remain distinct. The draft totals 14,117 authored dispositions
and 13,598 changed values; Generated/DilemmasConfig has 2,577 of 9,129 dispositions.
Exact ordered 72-field delta, one exact source hold, protected values and binary
read-back pass. Evidence:
`localization/locales/ru/review/endless-introductions-horizon-rushed-construction-author-edit/`.
Hold 4820 is not an approved exclusion. Full source, semantic/independent, special
text and runtime acceptance remain open.

Batch 153 adds all 36 Russian Cultural Archives/Memento fields. All received paired
and separate native reads; two edits received eight complete-parent closure reads.
Signed construction/operating temperature distinctions, Sheffield/short John,
uncertain royal-regalia history, prototype possibilities and Victoria-type wrecks
remain source-bound. The draft totals 14,153 authored dispositions and 13,634 changed
values; Generated/DilemmasConfig has 2,613 of 9,129 dispositions. Exact ordered
36-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/archives-relics-mementos-author-edit/`.
Full source, semantic/independent, special-text and runtime acceptance remain open.

Batch 154 adds 88 Russian fields across both Malfunction and all twenty Modifier
parents. All received paired and separate native reads; three edits received 12
complete-parent closure reads. Base stress, rise/fall rates, by/at percentages,
medical/storage capacity, resource output, fuel use, heat-zone size, law waiting
and travel speed remain distinct. The draft totals 14,241 authored dispositions
and 13,722 changed values; Generated/DilemmasConfig has 2,701 of 9,129 dispositions.
Exact ordered 88-field delta, protected values and binary read-back pass. Evidence:
`localization/locales/ru/review/generator-malfunctions-temporary-hazards-author-edit/`.
Actual modifier formulas, stacking, timers, full source/editorial/independent and
runtime acceptance remain open.

Batch 155 adds 37 Russian settlement-discovery/contact fields and preserves six
token-only hosts across seven complete parents. All 43 received paired/separate
target reads, including 37 Russian native fields; one spelling edit received six
complete-parent closure fields (four Russian, two technical). All 240 CustomScenario
records have dispositions: 233 Russian changes, six protected hosts and unresolved
English Intro 4820. Existing locked Debug 5059-5174 values were separately verified
exact without translation credit. The draft totals 14,284 authored dispositions
and 13,759 changed values. Exact ordered delta, protected values and binary read-back
pass. Evidence:
`localization/locales/ru/review/settlement-discoveries-first-contacts-author-edit/`.
Full source, semantic/independent, special-text and runtime acceptance remain open.

Batch 156 adds 54 Russian Default fields for execution paths, prisons, arrivals,
amputation and survival hints. All received paired and separate native reads, with
no text edits; two complete TLA false/true Steam Core views were read in both forms.
All-versus-some prisoners, execution orders, feared versus actual freezing deaths,
optional laws and patient status remain distinct. The draft totals 14,338 authored
dispositions and 13,813 changed values. Exact ordered 54-field delta, protected
values and binary read-back pass. Evidence:
`localization/locales/ru/review/executions-prisons-arrivals-survival-hints-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 157 adds 45 Russian frostbite, overdrive and automaton-safety fields.
All received paired and separate native reads; two wording edits received nine
whole-parent closure reads in each form. Probable child death, the alternative
core cost, explicit 100% warning and distinct refueling/accident effects are
preserved. All 83 stored Default fields now have draft dispositions; this is
not full source or editorial acceptance. The draft totals 14,383 authored
dispositions and 13,858 changed values. Exact ordered delta, protection and binary
read-back pass. Evidence:
`localization/locales/ru/review/generator-overdrive-automaton-safety-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 158 adds all 60 stored Automaton Project fields across nine complete
parents. All received paired and separate native reads; three wording edits
received 19 whole-parent closure reads in each form. Engineer versus machine
downtime, deferral versus closure, distinct medical rewards and uncertain fatigue
causation remain separate; no bonus stacking is inferred. The draft totals 14,443
authored dispositions and 13,918 changed values. Exact ordered delta, protection
and binary read-back pass. Evidence:
`localization/locales/ru/review/automaton-project-research-outcomes-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 159 adds the final 41 stored Disability and Automatons fields. All
received paired and separate native reads; three edits received 21 whole-parent
closure reads in each form. Two full workplace-label diagnostics were read in
both forms; actual runtime values remain unverified. A late medical-fidelity edit
retains the broader limb-loss rate and was rebuilt with exactly one further
ordered change. All 117 family fields now have draft dispositions. The draft totals
14,484 authored dispositions and 13,959 changed values. Exact ordered delta,
protection and binary read-back pass. Evidence:
`localization/locales/ru/review/amputee-aid-stuck-automaton-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 160 adds 48 Endgame riot, food-theft and storm-warning fields. All
received paired and separate native reads; seven edit operations across six fields
received 55 closure reads per form, covering 39 unique whole-parent fields. Thirty
final full-field numeric diagnostics have paired/native coverage; singular resource
units and kin references were corrected before the sole build. The project recipe
now includes this regression. Literal counts do not establish runtime domains.
The draft totals 14,532 authored dispositions and 14,007 changed values. Exact
ordered delta, protection and binary read-back pass. Evidence:
`localization/locales/ru/review/endgame-riots-food-theft-storm-warnings-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 161 adds 67 Endgame father/daughter, prayer, cold-death and Emergency
Shift fields. All received paired and separate native reads; five edits received
32 whole-parent closure reads per form. Two complete workplace-label views were
read in both forms. Distinct ration amounts/routes, attributed beliefs, family
details and this-shift absolute 50% remain separate. The draft totals 14,599
authored dispositions and 14,074 changed values. Exact ordered delta, protection
and binary read-back pass. Evidence:
`localization/locales/ru/review/endgame-father-cold-deaths-emergency-shifts-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 162 adds the final 60 Endgame coal-crisis and last-hours fields. All
received paired and separate native reads with no text edits; 20 complete count
and four workplace-label views were read in both forms. Per-mine volunteer counts,
by-percent reductions, cumulative casualties and staff-versus-group scope remain
distinct. Literal low counts are not certified as plot-valid runtime inputs.
All 175 stored Endgame fields now have Russian draft dispositions. The draft totals
14,659 authored dispositions and 14,134 changed values. Exact ordered delta,
protection and binary read-back pass. Evidence:
`localization/locales/ru/review/endgame-coal-crisis-final-hours-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 163 adds all 80 stored Fails fields across fifteen complete parents.
All received paired and separate native reads; three edits received 17 whole-parent
closure reads in each form. Six complete nogenerator views were read in both forms.
Execution threats versus banishment, distinct extinction classes and scenario
failures remain separate. Rough source placeholder 5616 is translated literally,
with source quality/visibility still unaccepted. The draft totals 14,739 authored
dispositions and 14,214 changed values. Exact ordered delta, protection and binary
read-back pass. Evidence:
`localization/locales/ru/review/failures-ousters-extinction-endings-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 164 adds 61 Faith community, Keepers and truth-debate fields across ten
complete parents. All received paired and separate native reads; two edits received
eight whole-parent closure reads in each form. Attribution of coercion, uncertain
suicide motives and unestablished worker sex remain explicit. The chalk-insult
adaptation has bounded English lexical/source notes, not identity or full special
acceptance. The draft totals 14,800 authored dispositions and 14,275 changed values.
Exact ordered delta, protection and binary read-back pass. Evidence:
`localization/locales/ru/review/faith-community-keepers-truth-debates-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 165 adds the final 55 Faith consequence fields across nine complete
parents. All received paired and separate native reads with no text edits. List
variants, unverified accusations, female child/mother roles and Pub opening/effect
changes remain distinct. All 116 stored Faith - consequences fields now have
Russian draft dispositions. The draft totals 14,855 authored dispositions and
14,330 changed values. Exact ordered delta, protection and binary read-back pass.
Evidence:
`localization/locales/ru/review/faith-penance-denunciations-temple-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 166 adds all 70 Faith post-breakpoint fields across twelve complete
parents. All received paired and separate native reads; five edits received
26 complete-parent closure reads in each form. Preacher allegations, separate
death routes, repeated letter, family relic dispute and the red X remain distinct.
The draft totals 14,925 authored dispositions and 14,400 changed values. Exact
ordered delta, protection and binary read-back pass. Evidence:
`localization/locales/ru/review/faith-coercion-dissident-family-relics-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 167 adds all 27 Fanatism fields across five complete parents. All received
paired and separate native reads; one edit received five complete-parent closure
reads in each form. Five full dead-count diagnostics were read paired/native.
The draft totals 14,952 authored dispositions and 14,427 changed values. Exact
ordered delta, protection and binary read-back pass. Evidence:
`localization/locales/ru/review/faith-breakpoint-denunciation-variants-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 168 adds the first 76 Frostland Story fields across ten complete parents.
All received paired and separate native reads; four edits received 35 complete-
parent closure reads in each form. Eighteen full survivor-count diagnostics were
read paired/native; singleton group narratives remain needs-review pending actual
per-event domains. The draft totals 15,028 authored dispositions and 14,503 changed
values. Exact ordered delta, protection and binary read-back pass. Evidence:
`localization/locales/ru/review/frostland-expedition-winterhome-children-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 169 adds 76 Frostland Story dispositions across six complete parents:
73 Russian changes and three preserved technical effect values. All fields had
paired reads; prose had separate native reads. Four edits received 40 complete-
parent closure reads in each form, including one technical value. Sixteen full
survivor-count diagnostics retain singleton/domain findings as needs-review.
The draft totals 15,104 authored dispositions and 14,576 changed values. Exact
ordered delta, protection and binary read-back pass. The durable verifier permits
only explicitly bound context variants, rejecting missing or unused exceptions;
the one Carry on difference preserves existing travel/event wording. Evidence:
`localization/locales/ru/review/frostland-ice-cave-observatory-coal-tesla-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 170 adds 75 Frostland Story dispositions across seven complete parents:
72 Russian changes and three preserved technical values. All fields had paired
reads; prose had separate native reads. Five edits received 64 complete-parent
closure reads in each form, including two technical values. Six full survivor-
count diagnostics retain singleton/domain findings as needs-review. Local named
mentions and diary roles remain distinct. The draft totals 15,179 authored
dispositions and 14,648 changed values. Exact ordered delta, protection and binary
read-back pass, with 126 exact prior matching pairs and no new context exception.
Evidence: `localization/locales/ru/review/frostland-tesla-exiles-bridge-refugee-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 171 adds the final 98 Frostland Story fields across thirteen complete
parents. All received paired and separate native reads; twelve edits received
69 complete-parent closure reads in each form. Twenty-six full survivor-count
diagnostics retain singleton/domain findings as needs-review. All 325 stored
Frostland Story fields now have draft dispositions: 319 Russian changes and six
exact technical values. The draft totals 15,277 authored dispositions and 14,746
changed values. Exact delta, protection and binary read-back pass; 85 prior pairs
match exactly and three ID-bound Carry on context pairs preserve older wording.
Evidence: `localization/locales/ru/review/frostland-grove-final-expedition-camps-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 172 adds 75 shared Frostland resource-site dispositions across fifteen
complete parents: 60 Russian changes and fifteen exact siteName values. All had
paired reads; prose had separate native reads. Three edits received fifteen
complete-parent closure reads in each form, including three technical values.
Report certainty, future crate recovery and organization/period wording remain
source-bound. The draft totals 15,352 authored dispositions and 14,806 changed
values. Exact ordered delta, protection and binary read-back pass, with 721 exact
prior matching pairs and no context exceptions. Evidence:
`localization/locales/ru/review/frostland-coastal-first-mountain-resource-sites-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 173 adds 80 shared Frostland resource-site dispositions across sixteen
complete parents: 64 Russian changes and sixteen exact siteName values. All had
paired reads; prose had separate native reads. Four edits received twenty complete-
parent closure reads in each form, including four technical values. Fuel-transfer
alternatives, fall survival, partial dismantling and source claim levels remain
distinct. The draft totals 15,432 authored dispositions and 14,870 changed values.
Exact delta, protection and binary read-back pass with 1,488 exact prior matching
pairs and no context exceptions. Evidence:
`localization/locales/ru/review/frostland-mountain-plain-resource-sites-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 174 adds all 65 plain memento-wreck dispositions across four complete
parents: 53 Russian changes and twelve exact technical values. All had paired
reads; prose had separate native reads. One edit received sixteen complete-parent
closure reads in each form, including three technical values. Fixed costs, find
number, presumed deaths, graded hazards and the Victoria class remain distinct.
The draft totals 15,497 authored dispositions and 14,923 changed values. Exact
delta, protection and binary read-back pass with 259 exact prior matching pairs.
Evidence: `localization/locales/ru/review/frostland-relic-wreck-exploration-variants-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 175 adds 75 dispositions across fifteen plain resource-site parents:
60 Russian changes and fifteen exact siteName values. All had paired reads and
separate native/technical reads; two edits received ten whole-parent closure
reads in each form. Unknown actors, report certainty, sled/load references and
the tentative suicide caption remain distinct. The draft totals 15,572 authored
dispositions and 14,983 changed values. Exact delta, protection and binary
read-back pass with 2,175 exact prior matching pairs.
Evidence: `localization/locales/ru/review/frostland-plain-resources-01-15-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 176 adds the final seven plain resource-site parents: 35 dispositions,
28 Russian changes and seven exact technical values. All had paired and separate
native/technical reads, with no edits or invented closure credit. All 22 plain
resource parents now total 110 draft dispositions: 88 Russian and 22 technical.
Landing/departure inferences, explicit versus possible explosions, and unknown
actors remain distinct. The draft totals 15,607 authored dispositions and 15,011
changed values. Exact delta, protection and binary read-back pass with 1,330 exact
prior matching pairs.
Evidence: `localization/locales/ru/review/frostland-plain-resources-16-22-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 177 adds six complete plain survivor-site parents: 72 dispositions,
66 Russian changes and six exact technical values. All had paired and separate
native/technical reads; no wording edits or post-edit closure credit. Escort,
independent-risk and definite abandonment-death alternatives remain distinct.
Thirty-six full 1/21 field diagnostics were read paired/native with the complete
static contexts reviewed initially; singleton/group cases remain needs-review
pending actual domains. The draft totals 15,679 authored dispositions and 15,077
changed values. Exact delta, protection and binary read-back pass with 630 exact
prior matching pairs.
Evidence: `localization/locales/ru/review/frostland-plain-survivors-01-06-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 178 adds six more plain survivor parents: 72 dispositions, 66 Russian
changes and six exact technical values. All had paired and separate native/technical
reads; one edit received twelve full-parent closure reads in each form. Armed
speaker identity, reported fire, lost-contact chronology and poisoning rescue stay
distinct. Thirty-six 1/21 count diagnostics were read paired/native; singleton
group cases remain needs-review pending actual domains. The draft totals 15,751
authored dispositions and 15,143 changed values. Exact delta, protection and binary
read-back pass with 990 exact prior matching pairs.
Evidence: `localization/locales/ru/review/frostland-plain-survivors-07-12-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 179 adds the final plain survivor and town parents: 24 dispositions,
22 Russian changes and two exact technical values. All had paired and separate
native/technical reads; no wording edit or post-edit closure credit. Ship-captain
sex/cause remain unspecified; town stay retains preparation and later invitation.
Ten full 1/21 field diagnostics were read paired/native, with singleton/group
domains still needs-review. All thirteen plain survivor parents now total 156
draft dispositions (143 Russian, thirteen technical), plus the twelve-field town.
The draft totals 15,775 authored dispositions and 15,165 changed values. Exact delta,
protection and binary read-back pass with 322 exact prior matching pairs.
Evidence: `localization/locales/ru/review/frostland-final-plain-survivors-town-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 180 adds all four Generic Frostland random-site parents: 25 dispositions,
21 Russian changes and four exact technical values. All had paired and separate
native/technical reads, no wording edits or post-edit closure credit. Navigation
name grammar, acquired resources, directions and future freezing remain distinct.
Two 1/21 field diagnostics were read paired/native; singleton domain stays open.
The draft totals 15,800 authored dispositions and 15,186 changed values. Exact
delta, protection and binary read-back pass with 563 exact prior matching pairs
and one bound Carry on context exception; existing values and guards unchanged.
Evidence: `localization/locales/ru/review/frostland-random-site-outcomes-author-edit/`.
Full source, semantic/independent and runtime acceptance remain open.

Batch 181 adds all 63 Holiday Gimmick fields across eleven stored parents,
including seven Christmas endings. Nine literary fields were prepared/read in
both forms first; one preparation repair had a full-field closure. The entire
batch had paired/native reads, with four final-ending closure fields after one
synchronized edit. Fifteen full expense 0/1/2/5/21 diagnostics were read in both
forms; actual amounts, calendar and branches remain unverified. Literary echoes,
speaker identities, public/home meals, gifts/food and years/forever stay distinct.
The draft totals 15,863 authored dispositions and 15,249 changed values. Exact delta,
protection and binary read-back pass with 94 exact prior matching pairs.
Evidence: `localization/locales/ru/review/holiday-christmas-complete-arc-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 182 adds eleven Londoners parents: 57 Russian fields covering victories,
protests and final-farewell alternatives. All had paired/native reads; one spacing
edit received four complete-parent closure reads in each form. Voluntary versus
coercive victories, explicit female departure and confirmed force casualties stay
distinct. Nine full count/food/casualty diagnostics were read paired/native, with
singleton/group and actual domains still needs-review. The draft totals 15,920
authored dispositions and 15,306 changed values. Exact delta, protection and binary
read-back pass with 92 exact prior matching pairs.
Evidence: `localization/locales/ru/review/londoners-victories-appearance-final-farewells-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 183 adds all three agitator variants: 60 Russian fields, each read
paired and separately in Russian. No wording edits or post-edit closure credit.
Different crowd reactions, local male actors, requests/actions and signed faction
changes stay distinct. Thirty complete 1/21 delta diagnostics were read in both
forms; actual tiers, formulas and amount domains remain unverified. The draft
totals 15,980 authored dispositions and 15,366 changed values. Exact delta,
protection and binary read-back pass with 36 exact prior matching pairs.
Evidence: `localization/locales/ru/review/londoners-agitator-variants-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 184 adds seven retaliation/father/first-graffiti parents: 62 Russian
fields, all read paired/native. Three edits received 39 whole-parent closure reads
in each form. Killed versus assaulted people, unknown note authors, father/daughter
uncertainty and Watch/guard/cleric roles remain distinct. Five fixed 3-day previews
retain their source wording without timer or branch acceptance. The draft totals
16,042 authored dispositions and 15,428 changed values. Exact delta, protection and
binary read-back pass with 77 exact prior matching pairs.
Evidence: `localization/locales/ru/review/londoners-retaliation-father-first-graffiti-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 185 adds four graffiti aftermath/protest parents: 26 Russian fields,
all read paired/native. No edits or invented post-edit closure credit. Prayers
for souls, generic hot soup, distinct quoted groups and the beaten male writer
retain source uncertainty and attribution. Fixed 3-day OR and force/rights choices
remain distinct without engine acceptance. The draft totals 16,068 authored
dispositions and 15,454 changed values. Exact delta, protection and binary
read-back pass with 90 exact prior matching pairs.
Evidence: `localization/locales/ru/review/londoners-graffiti-support-protest-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 186 adds three food-theft/protest parents: 39 Russian fields,
all read paired and separately in Russian. First-theft allegation, repeated theft,
possible partial recovery, crowd attribution and three-day promises stay distinct.
Four full 1/21 ration views are linguistic diagnostics, not runtime amount proof.
The draft totals 16,107 authored dispositions and 15,493 changed values.
Exact delta, protection and binary read-back pass with 129 exact prior pairs.
Evidence: `localization/locales/ru/review/londoners-food-thefts-protest-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 187 adds ten Londoners theft/capture/cessation parents: 81 Russian
fields, all read paired and separately in Russian. One grammar correction received
twelve-field paired/native closure. Murder victims remain distinct from the caught
non-murderer; prison, penance and two release endings retain their different facts.
Four full Wood 1/21 views are linguistic diagnostics; fixed 53/47 rewards stay exact.
The draft totals 16,188 authored dispositions and 15,574 changed values.
Exact delta, protection and read-back pass with 382 exact prior matching pairs.
Evidence: `localization/locales/ru/review/londoners-wood-thefts-consequences-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 188 adds thirteen opening/family/Winterhome/refugee parents:
74 Russian fields, all read paired and separately in Russian. Four corrections
received thirty-one whole-parent closure fields in each form. Fifteen final
whole count views retain number-neutral labels; source crowd/illness consistency
and actual counter domains remain needs-review. Three wave previews, absent
Nansen and attributed last-survivor claims stay distinct. The draft totals
16,262 authored dispositions and 15,648 changed values. Exact delta, protection
and read-back pass with 51 exact prior matching pairs.
Evidence: `localization/locales/ru/review/new-home-family-winterhome-refugees-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 189 adds nine Order coercion/guard-consequence parents: 65 Russian
fields, all read paired and separately in Russian. No wording edits or invented
post-edit closure credit. Device versus human, prison wardens versus guards,
death/injury/unconsciousness, quoted accusations and linked guard incidents stay
distinct. Fixed eight-hour repair and all source whitespace are preserved.
The draft totals 16,327 authored dispositions and 15,713 changed values.
Exact delta, protection and read-back pass with 346 exact prior matching pairs.
Evidence: `localization/locales/ru/review/order-coercion-guard-consequences-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 190 adds fourteen Watch/Patrol/informer/prison/propaganda parents:
93 Russian fields, all read paired and separately in Russian. Two corrections
received sixteen whole-parent closure fields in each form. Five bounded actual
case solutions retain child-address uncertainty, historical references, Dickens
and the cold-revenge idiom. Alternative injuries/death and fabricated cover stories
stay distinct. The draft totals 16,420 authored dispositions and 15,806 changed
values. Exact delta, protection and read-back pass with 440 exact prior pairs.
Evidence: `localization/locales/ru/review/order-patrol-informers-prison-propaganda-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 191 adds thirteen New Order/Dissident/book-purge parents: 81
Russian fields, all read paired and separately in Russian. Two possession
clarifications received fifteen whole-parent closure fields in each form.
Four bounded actual case solutions retain relayed voices, grey-haired speaker
uncertainty and metaphor callbacks. Separate engineer fates, book retention and
50%/25% reductions for 24 hours remain distinct. The draft totals 16,501 authored
dispositions and 15,887 changed values. Exact delta, protection and read-back
pass with 253 exact prior matching pairs.
Evidence: `localization/locales/ru/review/new-order-dissident-book-purges-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 192 adds seven remaining Order parents: 40 Russian fields,
all read paired and separately in Russian. Two full death-counter 1/21 views
remain linguistic diagnostics. Approximate quarter, mirrored assault roles and
suspect versus proven guilt stay distinct. Two exact contextual pairs retain
the named Prison building versus generic TLA imprisonment; old values unchanged.
The draft totals 16,541 authored dispositions and 15,927 changed values.
Exact delta, protection and read-back pass with 257 ordinary exact prior pairs.
Evidence: `localization/locales/ru/review/new-order-declaration-informer-assaults-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 193 adds nine complete Reconquest Endless resource-dispute parents:
80 Russian fields, all read paired and separately in Russian. One antecedent fix
received eight whole-parent closure fields in each form. Disputed ownership,
separate Favour exhaustion, resource gains versus a 150-Coal shipment and fixed
200/100/1 gains remain distinct. Two bounded title solutions retain food-struggle
and core-discord meanings. The draft totals 16,621 authored dispositions and
16,007 changed values. Exact delta, protection and read-back pass; within-batch
repetitions match, with no earlier same-English mappings or exceptions.
Evidence: `localization/locales/ru/review/reconquest-endless-resource-disputes-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

The settlement-Loyal repair corrects two existing authored fields without
increasing draft coverage: state label 19110 now matches approved «Верное», while
tutorial 19441 uses ordinary lowercase loyalty rather than Faith Devotion.
Nine whole closure fields were read paired/native. The fourteen-row selector
separates named state, six future conditions and ordinary people descriptions.
Regression: the six must-be-Loyal conditions must retain the same state label;
generic loyalty must not import a separate HUD statistic. LANG repair checks
validate recomputed byte size and preserve record count, raw keys and unrelated
records; the first uint32 is a size field, not an opaque version constant.
The verified LANG differs in exactly two values; source/glossary unchanged.
Evidence: `localization/locales/ru/review/settlement-loyal-status-author-repair/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 194 adds twelve Reconquest Endless crisis/aftermath parents:
72 Russian fields, all read paired and separately in Russian. Six ally-aid
directions, three-day/until-SENT timing, different registers and helped versus
self-repaired outcomes remain distinct. All six Loyal prerequisites now use the
repaired approved state label «Верное». Two bounded idiom/register records carry
no extra read credit. No wording edits or post-edit closure credit. The draft
totals 16,693 authored dispositions and 16,079 changed values. Exact delta,
protection and read-back pass with 322 exact prior matching pairs.
Evidence: `localization/locales/ru/review/reconquest-endless-settlement-crises-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 195 adds fifteen Reconquest Endless workplace/customs parents:
105 Russian fields, all read paired and separately in Russian. Three corrections
remove an invented instigator, distinguish consequence from purpose, and leave
arrival transport unspecified; all 21 affected-parent fields received paired/native
closure. Five actual address/idiom records add no extra read credit. Settlement
voices, allegations, supported roles and punishment choices remain distinct.
The draft totals 16,798 authored dispositions and 16,184 changed values; actual
candidate field coverage is 72.17%, with 6,179 candidates awaiting authored text.
Exact delta, protection and read-back pass with 720 exact prior matching pairs.
Original terminal events confirm the sole build and verifier completed after lost
observer output; neither was relaunched.
Evidence: `localization/locales/ru/review/reconquest-endless-workplace-customs-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 196 adds eighteen Reconquest Endless settlement-improvement parents:
121 Russian fields, all read paired and separately in Russian. Six prebuild
corrections received full forty-field paired/native parent closure. Seven actual
language/idiom records add no extra read credit. Missing children, temporary
parental care, reported medical/compost beliefs, uncertain grave identities,
tool loans and a decision to burn files retain their source scope.
The draft totals 16,919 authored dispositions and 16,305 changed values;
candidate field coverage is 72.71%, with 6,058 awaiting authored text.
Exact delta, protection and read-back pass with 1,184 exact prior matching pairs.
Canonical authoring regressions now cover unspecified travel and the distinction
between purpose, consequence and completion.
Evidence: `localization/locales/ru/review/reconquest-endless-settlement-improvements-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 197 adds sixteen Reconquest Frostland exploration parents:
96 Russian changes and 20 exact technical dispositions, 116 fields total. All
Russian fields received paired/native reads and technical values separate checks.
Nine prebuild corrections received full closure: 56 Russian fields paired/native
and 11 technical fields. Twenty full literal 1/21 views cover ten variable-bearing
fields; two singleton survivor/group narratives and actual formatter domains remain
needs-review. Seven actual title/idiom/quote/name solutions add no extra read credit.
The draft totals 17,035 authored dispositions and 16,401 changed values;
candidate field coverage is 73.13%, with 5,962 awaiting authored text.
Exact delta, protection and read-back pass with 2,281 exact prior matching pairs
and four bound Carry on context exceptions. All previous values remain unchanged.
Evidence: `localization/locales/ru/review/reconquest-frostland-first-sites-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 198 adds nineteen Reconquest Frostland exploration parents:
114 Russian changes and 23 exact technical dispositions, 137 fields total. All
Russian fields received paired/native reads and technical values separate checks.
Four prebuild wording corrections received full closure: 36 Russian fields
paired/native and six technical fields. Twenty-eight initial literal 1/21 views
cover fourteen fields; four Steel-branch views were corrected from generic Wood
to source-supported Steel and reread paired/native. Final unique coverage remains
28 views; singleton group narratives and actual formatter domains remain needs-review.
Nine local title/idiom/quote records add no extra read credit; the English possessive
echo in Children of Mine remains a full-special-text audit item.
The draft totals 17,172 authored dispositions and 16,515 changed values;
candidate field coverage is 73.64%, with 5,848 awaiting authored text.
Exact delta, protection and read-back pass with 3,540 exact prior matching pairs
and five bound Carry on context exceptions. Reconquest Frostland has 253 of 313
stored dispositions, with 60 remaining. Full editorial acceptance remains open.
Evidence: `localization/locales/ru/review/reconquest-frostland-ruins-bridge-convoys-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 199 adds twenty-five route/aid/Hot Springs consequence parents:
135 Russian changes and nine exact technical dispositions, 144 fields total.
All Russian fields received paired/native reads and technical values separate checks.
Eight prebuild corrections received full closure: 36 Russian fields paired/native
and six technical fields. Nine actual idiom/register/quote/name records add no extra
read credit. Fixed costs and casualties were read in full context; no variable
placeholders or synthetic quantity views in translated values. Different aid
recipients, Frank versus friend/report voices, medical beliefs and conditional
saboteur continuity remain distinct. All 313 Reconquest Frostland stored fields
now have authored dispositions, with full editorial/runtime acceptance still open.
The draft totals 17,316 authored dispositions and 16,650 changed values;
candidate field coverage is 74.24%, with 5,713 awaiting authored text.
Exact delta, protection and read-back pass with 2,214 exact prior matching pairs
and five bound Carry on context exceptions. All previous values remain unchanged.
Evidence: `localization/locales/ru/review/reconquest-safe-routes-aid-hot-springs-consequences-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 200 adds twenty-eight Children’s Mine/Shipwreck consequence parents:
150 Russian fields, all read paired and separately in Russian. Six prebuild
corrections received 30-field paired/native closure. Ten actual language/agency/
idiom records add no extra read credit. The last parent continued beyond the
previous planned cutoff: full-source membership rejected the 148-field range and
verified the 150-field range through 8356, including its body/title. The canonical
scope recipe now groups complete parents before selecting a batch.
Child health/return variants, treatment alternatives, quarantine consequences,
unproven accusations and reciprocal trade remain distinct. All 216 stored Scenario
consequence fields now have authored dispositions; full acceptance stays open.
The draft totals 17,466 authored dispositions and 16,800 changed values;
candidate field coverage is 74.91%, with 5,563 awaiting authored text.
Exact delta, protection and read-back pass with 2,623 exact previous matching pairs
and no context exceptions. All previous values remain unchanged.
Evidence: `localization/locales/ru/review/reconquest-children-shipwreck-consequences-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 201 adds twenty-four complete Scenario diplomacy parents: 133 Russian
fields covering Children’s Mine, New London and initial Hot Springs contact.
All fields were read paired and separately in Russian; four net edited fields
received twelve unique final closure fields. Three earlier task-parent reads in
each mode were superseded before build. Twelve literal conditional/name views
and six actual local solutions do not establish runtime or independent acceptance.
Resource requests, shipment promises, dispatch-before-food policy, conditional
Steam Cores, autonomous settlement voices and the final refugee appeal stay distinct.
Eleven displayed New London labels have exact context exceptions against the old
held English rename-comparison value; that unresolved hold remains unchanged.
The draft totals 17,599 authored dispositions and 16,933 changed values;
candidate field coverage is 75.51%, with 5,430 awaiting authored text.
Exact delta, protection and binary read-back pass; 928 other previous matching
pairs are exact. All older batch values remain unchanged.
Evidence: `localization/locales/ru/review/reconquest-diplomacy-mine-new-london-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 202 adds twenty-eight complete Scenario diplomacy/improvement parents:
131 Russian fields covering Hot Springs, Shipwreck Camp and Mine child events.
All fields were read paired and separately in Russian. Six prebuild corrections
received 26-field paired/native closure. Two literal city-name examples and ten
actual local cases add no global census or independent acceptance credit.
Conditional aid, community beliefs, debt despite hostile advice, requested versus
sent resources, work/food accusations and different child rescue outcomes remain
distinct. All 224 stored Scenario diplomacy fields now have authored dispositions;
full source, semantic and runtime acceptance remain open.
The draft totals 17,730 authored dispositions and 17,064 changed values;
candidate field coverage is 76.09%, with 5,299 awaiting authored text.
Exact delta, protection and binary read-back pass; 1,773 previous matching pairs
are exact with no exceptions. All older batch values remain unchanged.
Evidence: `localization/locales/ru/review/reconquest-springs-camp-diplomacy-mine-improvements-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 203 adds twenty-two complete settlement-improvement parents: 130 Russian
fields spanning Mine repopulation/routes, Hot Springs geyser/treatment/conflicts,
and Camp illness/registry/food/housing/crime. Full paired and separate Russian
reads are complete. Ten prebuild corrections received 58-field closure. A later
CAN-versus-READY wording repair received five more full-parent fields, for 63
unique final closure fields. Both artifact versions passed build/read-back checks;
immutable intermediate inputs and exact one-value final delta are retained.
Daily and alternate-day offers, different burn deaths, attributed medical beliefs,
suspected culprits, institutional/individual voice and conditional help stay distinct.
Twelve actual local cases add no global census or independent acceptance credit.
The draft totals 17,860 authored dispositions and 17,194 changed values;
candidate field coverage is 76.67%, with 5,169 awaiting authored text.
Exact delta and protection pass; 1,923 previous matching pairs are exact and one
report-versus-travel Carry on exception is bound. Older batch values unchanged.
Evidence: `localization/locales/ru/review/reconquest-settlement-repopulation-geyser-camp-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 204 adds thirty complete parents: 131 Russian changes plus two exact
unresolved naming markers, for 133 dispositions. Camp completion/routes, scenario
intro/independence/refugees, four endings and six edicts retain separate voices,
conditions and outcomes. All Russian fields received paired and separate native
reads; nine corrections received 40-field closure. Fourteen local-case solutions
add no global census or independent acceptance credit. All 203 stored Scenario
improvement fields now have changed draft text; full acceptance remains open.
Naming markers 8815/8816 stay English pending source/visibility adjudication;
neither is an accepted technical exclusion or Russian completion.
The draft totals 17,993 authored dispositions and 17,325 changed values;
candidate field coverage is 77.25%, with 5,037 lacking authored dispositions.
The 64 unchanged authored candidates include the new placeholder-title hold.
Exact delta, protection and binary read-back pass; 981 previous matching pairs
are exact with no exceptions. Older batch values remain unchanged.
Evidence: `localization/locales/ru/review/reconquest-camp-endings-independence-edicts-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 205 adds twenty-six complete parents: 132 Russian changes and one exact
protected siteName token, for 133 dispositions. Five final edicts, hints, failure,
settlement contact and New London supply/rescue messages received complete paired
and separate Russian reads. Three corrections received fourteen Russian closure
fields plus one technical check. Thirteen local-case solutions add no global census
or independent acceptance credit. All 55 stored Scenario edict fields are drafted;
Snow Pits versus Corpse Disposal wording remains a full terminology follow-up.
The draft totals 18,126 authored dispositions and 17,457 changed values;
candidate field coverage is 77.84%, with 4,905 lacking authored dispositions.
Exact delta, protection and read-back pass; 1,296 prior matching pairs are exact.
Twenty exact context pairs preserve displayed names versus a held comparison value,
unsexed Outpost versus supported male replies, and group versus individual status.
All matching prior replies were enumerated; older batch values remain unchanged.
Evidence: `localization/locales/ru/review/reconquest-final-edicts-hints-new-london-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 206 adds twenty-one complete parents: 132 Russian changes and one exact
protected effect, for 133 dispositions. Final New London messages and first Refugees
Frostland camps/mine/lords/lore received full paired and separate Russian reads.
Five corrections received 33-field closure. Twenty-two literal 1/21 views cover
eleven mixed fields; three singleton group stories remain needs-review until their
actual domain/minimum or wording is resolved. Fifteen local solutions add no global
census or independent acceptance credit. Diary/letter identities and the unknown
engineer gift remain unexpanded; historical London differs from New London.
All 280 stored core Reconquest dispositions are prepared: 277 changed Russian
values, two unresolved naming markers and one protected token, not full acceptance.
The draft totals 18,259 authored dispositions and 17,589 changed values;
candidate field coverage is 78.43%, with 4,773 lacking authored dispositions.
Exact delta, protection and read-back pass; 1,489 prior matching pairs are exact,
with five bound displayed-name versus held-comparison context pairs.
Evidence: `localization/locales/ru/review/reconquest-last-messages-refugees-first-lore-author-edit/`.
Full source, semantic/special-text/independent and runtime acceptance remain open.

Batch 207 adds twenty-three complete parents: 87 Russian changes and 48 complete
English source holds under the existing whole-value preservation contract, for 135
dispositions. The source-held records are not accepted exclusions or translated text.
Outposts, resources, survivor alternatives, Craven's letter and the dying appeal
received full paired and separate Russian reads. Three edits received 18-field
closure. Thirty-two literal 1/21 views cover sixteen mixed fields; six singleton
group cases remain needs-review until their actual domain or wording is resolved.
Twelve actual local solutions add no global census or independent acceptance credit.
All 173 stored Refugees Frostland dispositions are now drafted: 172 Russian changes
and one pure protected effect, not final source/semantic/runtime acceptance.
The draft totals 18,394 authored dispositions and 17,676 changed values;
candidate field coverage is 78.82%, with 4,686 lacking authored dispositions.
Exact delta, protection and read-back pass; 1,365 prior matching pairs are exact,
with no context exceptions. Full source, special-text and independent gates remain open.
Evidence: `localization/locales/ru/review/refugees-outposts-survivors-and-held-incidents-author-edit/`.

Batch 208 adds twenty-nine complete parents: 87 Russian changes and 50 complete
English source holds, for 137 dispositions. Collective introduction, rescue results,
Beacon petition, population milestones, suicide note, memorial and reunited couple,
and first arrival variants received full paired and separate Russian reads.
Five prebuild edits received 17-field closure; thirteen actual local solutions and
ten complete character cases add no global census or independent acceptance credit.
Fixed counts and colour-only map markup retain source values; no synthetic quantity
views or actual engine/trigger proof are claimed. All 98 stored Refugees unused-family
records now have exact-English held dispositions, not final technical exclusions.
The draft totals 18,531 authored dispositions and 17,763 changed values;
candidate field coverage is 79.21%, with 4,599 lacking authored dispositions.
Exact delta, protection and read-back pass; 1,964 prior matching pairs are exact,
with fourteen exact reply-context pairs and no prior value changes.
Evidence: `localization/locales/ru/review/refugees-rescue-beacon-and-first-arrivals-author-edit/`.
Full source, glossary, semantic/special-text/independent and runtime gates remain open.

Batch 209 adds twenty-eight complete parents, 140 Russian changes. Remaining
arrival variants, stranger rumours, hungry lords, health warnings, Old Habits and
first ration demands received full paired and separate Russian reads.
Three prebuild repairs received twelve-field closure; ten literal 1/2/5/21 counter
views and sixteen actual local solutions add no global census or independent credit.
Reported Craven orders, uncertain intent/disease, explicit versus unknown voices,
two-day housing/feeding needs, the building alternatives with three in total and ration recipients remain
distinct. A rejected pre-authoring final-space mismatch was corrected before project
outputs; successful build and verifier each ran once. All earlier holds remain open.
The draft totals 18,671 authored dispositions and 17,903 changed values;
candidate field coverage is 79.83%, with 4,459 lacking authored dispositions.
Exact delta, protection and read-back pass; 3,022 prior matching pairs are exact,
with no context exceptions. Full source/editorial/independent/runtime gates remain open.
Evidence: `localization/locales/ru/review/refugees-strangers-hungry-lords-and-old-habits-author-edit/`.

Batch 210 adds twenty-five complete parents, 138 Russian changes. Ration/theft
consequences, sick-lord care alternatives, Craven's distinct death/survival voices,
child arrivals and first class conflicts received full paired and separate Russian reads.
Five prebuild edits received 25-field closure; four full count diagnostics and
seventeen actual local solutions add no global census or independent acceptance credit.
Two prior quest fields corroborate treatment facilities, not beds; existing values
remain unchanged. Hands-cutting versus death, cure versus facility opening, uncertain
disease stories and Craven's great/bad reversal remain distinct. Earlier holds persist.
The draft totals 18,809 authored dispositions and 18,041 changed values;
candidate field coverage is 80.45%, with 4,321 lacking authored dispositions.
Exact delta, protection and read-back pass; 3,064 prior matching pairs are exact,
with no context exceptions. Full source/editorial/independent/runtime gates remain open.
Evidence: `localization/locales/ru/review/refugees-ration-aftermath-sick-lords-and-craven-author-edit/`.

Batch 211 adds fifteen complete parents, 142 Russian changes. Class-conflict
offences, punishment alternatives, excluded-camp aid/theft and weapon demands
received full paired and separate Russian reads. Three prebuild repairs received
34-field closure; fifteen actual local solutions add no global census or independent
acceptance credit. Victim/offender roles, unknown speaker gender, attributed claims,
fixed resources/deadlines and proverb solutions remain distinct. Four older promise
fields provide paired terminology context, without new target or full-parent credit.
The draft totals 18,951 authored dispositions and 18,183 changed values;
candidate field coverage is 81.08%, with 4,179 lacking authored dispositions.
Exact delta, protection and read-back pass; 1,294 prior matching pairs are exact,
with one bound named-Prison/generic-imprisonment pair and no old-value changes.
Evidence: `localization/locales/ru/review/refugees-class-conflict-and-camp-retaliation-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 212 adds nineteen complete parents, 135 Russian changes. Five distinct
Refugees endings, past discoveries and health/food demands received full paired and
separate Russian reads. Four prebuild corrections received 23-field closure; twelve
literal variable views check count-neutral Ration wording without engine-domain proof.
Nineteen actual local decisions, three complete character cases and two older paired
duration fields add no global census or independent acceptance credit. Unknown time,
attributed claims, admission versus cure, Triage deaths and differing deadlines remain
explicit. All 531 stored main Refugees fields now have Russian drafts; the separate
98-field unused namespace retains English locks and unresolved reachability/exclusion.
The draft totals 19,086 authored dispositions and 18,318 changed values;
candidate field coverage is 81.68%, with 4,044 lacking authored dispositions.
Exact delta, protection and read-back pass; 1,812 prior pairs are exact, no exceptions
or old-value changes. Original build terminal metadata was not observed; complete
output/manifest and actual artifact were independently verified without rebuilding.
Evidence: `localization/locales/ru/review/refugees-endings-past-discoveries-health-food-demands-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 213 adds thirteen complete parents, 140 Russian changes. Shelter and
home/work heating demands plus advice received full paired and separate Russian reads.
Three prebuild corrections received 33-field closure; 48 full literal variable views
check count-neutral grammar without proving actual domains or engine quest execution.
Thirteen local solutions, two complete character cases and two older paired work-cold
fields add no global census or independent acceptance credit. Housing quality/counts,
sequential heating start and holding periods, differing branches and unknown workplace
location remain distinct. The draft totals 19,226 authored dispositions and 18,458
changed values; candidate field coverage is 82.31%, with 3,904 lacking dispositions.
Exact delta, protection and read-back pass; 1,451 earlier pairs are exact, no exceptions
or old-value changes. Build and verifier original sessions both terminated with zero.
Evidence: `localization/locales/ru/review/simple-shelter-and-home-work-heating-demands-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 214 adds 26 complete parents, 128 Russian changes and five exact technical
dispositions. Sociotech advice and Arks introduction, loss/danger and expedition
records received 128 full paired/native reads plus five technical inspections.
Five corrections received 28-field closure; six generic-resource views check grammar
without proving reward pools or runtime domains. Law alternatives, medical risk,
Ark states, Chilly threshold, unknown distance and expedition outcomes stay distinct.
The draft totals 19,359 authored dispositions and 18,586 changed values;
candidate field coverage is 82.88%, with 3,776 lacking authored dispositions.
Exact delta, protection and read-back pass; 2,394 earlier pairs exact, no exceptions
or old-value changes. Build and verifier original sessions terminated with zero.
A bounded distance follow-up found 5814 closeness wording requiring full-parent
review/repair before the next ordinary batch; no clean global distance claim.
Evidence: `localization/locales/ru/review/sociotech-hints-and-arks-first-expeditions-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

The 5814 distance repair removes the unsupported closeness qualifier from the
older faith-relic burning report. Its complete seven-field parent received paired
and separate Russian reads before and after correction. Exactly one ordered value
changed; all other record bytes, keys, source/dependency hashes and coverage counts
remain unchanged. The rebuilt artifact passes preservation and exact round-trip checks.
This closes the specific finding recorded with batch 214. Historical input receipts
remain bound to their original versions; the repair snapshot preserves the old batch.
Evidence: `localization/locales/ru/review/faith-relic-burning-distance-author-repair/`.
All whole-game source/editorial/special-text/independent/runtime gates remain open.

Batch 215 adds 22 complete parents, 127 Russian changes and seven protected
site-name dispositions. Arks expeditions and New Manchester messenger/aid branches
received full paired/native reads plus technical inspection. Four repairs received
18-field Russian closure and two technical rechecks; twelve generic-resource views
check grammar without engine-domain proof. Recurring male messenger, distinct woman
caregiver, medical alternatives, aid states, inferred past transport and chronology
remain separate. Eleven older paired vehicle-term fields, 22 local decisions and
three new complete character cases add no global census or independent credit.
The draft totals 19,493 authored dispositions and 18,713 changed values;
candidate field coverage is 83.44%, with 3,649 lacking authored dispositions.
Exact delta, protection and read-back pass; 2,483 earlier pairs exact, no exceptions
or old-value changes. Build and verifier original sessions terminated with zero.
Evidence: `localization/locales/ru/review/arks-expeditions-new-manchester-messenger-and-aid-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 216 adds 23 complete parents, 125 Russian changes and eleven protected
technical dispositions. Final New Manchester appeals, seven Winterhome endings and
first Winterhome lore received full paired/native reads plus technical inspection.
Twelve repairs received 57-field Russian closure and six technical rechecks;
22 full literal quantity views check grammar without actual formatter-domain proof.
Distinct letter and narrative voices, guilt versus completed deaths, evacuation tiers, vehicle
states and escort/shipments remain distinct. Six new character cases, 23 local
solutions and 22 older paired label fields add no global census or independent credit.
All 248 stored TechHaven/Arks fields have dispositions (236 Russian, twelve exact
technical); all 28 stored Winterhome ending fields are Russian drafts. Other text
families, source completeness, runtime branches and final acceptance remain open.
The draft totals 19,629 authored dispositions and 18,838 changed values;
candidate field coverage is 84.00%, with 3,524 lacking authored dispositions.
Exact delta, protection and read-back pass; 2,387 earlier pairs exact, no exceptions
or old-value changes. Build and verifier original sessions terminated with zero.
Evidence: `localization/locales/ru/review/new-manchester-last-appeals-winterhome-endings-first-lore-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 217 adds twenty complete parents, 113 Russian changes and nineteen exact
technical dispositions. Winterhome Frostland, pressure-release and first malfunction
branches received full paired/native reads plus technical inspection. Six prebuild
repairs received 39-field Russian closure/six technical rechecks; a late fish-species
number correction received four-field Russian closure/one technical recheck. First
build inputs/artifact are frozen, its process was terminal before editing, and the
final rebuild differs by exactly one fish value with all other record bytes unchanged.
Thirty full quantity views were read; 10582 composite/singleton compatibility remains
needs-review, with all earlier actual-domain questions retained. Three new character
findings, twenty local solutions and nine older paired labels add no global/independent
credit. All 136 stored Winterhome Frostland fields have dispositions (106 Russian,
30 exact technical), without whole-game source/runtime/editorial acceptance.
The draft totals 19,761 authored dispositions and 18,951 changed values;
candidate field coverage is 84.50%, with 3,411 lacking authored dispositions.
Final delta, protection and read-back pass; 2,957 prior pairs exact, with three precise
path/acknowledgement exceptions and no old-value changes. Both builds and the one
final-version verifier terminated with zero on their original observed sessions.
Evidence: `localization/locales/ru/review/winterhome-frostland-lore-generator-stress-first-repairs-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 218 adds 133 independent Russian display-field drafts across 24 complete
Winterhome parents 10652-10784: later Generator repairs/failures, the final warning,
an amputee evacuation plea, worried crowds, missing children and the Snow Pit
alternative. Every field was read paired and separately in Russian. Four prebuild
edits received twenty-field complete-parent paired/native closure. Staffing/time
branches, further 10% range/1 heat-level losses, unknown amputee sex, distinct
missing-child/search groups and uncertain fate remain source-faithful. 24 local
solutions and six new bounded character findings add no global/independent credit.
No variable views were needed; fixed quantities were read in their actual fields.
The draft totals 19,894 authored dispositions and 19,084 changed values; candidate
field coverage is 85.10%, with 3,278 still lacking authored dispositions. Build and
one final-version verifier exited zero on their original observed sessions. Keys,
protection, ordered delta and read-back pass; 934 prior pairs exact, two precise
journey/acknowledgement exceptions, no old-value changes.
Evidence: `localization/locales/ru/review/winterhome-late-generator-stages-worries-and-missing-children-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 219 adds 78 independent Russian display-field drafts and 52 exact held-source
dispositions across 28 complete parents 10785-10914. Rescue outcomes retain separate
early death, recovery, above-elbow amputation and later death; timely treatment is
distinct from completed cure. Violent thug register, food-risk uncertainty and the
legacy hunting-death introduction remain source-faithful. All 78 Russian values
received full paired/native reads; four prebuild repairs received 17-field whole-parent
paired/native closure. 52 DO NOT TRANSLATE English/Polish values were inspected and
preserved exactly; these are pending source holds, not Russian translations or
accepted technical exclusions. 16 Russian-containing local parent solutions, 12 held-only
decisions, four new character findings and three older medical pairs add no global
or independent credit. No synthetic variable views were needed.
The draft totals 20,024 authored dispositions and 19,162 changed values; candidate
field coverage is 85.45%, with 3,200 lacking authored dispositions. The one build and
one final-version verifier exited zero on their original sessions. Ordered delta,
keys, protection and read-back pass; 961 prior pairs exact, two precise journey/report
exceptions, no old-value changes.
Evidence: `localization/locales/ru/review/winterhome-rescue-food-warning-and-held-backup-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and all earlier holds remain open.

Batch 220 adds 166 independent Russian drafts across 36 full parents 10915-11117,
plus 34 protected legacy source holds, one unfinished displayed-source hold 11044,
and two exact empty values. Evacuation priorities/capacity, final events, distinct
arrival voices and child-care outcomes retain their branch states and quantities.
166 full paired/native reads, nine prebuild edits with 74-field whole-parent closure,
and eight full quantity views were completed. 27 Russian-parent decisions, nine
held-only decisions and nine new character findings add no global/independent credit.
The first build rejected a legitimate protected empty source before output. The
shared guard now permits only explicit exact protected empty holds; seven guard
tests include all 30 original empty records and negative deletion/whitespace/reason
cases. The successful retry preserves both current empty records byte-for-byte.
The final build and one verifier exited zero on their original observed sessions.
The draft totals 20,227 authored dispositions and 19,328 changed values; candidate
field coverage is 86.19%, with 3,033 lacking authored dispositions and 65 authored
unchanged candidates. Ordered delta, keys, protection and read-back pass; 1,532 prior
pairs exact, zero exceptions, no prior target changes. 11044 and earlier holds remain
pending source adjudication; quantity probes do not prove actual engine domains.
Evidence: `localization/locales/ru/review/winterhome-evacuation-priorities-final-story-and-child-care-author-edit/`.
Full source/editorial/special-text/independent/runtime gates remain open.

The neutral-past/Technology Tree repair updates two older values without changing
coverage. The necessity response 4657 now preserves past firstperson agency without
choosing personal sex; the hotkey label 11773 matches the two actual interface names.
Both complete parents (eight fields) received paired/native reads before and after,
plus two supporting UI label pairs. One build and one repair verifier exited zero;
exactly two ordered values changed and all unrelated LANG record bytes remain exact.
The draft stays at 20,227 dispositions/19,328 changed values (86.19% candidate fields).
The next 208 source fields have been fully read, with speaker evidence prepared, but
are not yet authored Russian. Existing source/special/independent/runtime gates and
all earlier holds remain open.
Evidence: `localization/locales/ru/review/neutral-past-and-technology-tree-author-repair/`.

Batch 221 adds 208 independent Russian fields across 33 complete parents 11118-11325:
Dreadnought advice/capacity, family requests, Generator/clearance reports, engineers,
two escape directions, the elderly note, teacher, amputees and London-lie blackmail.
All 208 fields received paired/native reads. Sixteen prebuild refinements received
79-field complete-parent paired/native closure; twelve full quantity views were read.
33 local solutions and eleven previously read character cases/one finding add no
global or independent credit. 21 earlier labels support names; repaired Tree/neutral
past context was reused. Capacity increases to 200/300/400/500, first-deck costs of 300 Steel plus 1 Steam Core,
and a minimum of 250 Rations remain distinct; future/actual states, role genders, quoted beliefs,
two destinations and the joint note retain source scope. One build and one
final verifier exited zero on their original sessions; keys, ordered delta, protection
and read-back pass. 3,900 prior pairs exact, zero exceptions, no older-target changes.
The draft totals 20,435 dispositions/19,536 changed values (87.11% candidate fields),
with 2,825 lacking authored dispositions and 65 authored unchanged candidates.
The remaining 234 Dilemmas fields are disjoint: 116 protected Debug fields 5059-5174
and 118 Winterhome/miniSNOPs candidates 11326-11443, in 28 full parents. They were
selected by actual ID difference, without future source reads or accepted exclusions.
Evidence: `localization/locales/ru/review/winterhome-dreadnought-advice-families-and-london-lie-author-edit/`.
Full source/editorial/special-text/independent/runtime gates and earlier holds remain open.

Batch 222 adds 118 Russian changes and 116 protected Debug source holds across
28 complete parents in disjoint runs 5059-5174 and 11326-11443. The Russian fields
cover final Winterhome events and mini-demands. All 118 received paired/native
reads; six refinements received 51-field complete-parent closure, and twenty full
quantity views were read paired/native. The 116 originals were inspected and kept
exactly; they are not translations or accepted technical exclusions. One build and
one final verifier exited zero on their original sessions. All keys, ordered changes,
protected values and read-back pass; 1,537 prior pairs match with zero exceptions.
All 9,129 stored Generated/DilemmasConfig fields now have draft dispositions:
8,596 changed values and 533 unchanged values. This does not close source holds,
player visibility, whole-family editorial or runtime acceptance. The complete draft
has 20,669 dispositions/19,654 changed values (87.64% of candidate fields), with
2,707 candidates lacking dispositions and 65 authored unchanged candidates.
Evidence: `localization/locales/ru/review/winterhome-last-events-mini-demands-and-held-debug-author-edit/`.
Next metadata selection covers five complete Oneliners groups, fields19460-19621
(162 fields), whose full source values have not yet been read. All earlier full
source/glossary/special-text/independent/runtime gates and held cases remain open.

Batch 223 adds 162 independent Russian display fields19460-19621 in five complete
Oneliners groups: storm/faith/order reactions, cannibalism, Winterhome ruins,
Endless Mode objects and assault onlookers. All162 received paired/native reads;
nine refinements received45-field complete-context closure. No numeric/placeholder
substitution views were required. One build and one final verifier exited zero on
their original sessions; all-record keys, ordered changes, protection and read-back
pass. Anonymous speakers remain distinct from male referents; transport mode and
medical severity are not invented. Explicit non-Entries group completeness now has
seven focused positive/negative tests; the historical verifier is unchanged.
The draft totals20,831 dispositions/19,816 changed values (88.36% candidate fields),
with2,545 candidates lacking dispositions and65 authored unchanged candidates.
167 of1,897 stored Oneliners fields now have Russian dispositions;1,730 remain.
Evidence: `localization/locales/ru/review/oneliners-storm-cannibalism-ruins-endless-assault-author-edit/`.
The next186 fields are disjoint:19622-19674 and19680-19812, with earlier five
DLC3_johnny/Elysium fields preserved. All global source/glossary/special-text,
semantic/clean-independent/runtime gates and earlier holds remain open.

Batch 224 adds 186 independent Russian display fields in25 complete groups,
covering agitators, graffiti, faith/order, theft, chants and eleven failure contexts.
All186 received paired/native reads;15 refinements received67-field complete-context
closure. A late CAN correction received four further paired/native context reads.
Preparation recovered from three wrong representative metadata IDs; exact intended
target edits were verified, and missing outputs resumed without repeating mutation.
The first successful build inputs/artifact were preserved before the late correction.
Both builds and both verifiers exited zero on their original sessions; final keys,
ordered changes, protection and read-back pass. Only19773 differs between artifacts.
The draft totals21,017 dispositions/20,002 changed values (89.19% candidate fields),
with2,359 candidates lacking dispositions and65 authored unchanged candidates.
353 of1,897 stored Oneliners fields have dispositions;1,544 remain. Chant provenance
and all full source/glossary/special-text/semantic/independent/runtime gates stay open.
Evidence: `localization/locales/ru/review/oneliners-agitators-graffiti-faith-theft-and-failures-author-edit/`.
Next selection:172 fields19813-19984 in ten complete groups, metadata only so far.

Batch 225 adds 172 independent Russian display fields19813-19984 in ten complete
groups: Automaton reactions, Londoners leaving/staying, low Hope, care bribes,
FaithLight and high-Discontent morning variants. All172 received paired/native
reads; twelve refinements received78-field/nine-context full paired/native closure.
One build and one verifier exited zero on their original sessions. Keys, ordered
changes, protection and read-back pass; one prior exact pair, zero exceptions.
Unknown speakers retain neutral past/dream/readiness phrasing, hypothetical leader
comparisons stay conditional and happier stays a mood comparison. Bribe branches,
profanity and religious imagery remain distinct; no earlier targets changed.
The draft totals21,189 dispositions/20,174 changed values (89.96% candidate fields),
with2,187 candidates lacking dispositions and65 authored unchanged candidates.
525 of1,897 stored Oneliners fields have dispositions;1,372 remain.
Evidence: `localization/locales/ru/review/oneliners-automaton-londoners-care-and-faith-mornings-author-edit/`.
Next selection covers all246 remaining MorningOneliners,19985-20230 in twelve
complete groups. Full source bodies not yet read; LightFaith differs from FaithLight.
All full source/glossary/special-text/semantic/independent/runtime gates stay open.

Batch 226 adds 246 independent Russian display fields in twelve complete groups:
remaining LightFaith/mood/OrderLight mornings, post-breakpoint rhetoric and storm
reactions. All 246 received paired/native reads; twelve refinements received
66-field/eight-context full paired/native closure. One build and one verifier
exited zero on their original sessions. Keys, ordered changes, protected values,
hashes and read-back pass; 61 exact prior pairs/55 fields match, zero exceptions.
All 354 stored MorningOneliners fields now have changed Russian draft dispositions.
Memory, invocation, conditional/actual states and individual/collective pronouns
remain distinct; no actual guilt, death, miracle or weather metric is inferred.
The complete draft totals 21,435 dispositions/20,420 changed values (91.06% of
candidate fields), with 1,941 candidates lacking dispositions and 65 authored
unchanged candidates. 771 of 1,897 Oneliners fields have dispositions; 1,126 remain.
Evidence: `localization/locales/ru/review/oneliners-remaining-mornings-order-and-storm-author-edit/`.
Next metadata selection covers 220 fields20231-20450 in five complete groups,
including the first Builders groups; full source bodies not yet read. All full
source/glossary/special-text/semantic/independent/runtime gates and earlier holds remain open.

Batch 227 adds 220 dispositions in five complete Oneliners groups:
215 independent Russian changes and five unresolved exact-source `x` holds.
The source holds are not translations, accepted exclusions or proved unreachable.
All 215 targets received paired/native reads; fifteen refinements received
63-field/14-context complete paired/native closure. One build and one verifier
exited zero on their original sessions. Ordered keys, protected values, hashes,
whitespace and binary read-back pass; zero prior exact-English pairs/exceptions.
Forty Builders law-response contexts retain anonymous voices, class conflict,
agency, medical hearsay and funeral distinctions. Two primary textual references
support local verse/slogan decisions without proving authorial intent or completing
the shared special-text gate. No official Russian game wording was used.
The draft totals 21,655 dispositions/20,635 changed values (92.01% of candidates),
with 1,721 candidates lacking dispositions and 70 authored unchanged candidates.
991 of 1,897 Oneliners fields have dispositions; 906 remain. Builders has
205 dispositions (200 Russian/five held), with 294 fields remaining.
Evidence: `localization/locales/ru/review/oneliners-refugees-builders-crises-and-laws-author-edit/`.
Next metadata selection covers 214 fields20451-20664 in seven complete Builders
groups; full source bodies have not yet been read. All earlier holds and full
source/glossary/special-text/semantic/independent/runtime gates remain open.

Batch 228 adds 214 dispositions in seven complete Builders Oneliners groups:
212 independent Russian changes and two unresolved exact-source `x` holds.
All 212 targets received paired/native reads; 28 refinements received full closure
through 98 members of 20 contexts: 97 Russian paired/native fields and one held
source inspection. One build and verifier exited zero on their original sessions.
Seven full memberships, ordered keys, protected values, dependency hashes,
whitespace and binary read-back pass. All ten prior exact-English pairs concern
the two `x` holds matching five prior held values; zero exceptions or Russian reuse.
Gun type, killing means, rescue transport, anonymous versus locally explicit male
speaker, third-person gun possessor, work, past support and WHEN disaster retained.
Medicine, political accusations, threats and safety claims remain dialogue; distinct
save-both/generator/workers and before/after-Act3 variants are not merged.
The draft totals 21,869 dispositions/20,847 changed values (92.96% of candidates),
with 1,507 candidates lacking dispositions and 72 authored unchanged candidates.
1,205 of 1,897 Oneliners fields have dispositions; 692 remain. Builders has
419 dispositions (412 Russian/seven held), with 80 fields remaining.
Evidence: `localization/locales/ru/review/oneliners-builders-consequences-convicts-and-endings-author-edit/`.
Next metadata selection covers 214 fields20665-20878: remaining Builders80,
Reconquest25 and Refugees109; full source bodies have not yet been read. All earlier
holds and source/glossary/special/semantic/clean-independent/runtime gates remain open.

Batch 229 adds 214 independent Russian display fields in eleven complete groups:
remaining Builders80, Reconquest25 and Refugees109. No new source holds.
All 214 received paired/native reads; 13 refinements received 43-field/nine-context
complete paired/native closure. One build and verifier exited zero on their
original sessions. Eleven full memberships, ordered keys, protected values,
dependency hashes, whitespace and read-back pass; six prior exact pairs match,
zero exceptions or earlier target changes. Two full earlier source/target fields
2727/2728 resolve source20718 as the underground heat source, without extra native,
full-parent or global editorial credit. Inclusive action/ownership, improved versus
stricter rules, distinct Beacon/camp/welcome variants and unnamed HE retained.
All 499 stored Builders Oneliners now have dispositions: 492 Russian and seven
unresolved exact-source `x` holds, not accepted exclusions or final editorial approval.
The draft totals 22,083 dispositions/21,061 changed values (93.91% of candidates),
with 1,293 candidates lacking dispositions and 72 authored unchanged candidates.
1,419 of 1,897 Oneliners fields have dispositions; 478 remain.
Evidence: `localization/locales/ru/review/oneliners-builders-final-reconquest-and-refugees-author-edit/`.
Next metadata selection covers 286 fields20879-21164 in three complete groups:
Arks44, Sequences_new44 and SociotechReactions198; full source bodies not yet read.
All earlier holds and source/glossary/special/semantic/clean-independent/runtime
gates remain open. No official Russian game wording was used.

Batch 230 adds 286 independent Russian display fields: Arks44, new sequences44
and sociotech reactions198 in 50 complete subgroups. No new source holds.
All 286 received paired/native reads; 16 refinements received 55-field/13-context
complete paired/native closure. Five actual special-text solutions retain the
sin-price maxim, three-part burial cadence, fertilizer reprise, daily-drink saying
and proposed pub name «Труба и дыра», without claiming external authorial intent,
an actual pub identity or complete shared-special acceptance. One build/verifier
exited zero on original sessions; memberships, ordered keys, protected values,
hashes, whitespace and read-back pass. All 16 prior pairs/15 fields match;
zero exceptions or earlier target changes. Actual feeding, necessity, control
agency, personal safety feeling and anonymous versus mentioned roles preserved.
The draft totals 22,369 dispositions/21,347 changed values (95.19% of candidates),
with 1,007 candidates lacking dispositions and 72 authored unchanged candidates.
1,705 of 1,897 Oneliners fields have dispositions; 192 remain.
Evidence: `localization/locales/ru/review/oneliners-arks-sequences-and-sociotech-author-edit/`.
Next metadata selection covers all 192 remaining Oneliners21165-21356 in four
complete groups: temperature16, Winterhome mornings36, Winterhome scenario137
and free prisoners3; full source bodies not yet read. All earlier holds and
source/glossary/special/semantic/clean-independent/runtime gates remain open.

Batch 231 adds the final 192 unprocessed stored Oneliners: temperature16,
Winterhome mornings36, Winterhome scenario137 and free prisoners3. All are
independent Russian display changes; no new source holds. All 192 received
paired/native reads; 12 refinements received 64-field/nine-context full closure.
One build and verifier exited zero on original sessions. Memberships, ordered
keys, protected values, hashes, whitespace and read-back pass; one exact prior
pair matches, zero exceptions or earlier target changes. Complete shattering,
personal/collective voice, leniency versus city departure and actual/conditional
states preserved. Father being sent, permitted to leave, refused or stopped
remains distinct, with a vehicle ride only where explicitly stated.
All 1,897 stored Oneliners now have dispositions: 1,890 Russian/seven unresolved
source `x` holds, not accepted exclusions or complete editorial approval.
The draft totals 22,561 dispositions/21,539 changed values (96.04% of candidates),
with 815 candidates lacking dispositions: 812 cinematic-text fields and three
street labels. 72 authored candidates remain unchanged and require disposition.
Evidence: `localization/locales/ru/review/oneliners-temperature-and-winterhome-final-author-edit/`.
Next metadata selection covers 168 cinematic LANG/config fields1236-1403 in two
whole baskets: Builders-neutral63/DLC3(105), with143 display/13 mixed/12 exact-
protected roles. Full originals/conditional alternatives not yet read. This is
text-only work; no video assets. All earlier holds and source/glossary/special/
semantic/clean-independent/runtime gates remain open.

Offline cinematic structure decoding now accounts for the complete 288,889-byte
configuration: 19 baskets, 95 entries, 212 parts, all 840 stored text occurrences,
10 cinematic groups/69 entries, 219 bound basket-slot references and nine text
parameters. A separate serializer reconstructs the original bytes exactly.
The serialized DLC3 lesson uses IDs1379/1378/1377, not language-table order.
Match a conditioned opener and ending by reference GUID and flag before checking
the Romanian sentence. In Basket 6A, Faith joins 1440 to 1438 and 1439 to 1441.
Order joins 1737 to 1739 and 1738 to 1736. The first branch takes a direct verb.
The second completes the speaker's fear with a subordinate clause. Verify the
compiled Romanian target with `tools/verify_ro_cinematic_joins.py --lang PATH`.
Eleven real-input positive/negative controls cover reference binding, opaque marker
lookalikes, variable-size headers, nullable strings, three lost-agent flags,
unknown types/targets/parameters/presets, duplicate membership and exact EOF.

```sh
python3 -B tools/frostpunk_cinematics.py --output localization/source/cinematic-structure.json
python3 -B -m unittest discover -s tools -p 'test_frostpunk_cinematics.py' -v
```

The compact JSON report preserves raw opcodes, GUIDs, float fields and opaque
appearance bytes. It is a structural map, without a reachable-state evaluator,
validated time-field meanings or runtime/visual acceptance. Three configured Intro
slide references lack stored English occurrences and remain source findings;
they are not filled, excluded or declared unreachable. This preparatory repair
changes no Russian target or build artifact. The next text scope remains the
first 168 cinematic fields; their originals have been read, while complete ordered
assemblies, wording, dynamic-name/count views and semantic decisions remain pending.
Evidence: `localization/source/cinematic-structure-validation.json`.

Batch 232 adds the first two complete cinematic-text baskets: Builders-neutral63
and DLC3(105), with 156 Russian changes and 12 exact year locks. All 156 initial
pairs and native fields were read; after 17 refinements, all 52 configured parts
covering 168 fields were reread paired and separately native, including the full
77-field/five-entry repair closure. Fifty-two literal count/name diagnostics also
received paired/native reads. Unknown narrator sex uses neutral wording; source
personal versus collective agency, exploitation causing revolt, pleading for rescue,
OUR power, CITY versus REFUGEES and purpose versus result remain distinct.
One build/verifier passed on original sessions: exact whole-LANG ordered delta,
protected values, source/dependency hashes, numbers/tokens/whitespace/read-back,
11 exact prior pairs, zero exceptions or earlier target edits. The draft totals
22,729 dispositions/21,695 changed values (96.74% of candidates), with 659 candidates
lacking dispositions: 656 cinematic fields and three street labels. Seventy-two
authored candidates remain unchanged. Cinematic dispositions are168 of840;672 stored
fields remain, including16 protected records. Configured parts are not proof of
reachable complete endings, selector/float-field meanings or runtime playback.
Evidence: `localization/locales/ru/review/cinematics-builders-neutral-and-on-the-edge-author-edit/`.
A partial preparation failed on a guessed manifest filename after two writes;
actual outputs were reconciled, only the missing snapshot completed, and the
existing verifier snapshot filename restored without rerunning target authoring.
The canonical preflight recipe now verifies dependent inputs before first writes.
Next metadata selection is180 fields1404-1583 in Faith/FaithGeneral/FaithMixed/
General/Neutral; full originals and assemblies remain unread. All prior source,
glossary, special, full-semantic, clean-independent and skipped runtime gates stay open.

Batch 233 adds five complete cinematic-text baskets: Faith47, FaithGeneral18,
FaithMixed48, General18 and Neutral49. All174 Russian fields received full paired
and separate native reads; six exact values are three years and three temperature
formatter strings. One refinement received full30-field/one-entry paired/native
closure. Thirty-eight configured parts and42 raw conditions were inspected;
four two-line same-expression views and12 full count diagnostics also received
paired/native reads. Literal haven remains a refuge, not an invented Heaven.
Soul/person language, personal fear/thought/question versus collective WE,
faith becoming fanaticism versus abuse and purpose/necessity/decision distinctions
remain separate. Violence is explicit without an invented punishment method.
One build and verifier passed on original sessions, with174 exact ordered changes,
full protection/hash/token/number/whitespace/read-back checks,110 prior pairs and
two version-bound display-name versus unresolved comparison-candidate exceptions.
No earlier target changed. The draft totals22,909 dispositions/21,869 changed
values (97.52% of candidates), with485 candidates lacking dispositions:482 cinematic
fields and three street labels.72 authored candidates remain unchanged.
Cinematic dispositions are348 of840;492 stored fields remain, including10 exact
protected records. Configured parts/cohorts do not prove reachable complete endings,
selector/float-field meaning, actual formatter units or runtime playback.
Evidence: `localization/locales/ru/review/cinematics-faith-shared-and-neutral-author-edit/`.
Next metadata scope is234 fields1584-1817 in six neutral/order baskets; full originals
and assemblies remain unread. All prior source/glossary/special/full-semantic/
clean-independent gates and owner-skipped runtime status remain open.

Batch 234 adds six complete neutral/order cinematic baskets:234 dispositions,
226 Russian changes and eight exact values (three1887,one1894,four temperature
formatter strings). All226 pairs and native fields were read across45 configured
parts;42 raw conditions, four two-line same-expression subsets and eight complete
count diagnostics were inspected. No target corrections or repair-closure credit.
Fixed157/532 people remain fixed; source1894 is not harmonized to1887. Contemptuous
rabble, weather hardship, spying, brainwashing propaganda, forceful interrogations
and oppressive versus watchful guards retain their source distinctions. Personal
fear/thought/question versus collective WE and Order despotism/abuse/strength stay
separate; no named historic reference or torture method is invented.
One build/verifier passed on original sessions, with226 exact ordered changes,
full protection/hash/token/number/whitespace/read-back checks,660 prior pairs and
three exact display-name versus unresolved comparison-candidate exceptions.
No earlier target changed. The draft totals23,143 dispositions/22,095 changed
values (98.52% of candidates), with259 candidates lacking dispositions:256 cinematic
fields and three street labels.72 authored candidates remain unchanged. Cinematic
dispositions are582 of840;258 stored fields remain, including two exact records.
Configured parts/subsets are not complete reachable-ending or runtime evidence.
Evidence: `localization/locales/ru/review/cinematics-neutral-variants-and-order-author-edit/`.
Next metadata scope is all258 remaining cinematic fields1818-2075 across Refugees,
TechHaven,TinyCommunityNeutral and Winterhome. Full originals/assemblies remain
unread. All previous source/glossary/special/full-semantic/clean-independent gates
and the owner-skipped runtime status remain open.

Batch 235 adds the final four stored cinematic baskets:258 dispositions,
256 Russian changes and two exact values. All256 pairs and native values were
read across77 configured parts;82 raw conditions and relevant slot plans inspected.
A finite-WE repair received11-field/two-entry closure and three conservative joins;
12 full named-Dreadnought/count diagnostics received paired/native reads. Personal
and collective voice, sent versus saved children, passive blood/enslavement,
justice questioned versus revenge, humanity versus the human species, ongoing
cannibalism/hope and wishes for burial retain their source distinctions.
One build/verifier passed on original sessions:256 exact ordered changes, complete
protection/hashes/numbers/tokens/whitespace/read-back,663 prior pairs and two exact
context exceptions(Frozen city versus old death title; displayed New London versus
old unresolved comparison candidate). No earlier target changed. All840 stored
cinematic fields now have dispositions:812 Russian/28 exact protected values.
That is draft field coverage, not complete reachable endings or editorial/runtime
acceptance. Source selection/visibility/opcode/formatter and global gates stay open.
The draft totals23,401 dispositions/22,351 changed values (99.67% of currently
classified candidates). Three candidates lack dispositions(Streets);72 authored
candidates remain unchanged. Another71 unowned records are35 held-display and36
preserve-exactly, not an accepted block of technical exclusions.
Evidence: `localization/locales/ru/review/cinematics-refugees-arks-tiny-and-winterhome-author-edit/`.
Next metadata scope is all74 remaining stored occurrences across14 families; full
originals/consumers and relevant complete parents must be inspected before wording
or holding. All prior source/glossary/special/full-semantic/clean-independent and
owner-skipped runtime gates remain open.

The last74 unowned stored occurrences now have explicit dispositions:three independently authored street/pipe action captions and71 exact canonical source locks (35 held-display,28 empty cells,three do-not-translate markers,five formatting literals). The single build and final verifier pass, with exactly three ordered target changes and no unrelated changes. All23475 stored IDs now have an authored disposition;22354 are changed. This does not close source visibility/exclusion, glossary, semantic, independent or runtime acceptance. A26-field date/month dependency finding records literal offline grammar diagnostics; no month target or protected template was changed. See `localization/locales/ru/review/street-actions-and-remaining-source-dispositions-author-edit/current-decision.json`.

The dynamic special-case selector now includes the24 plain long/short month labels alongside both date formats. The26-field candidate group is generated normally, not appended only to one review receipt. `python3 -B tools/register_special_cases.py --refresh-case FP-DYNAMIC` updates the unreviewed case while preserving all ten unrelated case objects and eight locale-decision groups; add `--check` for a read-only comparison. Six real-inventory/guard controls passed, followed by successful normal regeneration and an unchanged check. Source text, IDs, Russian wording and LANG artifact are unchanged. Actual formatter lookup, case conversion and standalone month headers remain unresolved; this repair establishes dependencies only. See `localization/source/review/date-month-dependencies/current-decision.json`.

Source-case reconciliation now covers366 of495 mappings, with129 remaining. The latest90 include55 previously read but unadjudicated records and21 additional complete original English fields. Current328-entry mapping corrects an obsolete claim that the Dissident engineer is absent; a missing-children pronoun hypothesis is no longer treated as established singular-they grammar. Four institutional correspondence-role candidates are prepared but not applied or approved. Source/glossary readiness, final visible inventory, full target semantic/independent audits and runtime remain open. No Russian wording or LANG artifact changed. See `localization/glossary/readiness/2026-10-29/reconciliation/ru-cases-312-411.json`.

All495 source-census case mappings now have coordinator reconciliation; the last129 were read in six complete bounded outputs, with19 full original fields for concrete referent/quote questions. Ten late mappings are reconciled to the current328-entry glossary, and all eight IDs in the old316-era candidate proposal are already included. This completes case reconciliation only: final roster/source-entry selection,154 conclusion dispositions, source/consumer/visibility gaps, calendar semantics and full Russian semantic/independent acceptance remain open. No source glossary, target wording, game assets or LANG artifact changed. See `localization/glossary/readiness/2026-10-29/source-selection-docket.json`.

The remaining154 historical findings/questions now have explicit dispositions:151 closed within their item scope and three linked to placeholder/held classification or cinematic assembly. Coordinator source selection retains the current328 entries, with separate per-occurrence speaker facts and explicit institution/strategy bindings; the partial four-ID correspondence proposal is retired without applying it. All649 report items have been reconciled; the495/154 field partition is not a character count, since some findings contain actual voice cases. The reader supports `--kind conclusions` without changing the default case representation. Two self-test revisions passed, including actual finding452. Thirty-five complete originals and four existing target pairs were inspected; no source glossary, Russian wording or LANG changed. French/German control-format metadata supports localized LIE labels; no foreign wording was adopted and no Russian official pack opened. See `localization/glossary/readiness/2026-10-29/source-selection-review-20261031.json`.

The October 31 unchanged-display reconciliation translated six literal source
placeholders/stub labels and recorded 51 intentional unchanged visible values
(keycaps, endonyms, symbols, names and the convict number format). The rebuilt
draft now changes 22,360 of 23,475 stored records. Fifteen unchanged display/mixed
values and 485 held-display classifications still need source/consumer decisions.
The complete four-parent correction closure has paired/native coordinator reads;
all unrelated LANG records and protected data remain byte exact. This is not
final visibility, semantic, independent or runtime acceptance. See the current
[decision](localization/locales/ru/review/unchanged-display-dispositions-20261031/current-decision.json).

The complete 485-value legacy classification read now separates 240 exact
status/layout placeholders from 245 editable prose values. It preserves 239
status prefixes and all original English content. Current inputs have 22,671
display/mixed candidates and 804 whole-value locks. All 236 Russian translation
dictionaries, every special-case decision and the LANG bytes remain unchanged.
The 245 prose values still need Russian wording; zero held roles is not
translation or source acceptance. The 15 earlier unresolved cases and all
final editorial/runtime limits remain open. See the
[classification decision](localization/source/review/held-display-classification-20261031/current-decision.json).

All 245 newly editable legacy prose values now have Russian drafts, including
the two explicitly flagged Polish notes in the original English table. The
271-field complete context received paired/native coordinator reads, with one
27-field prebuild repair and an 87-field affected closure. All 239 status
prefixes and 804 whole locks remain exact; 218 equal-source pairs agree and
35 offline count views were read. At that checkpoint the draft changed 22,605
stored values; 66 candidates remained unchanged (51 intentional values and
15 unresolved cases).
This is bounded author editing, not full semantic, independent or runtime
acceptance. See the [current decision](localization/locales/ru/review/legacy-prose-author-edit-20261031/current-decision.json).

The last 15 unchanged-field holds now have explicit content dispositions:
eight directly authored Russian values and seven exact ASCII `x` source
placeholders. The current draft changes **22,613** values; all **58** remaining
source-equal display/mixed candidates have explicit intentional reasons.
All 55 fields in 11 complete stored groups received bounded paired/native
coordinator reading. A strict 233-entry unlock parser separates internal
symbols/GUIDs from nine localized display references; the five missing labels
are now translated. The locale-dependent expected city name now agrees with
all 39 other bare New London labels. Four prototype-intro annotations remain
exact, with their actual substitutions and inflection unverified. The threat
note's drawing interpretation is an explicit contextual inference, not a
confirmed game-image fact. All 804 whole locks, 239 prefixes and 23,475 raw
keys/order remain exact; only eight LANG values changed. Ten unrelated special
cases and eight locale-decision objects are preserved. The full semantic pass,
source/special-text acceptance, independent review, packaging and skipped
runtime checks remain open. See the
[candidate decision](localization/locales/ru/review/final-unchanged-candidates-20261031/current-decision.json).

The full catalog metadata addendum now reconstructs all 23,820 records and
every source byte. Its 46 custom annotations bind by numeric ID, with a
regression against incorrect name-table-ordinal pairing. One annotation
explicitly distinguishes Winterhome Generator usability from active running
or complete serviceability. A consolidated 16-value Russian repair applies
that distinction across matching captions, repair descriptions and the tutorial;
37 complete context fields were read paired/native, including the unchanged
Repair Station negative control. Exactly 16 LANG values changed, with 45 strict
equal-source pairs, all protected data and all unrelated records preserved.
Counts remain 22,613 changed values and 58 intentional source-equal candidates.
This resolves a bounded modality defect; final source readiness and the full
semantic/independent audits remain pending. See the
[metadata inspection](localization/source/review/catalog-metadata-20261031/current-decision.json)
and [usability repair](localization/locales/ru/review/generator-usability-author-repair-20261031/current-decision.json).

The resumed source check now includes the pinned native executable's physical
string pools and shared-suffix contexts. Reproduce the first extraction with
`python3 -B tools/inspect_native_text_sources.py`, then the context component with
`python3 -B tools/inspect_native_string_views.py`; existing outcomes deliberately
refuse replay and must be reconciled by their manifests/plans. The native data
includes a saved-name format and ordinal suffixes, so complete LANG coverage
alone does not settle whole-text scope. No native text has been patched and the
Russian LANG stays byte-identical. See the
[native source decision](localization/source/review/native-source-inventory-20261101/current-decision.json).

The owner directed moving from preparatory research to actual Russian text.
Bounded drafts now take priority. Outstanding glossary, source, special-case and
editorial acceptance work remains explicit and is not certified by the compiler.

For draft coverage, compare every candidate occurrence with the parsed current
LANG artifact and reconcile authored IDs with all batch adapters. Direct
`translations` maps alone omit the credits record and four subtitle tracks
assembled from authored spans/cues. Regression: these five derived records must
count as authored and changed when their rebuilt values differ from English;
they must not be reported as missing drafts. The current candidate roles are
`display` and `mixed`; their denominator remains provisional source classification.

The complete 328-entry Russian glossary draft is in
`localization/glossary/locales/ru/draft.json`, assembled from directly authored
batches by `python3 -B tools/build_ru_glossary_draft.py`. IDs/order and source
metadata are preserved. Both full fidelity/native coordinator self-audit layers
are clean. Shared source-roster readiness and canonical master locale integration
remain pending; two included-entry reviews do not certify whole-game readiness. Unchanged rebuilds retain only exactly pinned
review evidence; changed wording cannot inherit a clean layer count.

Source preparation is not yet accepted. The twelve owner-approved source-glossary
roster additions are recorded in
`localization/glossary/readiness/2026-10-29/ru-source-proposal/`. They have been
applied locally (316 → 328). The owner also authorized the twelve new IDs in each
of the nineteen existing locale layers. All 228 additions now have two bounded
coordinator self-audit layers and are integrated locally; the 6004 previous
translations are unchanged. The public CLI's global glossary check passes.
Nothing new has been published. Source-case reconciliation and text-consumer
completeness remain separate open requirements. This does not yet establish the
Russian glossary or ordinary game-text translation readiness.

`tools/integrate_glossary_extensions.py` validates the pinned committed baseline,
approved source and final extension receipts. Each output replacement is atomic;
the canonical/game-snapshot pair is not a transaction. Its failure-injection test
verifies continuation after interruption between writes, and refuses unexpected
states before mutation. `--apply` only reconciles exact old/new outputs. Evidence
and the source fingerprint are in the proposal directory's
`locale-extension-integration.json` and `canonical-validation.json`.

The source classifier now recognizes all Unicode scripts. Seven formerly locked
values are display text: five native language-name labels and two Chinese festive
Photo Mode greetings. The whole credits field is now a mixed text/control value
with 201 explicitly reviewed editable spans. Everything outside those spans,
including personal names, brands, legal notices, styles and column padding,
remains exact. The complete original 23,475 IDs, keys, values and byte spans are
unchanged; classification/protection metadata changed for eight records. The
updated ordinary display-candidate count is 22,426, not the historical 22,418.

```sh
python3 -B tools/frostpunk_credits.py --self-test
python3 -B tools/validate_source.py --preservation-only
```

The focused validator rechecks all sixteen extracted LANG hashes and byte-exact
round trips, encoding/control regressions, credits preservation and branch-scoped
placeholder identity. It writes a separate receipt and does not refresh original
installation or full 31,354-resource integrity claims. The original conditional
at `english.lang:22371` contains a nested/unclosed if. Its exact control skeleton
is preserved and reported as a source anomaly, not silently corrected or accepted
as runtime-valid. The old source ledger stays locally in its content-addressed
history directory for existing census/review provenance.

The special-scene registry now also covers the suspicious Aunt Bertha letter,
rhymed missing-text placeholder, Johnny/animal reaction lines and Chinese studio
greetings. Russian name choices are recorded in
`localization/glossary/locales/ru/decisions.json`; no game-text adaptation or
editorial acceptance is implied by registering them.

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

## Thai text delivery, 2026-11-18

The separate `ThaiVN` language uses the autonym `ภาษาไทย (VN)` and raw GUID
`ddf39f53ecef498087f289c82e9cab16`. Its four font roles select the redistributable
Noto Sans Thai Looped bitmap, with the required licensed supplementary glyphs.
The accepted text covers 23,475 ordered LANG records and four native display
fields against the reviewed 328-entry Thai glossary. The English fallback
retains all 23,475 original record bodies and appends four custom autonyms.
The other 15 built-in language payloads and the Russian, Latin American Spanish
and Traditional Chinese VN packs remain byte-exact in the archive and installer
read-back checks.

The owner approved the exact Thai-only `english.lang:23005` transform to
`{SocialClass} {CitizensCount}`. Both placeholders and the shared source contract
are preserved. The other 803 whole-value locks remain exact. The grant, 33 guard
regressions and final independent review are under
`localization/locales/th/audit/format-adaptation-20261118/`.

The current ZIP is
`dist/th-package-final-v2-20261118/frostpunk-th-vn-1.6.1.zip`.
Its adjacent `.zip.sha256` file and `localization/CHECKPOINT.json` bind delivery
to the accepted target and actual package. The final source LANG SHA-256 is
`0aa5026f88449e514be6878d2c6e2c9dd1d77f7bd2e07be4d864c2c7d0e9169b`.

Run the normal text compiler and package factory from the canonical checkout.
The factory uses the accepted corpus and font pins in CHECKPOINT, the original
GOG macOS x86_64 content 1.6.1 bundle, and the verified three-locale baseline
declared in `localization/locales/th/config.json`. Select fresh output folders.

```sh
python3 -B tools/build_th_draft.py --output dist/th-source-rebuild-new
python3 -B tools/build_th_vn_package.py --source-app /path/to/Frostpunk.app --font-receipt dist/th-font-approved-format-20261118/receipt.json --output dist/th-package-rebuild-new
```

Thai contextual rendering, combining marks, word wrapping, narrow UI fields,
picker, Apply and restart persistence await separately authorized isolated game
testing. The delivery records zero Thai game launches. Source-only archival
remains pending the missing mandatory workstation archival protocol.

## Romanian text localization

`RomanianVN` appears as `Română (VN)` and uses GUID
`564865e6a08d2f509a66152459706dad` on GOG macOS x86_64 content 1.6.1.
The Romanian entry in [CHECKPOINT.json](localization/CHECKPOINT.json)
binds the approved 328-entry glossary, all 23,475 ordered LANG records,
four native display values, the editorial receipts, and the package and runtime
evidence. The text covers the existing subtitles and credits. The package
preserves all 16 built-in languages and the 11 earlier VN packs, including Dutch.

Use the checkpoint's `translationConfig.path` and accepted
`independentEditorialAcceptance` receipt. The receipt identifies the exact
`closureManifest.path` used by the package builder. Restore the pinned local
build and review inputs listed there, then use fresh output directories.

```sh
python3 -B tools/build_ro_draft.py --configuration "$romanian_config" --output dist/ro-source-rebuild-new
python3 -B tools/build_ro_vn_candidate.py --accepted --closure "$romanian_closure" --output dist/ro-package-rebuild-new
```

Check the adjacent `.zip.sha256` file from the package directory. Extract the
verified ZIP and use the included `install.py` with the closed GOG game copy.
The default command checks compatibility and `--apply` installs the package.
Select `Română (VN)` under the language settings and choose Apply.

The Hope and Discontent HUD bars replace their template captions with the
generated display names at `english.lang:1026` and `english.lang:2205`. The
Hope tooltip also reads `english.lang:1026` for its title. Review both consumers
when changing that field. Changing only the template captions at
`english.lang:22597` and `english.lang:22598` left both rendered glyph masks
identical in two isolated runs. The corrected generated names and the exact
package runtime evidence are recorded in the Romanian checkpoint.

The scenario list and workplace heading use the engine's uppercase conversion.
Its UTF-16 table omits comma-below `ș` and `ț`, so it produced `REFUGIAțII` and
`EFICIENțĂ`. The casing-enabled package extends this conversion while
`RomanianVN` is active and preserves the protected formatting spans. The exact
ZIP displayed `REFUGIAȚII` and `EFICIENȚĂ: 100%` in the isolated Winterhome run.
The same ZIP passed picker Apply, restart persistence, the tested HUD fields,
and the native `24h` schedule. The checkpoint records the three native
display branches that still lack runtime evidence.

To rebuild the tested casing package, restore the pinned cumulative bridge build
at `dist/ar-mixed-and-color-runtime-20261121/build/` and the accepted Romanian
closure. The first command verifies the predecessor source snapshot and runs
the x86_64 bridge and casing tests. The second packages the verified bridge and
exercises the existing installer in a disposable copy.

```sh
python3 -B tools/build_ro_uppercase_bridge.py \
  --predecessor-build dist/ar-mixed-and-color-runtime-20261121/build/build.json \
  --output dist/ro-uppercase-bridge-new
python3 -B tools/build_ro_vn_candidate.py --accepted --closure "$romanian_closure" \
  --uppercase-bridge dist/ro-uppercase-bridge-new/build/build.json \
  --output dist/ro-uppercase-package-new
```
