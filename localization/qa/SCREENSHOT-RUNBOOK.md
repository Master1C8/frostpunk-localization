# Frostpunk localization screenshot runbook

Use [revision 4](screenshot-standard-v4.json) for the 13-frame comparison set.
It covers Frostpunk GOG macOS x86_64 content 1.6.1 and was exercised on official
Russian (`Russian`) and Russian VN (`RussianVN`) in the same cumulative game
build. The [previous standard](screenshot-standard.json) records the provenance
of slots 01–11. The verified Russian comparison has 13 native PNGs per locale.
The capture receipts establish scene, locale and file identity. Visual review of
layout and glyphs remains a separate step.

## Set up a comparable run

1. Work from the canonical Frostpunk checkout. Read [AGENTS.md](../../AGENTS.md),
   its runtime references, and the `game-localization-visual-qa` skill. Check the
   current task's authorization before starting the game.
2. Inventory accepted captures, running jobs and the exact installed game and
   locale package. Pin the executable, active locale payload, package and
   renderer/font inputs. Use the locale's recorded runtime ID and its explicit
   mapping to the publishing locale. Official Russian and Russian VN use separate
   result directories with the same `ru` file prefix.
3. Use a verified, task-owned game installation and a fresh disposable profile
   for each locale and route. Match difficulty, unlocks, tutorial and subtitle
   settings, HUD and render scale, graphics settings and native window size.
   The reference window is **2560 × 1656** pixels. Start opening scenes from
   equivalent fresh A New Home profiles. For a later-scene retake, reuse a
   pinned A New Home save once a fresh process has restored the required scene
   and controls. Copy the pinned Winterhome save into each test profile for
   slot 11.
4. Select the intended language, press **Apply**, and restart the test process.
   Verify the actual locale with active payload or bridge evidence and visible
   text. For the Russian comparison, the built-in `Russian` resource is
   `russian.lang`. The independent `RussianVN` resource is `russian-vn.lngp`.
   The main menu title alone can look the same in both variants. The opening
   button distinguishes «Нам надо выжить» from «Мы должны выжить».
5. Set **Settings → Audio → Master Volume → 0 → Apply** in the disposable
   Frostpunk profile. Reopen Audio and confirm `0` after a fresh process
   loads that profile. Pin the saved configuration hash and its UI receipt,
   then copy the verified profile into later disposable routes. After any
   language or profile change, verify that the copied setting still applies.
   Leave macOS audio and the owner's profile untouched. Use the in-game
   control for all new runs. Historical launchers that inject a mute library
   or require its log marker must be adapted before reuse. Regression: seeing
   `0` before Apply proves the current UI selection only. A restored profile
   needs its own verification. The intro still requires its playback check.
6. Run one CLI for the current locale and at most one active locale. For
   unattended capture, use the verified task-owned SDL input queue and native
   window capture. Keep `CFFIXED_USER_HOME`, write isolation to the disposable
   profile, `SDL_MAC_BACKGROUND_APP=1` and `SDL_VIDEO_MAC_FULLSCREEN_SPACES=0`.
   Verify PID, window identity and `active=false`. Keep the launcher's
   deadline, stop marker and process-exit receipt. Record the launcher path
   and the signed native engine path separately. After the launcher hands off
   with `exec`, bind the same PID to the pinned engine path, its owned on-screen
   window, and a distinct foreground PID. An AppKit lookup without a matching
   application object requires those independent identity checks. An explicit
   active or terminated state blocks the route. Regression: the Arabic
   disposable launcher is `Frostpunk` and the live executable is
   `Frostpunk.vn-engine`. Comparing the live path to the launcher path would
   reject a valid background window. The capture keeps the owner's foreground
   application in place.

## Plan only the remaining work

Start with the existing 13-slot ledger. List the slots that need capture,
visual review, or a retake. If the files and evidence still match, carry
forward completed work. For each remaining capture, select the shortest route
from a verified fixture. Verify a fixture by restoring a disposable copy in
a fresh process and checking the target or the next required action. Record
the input hash and the state proved after restoration. If a fixture fails to
restore, diagnose that boundary before rebuilding it.

