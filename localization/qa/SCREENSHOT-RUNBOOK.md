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
5. Run one locale at a time. For unattended capture, use the verified
   task-owned SDL input queue and native window capture. The prior run used
   `CFFIXED_USER_HOME` for the disposable profile, a runtime sandbox limiting
   writes to that profile, `SDL_MAC_BACKGROUND_APP=1`,
   `SDL_VIDEO_MAC_FULLSCREEN_SPACES=0` and `SDL_AUDIODRIVER=dummy`.
   Check the target PID and window identity, `active=false`, and the game mute
   receipt. Build the [OpenAL PCM mute helper](../../tools/frostpunk_qa_mute_pcm.c)
   with `xcrun clang -arch x86_64 -dynamiclib -framework OpenAL` and ad-hoc sign
   the resulting dylib. Pin its digest in the task-owned route setup and inject
   it into the test process. It keeps buffer sizes and sample rates for movie
   timing. Require `OpenAL PCM replaced with silence` in the game log, then
   verify actual movie playback separately with videos enabled. Leave system
   volume as the owner set it. Keep the launcher's deadline, stop marker and
   process-exit receipt.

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
identity before advancing. With videos enabled and audio at zero gain, start the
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
Workshop and continue from its panel. To create that state in a fresh profile,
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
- Record the actual runtime ID, build and package/renderer hashes, profile or
  save hash, native dimensions and settings, scene markers, stable source IDs
  where known, PNG SHA-256, capture method, process exit and restoration status.
- Verify a full native PNG decode at 2560 × 1656, exact slots 01–13, matching
  route states and hashes, and the task-owned process exit. At an unknown state,
  retain the diagnostic frame and stop that route. After interruption, check the
  real PID, runner and receipts before starting another attempt. Reuse verified
  frames from the same inputs and state.
  If recognition times out after capture, retain the original observation.
  Recover it only when the saved input trace, capture guard, exact PNG and
  offline scene checks establish the same window and requested scene. Record
  which window evidence was retained and which receipt was interrupted.
- Prepare model/chat previews with
  `python3 -B ~/.codex/tools/screenshot_preview.py <original.png> --output <new.webp>`.
  WebP previews use quality 80, at most 1280 pixels on the longest edge, with
  aspect ratio preserved and no upscaling. Use one or two prepared images per
  review context. For uncertain small text, use `--crop X Y WIDTH HEIGHT` and
  keep the original hash and crop bounds. Record per-image visual judgments
  separately from capture checks.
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
