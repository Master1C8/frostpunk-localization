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

Execution requires owner authorization for fresh subagents; this brief itself
grants none. Every authorized assignment must use fork_turns:none and explicit
openai/gpt-6.1-sol/high. Verify actual session metadata before semantic work.
NEVER use Astra, descendants, external translation services or another model.
Root owns canonical target writes, adjudication, Git, and final acceptance.
No source changes, publication, game execution or server lifecycle operations.

Read mandatory project instructions, sitefor-mods.md, the focused glossary skill
and current GLOSSARY-REVIEW/CHARACTERS contracts. Do not load game-text/runtime
manuals or unrelated games/locales. Use bounded complete-field reads, about
3000–6000 tokens per output. Load shared rules once. Keep fresh-context input
below the approximately 80000-token working ceiling. Report unseen/truncated
fields; never infer a read from counts. Stop and checkpoint before exceeding it.

Author role, when authorized:
- Translate every term/meaning directly from English into the exact assigned locale.
- Preserve IDs, order, metadata, exceptions and uncertainty; no pivot translation.
- Follow the already approved name decisions; flag new owner-controlled choices.
- Write only the designated task-owned candidate file. No canonical writes or Git.
- Immediately edit each bounded draft batch for fidelity and natural target language.
- Drafting does not establish either final editorial layer.

Review role, when authorized, assigned layer 1 or 2:
- Review all 316 complete English and target term/meaning pairs for fidelity,
  every concept use/cross-reference, grammar, agreement and compactness.
- Separately read all complete target terms/meanings for native idiom and fluency.
- Each layer is its own actual complete reading, not the other layer's findings.
- Record exact reviewed IDs/fields/dimensions and per-entry semantic hashes, source
  raw/fingerprint, target layer hash, decision/style/rule and protocol digests.
- Collect findings across the assigned scope before root applies one correction set.
- Review dependency-aware repairs within the same role; do not recertify stale reads.
- Write only the assigned immutable report. Do not edit canonical translations.
- No claim of independence if the role authored that wording. No global completion
  from structural validation. Unknown telemetry remains unknown; root collects it.

es-419 is a complete 316-entry draft. Its source-to-target layer hash and size
are pinned in review-status.json and size-draft.json. Owner-approved Craven term:
lord Craven. Two editorial layers have not yet begun. Both require fresh contexts.
es-419 draft currently passes structural CLI checks; this is not editorial acceptance.

Locales must finish sequentially:
es-419, zh-TW, th, vi, id, uk, ar, cs, hu, nl, fa, ro, hi, fil, el, bg, sr, sw, he.
Never start authoring the next locale before the current locale has both complete
clean editorial layers, required decision/repair checks, structural validation,
matching snapshots and root's canonical commits/pushes.

This is a ready execution brief, not a completed review, an agent dispatch,
translation publication permission or a downgrade of the two-layer standard.