| Slots needing capture | Starting state |
| --- | --- |
| 01–02 | Restarted localized menu with the saved profile. Enter Graphics only for 02. |
| 03 and 08 | Equivalent fresh A New Home opening. Save each frame before dismissing its panel. |
| 04–05 and 10 | Paused opening city with the first event dismissed and the tracker populated. Reuse a verified save at that state. |
| 06–07 | The Last Autumn selector and final Builders start screen. Preserve 06 before starting playback. |
| 09 | Verified Day 2 mid-shift Steel Wreckage save. Confirm staffing and the work readouts. |
| 11 | Verified Day 2 Winterhome save. Continue only as far as paused scout arrival and the site card. |
| 12–13 | Verified save with the staffed Workshop. Capture the pending tree or Heaters card and end the route. |

Create the opening-city save while the city is paused, before opening the
Book of Laws. Bind the save hash to the visible objectives, workforce, day
and clock, then verify it on the next required restore. If loading resumes
the clock, pause as soon as the restored city and HUD match. Record the
saved clock and the paused post-load clock with the scene checks. The
Indonesian regression loads the pinned 08:15 file and reaches the same
Day 1 Adaptation tree with 65/80 workforce after pausing at 08:21.

Group pending slots that share a starting state in one pass. Keep the first
good capture of each slot and stop the route once its pending slots are
captured. If the current attempt already has the expected scene, finish its
capture checks there. For a font-size or width change, check the longest
affected labels, suffixes and margins before approving the retake recipe.
Regression: both longest generator upgrade labels must keep `III` together
inside their capsules when validating a Technology Tree font change.

## Capture slots

Capture the scenes in a convenient route order and name them by the order
below. Verify a distinctive control or text marker before each action and
verify the next state before recording it. Calibrate any saved pixel
coordinates against the native window and a fresh reference. Allow animations
and buttons to settle, especially the opening and city-event confirmation
buttons. The successful official research route used separate mouse press and
release events through the delayed-release SDL helper.

| Slot | Slug | Capture when |
| --- | --- | --- |
| 01 | `main-menu` | The freshly restarted localized main menu has settled on the A New Home preset. Match save availability across the two profiles. |
| 02 | `graphics-settings` | Settings → Graphics shows Resolution, Render Scale and Graphics Quality together at the same scroll position. |
| 03 | `scenario-opening` | A New Home displays the opening survival panel with the full body and its confirmation button. |
| 04 | `idle-workforce-tooltip` | The opening and first city event have been dismissed, the starting city is paused, and hovering the idle workforce counter shows both worker and engineer counts. The reference city starts with population 65/80. |
| 05 | `opening-objective-hud` | In the same paused city, the coal and generator objectives are expanded and the tooltip is clear. Keep the clock and top resources visible. |
| 06 | `last-autumn-scenario-start` | The Last Autumn (Builders) is selected at the final scenario start screen with the agreed difficulty and survivor setting visible. |
| 07 | `last-autumn-intro-subtitle` | The first Builders subtitle is fully visible in the running intro. The cue spans movie time 3–10 seconds. Match the reference near 6.667 seconds using the movie image or playback evidence. |
| 08 | `city-event-dialogue` | The first A New Home city event shows the cold objective, body and confirmation button before dismissal. Capture this before slots 04 and 05. |
| 09 | `staffed-workplace-panel` | Steel Wreckage is selected with 15/15 workers. Keep the title, employment controls, staffing count and work schedule in the frame. |
| 10 | `book-of-laws-adaptation` | The Book of Laws is open on Adaptation with the tree visible before opening a law description. |
| 11 | `frostland-expedition-site` | In The Fall of Winterhome, day 2, the paused Frostland map shows the Weather Station card after scout arrival. Include the heading, description, possible findings and Explore button. |
| 12 | `technology-tree` | The staffed Workshop has opened the Technology Tree on Heating, with no technology detail card covering the visible tree. |
| 13 | `heaters-technology-description` | The same tree displays the Heaters card with its full description, cost, research time and Start button before research begins. |

### A New Home opening, laws and workplace

Capture 01 and 02 before starting A New Home. Capture 03, dismiss it after the
button settles, and capture 08 before acknowledging the first city event.
Wait for the objective tracker to populate before pausing. Capture 04 and 05.
Compare the visible tracker rows with the objectives for the verified save.
If a row is missing or markers overlap, check the complete text and formatted
counter at the draw boundary before moving marker widgets. The Arabic
regressions cover the opening coal row with `0 / 200` and the Winterhome
ruins row with `0 / 30`. Both counters use the native `|_|` separators.
After restoring the rendered rows, verify the objectives, counter order
and separate marker outlines on the native frame.

