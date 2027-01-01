# Fishing Macro

**Version 1.8.3.7** adds a safety check for the Legacy Fisherman menu.
If the macro detects all four choices but some fall outside your saved
search area, it stops before another interaction or backward step.

In **Calibrate**, select **NPC menu search area** and click **Reset selected**.
Use **Check menu on screenshot** with the main dialogue open. Save when all
four choices from Shop to Nevermind are marked. Your other calibration
settings stay intact. See the [menu guide](GUIDE.html#faq-root-rows).

When buying bait, the macro checks that Craft is visible before each **+**
click. Buying 10 bait skips the quantity delay. Saved custom cooldowns still
apply. See the [restocking guide](GUIDE.html#faq-purchase-amount).

The bite detector filters out false signals from glowing accessories such
as wings. The Legacy menu check also filters out the rod name and Mastery text.

The macro can recover when it detects only part of the reel bar.
Choose New or Legacy in calibration. Each layout keeps its
own saved regions, click points, color samples, and fish template. Legacy adds
fixed-slot NPC navigation and blue catch-card detection. Existing New calibration
is preserved. See the calibration section in [GUIDE.html](GUIDE.html#calibration).

An auto-fisher for the Blox Fruits fishing minigame. It reads the screen, plays
the reel minigame, buys bait when it runs low, and sells the catch — driven by
what's on screen (colors and shapes), not fixed timings, so it adapts to
different rods, lighting and times of day.

**New here or stuck?** Download and extract the project, then open
**[GUIDE.html](GUIDE.html)** in your browser for installation, calibration,
searchable questions, and fixes. The guide works offline on Windows and Linux.

The project is split by platform:

## 🪟 [`WINDOWS/`](WINDOWS/README.md) — the main version

Everything you need on Windows. Download this repository (green **Code** button →
**Download ZIP**), unzip it, then open the **`Windows`** folder and:

- double-click **`easy_run.py`**, or
- for the reliable path, open **PowerShell or Windows Terminal as
  administrator**, change to the `WINDOWS` folder, and run
  `python easy_run.py`. Why: if Roblox is elevated and the macro isn't, Windows
  drops its input and the bar drifts off and gives up.

Full setup, calibration, options, and troubleshooting are in
**[`WINDOWS/README.md`](WINDOWS/README.md)**.

**Want to fish without an NPC?** Select **Don't buy** in Setup. Fish-only mode
skips automatic buying/selling, NPC dialogue/movement, and Shift Lock checks.
Choose your fishing spot, aim, and Shift Lock state yourself before F2. Fishing
detectors and the safety watchdog remain active. This mode is shared by Windows
and Linux/Sober.

> **Do not assume an antivirus or download warning is a false positive.**
> Screen capture and automated input can attract heuristic warnings, but that
> does not establish the cause of a particular alert. Download from this
> repository and inspect the source and the warning before allowing anything.
> The macro is readable Python, with no bundled Windows executable; Linux also
> includes readable setup shell/rules files. Python dependencies are installed
> separately. See `WINDOWS/README.md` for details.

## 🐧 [`LINUX/`](LINUX/README_LINUX.md) — experimental (Sober)

Runs the **same** macro on Linux against Roblox via
[Sober](https://sober.vinegarhq.org/) (X11 sessions), swapping only the
input/window layer for a `uinput` backend. It reuses the shared core in
`WINDOWS/` — the detection/control code is cross-platform; only `inputs.py` has a
Windows branch. Setup and the current limitations are in
**[`LINUX/README_LINUX.md`](LINUX/README_LINUX.md)**.

---

*Personal project shared as-is. Automating a game may be against its rules; use
at your own risk.*
