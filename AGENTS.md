# Frostpunk localization research

Canonical project: `/Users/antonkrutov/Desktop/frostpunk`.
Source installation: `/Applications/Frostpunk.app`, GOG macOS x86_64, content 1.6.1.
The owner selected standard localization. On 2026-10-29, isolated runtime probes
were authorized, then the owner explicitly skipped the remaining loader/font stage.
A baseline title launch passed; target package/font behavior remains unverified.
Read the recorded runtime decision before continuing. The owner subsequently
requested the English source glossary: 316 included entries now have two editorial
coverage layers. Whole-corpus speaker/selection and source-completeness gates remain
open. The glossary request does not start locale translation, publication or deployment.

Read `/Users/antonkrutov/.codex/instructions/sitefor-mods.md` before localization work.
Use the current universal process and audit references recorded in `localization/project.json`.
The allowed model is explicitly `gpt-6.1-sol`, provider `openai`, reasoning `high`.
Never use an Astra model, inherit an unverified model, or launch workers implicitly.

Use `README.md` for reproduction and `localization/CHECKPOINT.json` for current status.
Keep source game assets and saves unchanged. Generated archives under `localization/probe`
are isolated test artifacts. A later synthetic overlay was installed only in the
task-owned clone, which is now stopped. A local rebuild/read-back
pass does not establish that Frostpunk loads it or renders any target script.
Runtime/visual acceptance and mass-translation readiness remain separate gates.

## Parser and validation invariants

- Preserve original archive version, hash/name identity, record order, compression
  flags, every unrelated payload and all opaque engine fields.
- Language keys are byte identities, not translated text. Preserve legacy bytes
  with UTF-8 surrogateescape in memory and escaped JSON. Regression: the source
  Numpad key contains 0x96, and some choice keys contain 0x92; decoding as strict
  UTF-8 or replacing these bytes must never pass a round trip.
- Keep ordered occurrence rows; never flatten the source into a tree that can drop
  duplicate keys or a node's own value. UTF-16 lengths count code units, not codepoints.
  Regression: a supplementary-plane sample occupies two UTF-16 units.
- Preserve conditional predicates, placeholder/icon identities and subtitle indices
  and timings. A byte search identifies candidate references, not a complete typed
  consumer graph or proof of runtime reachability. Random binary marker lookalikes
  must not inflate the missing-reference count.
- Bitmap-font table presence is not coverage. Page 255 is a non-rendering sentinel;
  require a valid page and nonempty ink rectangle before reporting a drawable glyph.
  Regression: Belgrad has over 40,000 codepoint records but only 59 drawable glyphs.
  Even drawable records do not prove glyph identity, shaping, bidi or readability.
- Never apply historical texture square-dimension guesses. The current sample converter
  accepts only byte-accounted single-mip DXT5 layouts and refuses all other layouts.

`python3 -B tools/validate_source.py` checks current export hashes, original file
hashes, source parsing and meaningful positive/negative preservation regressions.
Do not call this an editorial audit or runtime test. Read the exact current
assessment and source gaps before starting a later localization stage.
