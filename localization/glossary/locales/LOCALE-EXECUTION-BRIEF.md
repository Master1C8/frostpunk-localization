# Frostpunk locale authoring and review brief

Scope: the fixed 316-entry English glossary, not game-text translation.
The owner directed translation of the existing glossary after the explicit
source-roster scope question. Keep the protected English source unchanged.
The full-game roster gate remains open; it does not block this standalone task.

Canonical repositories:
- /Users/antonkrutov/Desktop/SiteForMods
- /Users/antonkrutov/Desktop/frostpunk

Source: SiteForMods/data/games/frostpunk/glossary.json
Raw source SHA256: 915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05
CLI parsed source fingerprint: d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a
Target layers: SiteForMods/data/games/frostpunk/glossary-translations.json
Locale rules/decisions: data/games/frostpunk/glossary-translation-reviews/<locale>/
Matching game snapshot: localization/glossary/glossary-translations.json

The owner requested direct CLI commands and rejected subagents on October 29.
Use fresh noninteractive codex exec commands; do not use collaboration subagents,
multi-agent features, worktrees, or inherited parent conversations. Same-task CLI
resume may retain its own context after a reconciled terminal interruption.
Pin --ignore-user-config, -m gpt-6.1-sol, model_provider=openai,
model_reasoning_effort=high, service_tier=priority, and disable multi_agent,
multi_agent_v2 and step_model_switching. Use --no-daemon and task-owned output paths.
Check the exact allowed model and advertised tier before requests; verify actual
session_meta/turn_context afterwards. NEVER use Astra or an unverified fallback.
Root owns canonical target writes, adjudication, Git, and final acceptance.
No source changes, publication, game execution or server lifecycle operations.

Read mandatory project instructions, sitefor-mods.md, the focused glossary skill
and current GLOSSARY-REVIEW/CHARACTERS contracts. Do not load game-text/runtime
manuals or unrelated games/locales. Use bounded complete-field reads, about
3000–6000 tokens per output. Load shared rules once. Keep fresh-context input
below the approximately 80000-token working ceiling. Report unseen/truncated
fields; never infer a read from counts. Persist actual IDs, hashes, rules and remaining work before the configured 60000-token compaction trigger. Continue the same task using the same pinned model and verified checkpoint; a shell call alone does not reset context.

Author role, when authorized:
- Translate every term/meaning directly from English into the exact assigned locale.
- Preserve IDs, order, metadata, exceptions and uncertainty; no pivot translation.
- Follow the already approved name decisions; flag new owner-controlled choices.
- Write only the designated locale candidate, notes, review and working files. No canonical writes or Git.
- Immediately edit each bounded draft batch for fidelity and natural target language.
- Drafting does not establish either final editorial layer.

Review role, when authorized, assigned layer 1 or 2:
- Review all 316 complete English and target term/meaning pairs for fidelity,
  every concept use/cross-reference, grammar, agreement and compactness.
- Separately read all complete target terms/meanings for native idiom and fluency.
- Each layer is its own actual complete reading, not the other layer's findings.
- Record exact reviewed IDs/fields/dimensions and per-entry semantic hashes, source
  raw/fingerprint, target layer hash, decision/style/rule and protocol digests.
- Collect findings across the full assigned layer before its permitted correction batch; root alone writes canonical aggregates.
- Review dependency-aware repairs within the same role; do not recertify stale reads.
- Preserve immutable read receipts and reports. Candidate edits require explicit role authority; never edit canonical translations.
- No claim of independence if the role authored that wording. No global completion
  from structural validation. Unknown telemetry remains unknown; root collects it.

es-419 passed both complete editorial layers with a four-entry repair closure,
final structural validation and matching snapshots. See review/final-coverage.json.
Owner-approved Craven term: lord Craven. Full-game roster/runtime gates remain open.

The owner's later October 29 instruction superseded sequential execution:
run up to TEN parallel direct CLI language tasks, one task per language. The first
ten locales ran together; the final seven started as slots became available.
Each task owns only its locale's candidate, notes, review and working files.
Root remains the only canonical aggregate writer and commit coordinator.
For this one-task-per-language execution, each author performs TWO distinct full
self-review layers, each with complete bilingual fidelity and separately complete
native-language reading. Label these honestly as self-reviews, never independent.
The author may apply a collected correction batch to its own candidate, then
actually reread the entire affected dependency closure in both dimensions and
all invalidated layers. Root verifies current hashes and exact final coverage.
Canonical acceptance still requires clean layers, all decision/repair checks,
structural validation, matching snapshots and root's canonical commits/pushes.

Target order: es-419, zh-TW, th, vi, id, uk, ar, cs, hu, nl, fa, ro, hi, fil, el,
bg, sr, sw, he. See translation-completion.json for the completed 19-locale result.

This is the execution recipe. Per-locale immutable review receipts and the final
completion index establish actual coverage; this recipe itself grants neither
publication authority nor a semantic pass.


## Observed CLI recovery and bounded-context regression

A standard-tier layer-1 invocation terminated with Selected model is at capacity.
Its PID/process group and terminal event were reconciled before resuming the same
session with the model-advertised priority tier. Never duplicate an unknown/live
launch or silently switch model. Session counters remained cumulative across this
resume: first resumed total input 369881 = prior 301475 + new request 68406.
Do not add the failed-attempt subtotal again to the final same-session counter.

The initial combined 316-entry fidelity/native jobs reached 107082 and 98044
request-input tokens. The actual complete reads remain recorded honestly.
Fresh four-entry repair jobs reached 75003 and 69859. Inspection found repeated
loads of unchanged mandatory references, including sitefor-mods and the review
protocol. For future commands keep a path/hash read ledger: read each required
reference once per fresh context; when another reference points to it, reuse the
already loaded identical version. Compare installed/canonical-copy hashes before
reusing aliases; do not reread identical files or omit a required changed version.

Separate full fidelity and native dimensions into fresh CLI commands when needed.
Measure compact input text before launch and choose smaller complete ranges when
the mandatory instructions plus work would approach 80000 tokens. Keep a safety
margin for report generation. Provide full term mappings for cross-reference
consistency; preserve every field and complete final unions across ranges.
Do not emit full prior reports, 316 digest records or retained-ID lists into model
context. Compute/link those structurally and print only hashes/counts/gaps.
Checkpoint actual IDs before the ceiling; a fresh turn or shell call is not reset.
This changes execution sizing, not semantic scope or required editorial coverage.