Open the Book of Laws, select Adaptation and capture 10. For the reference
workplace route, sign Emergency Shift, return to the city and resume the
simulation long enough for the starting city view to settle. Select the Steel
Wreckage pile, verify its title, apply maximum worker staffing, and verify the
change from 0/15 to 15/15 before taking 09.

For a 09 retake, load a copy of a verified save and check the title, worker
count and shift again after loading. A mid-shift save can restore with low
efficiency until the simulation runs briefly. Verify efficiency in the
workplace panel, pause again, and capture the stable state. The Spanish
Day 2 08:07 checkpoint restored 15/15 workers and 100% efficiency in a fresh
process after this step. Reuse the accepted opening frames. If the
workplace readout approaches the rim of its bar, compare both bevels with the
complete text on the native PNG and review a tight source-pixel crop. A Hindi
readout with twelve ink rows crossed the lower bevel when aligned at the top of
an eleven-row interior. Shifting it up one pixel crossed the other bevel. The
verified correction fit eleven rows inside the bar while retaining the glyph
width and leaving adjacent controls in place.
When the restore opens the economy list, check all matching Steel Wreckage
rows for 15/15 workers and verify the camera after selection. The Chinese route
found the staffed site below an unstaffed row with the same name. The HUD
clock label binds to `english.lang:22644`. The separate workplace label
`english.lang:23026` includes punctuation specific to that field.

### The Last Autumn

Open the scenario selector, select The Last Autumn (Builders), and record 06 at
the last start screen. If the game displays a continuation prompt, confirm its
identity before advancing. With videos enabled and Master Volume at `0`, start the
scenario and record 07 as a **native PNG**. Align to movie content because the
loading delay after pressing Start varies. The historical Hungarian JPEG is a
timing and scene reference. Save a separate later frame or opening-panel receipt
to prove playback continued after the first cue.

### Winterhome expedition

Load the pinned day-2 save listed in the standard and verify its SHA-256 before
copying it. The same fixture must be used for both locales. The verified route
continues the story, advances the simulation, dismisses the serious-illness tip
with its deferral button and waits for the first scout party to arrive and show
its waiting status. The Final Warning can appear just after the scout status
first changes. Verify the modal's heading, body and choice before dismissing it,
then confirm the waiting status and **paused Day 2** together in the city.
Select that scout party to open the Weather Station card. Frostland hides the
city time controls. Bind its pause and date to the immediately preceding
same-process receipt and the absence of a resume action during the transition.
Match the card description to `english.lang:17394` and verify the Explore
control before capturing 11. Leave Explore unpressed. If the exact fixture is
unavailable, preserve slot 11 as pending until an equivalent matched fixture
has been established and labeled.

### Research tree and Heaters

For a retake of 12 and 13, load a pinned A New Home save with the verified
Workshop and continue from its panel. In the Load window, verify the scenario
and day of the pinned save. Select the row by its visible scenario label
and confirm the Load button is enabled before pressing it. In the Arabic
Day 2 regression, a fixed click to the right of the label missed the save
row. Selecting the detected A New Home label enabled Load
and the same save restored the staffed Workshop.

To create that state in a fresh profile,
wait for the opening and city event to clear and the HUD to populate. Open
Construction → Tech, hover the Workshop card to verify its identity, select
it and find a valid road-adjacent placement showing the green blueprint. In
the recorded 2560 × 1656 viewport,
the Workshop card center was around (218, 1439), the valid placement was near
(1280, 977), and the resulting Workshop was selected near (1215, 1080). Use
those points only when the matching UI or terrain marker is still present.

After construction, select the Workshop and confirm the panel title. Assign
maximum engineer staffing and verify 5/5. Choose **Add new research**, verify
Technology Tree → Heating, and take 12. Select **Heaters**, internal key
`Technologies/BoilerUpgrade1`, source IDs `english.lang:21738` and
`english.lang:21739`. Verify the card title, complete description and research
requirements, then capture 13 with **Start** still available. The Heating tab
reads «Отопление» in official Russian and «Обогрев» in Russian VN.

## Save, verify and resume

