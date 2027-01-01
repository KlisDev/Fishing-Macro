# Fishing Macro

**Version 1.8.3.7** adds a safety check for the Legacy Fisherman menu.
If the macro detects all four choices but some fall outside your saved
search area, it stops before another interaction or backward step.

In **Calibrate**, select **NPC menu search area** and click **Reset selected**.
Use **Check menu on screenshot** with the main dialogue open. Save when all
four choices from Shop to Nevermind are marked. Your other calibration
settings stay intact. See the [menu guide](../GUIDE.html#faq-root-rows).

When buying bait, the macro checks that Craft is visible before each **+**
click. Buying 10 bait skips the quantity delay. Saved custom cooldowns still
apply. See the [restocking guide](../GUIDE.html#faq-purchase-amount).

The bite detector filters out false signals from glowing accessories such
as wings. The Legacy menu check also filters out the rod name and Mastery text.

The macro can recover when it detects only part of the reel bar.
Choose New or Legacy in calibration. Each layout keeps its
own saved regions, click points, color samples, and fish template. Legacy adds
fixed-slot NPC navigation and blue catch-card detection. Existing New calibration
is preserved. See the calibration section in [GUIDE.html](../GUIDE.html#calibration).

**Start with [GUIDE.html](../GUIDE.html)** after extracting the project. Open it
in your browser for illustrated calibration, searchable fixes, and answers to
the common questions from the fishing videos.

An auto-fisher for the Blox Fruits fishing minigame. It reads the screen, plays
the reel minigame, buys bait when it runs low, and sells the catch.

Everything it does is driven by what is on screen — colors and shapes — rather
than by fixed timings, so it adapts to different rods, lighting and times of day.

---

## Quick start (new computer)

**You need:** Windows, [Python](https://www.python.org/downloads/) 3.10 or newer
(tick **"Add Python to PATH"** during install), and Roblox.

> Python **3.12** is the safest choice. Very new versions sometimes don't have
> prebuilt downloads for these libraries yet, which makes the install fail.

1. Download this repository (green **Code** button → **Download ZIP**) and
   unzip it somewhere you can find again.
2. Double-click **`easy_run.py`**.

That's it. The first launch installs what it needs (about a minute) and then
opens a window that walks you through the rest.

> **Do not assume an antivirus or download warning is a false positive.**
> Screen capture and automated input can attract heuristic warnings, and a new
> download can lack an established reputation. Neither explanation proves why
> your particular file was flagged. Download from the official repository,
> inspect the source and alert, and do not disable security protection or
> bypass a warning you have not understood. The macro is readable Python, with
> no bundled Windows executable; Python dependencies are installed separately.

If double-clicking opens the file in a text editor instead of running it, open a
terminal in the folder and run:

```bash
python easy_run.py
```

### Prefer a terminal?

```bash
pip install -r requirements.txt
python run.py
```

Same bot, same questions, no window.

---

## Before you press start

The bot clicks at fixed places on screen, so a few things have to be true or the
clicks land on nothing. The app shows this list too.

1. **Run the macro as administrator.** This is the big one. If Roblox is
   running as admin and the macro is not, Windows silently drops every click
   and keypress it sends — the fishing bar drifts to one side and never
   catches, and `F2`/`F4` do nothing. Open PowerShell or Windows Terminal with
   **Run as administrator**, change to this `WINDOWS` folder, then run
   `python easy_run.py`.
2. **For automatic NPC buying or selling:** stand at the NPC, right on the
   edge of interaction range. The `Interact` prompt should be showing.
   **For fish-only mode:** choose your fishing position and aim yourself,
   outside NPC interaction range. No NPC dialogue is required.
3. **Turn OFF auto-run / running.**
4. **For NPC routes, turn OFF Shift Lock** before starting; the macro manages
   and verifies it. **In fish-only mode, set Shift Lock yourself.** The macro
   neither toggles nor verifies it, including before casts.
5. **Leave Roblox focused** and don't touch the mouse while it runs.
6. **Don't let another window overlap the game.** The bot reads the screen; a
   covered panel reads as "not there".
7. **Equip your fishing rod** and tell the app which hotbar slot it is in. The
   bot stows and re-draws the rod around each bait trip — that is what clears a
   known game bug where the character freezes after a catch.

Two more things that matter, because of how the bite marker is detected:

* **Don't wear red or pink items.** The bite marker is a pink `!`; a red
  cosmetic near your head can look like one.
* A **standard-size character** is assumed. A very different avatar height can
  push the marker outside the area the bot watches — fixable with **Calibrate
  controls** (below).

In the **GUI Run Console**, `F2` starts/pauses, `F4` stops the run without closing
the application, and `F8` shows/hides hitboxes and writes a diagnostic log.
In the **terminal runner**, `F2` starts/stops, `F4` quits, and `F8` toggles the
diagnostic log only.
If the main hotkeys do not work, the window has buttons that do the same thing
(a global hotkey needs administrator rights on Windows).

---

## Calibrate controls

Every position the bot uses is stored as a *fraction* of the game window, so it
travels between machines — but the numbers it ships with were measured on one
particular setup. If clicks are missing, calibrate once and you are done.

Open **`easy_run.py` → Calibrate controls**. Compare the pictures on the first
visit with your Fisherman menu. **New** has icons beside choices. **Legacy**
has centered text without icons.

Each layout keeps separate calibration and an optional fish template. Existing
flat configs become New. Legacy copies fishing regions and fishing color
samples once, then keeps independent edits. Check its NPC and Craft controls.
Rod slot, bait, selling, and cooldown choices apply to both layouts.

Use **Change layout** in calibration or **Layout** in the idle Run Console.
Unsaved edits offer Save, Discard, or Cancel. Close the editor before F2.
**Check menu on screenshot** marks detected choices on captured pixels.
Include all four main buttons and their outside edges. Legacy submenus leave
some middle slots empty. The NPC push and straight alignment still apply.
Full autonomous Legacy fishing remains to be verified.

The screenshot overlays are grouped and color-coded:

| Group | What it covers |
|---|---|
| 🎣 **Fishing** | reel bar band, zone track (optional), bite marker area, cast charge meter |
| 💬 **Catch popups** | legacy catch card area and the `Learn` button on the rare recipe note |
| 🧑 **Talking to the NPC** | Interact plus all four ordinal menu-row fallbacks; Update 30 rows are found live |
| 🪙 **Buying bait** | the craft window, `+`, `Craft`, `Close` |

Pick an item on the left. Only that one becomes editable — everything else greys
out so the view stays readable. Each item explains where it belongs and why it
matters.

* **▭ areas** — drag inside to move, drag the white corner to resize.
* **⦿ click points** — drag the dot onto the button.

### Inspect small details with zoom

The calibration window fits the display initially and can be reduced to 900×520.
Scroll the right workspace to reach all instructions and reference examples;
the screenshot keeps a usable height. On smaller windows, the reference moves
below the instructions instead of disappearing. Resizing does not reset reviews.

Click **Zoom screenshot** above the captured image, or **Zoom reference** for
the selected example. You can also click the reference thumbnail. Scroll over
the image to zoom around your pointer; drag to pan. **Fit** shows the whole
image, **1:1** shows source pixels at native size, and **Escape** closes it.
The screenshot inspector can show or hide the selected calibration outline.

Both inspectors are **view-only**: zooming, panning, and clicking cannot edit
calibration, mark an item reviewed, or sample a color. Close the inspector to
adjust controls in the normal workspace. Re-shoot closes it before capturing
a new screenshot. A tiny reference image will still look pixelated when enlarged.

### Update 30: NPC menus now fall into place

The Fisherman's new dark button stack falls as pages gain or lose choices. The
macro now finds its visible white label/icon rows just before every click and
uses an explicit page/action map — it never treats a Y coordinate as a label.
The **Menu buttons — area** must cover the whole four-row root menu and the
lower two-row bait menu: it scopes live detection so terminal/HUD text cannot
be mistaken for a menu entry.

| Page | Visible rows, top → bottom |
|---|---|
| Root (4) | Shop · Fishing Index · Job Stats · Nevermind |
| Shop (3) | Buy Bait · Sell Fish · Nevermind |
| Bait (2) | Basic Bait · Back |
| Sale confirmation (2) | Confirm · Nevermind |

So the second row is **Fishing Index** on Root but **Sell Fish** on Shop, and
the bottom row is **Nevermind** except on Bait where it is **Back**. The macro
waits for the full four-row root page, then confirms the live stack changes
**4 → 3 → 2** while buying or selling. The menu box and four ordinal menu dots
remain as a conservative fallback for older UI or an unusual display where the
live stack cannot be proved.

### Calibration reference-image slots

The calibrator displays an optional reference picture when a PNG exists at
`WINDOWS/assets/gui/calib/<slot>.png`. These are illustrations only: they do
not become templates, are never sent anywhere, and an absent slot does not
affect detection. Do **not** copy a live screenshot containing account or
other personal details into the project.

| Calibration addition | Exact optional PNG slot |
|---|---|
| 1st / top NPC row | `WINDOWS/assets/gui/calib/menu_item1.png` |
| 2nd NPC row | `WINDOWS/assets/gui/calib/menu_item2.png` |
| 3rd NPC row (new) | `WINDOWS/assets/gui/calib/menu_item3.png` |
| 4th / bottom NPC row | `WINDOWS/assets/gui/calib/menu_last.png` |
| Catch-dialogue header, yellow | `WINDOWS/assets/gui/calib/dialogue.png` |
| Craft button, yellow | `WINDOWS/assets/gui/calib/craft.png` |

The existing project already has the first, second, and bottom-row illustration
slots. The three new names above are intentionally empty slots until a
sanitised reference image is available; calibration itself still works without
them.

### The reel bar band is worth your time

Of the fifteen, this is the one that pays. The bot has never confused the reel
bar with something *near* it — it gets confused by things at the far edges of
the screen that happen to look similar: your green health and energy bars on
the left, the two-tone Power/Mastery strip on the right. Cropping the band in
around the bar removes them from the picture entirely, which no amount of
color-matching can do as reliably.

Measured on a recording, pulling the band in from full width to hugging the bar
exactly cost nothing: the bar was still found in **100%** of the frames it was
found in before, reading the same track edges to the pixel.

One caveat, and it is the reason to leave a margin. A band that cuts *into* the
bar does not fail cleanly — it still finds a bar, just a short one, and every
position the reel aims at is then a fraction of the wrong width. So leave a
visible gap either side. The bot warns you in the log if the bar reaches the
edge of your band.

### The zone track box — for stubborn imprecision (optional)

If the bot tracks but never quite settles — worse on small beginner zones — or
if at night it confuses the zone with the dock floor and the fish with the
water, the **zone track** box helps. It is off until you turn it on.

Draw it *tightly* around the inner track — the dark rail the zone slides along,
including the thin progress strip beneath it — with only a hair of margin, then
tick **"Use this box to read the bar"**. When on, the bot finds and reads the bar
from this box instead of the wider reel bar band. That does two things:

* **It pins the track width.** The reel aims at every target as a *fraction of
  the track width*, and the width is measured once at the start of each catch.
  Measured on one 4K recording, re-reading the bar each frame, that measurement
  swung between 1117 and 1763 px depending on whether a tile was covering the
  edge of the progress strip when it was taken — and a catch that starts on a
  short read is scaled wrong for its whole duration. A tight box removes the
  scenery that causes those short reads.
* **It keeps the ground and water out of shot**, which is what throws detection
  off at night.

The reel bar band still does its main job (spotting that a minigame is on, and
finding the fish by its saved picture); the zone track box is a focus assistant
on top of it. Leave the box unticked and nothing changes.

> Even without the box, this release also measures the track width over the
> first few frames of every catch and keeps the widest reading, so a single
> unlucky short read no longer skews the whole fight. The box makes that even
> more reliable by removing the scenery in the first place.

### The cast charge meter is the exact opposite

Do **not** crop this one. The reel bar is drawn at a fixed place on screen; the
charge meter hangs next to your character in the world, so it lands somewhere
different on every cast. Measured across two casts a minute apart on the same
character, it moved 3% of the screen width and **9% of the screen height**
while staying exactly the same size.

A box drawn snugly around the meter therefore catches some casts and misses
others — which shows up as `[cast] no charge — retrying` and looks like a
timing bug rather than a calibration one. Leave it as a wide central band. The
log now prints the peak the meter reached against the threshold it needed, so
you can tell "not in the box" (peak near zero) from "reading short".

### Advanced — colors (optional)

The bot recognises the reel bar, chests and so on by color, and different
graphics cards render those colors a little differently — occasionally enough
to throw detection off. The **🎨 Advanced — colors** section at the bottom of
the list lets you pin the detector to *your* screen's exact colors:

1. With a fishing minigame on screen, pick an item (start with **Treasure chest
   tile** — that's the one that helps most).
2. **Click that element on the screenshot.** It samples the color there.
3. The screenshot tints **magenta** everywhere the bot would now match — check
   it lights up the chest tile and little else. Nudge **Tolerance** if needed.
4. **Save.**

It's entirely optional and off until you capture something — leave it alone and
detection works exactly as before. **Reset to default** undoes a capture.

**Every** capture only ever *adds* your color on top of the built-in
detection — it never replaces it. That is deliberate: a capture that turns out
to be off (you clicked a semi-transparent edge, say) can only widen what the bot
matches, never blank it. So a bad capture can slow things down but can never make
the bot go blind to a bar that is plainly on screen. (The reel bar's own track
color is the important one here: earlier builds let its capture *replace* the
default, and one bad sample there stopped the bot seeing the bar at all —
`bar never appeared` over a visible bar. Captures are additive now.)

The **zone** and **fish** each change color depending on whether the fish is
inside the zone, so each has an **in** and an **out** capture (zone green/grey,
fish tile in/out). If the bot loses the fish when it runs to the edge, capture
**Fish tile (out)** — that's usually the fix.

**Fish image (template)** is a color-independent fallback for machines whose
fish tile is an unusual color: click the centre of the fish, size the box to
frame it, and the bot finds the fish by its *picture* instead of its color. A
green box shows where it matches. Recapture it if you change your window size.
It saves `fish_template.png` next to `config.json`.

Update 30 also uses a broad yellow glow on the bottom catch/dialogue card and
the Craft action. Both have their own optional captures: choose **Catch-dialogue
header (yellow)** or **Craft button (yellow)**, then click a plain yellow part
of that element. This is only needed when the built-in detection misses it; do
not sample the white letters or black outline. Their optional reference-picture
slots are `assets/gui/calib/dialogue.png` and `assets/gui/calib/craft.png`.

(Drop reference pictures into `assets/gui/calib/` — `track.png`, `chest.png`,
`progress.png`, `zone.png`, `zone_out.png`, `fish.png`, `fish_out.png` — to
illustrate each one.)

**Re-shoot** retakes the screenshot (open the relevant dialogue in game first,
so you can line things up against the real UI). **Save** writes to `config.json`.

A good order: open the Fisherman's root dialogue → Re-shoot → line up
**Interact** and, if the live detector ever needs fallback help, the **four**
visible rows in order. On Update 30 the menu rows normally need no dots. The
craft window and a rare recipe note need their own pass, since they must be
open to calibrate their controls.

---

## Options

Set in the app, or in `config.json` afterwards.

The setup answers and calibration are saved when you continue, so they return
on the next launch. **Advanced cooldowns** are also persisted when changed;
Reset removes an override so a future code update can supply its new default.

| Option | What it does |
|---|---|
| **NPC** | Fisherman, or "Don't buy" for fish-only mode: no buying, selling, NPC anchoring/movement, or automatic Shift Lock checks. |
| **Bait per purchase** | How much to buy per trip (multiples of 10). |
| **Rod hotbar slot** | Which key stows/draws your rod. |
| **Sell every N catches** | 0 turns auto-selling off. The NPC never buys favourited fish or your heaviest. |
| **Bait you have now** | Optional. Leave blank and the bot never stops to buy. |
| **Slower fish trick** | Turn on if you end up holding a glitched fish. Slower per catch, but avoids it. |
| **Faster bite reaction** | Reacts in ~7 ms instead of ~80 ms. Uses more CPU, and can occasionally react to a false marker. |

### Fish without an NPC

Select **Don't buy** to fish with your existing resources from your chosen
position. A saved sell interval is ignored in this mode, not erased. Selecting
Fisherman again restores that choice. Blank bait tracking plus **Sell every 0**
also selects fish-only behavior. If automatic selling remains enabled on the
Fisherman route, NPC positioning and Shift Lock verification still apply.

Fish-only mode keeps casting, bite/reel detection, the rod flick, chest handling,
F2/F4/F8, and the safety watchdog. It does not inspect or close NPC menus after
a failed cast. Close menus and prepare your aim before starting. No bait count
can trigger a purchase when buying is off. Restocking also stops when the
purchase amount is non-positive or the session's purchase-failure limit is reached.

If a persistent recipe **Learn** note is detected in fish-only mode, the macro
stops rather than blindly changing your Shift Lock. Clear the note manually,
restore your fishing aim/cursor setup, and restart with F2.

---

## Troubleshooting

### Shift Lock could not be verified

This verification applies only to an active automatic NPC route. Fish-only
mode does not require the cursor-snap test.

Update to the latest build before changing calibration. Older builds incorrectly
used the saved **Interact click point** (`shop.center`) to check the locked cursor.
An Interact point away from the window centre could reject working Shift Lock.
The check now uses the game window's centre independently, and a failed startup
returns to idle so F2 can start another attempt.

Keep Interact on the actual prompt; do **not** change its Y coordinate to `0.5107`
just to pass this check. If you already applied that workaround, recalibrate the
Interact point to its real location. Other saved calibration stays valid.

If verification still fails, check focus, input permissions, and Roblox's
**Shift Lock Switch**. Leave the current lock **OFF** before F2. A stationary
cursor already at the centre cannot prove a successful toggle; move it away
while the run is stopped and the lock is off. The failure log includes cursor
positions before/after, expected centre, and tolerance. Include these in a report.

| Symptom | Likely cause |
|---|---|
| **Bar tracks the fish then drifts to one side and gives up; F2/F4 dead** | **Not running as administrator.** Roblox is elevated and the macro isn't, so Windows drops its input. Open an Administrator terminal and run `python easy_run.py`. This is the #1 cause of "it gives up on the fish". |
| `NPC dialogue never opened` | Out of interaction range. On Update 30, make sure the button labels/icons are visible and not covered; on an older UI, calibrate the menu box. |
| NPC menu is visibly open but the macro never chooses Shop | Update to the DPI-aware build and restart it. On a scaled 4K display, an older build could capture only the left logical half of Roblox while the menu sat in the physical right half. Keep **Menu buttons — area** around the full four-row / two-row menu envelope. |
| `CRAFT window never opened` | The craft-button area is mis-calibrated, or another window overlaps it. |
| Restocking stays on Basic Bait / Back and reports CRAFT did not close | The 1.8.2.1 fix distinguishes the Craft button from the yellow Fisherman name banner, keeps hovered action rows detectable, and allows a bounded settling interval after rendering. These corrections pass recorded-image and simulated routes; the reporter's exact intermittent failure is not yet live-confirmed. No color-sample workaround or config reset is required. |
| Bot bites at nothing | The bite area reaches the player list in the top-right — shrink it, or remove red/pink cosmetics. |
| Clicks land in the wrong place | Calibrate. The shipped positions assume a particular window size. |
| Swims past treasure chests / never collects them | The default chest color may not match your screen's. In **Calibrate → 🎨 Advanced — colors**, capture **Treasure chest tile**. (On one tester's 80-second recording the default detector saw zero chests until this was captured.) |
| Tracks but never quite settles, worse on small zones; or night confuses zone/ground | Turn on the **zone track** box (see *Calibrate controls*). |
| F8 shows only part of a full reel bar | The opening fade could make the detector lock onto the filled progress section. The 1.8.2.1 fix measures the dim remainder too and protects captures from nested F8 graphics. Keep the complete track and progress strip inside your search box. |
| `bar never appeared` while a reel bar is plainly on screen | A **color capture is off** (most often the reel-bar track). On the latest build captures can't cause this, but if you're on an older one, **Reset to default** the captured colors. Also check the **zone track** box isn't cutting off the thin progress strip. |
| `[warn] the Zone track box did not contain a full reel bar` | Your zone track box is too tight (cutting the progress strip). Redraw it a little taller to include the strip, or untick it. The bot keeps fishing via the Reel bar band meanwhile. |
| Hotkeys do nothing | Run `python easy_run.py` from an Administrator terminal, or use the on-screen buttons. |
| Nothing works after editing `config.json` | Delete it — the defaults come back. |
| `ModuleNotFoundError: No module named 'numpy'` | The libraries aren't installed. Both entry points install them automatically now, so make sure you're on the latest version. Otherwise run `pip install -r requirements.txt` yourself. |
| pip installs, but packages are still missing | Your Python is probably too new for prebuilt downloads to exist yet. Python 3.12 is the safest choice. |

Running `python run.py --debug` prints tracking error and progress during each
reel, which is the fastest way to see what the bot thinks is happening.

See [troubleshooting in GUIDE.html](../GUIDE.html#faq) for red/pink cosmetics,
fruit auras, detection boxes, daytime glare, and other common problems.
The one-line version: plain avatar, no aura fruit, fish at night, calibrate once
on your own machine, Roblox fullscreen and focused, hands off the mouse.

**Reporting a bug?** Two easy ways, both far more useful than a plain video:

* **Press `F8` while it runs.** This is the simplest. In the app window it turns
  on a **visual debug overlay** — every detection box the bot uses is framed on
  your screen with its name, and every click is marked with a labelled dot, so a
  screen recording *shows* exactly what the bot saw and did. It also starts a
  **`diag_session_<time>.log`** (next to `config.json`) that records every cast,
  bite, bar-found size, reel result and click with timestamps. Press `F8` again
  to stop; it prints where the log was saved. Send that log (and the recording).
  From a terminal (`run.py`) `F8` writes the log only, no overlay.
  As of 1.8.1.1.44, the Windows overlay verifies its native click-through setup
  before displaying markers. If that setup fails, it keeps the diagnostic log
  without displaying a window that could intercept game clicks.
* **Run `python run.py --dev`.** Turns on the log, the failure-pixel dumps and
  the working-strip captures at once into a single `capture_<timestamp>/` folder
  — zip that one folder and send it. (`--diag` alone still works for just the
  failure frames.)

A gameplay video is re-encoded and never shows what the bot actually sampled;
the `F8` log and the `--dev` captures do.

---

## How it works

Short version: the reel zone is a double integrator (you can only accelerate it
left or right, never stop it), which makes optimal control a closed-form
switching curve. The bot measures its own acceleration live, so different rods
self-correct.

The implementation is organized as follows:

```
bloxfish/
  capture.py     screen grabs, locating the game window
  vision.py      all the detectors (bar, fish, chest, bite marker, popups)
  controller.py  the reel controller
  engine.py      the state machine: cast -> bite -> reel -> catch
  shop.py        buying bait and selling fish at the NPC
  config.py      every tunable value (only your own settings are saved)
tools/           calibration and offline replay utilities
```

---

## Notes

* Built for Windows — it uses Windows input APIs directly, because Roblox
  ignores synthetic window messages. **Experimental Linux support** (for Roblox
  via [Sober](https://sober.vinegarhq.org/), X11 sessions) lives in
  [`LINUX/`](../LINUX/README_LINUX.md); it reuses this same core and swaps only
  the input/window layer for a `uinput` backend.
* `config.json` holds **only your own settings** — the calibration boxes and
  the answers to the setup questions. Detector thresholds deliberately stay in
  the code, so an update can improve them. A saved file used to include every
  threshold too, which quietly pinned them forever: one tester kept hitting a
  bug months after the fix shipped, because their config still carried the old
  number. Old files are migrated automatically. Not tracked by git.
* This is a personal project shared as-is. Use it at your own risk; automating
  a game may be against its rules.
