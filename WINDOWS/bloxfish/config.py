"""Tunable settings for the fishing engine.

Every value here was either measured from the reference recording (see
docs/MECHANICS.md) or is a latency/threshold knob you may want to touch.
Load order: defaults -> the active runtime profile's config.json (if present).
Windows uses the project profile by default; a platform launcher can select an
isolated profile before this module is imported.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from copy import deepcopy
from dataclasses import dataclass, field, asdict, is_dataclass
from pathlib import Path

# ``ROOT`` is the code directory and remains stable for source-relative docs.
# A platform launcher may keep its *user state* elsewhere.  Linux/Sober uses
# this to avoid a calibration or fish template overwriting the Windows profile.
ROOT = Path(__file__).resolve().parent.parent
_config_override = os.environ.get("BLOXFISH_CONFIG_PATH", "").strip()
if _config_override:
    CONFIG_PATH = Path(_config_override).expanduser().resolve()
    RUNTIME_ROOT = CONFIG_PATH.parent
else:
    _runtime_override = os.environ.get("BLOXFISH_RUNTIME_ROOT", "").strip()
    RUNTIME_ROOT = (Path(_runtime_override).expanduser().resolve()
                    if _runtime_override else ROOT)
    CONFIG_PATH = RUNTIME_ROOT / "config.json"

# Printed at startup. Bump this on every release: the fastest way to waste an
# afternoon is debugging a bug report from a build that already has the fix.
# Patch iteration only. A confirmed, fully adapted Update 30/NPC release is
# reserved for the next minor version.
VERSION = "1.8.3.6"

FISHERMAN_LAYOUTS = {"new": "New", "legacy": "Legacy"}


@dataclass
class Colors:
    """Color predicates for the reel bar.

    These are *relational* rather than "reference color +/- tolerance" on
    purpose. When the fish leaves the zone the game plays an alarm animation:
    the green zone desaturates all the way to (70,86,71) and the fish tile
    shifts from teal (133,153,16) to blue (142,95,24). A fixed-color match
    goes blind for ~0.3 s exactly when the bot most needs to see. The
    relations below hold through the whole animation (verified frame by frame
    over the flash at frames 2985-3025 of the reference recording).
    """

    track: tuple = (34, 34, 34)
    track_tol: int = 14
    # How far the track's three channels may differ from each other. Measured
    # across machines: the author's renders (34,34,34) but a tester's renders
    # (24,32,32), an 8-point gap between blue and green. This was hardcoded at
    # 6, so on that machine the mask matched 4% of the track instead of 70% and
    # the bot decided the bar had gone, mid-fight, several times a catch.
    track_neutral_tol: int = 12

    # Green zone. Two accepted looks, both neutral between blue and red:
    #   * green-dominant — the normal zone (16,150,21) and its arrow (193,230,195)
    #   * bright but *fully neutral* — the sustained escape alarm, which decays
    #     all the way to (89,89,89), i.e. g-b = g-r = 0. A green-dominance test
    #     alone loses the zone entirely once the alarm settles; the empty track
    #     is (33,33,33), so brightness is what separates them.
    zone_g_min: int = 62
    zone_g_over_b: int = 10
    zone_g_over_r: int = 10
    zone_br_diff_max: int = 16
    # Neutral (alarm) branch: how far g may sit from b, and how bright it may
    # get. The cap keeps near-white sprite highlights out of the zone span.
    zone_neutral_tol: int = 12
    zone_neutral_g_max: int = 170

    # Fish tile: blue-dominant.
    # normal (133,153,16) ... flash (142,95,24)
    fish_b_min: int = 110
    fish_b_over_r: int = 60
    fish_g_over_r: int = 30

    # Treasure-chest tile: gold/amber, i.e. warm (red>=green>>blue). Everything
    # else on the track is cool or neutral, so this cannot collide with the fish.
    # NOTE: tuned from screenshots, not yet from a recording — see docs.
    chest_r_min: int = 140
    chest_g_min: int = 90
    chest_b_max: int = 130
    chest_r_over_b: int = 60
    chest_g_over_b: int = 20

    # Bite "!" billboard: a bright magenta-pink ring. Detected in HSV (OpenCV
    # ranges: H 0-179, S/V 0-255) so it survives brightness/character changes.
    # Measured from the reference marker: H 160-178, S 109-172, V 195-247. The
    # bands below are widened for tolerance; the magenta hue (>=158) is what
    # keeps a pure-red costume item (candy cane, H ~0-8) from matching.
    bite_hue_lo: int = 158
    bite_hue_hi: int = 179
    # Saturation/value kept low: the marker is a *semi-transparent* glow, so
    # over a bright daytime background (sand, sky) the pink washes out and its
    # saturation drops well below the night value (109-172). Relaxing these is
    # safe now that the tight ROI excludes the player list and no red items are
    # worn — nothing else pink can appear in the box. Validated: no new false
    # positives, and it recovers the washed-out daytime marker.
    bite_sat_min: int = 45
    bite_val_min: int = 110

    # --- per-machine color capture (Calibrate -> Advanced) ---------------
    # The predicates above are relational on purpose, so they survive the
    # mid-fight animations and travel between machines. But the *anchors* were
    # measured on one screen, and a different GPU/settings renders them a little
    # differently (measured: a tester's track was (24,32,32) where the author's
    # is (34,34,34)). These let a user pin the anchor to THEIR screen.
    #
    # EVERY capture is UNIONED with the relational mask, never a replacement
    # (track/chest/progress + zone/fish alike -- see vision.py). It can only ADD
    # the captured color; the relational default keeps working underneath. That
    # is deliberate and load-bearing: an earlier build let the static elements
    # REPLACE their mask, and one bad track sample (captured as (95,85,91)) then
    # zeroed track detection and blinded the bot to a bar plainly on screen --
    # "bar never appeared". Unioned, the worst a bad capture can do is add stray
    # pixels; it can never blank detection, and the zone's green-OR-grey /
    # fish's teal-OR-blue mid-fight handling can never be lost.
    #
    # Each is OPT-IN: `cap_<elem>_on` defaults False, so an un-captured install
    # detects exactly as before and still tracks code updates (no frozen-config
    # trap). `cap_<elem>_bgr` is stored BGR (the detector's space), matched
    # within `cap_<elem>_tol` per channel. Reset flips `_on` back to False. Named
    # `cap_*` so they never collide with the relational anchors above.
    cap_track_on: bool = False
    cap_track_bgr: tuple = (34, 34, 34)
    cap_track_tol: int = 16
    cap_chest_on: bool = False
    cap_chest_bgr: tuple = (40, 170, 210)
    cap_chest_tol: int = 45
    cap_progress_on: bool = False
    cap_progress_bgr: tuple = (52, 210, 90)
    cap_progress_tol: int = 55
    # Zone and fish each have TWO states -- in-zone vs out-of-zone -- that render
    # different colors (the zone greens when the fish is inside it and greys
    # `(89,89,89)` when it escapes; the fish tile likewise). `cap_<e>_*` is the
    # IN state, `cap_<e>_out_*` the OUT state; both are UNIONED with the
    # relational mask, so they can only broaden it -- the built-in green/grey and
    # teal/blue handling stays, and the catastrophic mid-fight loss is impossible
    # even from a bad capture. A machine whose tiles are unusual (e.g. a purple
    # fish tile) can pin both states here.
    cap_zone_on: bool = False
    cap_zone_bgr: tuple = (16, 150, 21)
    cap_zone_tol: int = 40
    cap_zone_out_on: bool = False
    cap_zone_out_bgr: tuple = (89, 89, 89)
    cap_zone_out_tol: int = 30
    cap_fish_on: bool = False
    cap_fish_bgr: tuple = (133, 153, 16)
    cap_fish_tol: int = 40
    cap_fish_out_on: bool = False
    cap_fish_out_bgr: tuple = (142, 95, 24)
    cap_fish_out_tol: int = 40
    # Dialogue sampling is profile-specific: New uses its yellow catch-card
    # header; Legacy uses the blue backing behind the two catch-detail lines.
    # CRAFT uses yellow in both layouts. Samples supplement structural checks.
    cap_dialogue_on: bool = False
    cap_dialogue_bgr: tuple = (40, 205, 245)
    cap_dialogue_tol: int = 45
    cap_craft_on: bool = False
    cap_craft_bgr: tuple = (35, 210, 245)
    cap_craft_tol: int = 45


@dataclass
class Physics:
    """Reel-bar dynamics, in *fractions of the track width* per second.

    Resolution independent: the engine converts to pixels once the bar is
    located. Defaults are the fitted values from the reference recording.
    """

    accel: float = 1.92          # track widths / s^2, both directions
    v_max: float = 0.545         # track widths / s
    # Live re-estimation: the engine measures its own acceleration during a
    # minigame and blends it in, so a different rod/level self-corrects.
    adapt_accel: bool = True
    accel_adapt_rate: float = 0.05


@dataclass
class Timing:
    """Latencies and fixed waits, in seconds."""

    # Screen capture + input round trip, used to extrapolate the world forward
    # before deciding hold/release. A screen grab blocks until the next vblank
    # (DWM throttles BitBlt/DXGI alike), so the frame we act on is up to one
    # refresh old; add the input's own trip through the game and ~45 ms is the
    # right ballpark for a 60 Hz display.
    latency: float = 0.045

    # 0 = unpaced: the reel loop runs as fast as the capture allows. Do not set
    # this to a positive rate unless you know your capture is faster than it --
    # sleeping on top of an already-blocking grab just makes you miss vblanks
    # and halves the real rate.
    control_hz: float = 0.0
    # Bite polling rate. 18 Hz was far too slow: the "!" is sometimes only
    # *detectable* for ~50 ms (measured), and at 55 ms per poll needing two
    # consecutive confirmations the bot could not see it at all — it missed the
    # bite and reacted seconds late. The ROI is small, so polling hard is cheap.
    scan_hz: float = 60.0

    cast_hold: float = 1.20      # LMB hold to charge a full-power cast (~0.5 s to full)
    cast_settle: float = 1.60    # after release, before we start watching for a bite

    # A cast is only trusted once the charge meter is seen while holding. If it
    # never appears the press was swallowed (a lingering catch dialog, or the
    # rod not ready yet right after a catch), so we release and try again. This
    # is what makes the post-catch recast reliable.
    verify_cast: bool = True
    max_cast_attempts: int = 4
    cast_retry_gap: float = 0.45   # wait between attempts

    bite_click_delay: float = 0.05   # reaction padding before clicking the "!"
    # "Faster bite reaction": poll much harder while waiting for the "!" and
    # drop the reaction padding. Costs CPU, so it is opt-in. The two-poll
    # confirmation is kept — at 60 Hz that is ~33 ms, so it stays cheap.
    fast_bite: bool = False
    fast_bite_scan_hz: float = 144.0
    # With the marker sometimes visible for only ~50 ms, a second confirmation
    # can cost more than it protects. Fast mode acts on the first sighting.
    fast_bite_confirm: int = 1
    # Bar should appear ~0.73 s after the bite click. The generous ceiling is
    # deliberate: giving up here means casting while a fish is still on the
    # line, which is far worse than waiting a moment longer.
    bite_to_bar_timeout: float = 5.0

    max_wait_for_bite: float = 30.0  # user reports up to 20 s; give margin

    # Hard ceiling on one reel. A real minigame is 5-6 s; anything longer means
    # the bar detector is stuck on a false positive (e.g. a lingering catch
    # animation), so we bail out and recast instead of hanging forever. This is
    # the safeguard that guarantees the loop keeps going after every catch.
    max_reel_seconds: float = 12.0

    # Flicking the rod (unequip + re-equip) right after a catch skips the
    # Species/Weight card *entirely* — it never appears, so there is nothing to
    # wait for and nothing to click. Measured on 2026-08-06 17-53-33: catch to
    # next cast in ~1.3 s with no card at any point. Worth ~70% throughput.
    rod_flick: bool = True
    rod_flick_gap: float = 0.08      # between the two key presses; keep it fast
    # "Slower fish trick": some accounts end up holding a glitched fish when the
    # flick is instant. Waiting before the flick, and longer between the two
    # presses, avoids it at the cost of ~1 s per catch.
    slow_rod_flick: bool = False
    rod_flick_slow_delay: float = 0.50   # wait before unequipping
    rod_flick_slow_gap: float = 0.50     # wait between unequip and equip
    rod_flick_settle: float = 0.50   # after re-equipping, before anything else
    # How long to watch for the bar coming back before accepting the catch.
    # Short: the flick has already fired by now, so this only guards against
    # having mistaken a hiccup for the end of the fight.
    catch_confirm_window: float = 0.30

    # Fallback path, used only when rod_flick is off.
    catch_popup_delay: float = 1.60  # bar gone -> "Species/Weight" popup
    catch_click_gap: float = 0.35    # the two dismiss clicks (<0.7 s apart)
    # After dismissing, before recasting. Short on purpose: the catch card may
    # still be fading, and casting through it is safe because `verify_cast`
    # re-presses if the card swallows the click. Waiting it out instead cost
    # ~8 s per catch on cards that ignore the dismiss clicks.
    catch_settle: float = 0.55
    # After a catch, wait until the reel UI is really gone before recasting, so
    # a fading bar is never mistaken for a fresh minigame.
    bar_clear_timeout: float = 3.0

    # After an unexpected error in a cycle, pause this long, then carry on.
    error_recovery: float = 1.0

    # Safety stop: end the run if the game produces no confirmed response for
    # this long. Zero disables the guard. A response is a hooked fish, a reel
    # ending, or a completed purchase/sale -- merely sending another click does
    # not reset it, so a broken UI cannot keep the macro alive indefinitely.
    response_timeout: float = 300.0


@dataclass
class Detection:
    """Where and how hard to look."""

    # Reel bar search window, as fractions of the game window. Worth cropping
    # in on all four sides: everything the bot has ever mistaken for the reel
    # bar lives at the edges of this box, not near the bar. The health and
    # energy bars on the left are green and wide; the Power/Mastery bars on the
    # right are a two-tone strip much like the progress strip. Excluding them
    # outright is stronger than any color rule that has to tell them apart.
    bar_search_top: float = 0.45
    bar_search_bottom: float = 0.98
    bar_search_left: float = 0.0
    bar_search_right: float = 1.0
    # How much of the **game window** the reel track may span. Deliberately
    # measured against the window and not against the search box, so cropping
    # the box in does not move the goalposts: a track that is 0.46 of the
    # window is still 0.46 here after you halve the box around it. Getting
    # this wrong would silently reject the real bar the moment someone
    # calibrated a tight box.
    #
    # This is only a sanity bound, NOT how the bar is identified -- Roblox UI
    # does not scale linearly with window size, so the track measured 0.46 of
    # the window on one setup and 0.29 on another. A tight band around one
    # machine's number rejected the real bar everywhere else, and the bot then
    # cast on top of a live fight. What actually identifies the bar is
    # structural: a green band with a two-tone progress strip directly beneath
    # it, the zone sitting inside it.
    # Observed across recordings from several players: 0.271, 0.286, 0.457,
    # 0.577 and 0.969 of the window. Roblox does not scale this UI linearly
    # with window size, so a player on a small window gets a bar that fills
    # nearly the whole screen. The old 0.25..0.75 range was set from the
    # narrow end of that spread and silently discarded the 0.969 bar for an
    # entire recording -- 1252 frames of "no minigame" while one was plainly
    # on screen. These are a sanity bound only; the structure (progress strip
    # beneath, zone inside) is what actually identifies the bar.
    bar_min_width_frac: float = 0.18
    bar_max_width_frac: float = 0.99

    # Optional "zone track" box (Calibrate -> Fishing -> Zone track). Off by
    # default. When on, the reel loop finds and reads the bar from THIS tighter
    # region instead of the wide reel bar band, which (a) pins the track width --
    # the wide band re-measures the progress strip every acquisition and that
    # measurement swings badly (observed 1117..1763 px on one 4K clip), and
    # `track_w` is locked once per reel, so a short read mis-scales every target
    # for the whole fight -- and (b) keeps out-of-bar scenery (dock floor at
    # night, water) out of the picture. The reel bar band stays the wider
    # presence check. Defaults mirror `bar_search` so toggling on before
    # calibrating degrades to today's region rather than breaking.
    zone_track_on: bool = False
    zone_track_top: float = 0.45
    zone_track_bottom: float = 0.98
    zone_track_left: float = 0.0
    zone_track_right: float = 1.0
    # Width lock. The progress strip is only ever *occluded* (by the fish/chest
    # tile), never drawn wider than the true track, so the widest read over a few
    # frames is the true width. At reel start, sample the finder this many frames
    # and keep the widest -- turning a single unlucky clipped acquisition, which
    # would mis-scale the whole reel, into a non-event. Tuning constant, so it
    # stays in code (not user_fields); applies with or without the box.
    bar_lock_frames: int = 5

    # Bite marker search window, as fractions of the game window. A tight box
    # around where the '!' rides above the character. This deliberately excludes
    # the screen-edge HUD -- most importantly the top-right player/bounty list,
    # whose red faction row matched the marker hue and caused a false-bite loop.
    # Relies on same-size characters + shift-lock keeping the character centred
    # (a documented usage requirement).
    bite_top: float = 0.16
    bite_bottom: float = 0.60
    bite_left: float = 0.28
    bite_right: float = 0.72
    # Bite marker shape gates (see vision.find_bite_marker). Scale-relative so
    # they hold at any resolution.
    bite_close_frac: float = 0.006     # morphological-close kernel, frac of ROI width
    bite_min_area_frac: float = 6e-4   # blob must be at least this frac of ROI area
    # The marker's ring/"!" is big (~150 px at 4K); a player-list icon or stray
    # speck is small (<=56 px). Require the blob's larger side to clear this
    # fraction of the ROI width -- the single most decisive gate.
    bite_max_dim_frac: float = 0.055
    bite_aspect_lo: float = 0.40       # bbox width/height; the "!" is tall (~0.46)
    bite_aspect_hi: float = 2.30       # ... the wide player-list bar (~3.2) is out
    bite_fill_min: float = 0.15        # blob area / bbox area
    # Consecutive polls the marker must persist before we act. The real marker
    # stays ~0.9 s; this rejects a one-frame speck without missing the window.
    bite_confirm: int = 2

    # How long the bar must stay unreadable before the minigame counts as over.
    # This is a *duration*, not a frame count: the reel loop is unpaced and runs
    # at 60-140 Hz, so the old 6-frame rule fired after ~100 ms — short enough
    # that one hiccup (a lighting change, a sprite, a dropped frame) ended a
    # live fight and fired the dismiss clicks into it. A bar that has genuinely
    # gone stays gone, so a generous interval costs nothing real.
    bar_lost_seconds: float = 0.9
    # Proof the bar is still on screen: this fraction of the strip must still be
    # the track's dark background. It exists because the zone tracker accepts
    # the neutral-grey alarm state, which grey scenery also satisfies.
    #
    # It is a FLOOR, not a discriminator, and the difference matters. At 0.35 it
    # was doing the second job, tuned on one machine where coverage sat at
    # 0.53-0.61 with room to spare. Measured elsewhere, mid-fight, on 1252
    # frames from three recordings: 0.27 on a tester's machine when a bright
    # effect shone through the semi-transparent bar, and 0.04 on another before
    # `track_neutral_tol` was fixed. Every frame under the threshold is a frame
    # the reel loop reads no zone and therefore *does not steer* -- 29% of one
    # fight, spent drifting, which looks exactly like the bot giving up
    # mid-catch.
    #
    # There are two failure modes and they pull opposite ways. Too high and a
    # real fight whose bar is bleeding daylight through it reads as gone
    # mid-catch (that was 0.35, which lost tester A's bright-effect frames at
    # 0.29). Too low and post-catch scenery that happens to be track-grey keeps
    # the reel alive for the full 12 s ceiling -- the author's "it forgot it
    # was fishing", which 0.12 reintroduced and 0.35 never had.
    #
    # The vision suite's lowest live-frame coverage across every recording is
    # 0.293, so anything below that keeps all real fights steering; 0.25 leaves
    # a margin while restoring most of the scenery rejection 0.12 gave away.
    # The zone-column test in read_bar is the other half of this and rejects
    # most scenery on its own; this gate is the backstop for the grey-dock
    # scenes that slip past it.
    bar_track_min_frac: float = 0.25
    # A reel that ends with the progress strip below this was a fish getting
    # away, not a catch. Progress starts at 0.50 and climbs to 1.0 over a clean
    # fight, falling back while the fish is outside the zone, so a bar that
    # vanishes down here vanished because the fight was lost. Counting those as
    # catches made the stats claim fish that were never landed and hid how
    # often the zone was losing them.
    catch_progress_min: float = 0.35

    # Before calling a catch finished, confirm the progress strip is really
    # gone. It must span at least this fraction of the track to count as still
    # drawn. Losing the zone alone means nothing — a chest sitting on a small
    # zone hides almost all of it while the fight continues.
    prog_present_frac: float = 0.5

    # Cast charge-meter search window, as fractions of the game window. Central
    # band that excludes the left/right HUD bars. Green pixels in the busiest
    # column above `meter_min_score` (scaled by window height) = charging.
    meter_top: float = 0.35
    meter_bottom: float = 0.85
    meter_left: float = 0.22
    meter_right: float = 0.78
    meter_min_score_frac: float = 0.05   # of window height (~52 px @1080, 108 @2160)

    # Fish template fallback (Calibrate -> Advanced -> "Fish image"). When the
    # color masks can't find the fish (a machine whose tile renders an odd
    # color), match a saved picture of the fish by shape instead -- color
    # independent. `fish_template.png` sits next to config.json; the engine
    # loads it once. Only used as a fallback, so the common path stays cheap.
    fish_tpl_on: bool = False
    fish_tpl_thr: float = 0.55           # matchTemplate score to accept (0..1)


@dataclass
class Control:
    """Controller shaping."""

    # Aim point inside the zone, 0 = zone centre. Positive biases right.
    aim_bias: float = 0.0
    # Velocity estimator window (samples).
    vel_window: int = 5
    # Deadband on the switching function, as a fraction of the track width.
    # Below this the controller PWMs instead of hard switching.
    deadband: float = 0.004
    # Keep the zone this far from the track ends (fraction of track width).
    edge_margin: float = 0.01


@dataclass
class Sell:
    """Selling the fish stock at the Fisherman.

    Route: Interact -> root.`Shop` -> shop.`Sell Fish` -> confirm.`Confirm`,
    after which the dialogue closes itself. Update 30's rows fall between
    pages, so shop.py resolves these named actions against the live stack.

    The NPC will not buy favourited fish or your heaviest, so nothing needs
    protecting here.
    """

    enabled: bool = True
    every: int = 100                # sell once this many fish have been caught
    after_click: float = 0.7        # between menu clicks
    confirm_timeout: float = 6.0    # wait for the Confirm page, and for the close


@dataclass
class Dialog:
    """Popups that cover the middle of the screen after a catch.

    The bot must not act while one is up: a click meant for the rod goes to the
    popup instead. Most clear themselves in ~1.2 s, but the rare "you found a
    new recipe" note (~0.1 % of catches) waits for a click on **Learn** and
    otherwise blocks the run forever.
    """

    enabled: bool = True
    # Centre band to watch, as fractions of the game window.
    left: float = 0.20
    right: float = 0.80
    top: float = 0.46
    bottom: float = 0.60
    # Panel coverage above this means a popup is up (measured 0.57-0.65 up,
    # <0.01 clear).
    present_frac: float = 0.55
    # How long to wait for one to clear before giving up and carrying on.
    clear_timeout: float = 8.0
    poll: float = 0.06
    # Settle time once the screen is clear, before the next action.
    after_clear: float = 0.35

    # The recipe note's Learn button: ROI to look in, and where to click.
    learn_left: float = 0.660
    learn_right: float = 0.840
    learn_top: float = 0.470
    learn_bottom: float = 0.570
    learn_navy_min: float = 0.45
    learn_white_min: float = 0.01
    learn_click: tuple = (0.7484, 0.5155)   # (1437,532) — centre of the button


@dataclass
class Chest:
    """Treasure chests that appear on the reel track mid-catch.

    Collecting one means parking the zone over it for ~1.5-2 s. The chest does
    not move, and after collection it stays on the bar with an open-chest icon,
    so the engine holds a *remembered* position for a fixed time and marks it
    done rather than trying to read the collect animation (the tile whitens
    while collecting, which would defeat a color test at exactly the wrong
    moment).
    """

    enabled: bool = True
    # Hold the zone on the chest this long. The mechanic needs 1.5-2 s; 2.5 s
    # is the margin the user asked for.
    # Extra time allowed to *travel* to the chest before giving up on it. The
    # hold below is time spent on the tile; this is the flight out to it, which
    # at ~2 track/s^2 is up to about a second for a chest across the track.
    travel_grace: float = 1.5
    hold: float = 2.5
    # Ignore specks: the tile is ~8.7 % of the track, same as the fish.
    min_width_frac: float = 0.035
    # Two sightings within this distance are the same chest (it never moves).
    same_chest_frac: float = 0.03
    # Don't chase a chest if the catch is already in trouble — the fish drains
    # progress at ~0.034/s while we are away, and 2.5 s costs ~0.085.
    min_progress: float = 0.20
    # Safety stop, in case a tile is somehow never marked done.
    max_grabs: int = 4


@dataclass
class Shop:
    """Buying bait from the fishing NPC. See bloxfish/shop.py for the route.

    Legacy click positions are fractions of the game window, converted from the
    reference recording. Update 30 locates the live visible menu rows instead;
    these remain a conservative fallback for older or unrecognised UI.
    """

    npc: str = "fisherman"          # "none"/"off"/"" = fish-only, no NPC actions
    bait_per_purchase: int = 20     # must be a multiple of craft_step
    # Buy at 1, not 0: at zero the game unequips the bait, which would break
    # the cast. Bait is spent when a bite registers.
    buy_at: int = 1
    craft_step: int = 10            # CRAFT starts at 10 and each '+' adds 10

    # Legacy click targets, as fractions of the game window. These are the measured
    # *centres* of each button, not wherever the cursor happened to sit in the
    # recording — several of those observed positions were within a pixel or two
    # of a button's top edge.
    center: tuple = (0.5000, 0.5107)        # Interact click only; not Shift Lock centre
    # These four dots are deliberately *ordinal*, not semantic. Update 30
    # reuses a row position for a different label after a click; shop.py owns
    # the page/action map and normally finds each live row itself.
    menu_item1: tuple = (0.7490, 0.5184)    # top: Shop / Buy Bait / Basic Bait
    menu_item2: tuple = (0.7490, 0.5717)    # second: Fishing Index / Sell Fish
    menu_item3: tuple = (0.7490, 0.6300)    # third: Job Stats (root page)
    menu_last: tuple = (0.7490, 0.6880)     # bottom: Nevermind / Back
    craft_plus: tuple = (0.6365, 0.5407)    # (1222,558) '+' quantity
    craft_button: tuple = (0.5000, 0.6667)  # (960,688)  'Craft'
    craft_close: tuple = (0.6600, 0.2926)   # (1267,302) craft 'Close' (recovery)

    # Where to look to confirm each step actually happened, as fractions of the
    # game window.
    menu_left: float = 0.677
    menu_right: float = 0.823
    menu_top: float = 0.484
    menu_bottom: float = 0.727
    # The CRAFT window is detected by its yellow *Craft button*, not its title
    # bar: the title bar sits top-middle where a terminal/editor often overlaps,
    # and a half-covered bar silently reads as "window not open".
    craft_btn_left: float = 0.40
    craft_btn_right: float = 0.60
    craft_btn_top: float = 0.60
    craft_btn_bottom: float = 0.74
    craft_btn_min_w_frac: float = 0.25
    # The main menu renders progressively and 'Nevermind' is the *last* entry to
    # appear, so we wait for this many buttons before clicking it.
    main_menu_items: int = 4

    # How long to wait for a UI state before giving up. The dialogue took 1.7 s
    # to appear in the failing run (vs 1.0 s in the reference), which is exactly
    # why these are waits-until, not fixed sleeps.
    dialog_timeout: float = 6.0
    craft_timeout: float = 6.0
    close_timeout: float = 4.0
    # Getting out of the bait page needs two clicks on the bottom entry: 'Back'
    # (main menu) then 'Nevermind' (closed). The new UI briefly has no reliable
    # rows while it redraws, so the exit waits for a complete root page instead
    # of treating that transient blank state as a successful close.
    after_back: float = 0.5
    root_menu_timeout: float = 2.0  # Back -> complete four-row root page
    root_menu_settle: float = 0.9   # let its final Nevermind row become clickable
    nevermind_retry: float = 1.4    # observed close window before a retry
    # Settle before the FIRST exit click. The craft window closing snaps the
    # dialogue back to the main menu, and 'Nevermind' is the last entry to
    # render; clicking into that half-drawn menu misses and the bot visibly
    # stabs at it a few times. A short wait lets the menu finish first. (Exposed
    # in Advanced cooldowns as "Before clicking Nevermind".)
    before_leave: float = 0.7

    # Waits, in seconds (measured: menu swaps ~0.5 s).
    after_click: float = 0.6
    # A row count alone cannot distinguish the finished three-row Shop page
    # from a four-row root page while its top row is still falling away. Require
    # the complete target stack to remain unchanged this long before acting.
    menu_page_settle: float = 0.65
    # Let Craft accept the first increment and each subsequent quantity change.
    after_plus: float = 0.60
    after_shift: float = 0.35
    # Dismissing the dialogue with 'Nevermind' locks the character for ~1.5 s.
    # Walking during that window goes nowhere, which would leave us short of the
    # fishing spot, so wait it out before moving.
    after_nevermind: float = 1.5
    # Let the rod finish being put away / taken back out before moving.
    after_rod: float = 0.45
    # NPC interaction pushes the character to its own perimeter position.
    # Never try to cancel that push with W: a fixed axis is a chord once the
    # character is even slightly off the NPC's radial line. First try Interact
    # from the pushed position, then use at most two very short S probes if
    # needed.
    walk_back_tap: float = 0.10     # S probe to reacquire interaction range
    approach_wait: float = 1.2      # after tapping S, before clicking Interact
    direct_dialog_timeout: float = 0.9  # direct Interact -> root menu witness
    # Number of S probes after the no-movement Interact attempt. A second short
    # probe covers a marginal starting position; more would reintroduce angular
    # drift, so two is a deliberately bounded default.
    max_approach_attempts: int = 2
    poll: float = 0.08              # how often to re-check a UI state

    # Give up on buying after this many consecutive failures.
    max_failures: int = 3

    # For active buying/selling routes, open and leave the NPC dialogue on F2.
    # Fish-only runs skip this regardless of its saved value. The game's push
    # establishes NPC-route fishing position; there is never a startup W.
    enter_stance_on_start: bool = True


# --- Advanced cooldowns (the GUI editor) ---------------------------------
# The delays/timeouts/rates a user may tune from the "Advanced cooldowns" window.
# Grouped for the UI; every entry is (section, field, label, unit). `section` is
# the Config attribute holding the dataclass, `field` the value on it.
#
# These are TUNING CONSTANTS, so they are NOT in `user_fields`: an un-edited
# install must keep tracking code updates (the frozen-config trap). Persistence
# is handled specially instead -- `save()` writes a cooldown ONLY when the user
# has changed it from its default, and `load()` applies any that are present
# (see COOLDOWN_PATHS below). So untouched values still follow the code; a value
# the user deliberately changed sticks until they Reset it.
COOLDOWNS: list = [
    ("Casting", [
        ("timing", "cast_hold", "Hold to charge a cast", "s"),
        ("timing", "cast_settle", "After cast, before watching for a bite", "s"),
        ("timing", "cast_retry_gap", "Between cast attempts", "s"),
        ("timing", "max_cast_attempts", "Max cast attempts", "×"),
    ]),
    ("Bite", [
        ("timing", "bite_click_delay", "Reaction padding before clicking the !", "s"),
        ("timing", "bite_to_bar_timeout", "Bite → reel bar appears (give up)", "s"),
        ("timing", "max_wait_for_bite", "Give up waiting for a bite after", "s"),
        ("timing", "scan_hz", "Screen scan rate", "Hz"),
        ("timing", "fast_bite_scan_hz", "Fast-bite scan rate", "Hz"),
    ]),
    ("Reel", [
        ("timing", "latency", "Input + capture latency (control)", "s"),
        ("timing", "control_hz", "Control rate (0 = as fast as the screen)", "Hz"),
        ("timing", "max_reel_seconds", "Abandon a reel after", "s"),
        ("timing", "bar_clear_timeout", "Wait for the bar to clear after a catch", "s"),
    ]),
    ("Catch & rod", [
        ("timing", "catch_confirm_window", "Confirm-catch watch window", "s"),
        ("timing", "catch_popup_delay", "Bar gone → catch popup", "s"),
        ("timing", "catch_click_gap", "Between the two dismiss clicks", "s"),
        ("timing", "catch_settle", "After dismissing the catch", "s"),
        ("timing", "rod_flick_gap", "Rod flick: between key presses", "s"),
        ("timing", "rod_flick_slow_delay", "Slow flick: before unequipping", "s"),
        ("timing", "rod_flick_slow_gap", "Slow flick: unequip → equip", "s"),
        ("timing", "rod_flick_settle", "After re-equipping the rod", "s"),
        ("timing", "error_recovery", "Pause after a cycle error", "s"),
    ]),
    ("Safety", [
        ("timing", "response_timeout", "Stop after no game response (0 = off)", "s"),
    ]),
    ("Catch popups", [
        ("dialog", "clear_timeout", "Wait for the catch popup to clear", "s"),
        ("dialog", "after_clear", "After clearing the catch popup", "s"),
        ("dialog", "poll", "Popup re-check interval", "s"),
    ]),
    ("Shop / NPC", [
        ("shop", "before_leave", "Before clicking Nevermind (menu settle)", "s"),
        ("shop", "after_nevermind", "After leaving the dialogue", "s"),
        ("shop", "after_back", "Between 'Back' and 'Nevermind'", "s"),
        ("shop", "root_menu_timeout", "Wait for root menu after 'Back'", "s"),
        ("shop", "root_menu_settle", "Root menu settle before 'Nevermind'", "s"),
        ("shop", "nevermind_retry", "Retry 'Nevermind' after", "s"),
        ("shop", "after_click", "Between menu button clicks", "s"),
        ("shop", "menu_page_settle", "Stable menu page before an action", "s"),
        ("shop", "after_plus", "Between '+' clicks in Craft", "s"),
        ("shop", "after_shift", "After a shift-lock toggle", "s"),
        ("shop", "after_rod", "After stowing / drawing the rod", "s"),
        ("shop", "walk_back_tap", "Back S hold (NPC range probe)", "s"),
        ("shop", "approach_wait", "After stepping toward the NPC", "s"),
        ("shop", "direct_dialog_timeout", "Direct Interact → NPC menu", "s"),
        ("shop", "dialog_timeout", "Wait for the NPC dialogue to open", "s"),
        ("shop", "craft_timeout", "Wait for the Craft window", "s"),
        ("shop", "close_timeout", "Wait for the dialogue to close", "s"),
        ("shop", "poll", "Shop UI re-check interval", "s"),
    ]),
    ("Selling", [
        ("sell", "after_click", "Between sell-menu clicks", "s"),
        ("sell", "confirm_timeout", "Wait for the Confirm page / sale", "s"),
    ]),
]
COOLDOWN_PATHS: set = {f"{sec}.{fld}"
                       for _grp, items in COOLDOWNS for sec, fld, *_ in items}


@dataclass
class Config:
    window_title: str = "Roblox"
    colors: Colors = field(default_factory=Colors)
    physics: Physics = field(default_factory=Physics)
    timing: Timing = field(default_factory=Timing)
    detection: Detection = field(default_factory=Detection)
    control: Control = field(default_factory=Control)
    shop: Shop = field(default_factory=Shop)
    chest: Chest = field(default_factory=Chest)
    dialog: Dialog = field(default_factory=Dialog)
    sell: Sell = field(default_factory=Sell)

    start_stop_key: str = "f2"
    quit_key: str = "f4"
    debug: bool = False
    # Save the pixels the detectors read when something fails, into diag/.
    # Turn on with `python run.py --diag` when reporting a bug.
    diag: bool = False
    diag_max: int = 40
    # Save the reel strip while things are WORKING, into record/. `--record`.
    # Unlike diag/ this samples success, which is what color questions need:
    # a lossless PNG of the strip settles what a track pixel really is on your
    # machine, where a re-encoded video cannot.
    record: bool = False
    record_every: float = 2.0      # seconds between saves
    record_max: int = 120
    # `--dev`: one switch for debug+diag+record, all written under this folder
    # (with a run.log) instead of the separate diag/ and record/ dirs, so a bug
    # report is a single folder to zip. Runtime only -- never persisted.
    capture_dir: str | None = None

    # Hotbar slot holding the fishing rod ('1'-'9' or '0'). Pressing it toggles
    # the rod in and out of the character's hands, which is the known cure for
    # the post-catch stuck state (see docs/MECHANICS.md).
    rod_slot: str = "1"

    # Bait is tracked in software: you enter the starting amount before F2 and
    # it drops by one per catch. Warn once the remaining count is this low (the
    # auto-buy step will hook in here next).
    low_bait_warn: int = 5

    @staticmethod
    def user_fields() -> set:
        """Everything in config.json that is the user's to decide.

        Nothing else may be written there, and this is not a tidiness rule --
        it is the difference between a fix shipping and not shipping.

        `save()` used to dump the entire dataclass, tuning constants included.
        The calibrator calls `save()`, so the first time anyone lined up a box
        their config.json froze every threshold in the program at that day's
        value. From then on the code could be updated all it liked and those
        numbers would never move, because a stale file always wins over a
        changed default.

        That is exactly what happened. A tester reported the bar still being
        lost mid-fight after the fix for it had shipped: their code had the
        fix, their config.json still said `bar_track_min_frac: 0.35`. Their own
        lossless captures put the track at a minimum of 0.351 -- three
        thousandths of margin -- where the shipped 0.12 would have given three
        times the headroom. The fix was on their disk and could not reach them.
        """
        boxes = ["left", "top", "right", "bottom"]
        fields = {"rod_slot", "window_title", "start_stop_key", "quit_key"}
        fields |= {f"detection.{p}_{s}"
                   for p in ("bar_search", "bite", "meter", "zone_track")
                   for s in boxes}
        fields |= {f"dialog.{s}" for s in boxes}
        fields |= {f"dialog.learn_{s}" for s in boxes} | {"dialog.learn_click"}
        fields |= {f"shop.menu_{s}" for s in boxes}
        fields |= {f"shop.craft_btn_{s}" for s in boxes}
        fields |= {f"shop.{k}" for k in ("npc", "bait_per_purchase", "center",
                                         "menu_item1", "menu_item2", "menu_item3",
                                         "menu_last",
                                         "craft_plus", "craft_button", "craft_close")}
        fields |= {"sell.enabled", "sell.every", "chest.enabled",
                   "timing.slow_rod_flick", "timing.fast_bite"}
        # Per-machine color capture (Calibrate -> Advanced). These are user
        # calibration like the boxes, not tuning constants, so they persist;
        # the `_on` flags default False so an install that never captured keeps
        # tracking code updates.
        for elem in ("track", "chest", "progress", "zone", "fish",
                     "zone_out", "fish_out", "dialogue", "craft"):
            fields |= {f"colors.cap_{elem}_on", f"colors.cap_{elem}_bgr",
                       f"colors.cap_{elem}_tol"}
        fields |= {"detection.fish_tpl_on", "detection.fish_tpl_thr"}
        fields |= {"detection.zone_track_on"}
        return fields

    @property
    def ui_layout(self) -> str:
        return getattr(self, "_layout", "new")

    @property
    def layout_chosen(self) -> bool:
        return getattr(self, "_chosen", False)

    @staticmethod
    def calibration_fields() -> set[str]:
        return {key for key in Config.user_fields()
                if key.startswith(("shop.", "detection.", "colors.", "dialog."))
                and key not in {"shop.npc", "shop.bait_per_purchase"}}

    def calibration_values(self) -> dict:
        values = {}
        for path in sorted(self.calibration_fields()):
            section, field_name = path.split(".")
            values.setdefault(section, {})[field_name] = getattr(getattr(self, section), field_name)
        return values

    @classmethod
    def layout_defaults(cls, layout: str) -> "Config":
        cfg = cls()
        if layout == "legacy":
            # Include the outside edges of all four fixed buttons. At narrow
            # aspect ratios the column is farther to the right of the NPC.
            cfg.shop.menu_left, cfg.shop.menu_right = .65, .97
            cfg.shop.menu_top, cfg.shop.menu_bottom = .43, .77
        return cfg

    def template_path(self, layout: str | None = None) -> Path:
        name = "fish_template_legacy.png" if (layout or self.ui_layout) == "legacy" else "fish_template.png"
        return getattr(self, "_config_path", CONFIG_PATH).parent / name

    def template_bytes(self) -> bytes | None:
        pending = getattr(self, "_pending_templates", {})
        if self.ui_layout in pending:
            return pending[self.ui_layout]
        path = self.template_path()
        return path.read_bytes() if path.is_file() else None

    def stage_template(self, data: bytes) -> None:
        self.__dict__.setdefault("_pending_templates", {})[self.ui_layout] = data

    def select_layout(self, layout: str) -> None:
        if layout not in FISHERMAN_LAYOUTS:
            raise ValueError("Unknown Fisherman layout")
        if layout != self.ui_layout:
            profiles = self.__dict__.setdefault("_profiles", {})
            profiles[self.ui_layout] = self.calibration_values()
            defaults = self.layout_defaults(layout)
            if layout in profiles:
                _merge(defaults, profiles[layout], self.calibration_fields())
            elif layout == "legacy":
                fishing = {key for key in self.calibration_fields()
                           if key.startswith(("detection.", "colors.")) and
                           not key.startswith(("colors.cap_dialogue_", "colors.cap_craft_"))}
                _merge(defaults, profiles["new"], fishing)
                if defaults.detection.fish_tpl_on:
                    template = self.template_bytes()
                    if template:
                        self.__dict__.setdefault("_pending_templates", {})[layout] = template
                    else:
                        defaults.detection.fish_tpl_on = False
            _merge(self, defaults.calibration_values(), self.calibration_fields())
            self._layout = layout
        self._chosen = True

    def copy_calibration_from(self, other: "Config") -> None:
        """Apply a saved editor draft without rolling back independent setup choices."""
        _merge(self, other.calibration_values(), self.calibration_fields())
        self._layout, self._chosen = other.ui_layout, other.layout_chosen
        self._profiles = deepcopy(getattr(other, "_profiles", {}))
        self._pending_templates = dict(getattr(other, "_pending_templates", {}))

    @staticmethod
    def load(path: Path | str | None = None) -> "Config":
        """Defaults, overlaid with config.json if it is readable.

        Never raises. This file is hand-edited by users and shipped between
        machines, so a truncated write or a stray comma must not stop the bot
        from starting — bad input is ignored and the defaults stand.
        """
        cfg = Config()
        # argparse and third-party callers naturally pass strings.  The old
        # implementation called ``.exists()`` on that string, swallowed the
        # resulting AttributeError, and silently returned defaults -- making
        # ``run.py --config other.json`` look accepted while ignoring the file.
        path = Path(path) if path is not None else CONFIG_PATH
        cfg._config_path = path
        try:
            if not path.exists():
                return cfg
            raw = path.read_text(encoding="utf-8").strip()
            if not raw:
                return cfg
            data = json.loads(raw)
            if isinstance(data, dict):
                # user_fields + any cooldown the user deliberately overrode.
                _merge(cfg, data, Config.user_fields() | COOLDOWN_PATHS)
                profiles = data.get("calibrations")
                if isinstance(profiles, dict) and isinstance(profiles.get("legacy"), dict):
                    cfg._profiles = {"legacy": profiles["legacy"]}
                if data.get("ui_layout") in ("new", "legacy"):
                    cfg.select_layout(data["ui_layout"])
        except Exception:                       # noqa: BLE001
            # Keep the broken file for the user to look at; carry on defaulted.
            pass
        return cfg

    def save(self, path: Path | str | None = None) -> None:
        """Write the user's own settings (see `user_fields`), plus any cooldown
        they changed from its default.

        Cooldowns are tuning constants, so a *default* one is never written --
        that is what keeps a later code fix reaching people who saved a config.
        Only a value the user deliberately changed is persisted; Reset returns it
        to the default and it drops back out of the file on the next save.
        """
        path = Path(path) if path is not None else getattr(self, "_config_path", CONFIG_PATH)
        keep = Config.user_fields()
        defaults = asdict(Config())
        full = asdict(self)
        out: dict = {}
        for key, value in full.items():
            if key in keep:
                out[key] = value
            elif isinstance(value, dict):
                section = {}
                for k, v in value.items():
                    path_k = f"{key}.{k}"
                    if path_k in keep:
                        section[k] = v
                    elif path_k in COOLDOWN_PATHS and v != defaults[key][k]:
                        section[k] = v          # a changed cooldown override
                if section:
                    out[key] = section
        profiles = dict(getattr(self, "_profiles", {}))
        profiles[self.ui_layout] = self.calibration_values()
        # The flat fields always describe New, so old files and older readers
        # retain their meaning. Only calibration belongs in the second profile.
        for section, fields in profiles["new"].items():
            out.setdefault(section, {}).update(fields)
        if "legacy" in profiles:
            legacy = self.layout_defaults("legacy")
            _merge(legacy, profiles["legacy"], self.calibration_fields())
            out["calibrations"] = {"legacy": legacy.calibration_values()}
        if self.layout_chosen:
            out["ui_layout"] = self.ui_layout
        # Write beside the destination and replace it only after the complete
        # JSON is safely on disk.  A killed process used to leave a truncated
        # config which load() then had to discard wholesale on the next run.
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                    "w", encoding="utf-8", dir=path.parent,
                    prefix=f".{path.name}.", suffix=".tmp",
                    delete=False) as fh:
                json.dump(out, fh, indent=2, allow_nan=False)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
                tmp = Path(fh.name)
            restored = {}
            try:
                for layout, image in getattr(self, "_pending_templates", {}).items():
                    target = path.parent / self.template_path(layout).name
                    old = target.read_bytes() if target.exists() else None
                    _replace_image(target, image)
                    restored[target] = old
                tmp.replace(path)
            except OSError:
                for target, old in restored.items():
                    if old is None:
                        target.unlink(missing_ok=True)
                    else:
                        _replace_image(target, old)
                raise
            tmp = None
            self._config_path = path
            self._pending_templates = {}
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass


def _replace_image(path: Path, image: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
        tmp = Path(fh.name)
    try:
        tmp.write_bytes(image)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _merge(obj, data: dict, keep: set | None = None, prefix: str = "") -> None:
    """Overlay `data` onto a dataclass, skipping anything that does not fit.

    Everything here is defensive on purpose: the JSON comes from a file people
    edit by hand. A key of the wrong type, or `null` where a section belongs,
    must leave the default in place rather than poisoning the config with a
    value the engine will later trip over.
    """
    if not isinstance(data, dict):
        return
    for key, value in data.items():
        if not hasattr(obj, key):
            continue
        current = getattr(obj, key)
        path = f"{prefix}{key}"
        if is_dataclass(current):
            _merge(current, value, keep, f"{path}.")   # ignores non-dicts/null
            continue
        if keep is not None and path not in keep:
            # A tuning constant left behind by an older save. Ignoring it is
            # what lets a shipped fix actually reach someone who has calibrated.
            continue
        elif isinstance(current, tuple):
            if isinstance(value, (list, tuple)) and len(value) == len(current):
                try:
                    converted = tuple(float(v) for v in value)
                    if all(math.isfinite(v) for v in converted):
                        setattr(obj, key, converted)
                except (TypeError, ValueError):
                    pass
        elif value is None:
            continue                            # never overwrite with null
        elif isinstance(current, bool):
            if isinstance(value, bool):
                setattr(obj, key, value)
        elif isinstance(current, (int, float)):
            if (isinstance(value, (int, float)) and not isinstance(value, bool)
                    and (not isinstance(value, float) or math.isfinite(value))):
                setattr(obj, key, type(current)(value))
        elif isinstance(current, str):
            setattr(obj, key, str(value))
        else:
            setattr(obj, key, value)