- Save native, unannotated PNGs as `<publishing-locale>-<two-digit-slot>-<slug>.png`
  under each locale or comparison variant's flat `originals/` directory.
  Keep previews, logs and diagnostics outside it. Capture the verified game
  window by window ID with `/usr/sbin/screencapture -x -o -l "$window_id" "$png_path"`.
  Resolve the game window against the task PID immediately before capture and
  verify the native PNG dimensions before reusing its calibrated coordinates.
  During a save load, `could not create image from window` can occur between
  window lookup and capture. Resolve the window again within the current
  route deadline. Keep that observation pending until capture and decode pass.
  A permission failure still stops the route.
  If the window briefly disappears before a queued input, wait within the
  current route deadline for the same PID, window ID, bounds and background
  status. Send the input only after those checks pass. If a fullscreen
  workspace keeps the game window offscreen, preserve the attempt and wait
  for an onscreen background window before resuming. Leave the foreground
  application and its workspace under the owner's control.
  When an already captured frame passes its scene check near the route
  deadline, give the post-capture window check its own bounded 12 seconds.
  Archive the PNG only after the same owned window passes this check. For
  example, if the Technology Tree title matches after the scene timer expires,
  recheck its window and save the frame when the window evidence still agrees.
  During a save load, compare the already verified Load control against the
  latest frame before retrying a click. Treat a local text recognizer timeout
  as a pending observation within the load deadline.
  When recognition adds an internal space to a confirmed interface word,
  compare the exact normalized candidate against the installed text at the
  known control. Preserve the scene and window checks. In the Indonesian
  regression, `PENGATU RAN` matches `PENGATURAN` after whitespace normalization
  while a truncated `PENGATUR` still fails.
- Save the evidence for each slot as soon as its capture checks pass. Keep
  the exact PNG, its hash and the capture receipt even if a later slot fails.
  Record a visual judgment as soon as it passes and preserve that accepted
  PNG. Invalidate a receipt only when an input or defect affects that slot.
  For a renderer change, check the other views that share the changed control
  or font before carrying their judgments forward.
- Record the actual runtime ID, build and package/renderer hashes, profile or
  save hash, native dimensions and settings, scene markers, stable source IDs
  where known, PNG SHA-256, capture method, process exit and restoration status.
- Verify a full native PNG decode at 2560 × 1656, exact slots 01–13, matching
  route states and hashes, and the task-owned process exit. At an unknown state,
  retain the diagnostic frame and stop that route. After interruption, check the
  real PID, runner and receipts before starting another attempt. When an
  acknowledged action leaves the exact pre-action state visible, recheck the
  control and window, then retry that action once in the same process. A
  pending transition needs observation of its expected destination before any
  further input. On a repeated miss or unknown state, preserve the last frame
  and diagnose it before another route. If recognition times out after capture,
  retain the original observation and check it offline first.
  Recover it only when the saved input trace, capture guard, exact PNG and
  offline scene checks establish the same window and requested scene. Record
  which window evidence was retained and which receipt was interrupted.
  Regression: if Thai OCR misses the HUD day number, inspect the native crop
  and the same-state HUD evidence. Preserve already verified menu, opening
  and dialogue frames. Recapture the HUD only if the scene cannot be proved.
- Prepare model/chat previews with
  `python3 -B ~/.codex/tools/screenshot_preview.py <original.png> --output <new.webp>`.
  WebP previews use quality 80, at most 1280 pixels on the longest edge, with
  aspect ratio preserved and no upscaling. Use one or two prepared images per
  review context. Pair full-scene previews by payload size when they fit.
  Bind each judgment to its own slot, original hash and delivered preview
  hash. Review uncertain details using `--crop X Y WIDTH HEIGHT` and keep the
  original hash and crop bounds. If a paired transfer fails, retry its
  outstanding frames individually and carry forward completed judgments.
  Regression: the 13 Ukrainian full frames fit into seven review contexts.
  The main-menu judgment and the Heating caption finding from the same
  context remain separate. The caption finding calls for a targeted retake.
- Keep source instructions and the compact standard in the checkout. Keep raw
  captures and runtime outputs under project-local `dist/` and
  `localization/runtime/`. Reuse one eligible install and disposable profiles
  to limit disk use. Preserve indispensable save fixtures and accepted evidence
  under the project archival policy.

The historical local comparison is indexed at
`dist/russian-visual-comparison-20261125/capture-index.json`. Its neighboring
`prepare-capture.py`, `run-capture.py`, `drive-*.py` and
`collect-captures.py` document the tested automation. They contain dated
paths and fixture assumptions. If still available, use them as reference for
a newly bound attempt and pin all required helper versions before launch.
The numbered routes above remain usable when those generated files are absent.
