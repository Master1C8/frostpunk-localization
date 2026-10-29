# Isolated runtime checkpoint — October 29, 2026

The owner requested skipping the remaining loader/font stage. The stage is closed
for this request with unresolved runtime support, rather than a successful test.
See `result.json` and the current `localization/CHECKPOINT.json`.

The unmodified control launched from an APFS copy into an isolated Cocoa home.
A fresh, explicitly authorized GPT-6.1 Sol/high reviewer inspected one prepared
1280×800 WebP80 image and confirmed the English title and start prompt. This was
not the main menu and did not exercise a custom language or target script.

A synthetic custom archive changed only English credits records 330 and 22133.
It was installed only in the task-owned copy. After the title prompt was guarded
with OCR, one Space input was posted to the verified foreground game process.
The game window identity changed, and the subsequent capture failed. No custom
marker or font grid was observed. Separate `.lngp` loading, glyph identity,
fallback, shaping, bidi, marks and layout remain unverified.

All three recorded game processes are stopped. Final checks matched all 49
original resource files, the executable and Info.plist. All four original save
files retained their hashes, sizes and modification timestamps. The copy, homes,
logs, native captures and frozen attempt launchers remain under
`localization/runtime/2026-10-29/`, excluded from Git.

## Tool findings for any separately requested continuation

- Oculix failed at `Mouse.init`; exact-window native capture was the fallback.
- Native Vision OCR stalled. The existing local Tesseract library worked; its
  TSV C API can omit the header, which `tools/ocr_frame.py` handles explicitly.
  Regression: the known English start prompt must yield words, not an empty list.
- Focus the exact game PID, verify foreground ownership, and reacquire its
  onscreen window after every transition before capture. A stale window ID must
  stop navigation; it must not trigger further blind input.
- CG window coordinates were 1440×900 while captures were 2880×1800. Record this
  scale before deriving click coordinates. Never emit native screenshots as model
  input without preparing the required separate preview or source-bound crop.
- The retained helpers are diagnostic tools, not a validated multilingual QA
  harness. Do not reuse an attempt directory or automatically launch another game.

The baseline review and measured usage are retained in adjacent receipts.
Coordinator usage is a mixed subtotal with an explicitly unmeasured tail.
Original extraction/assessment reports remain historical snapshots. Existing
source-completeness gaps are unchanged, and translation has not started.
