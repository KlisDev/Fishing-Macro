"""Reading the game state out of pixels.

Two detectors:

  * `find_bar`   — locates the reel minigame bar anywhere in a search region,
                   by color. Run once when the minigame starts.
  * `read_bar`   — given a located bar, extracts zone / fish / progress from a
                   thin strip. This is the one that runs at 140 Hz.
  * `find_bite_marker` — finds the "!" bite ring by hue + shape.

Nothing here hardcodes a resolution: the bar is found by color and everything
downstream is expressed relative to the detected track width.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .capture import Rect
from .config import Colors, Detection


# --------------------------------------------------------------------------
# masks
# --------------------------------------------------------------------------

def _split(img: np.ndarray):
    return (img[:, :, 0].astype(np.int16),
            img[:, :, 1].astype(np.int16),
            img[:, :, 2].astype(np.int16))


def _near(img: np.ndarray, ref, tol: int) -> np.ndarray:
    """Pixels within `tol` of the captured BGR `ref` on every channel.

    The opt-in per-machine color override (Calibrate -> Advanced). Only ever
    unioned into the relational detector for track, chest, progress, and both
    visual states of the zone/fish. It never replaces the built-in mask.
    """
    b, g, r = _split(img)
    return ((np.abs(b - int(ref[0])) <= tol)
            & (np.abs(g - int(ref[1])) <= tol)
            & (np.abs(r - int(ref[2])) <= tol))


def zone_mask(img: np.ndarray, c: Colors) -> np.ndarray:
    """Green player zone — strict, green-dominant only.

    Used to *locate* the bar, where the search region still contains scenery.
    It has to stay strict: a grey dock floor is neutral and bright, and would
    otherwise swamp the search. The zone is always green at the moment a
    minigame starts, so nothing is lost here.
    """
    b, g, r = _split(img)
    return ((g > b + c.zone_g_over_b) & (g > r + c.zone_g_over_r)
            & (g > c.zone_g_min) & (np.abs(b - r) <= c.zone_br_diff_max))


def zone_mask_tracking(img: np.ndarray, c: Colors) -> np.ndarray:
    """Green player zone, in both its normal and alarm looks.

    Used to *track* the zone inside an already-located bar, where the only
    things present are the track, the zone and the tiles — no scenery — so this
    can afford to be permissive.

    It must be. While the fish is out of the zone the game desaturates it, and
    if the fish stays out the fade does not stop at "grey-green": it settles on
    a fully neutral `(89,89,89)`, where green-dominance is exactly zero. The
    strict mask loses the entire zone about a second into any sustained escape,
    which reads as "the bar vanished" and ends the catch early.

    Both looks are neutral between blue and red, so that is the common gate; on
    top of it a pixel qualifies either by being green-dominant (normal zone and
    its pale arrow) or by being neutral and clearly brighter than the empty
    track's `(33,33,33)`. The upper brightness bound keeps near-white sprite
    highlights out of the zone span.
    """
    b, g, r = _split(img)
    neutral = np.abs(b - r) <= c.zone_br_diff_max
    greenish = ((g > b + c.zone_g_over_b) & (g > r + c.zone_g_over_r)
                & (g > c.zone_g_min))
    greyed = ((np.abs(g - b) <= c.zone_neutral_tol)
              & (g >= c.zone_g_min) & (g <= c.zone_neutral_g_max))
    branches = greenish | greyed
    # Per-machine captures of the zone's two states (Calibrate -> Advanced),
    # in (green) and out (grey). Unioned, never replacing: the built-in
    # green/grey branches stay, so a capture that misses a state can't lose the
    # zone mid-fight. Kept inside the neutral gate so a mistaken blue/red capture
    # is rejected.
    if c.cap_zone_on:
        branches = branches | _near(img, c.cap_zone_bgr, c.cap_zone_tol)
    if c.cap_zone_out_on:
        branches = branches | _near(img, c.cap_zone_out_bgr, c.cap_zone_out_tol)
    return neutral & branches


def track_mask(img: np.ndarray, c: Colors) -> np.ndarray:
    """The reel track's dark background.

    Neutral grey close to (34,34,34): the channels must also agree with each
    other, which rejects most of the dark scenery. How closely they have to
    agree is `track_neutral_tol` and it is not a formality — it was hardcoded
    at 6, and on a machine whose track renders (24,32,32) the blue channel sits
    8 below green, so every track pixel failed and coverage read 0.04 instead
    of 0.70. The bar was plainly there; the mask simply could not see it.
    """
    b, g, r = _split(img)
    tol = c.track_neutral_tol
    m = ((np.abs(b - c.track[0]) <= c.track_tol)
         & (np.abs(b - g) <= tol) & (np.abs(g - r) <= tol))
    # A per-machine capture (Calibrate -> Advanced) is UNIONED, never a
    # replacement. The track mask is load-bearing -- find_bar locates the whole
    # bar through it -- so a bad capture that replaced it zeroed detection and
    # the bot went blind to a bar plainly on screen (seen in the field: a track
    # captured as (95,85,91) tol 11 dropped coverage to 0.09 and every reel
    # reported "bar never appeared"). Unioned, a bad capture can only add stray
    # pixels; the relational default still finds the track.
    if c.cap_track_on:
        m = m | _near(img, c.cap_track_bgr, c.cap_track_tol)
    return m


def fish_mask(img: np.ndarray, c: Colors) -> np.ndarray:
    """Fish tile, teal or alarm-blue, including the sprite drawn on it."""
    b, g, r = _split(img)
    m = ((b > c.fish_b_min) & (b > r + c.fish_b_over_r)
         & (g > r + c.fish_g_over_r))
    # Per-machine captures of the fish tile's two states, in and out of the zone.
    # Unioned, so the relational test above still covers whatever they miss.
    if c.cap_fish_on:
        m = m | _near(img, c.cap_fish_bgr, c.cap_fish_tol)
    if c.cap_fish_out_on:
        m = m | _near(img, c.cap_fish_out_bgr, c.cap_fish_out_tol)
    return m


def chest_mask(img: np.ndarray, c: Colors) -> np.ndarray:
    """Gold/amber chest tile on the reel track.

    The chest tile is warm (red>=green>>blue); everything else in the playfield
    is cool or neutral — zone green `(16,150,21)`, fish teal `(133,153,16)`,
    track grey `(33,33,33)` — so a warm-dominant test separates it cleanly and
    cannot be confused with the fish.
    """
    b, g, r = _split(img)
    m = ((r > c.chest_r_min) & (g > c.chest_g_min) & (b < c.chest_b_max)
         & (r > b + c.chest_r_over_b) & (g > b + c.chest_g_over_b))
    # Per-machine capture unioned, not replacing: a machine whose chest renders
    # an odd color the default misses gets it added, while the default still
    # covers everyone else. Read only inside the located bar, so a warm color
    # elsewhere on screen cannot create a phantom chest.
    if c.cap_chest_on:
        m = m | _near(img, c.cap_chest_bgr, c.cap_chest_tol)
    return m


def find_fish_template(strip: np.ndarray, template: np.ndarray,
                       thr: float = 0.55) -> tuple[float, float] | None:
    """Locate the fish by matching a saved picture of it, color-independently.

    The fallback for machines whose fish tile renders an unusual color the
    masks miss. `strip` and `template` are BGR. Returns the matched tile's
    (left, right) columns, or None when the best match is below `thr`. Single
    scale on purpose -- the template is captured at the user's own resolution,
    so it already matches; a resize means recapture (documented).
    """
    th, tw = template.shape[:2]
    sh, sw = strip.shape[:2]
    if th > sh or tw > sw or tw < 4:
        return None
    res = cv2.matchTemplate(strip, template, cv2.TM_CCOEFF_NORMED)
    _minv, maxv, _minl, maxl = cv2.minMaxLoc(res)
    if maxv < thr:
        return None
    x0 = float(maxl[0])
    return x0, x0 + tw


def find_chest(strip: np.ndarray, colors: Colors,
               min_width: int) -> tuple[float, float] | None:
    """Column span of the chest tile within a playfield strip, or None.

    Only the *closed* tile needs finding: once a grab starts the engine holds a
    remembered position rather than re-detecting, because the tile turns white
    while collecting and swaps to an open-chest icon afterwards.
    """
    cols = chest_mask(strip, colors).sum(axis=0)
    present = cols > strip.shape[0] * 0.30
    span = _row_span(present, max_gap=4, min_fill=0.55)
    if span is None or (span[1] - span[0] + 1) < max(3, min_width):
        return None
    # Use one contiguous tile.  A broad per-machine capture can match a few
    # warm sprite highlights elsewhere on the rail; min..max merged those
    # separate blobs into a giant phantom chest centred between them.
    return float(span[0]), float(span[1])


def progress_mask(img: np.ndarray, c: Colors | None = None) -> np.ndarray:
    """Filled part of the thin progress bar: bright green (85,250,149)->(36,188,52).

    `c` is optional so the many call sites that only ever see the default green
    stay untouched; pass it to honour a per-machine capture of the fill color.
    The two-tone witness (`progress_track_mask`) is deliberately left on its
    hardcoded numbers -- it is load-bearing and gets its own pass later.
    """
    b, g, r = _split(img)
    m = (g > 150) & (b < 145) & (r < 185)
    # Per-machine capture unioned, not replacing (matches track/chest/zone/fish):
    # a bad capture can only broaden the fill, never blank it.
    if c is not None and c.cap_progress_on:
        m = m | _near(img, c.cap_progress_bgr, c.cap_progress_tol)
    return m


def progress_track_mask(img: np.ndarray) -> np.ndarray:
    """Filled *and* unfilled progress bar: bright green plus the (19,61,25) rest.

    This is the anchor used to measure the track width, because unlike the
    playfield row it is a single unbroken two-tone strip with no sprite drawn
    over it — one contiguous run spanning exactly the track.
    """
    b, g, r = _split(img)
    return (g > b + 15) & (g > r + 15) & (g > 40)


def _progress_width_mask(img: np.ndarray, strong: np.ndarray
                         ) -> tuple[np.ndarray, np.ndarray]:
    """Include the dim unfilled trough alongside a strong progress-strip seed.

    During the reel's opening fade the empty section can be (12,18,13), far
    darker than its settled (19,61,25). Measuring only the bright fill locks
    the track to a fraction of its true width. Weak green is only an extension
    of a sufficiently long strong strip; it cannot discover a bar by itself.
    """
    b, g, r = _split(img)
    dim = ((g >= 12) & (g <= 90) & (b <= 40) & (r <= 45)
           & (g >= b + 3) & (g >= r + 3))
    # A captured cyan F8 edge may cross an old, shorter measurement. It is a
    # narrow interruption only, never a seed. The black frame around the rail
    # must still separate it from scenery outside the track.
    cyan = (b > 100) & (g > 100) & (r < 120) & (np.abs(b - g) <= 40)
    return strong | dim, cyan


def _progress_span(strong: np.ndarray, width_mask: np.ndarray,
                   interruption: np.ndarray, min_w: int) -> tuple[int, int] | None:
    # Keep the original strong-strip seed and gap limit. Growing that limit
    # with resolution also joins small scenery highlights outside the frame.
    # Captured F8 interruptions are handled separately by the width mask.
    seed = _row_span(strong)
    if seed is None or seed[1] - seed[0] < min_w:
        return None
    # Do not bridge the dark border into dim scenery beyond the track. The
    # strong seed above retains its established small-interruption tolerance.
    gap = max(8, min(32, int(min_w * .04)))
    closed = cv2.morphologyEx(width_mask.astype(np.uint8)[None, :], cv2.MORPH_CLOSE,
                             np.ones((1, gap + 1), dtype=np.uint8))[0].astype(bool)
    wider = _row_span(width_mask | (interruption & closed), max_gap=2)
    if wider is not None and wider[0] <= seed[0] and wider[1] >= seed[1]:
        # Progress fills from the left, so dim pixels may extend its right
        # end, never move its known left edge into adjacent scenery/frames.
        # A cyan border alone cannot add width beyond the last trough pixel.
        xs = np.flatnonzero(width_mask[seed[0]:wider[1] + 1])
        return seed[0], max(seed[1], seed[0] + int(xs[-1]))
    return seed


# --------------------------------------------------------------------------
# bar location
# --------------------------------------------------------------------------

@dataclass
class BarGeometry:
    """Absolute screen coordinates of a located reel bar."""

    x0: int            # track interior, left edge
    x1: int            # track interior, right edge (exclusive)
    y0: int            # zone/fish band, top
    y1: int            # zone/fish band, bottom (exclusive)
    strip: Rect        # playfield band, in absolute screen coords
    zone_w: float      # observed green-zone width in px
    prog: Rect | None = None   # progress bar band, in absolute screen coords
    # One rectangle covering both, so the reel loop needs a single grab per
    # tick. A grab blocks until the next vblank, so a second one would halve
    # the control rate.
    full: Rect | None = None
    band_rows: int = 0          # height of the playfield band inside `full`
    prog_row0: int = 0          # first progress row inside `full`
    prog_rows: int = 0
    divider_row: int | None = None  # verified dark separator, relative to full
    partial_width: bool = False

    def slice_band(self, img: np.ndarray) -> np.ndarray:
        return img[:self.band_rows]

    def slice_prog(self, img: np.ndarray) -> np.ndarray | None:
        if not self.prog_rows:
            return None
        return img[self.prog_row0:self.prog_row0 + self.prog_rows]

    def divider_missing(self, frame: np.ndarray) -> bool:
        if self.divider_row is None:
            return False
        step = max(1, self.width // 64)
        divider = frame[self.divider_row, ::step]
        field = frame[self.band_rows // 2, ::step]
        return _divider_pixels(divider, field).mean() < 0.5

    def same_reel_row(self, other: BarGeometry) -> bool:
        """Both playfields and their separate progress strips agree vertically."""
        if self.prog is None or other.prog is None:
            return False
        slack = max(3, min(self.band_rows, other.band_rows) // 6)
        return (abs(self.y0 - other.y0) <= slack and abs(self.y1 - other.y1) <= slack
                and max(self.prog.top, other.prog.top) < min(self.prog.bottom, other.prog.bottom))

    def same_reel_bounds(self, other: BarGeometry) -> bool:
        slack = max(3, min(self.band_rows, other.band_rows) // 8)
        return (abs(self.x0 - other.x0) <= slack and abs(self.x1 - other.x1) <= slack
                and self.same_reel_row(other))

    @property
    def width(self) -> int:
        return self.x1 - self.x0

    def norm(self, px: float) -> float:
        """Pixels -> fraction of the track width."""
        return px / self.width

    def px(self, frac: float) -> float:
        return frac * self.width


def progress_bar_present(img: np.ndarray, min_w_frac: float = 0.5) -> bool:
    """True if the thin progress strip is still drawn in `img`.

    `img` is a grab of `geo.prog`. This is the honest witness for "is the
    minigame still running": the strip spans the whole track as one unbroken
    two-tone run with **no sprite ever drawn over it**, which is exactly why
    `find_bar` uses it to measure the track. It is there for as long as the
    catch is, and gone the instant the catch ends.

    The zone is not a safe witness. It can be hidden while the fight is very
    much still on — most obviously with a chest parked on top of it, which on a
    small (beginner) zone covers almost the whole thing.
    """
    pt = progress_track_mask(img)
    if not pt.any():
        return False
    need = int(img.shape[1] * min_w_frac)
    for y in range(pt.shape[0]):
        run = _longest_run(pt[y])
        if run and (run[1] - run[0]) >= need:
            return True
    # This crop was already identified as geo.prog, not an arbitrary search
    # area. A dim empty half must not make a low-progress live fight look
    # finished and trigger a rod flick. Still require a substantial bright
    # seed; weak green alone cannot keep a vanished bar alive over scenery.
    width_mask, interruption = _progress_width_mask(img, pt)
    seed_width = max(3, int(img.shape[1] * min(.15, min_w_frac)))
    for y in range(pt.shape[0]):
        run = _progress_span(pt[y], width_mask[y], interruption[y], seed_width)
        if run and run[1] - run[0] >= need:
            return True
    return False


def _row_span(mask_row: np.ndarray, max_gap: int = 8,
              min_fill: float = 0.55):
    """Extent of a row's True pixels, tolerating small gaps.

    Deliberately *not* "the longest unbroken run". The progress strip is one
    solid two-tone bar in a clean high-resolution capture, but on a smaller
    window, a different UI scale, or anything that has been through video
    compression, it breaks into pieces. Requiring one contiguous run then
    measures only the largest fragment, that falls under the width threshold,
    and the bar is never located at all - which is what left the bot casting in
    the middle of a fight.

    Pixels no more than `max_gap` apart count as the same bar. A group only
    counts if it is at least `min_fill` solid, so scattered specks across the
    row cannot merge into one huge false span.
    """
    xs = np.flatnonzero(mask_row)
    if len(xs) < 2:
        return None
    breaks = np.flatnonzero(np.diff(xs) > max_gap)
    starts = np.concatenate(([0], breaks + 1))
    ends = np.concatenate((breaks, [len(xs) - 1]))
    best = None
    for a_i, b_i in zip(starts, ends):
        a, b = int(xs[a_i]), int(xs[b_i])
        width = b - a
        if width <= 0:
            continue
        fill = (b_i - a_i + 1) / float(width + 1)
        if fill >= min_fill and (best is None or width > best[1] - best[0]):
            best = (a, b)
    return best


def _longest_run(mask_row: np.ndarray):
    """(start, end) of the longest True run in a 1-D bool array, or None."""
    if not mask_row.any():
        return None
    d = np.diff(np.concatenate(([0], mask_row.view(np.int8), [0])))
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1)
    i = int(np.argmax(ends - starts))
    return int(starts[i]), int(ends[i])


def _divider_pixels(divider: np.ndarray, field: np.ndarray) -> np.ndarray:
    """The near-black line immediately below the brighter playfield."""
    level = divider.max(axis=-1).astype(np.int16)
    return (level < 20) & (field.max(axis=-1) >= level + 8)


def _bar_geometry(img: np.ndarray, origin: tuple[int, int], x0: int, x1: int,
                  y0: int, y1: int, zone_w: float,
                  progress_rows: tuple[int, int] | None,
                  progress_width_mask: np.ndarray) -> BarGeometry:
    ox, oy = origin
    w = x1 - x0
    strip = Rect(ox + x0, oy + y0, w, y1 - y0)
    p0, p1 = progress_rows if progress_rows is not None else (y1, y1)
    prog = Rect(strip.left, oy + p0, w, p1 - p0) if progress_rows else None
    full = Rect(strip.left, strip.top, w, p1 - y0)
    geo = BarGeometry(strip.left, strip.right, strip.top, strip.bottom, strip,
                      float(zone_w), prog=prog, full=full, band_rows=strip.height,
                      prog_row0=p0 - y0 if prog else 0, prog_rows=p1 - p0)
    if p0 <= y1:
        return geo

    # Selected Bait text can split the progress strip. Check its measured ends
    # against an independent edge in this frame before locking the width.
    field = img[(y0 + y1) // 2]
    xs = slice(x0, x1, max(1, w // 64))
    support = _divider_pixels(img[y1:p0, xs], field[xs]).mean(axis=1)
    rows = np.flatnonzero(support >= .85)
    if rows.size:
        y = y1 + int(rows[rows.size // 2])
        geo.divider_row = y - y0
        # Look for a second stretch of the progress strip under the continuing
        # divider. A dark background or the game's red low-progress fill alone
        # must not disqualify an otherwise usable read.
        margin = max(8, w // 16)
        for start, direction in ((x0 - 1, -1), (x1, 1)):
            columns = start + direction * np.arange(3 * margin)
            columns = columns[(columns >= 0) & (columns < img.shape[1])]
            if len(columns) < margin:
                continue
            edge = _divider_pixels(img[y, columns], field[columns])
            if edge[:margin].mean() >= .85:
                green = progress_width_mask[p0:p1, columns].mean(axis=0) > .35
                run = _longest_run(edge & green)
                if run and run[1] - run[0] >= margin // 2:
                    geo.partial_width = True
                    break
    return geo


def find_bar(img: np.ndarray, origin: tuple[int, int],
             colors: Colors, det: Detection,
             ref_width: int | None = None) -> BarGeometry | None:
    """Locate the reel bar inside `img` (a grab of the search region).

    Two-step, because neither cue alone is enough:

      1. A green blob gives a candidate vertical band.
      2. A progress bar directly underneath it confirms the band really is the
         reel bar, and gives the track's width. The playfield row itself is
         useless for width: the fish sprite and the zone's anti-aliased edges
         chop it into fragments.

    **Every** green candidate is tried, not just the biggest one. That matters:
    the player's health bar is green, wide and sits inside the search region, so
    on many layouts it is the largest green blob on screen. Picking by size
    alone locked onto the health bar, found no progress strip beneath it, and
    reported "no minigame" for the entire fight - which left the bot casting
    while a fish was still on the line. The progress strip underneath is the
    thing that actually identifies the bar, so it decides.

    `origin` is the absolute (left, top) of `img`, so the result is in screen
    coordinates. Returns None when no bar is on screen.

    `ref_width` is the game window's width, which is what the width bounds are
    fractions of. Pass it whenever the search box is not the full window width:
    scoring the track against the box instead would mean a box cropped in
    around the bar makes the bar look proportionally wider, until it trips
    `bar_max_width_frac` and the real bar is thrown away.
    """
    h, w = img.shape[:2]
    ref = int(ref_width or w)
    min_w = int(ref * det.bar_min_width_frac)
    max_w = int(ref * det.bar_max_width_frac)

    zone = zone_mask(img, colors).astype(np.uint8)
    n, _lbl, stats, _cent = cv2.connectedComponentsWithStats(zone, 8)
    parts = [stats[i] for i in range(1, n)
             if stats[i, cv2.CC_STAT_HEIGHT] >= 20 and stats[i, cv2.CC_STAT_AREA] >= 800]
    if not parts:
        return find_bar_by_strip(img, origin, colors, det, min_w, max_w)

    ptrack = progress_track_mask(img)
    pwidth, overlay = _progress_width_mask(img, ptrack)
    tmask = track_mask(img, colors)
    fmask = fish_mask(img, colors)
    barish = zone.astype(bool) | tmask | fmask
    field_mask = zone_mask_tracking(img, colors) | tmask | fmask | chest_mask(img, colors)

    # Try each candidate band, biggest first. The first one with a real
    # progress bar under it wins.
    seen_bands: list[int] = []
    for cand in sorted(parts, key=lambda s: -s[cv2.CC_STAT_AREA]):
        band_top = int(cand[cv2.CC_STAT_TOP])
        band_bot = band_top + int(cand[cv2.CC_STAT_HEIGHT])
        if any(abs(band_top - b) < 8 for b in seen_bands):
            continue                      # already tried this band
        seen_bands.append(band_top)

        # Every blob sharing this band — the fish tile splits the zone in two.
        same_band = [s for s in parts
                     if abs(int(s[cv2.CC_STAT_TOP]) - band_top) < 12
                     and abs(int(s[cv2.CC_STAT_HEIGHT])
                             - int(cand[cv2.CC_STAT_HEIGHT])) < 12]
        zone_l = min(int(s[cv2.CC_STAT_LEFT]) for s in same_band)
        zone_r = max(int(s[cv2.CC_STAT_LEFT]) + int(s[cv2.CC_STAT_WIDTH])
                     for s in same_band)

        y_top, y_bot = band_top + 3, band_bot - 3
        if y_bot - y_top < 6:
            continue

        # Progress bar directly beneath this band.
        best_run = None
        scan_to = min(h, band_bot + max(8, int((band_bot - band_top) * 0.9)))
        for y in range(band_bot + 1, scan_to):
            run = _progress_span(ptrack[y], pwidth[y], overlay[y], min_w)
            if run and (best_run is None
                        or (run[1] - run[0]) > (best_run[1] - best_run[0])):
                best_run = run

        if best_run is not None and (best_run[1] - best_run[0]) >= min_w:
            x0, x1 = best_run
            prog_rows = [y for y in range(band_bot + 1, scan_to)
                         if pwidth[y, x0:x1].mean() > 0.55]
        else:
            # No progress bar under this band. Fall back to the dark track on
            # the band's centre row — but only for *this* candidate.
            mid = (y_top + y_bot) // 2
            run = _row_span(barish[mid])
            if not run or (run[1] - run[0]) < min_w:
                continue                  # not the bar; try the next candidate
            x0, x1 = run
            prog_rows = []

        if zone_l < x0 or zone_r > x1 or (zone_r - zone_l) > (x1 - x0) * 0.9:
            continue
        if not (min_w <= (x1 - x0) <= max_w):
            continue
        # Extending a dim progress trough still needs a real deep playfield
        # above it; weak green scenery cannot supply arbitrary extra width.
        if field_mask[y_top:y_bot, x0:x1].mean() < .5:
            continue

        progress_rows = (min(prog_rows), max(prog_rows) + 1) if prog_rows else None
        return _bar_geometry(img, origin, x0, x1, y_top, y_bot,
                             zone_r - zone_l, progress_rows, pwidth)

    return find_bar_by_strip(img, origin, colors, det, min_w, max_w)


def find_bar_by_strip(img: np.ndarray, origin: tuple[int, int], colors: Colors,
                       det: Detection, min_w: int,
                       max_w: int) -> BarGeometry | None:
    """Locate the bar from its progress strip upwards, with no green needed.

    The main path starts from a green blob, which quietly assumes the zone is
    green when we go looking. It is not always: while the fish is outside it
    the game desaturates the zone, and a sustained escape fades it to a fully
    neutral grey. Measured on one recording, in the band rows where the bar
    plainly was, the strict `zone_mask` matched **zero** pixels while the
    tracking mask matched 240-327 per row — so `find_bar` had no candidate to
    start from and reported no minigame for 1252 of 1256 frames.

    That is the worst possible time to go blind. The bot arrives here right
    after a bite, and if the zone is grey for the whole `bite_to_bar_timeout`
    it never acquires the bar, gives up, and recasts into a live fight.

    The progress strip has no such problem: nothing is ever drawn over it and
    it does not change color, which is why it is already the thing that
    *confirms* a candidate. Here it becomes the thing that finds one. Walk up
    from the strip while the rows still look like bar (dark track, zone in
    either state, or fish tile) and that is the band.
    """
    h, w = img.shape[:2]
    ptrack = progress_track_mask(img)
    pwidth, overlay = _progress_width_mask(img, ptrack)
    tmask = track_mask(img, colors)
    zmask = zone_mask_tracking(img, colors)
    fmask = fish_mask(img, colors)
    barish = tmask | zmask | fmask

    # Rows that carry a full-width two-tone run: the strip, and only the strip.
    runs: list[tuple[int, int, int]] = []
    for y in range(h):
        r = _progress_span(ptrack[y], pwidth[y], overlay[y], min_w)
        if r and (r[1] - r[0]) >= min_w:
            runs.append((y, r[0], r[1]))
    if not runs:
        return None

    # Group the rows into strips, then try each from the thickest down.
    groups: list[list[tuple[int, int, int]]] = [[runs[0]]]
    for rec in runs[1:]:
        if rec[0] - groups[-1][-1][0] <= 3:
            groups[-1].append(rec)
        else:
            groups.append([rec])

    for grp in sorted(groups, key=len, reverse=True):
        p0, p1 = grp[0][0], grp[-1][0] + 1
        x0 = min(a for _, a, _ in grp)
        x1 = max(b for _, _, b in grp)
        if not (min_w <= (x1 - x0) <= max_w):
            continue

        # Walk up from the strip for the playfield band. The two are not
        # flush: the bar draws a near-black border between them, measured at
        # (9,7,8) and about 10 rows deep, which is neither track nor zone. So
        # step over the gap to the first bar-like row before walking, rather
        # than treating the border as the end of the bar and giving up on it.
        need = 0.5
        gap_limit = max(12, int(h * 0.05))
        band_bot = None
        for y in range(p0 - 1, max(-1, p0 - gap_limit), -1):
            if barish[y, x0:x1].mean() >= need:
                band_bot = y
                break
        if band_bot is None:
            continue
        y_top = band_bot
        misses = 0
        for y in range(band_bot - 1, -1, -1):
            if barish[y, x0:x1].mean() >= need:
                y_top = y
                misses = 0
            else:
                misses += 1
                # The thin black top outline can be just one or two rows tall.
                # Crossing it merges a grey dock or NPC into the playfield.
                if misses >= 4 or (img[y, x0:x1:4].max(axis=1) < 20).mean() >= .85:
                    break
        y_bot = band_bot + 1
        # A real strip has a deep playfield above it; a HUD bar has almost
        # nothing. This is the gate that keeps the fallback off the level XP
        # bar in the bottom-left corner, which is two-tone, ~0.19 of the screen
        # wide and a perfectly good "progress strip" as far as the mask is
        # concerned. Measured band-height / strip-height: 4.4 and 5.1 for real
        # bars on two machines, 0.2 for the XP bar. Without this the fallback
        # reported 102 phantom bars against 19 real ones on one recording --
        # worse than the health-bar confusion it was written to replace.
        prog_h = p1 - p0
        if (y_bot - y_top) < max(10, prog_h * 2):
            continue

        band = zmask[y_top + 3:y_bot - 3, x0:x1]
        if band.size == 0:
            continue
        zcols = np.flatnonzero(band.sum(axis=0) > band.shape[0] * 0.5)
        if len(zcols) < 4:
            continue
        zone_l, zone_r = int(zcols.min()), int(zcols.max())
        if (zone_r - zone_l) > (x1 - x0) * 0.9:
            continue

        return _bar_geometry(img, origin, x0, x1, y_top + 3, y_bot - 3,
                             zone_r - zone_l, (p0, p1), pwidth)
    return None


@dataclass
class BarState:
    zone_l: float
    zone_r: float
    fish_l: float | None
    fish_r: float | None
    chest_l: float | None = None
    chest_r: float | None = None

    @property
    def zone_c(self) -> float:
        return (self.zone_l + self.zone_r) * 0.5

    @property
    def zone_w(self) -> float:
        return self.zone_r - self.zone_l

    @property
    def fish_c(self) -> float | None:
        if self.fish_l is None:
            return None
        return (self.fish_l + self.fish_r) * 0.5

    @property
    def chest_c(self) -> float | None:
        if self.chest_l is None:
            return None
        return (self.chest_l + self.chest_r) * 0.5


def read_bar(strip: np.ndarray, geo: BarGeometry, colors: Colors,
             zone_w_ref: float | None = None,
             chest_min_w: int = 0,
             track_min_frac: float = 0.0,
             fish_template: np.ndarray | None = None,
             fish_tpl_thr: float = 0.55) -> BarState | None:
    """Extract zone, fish and chest spans from a strip grabbed at `geo.strip`.

    The fish and chest tiles are drawn *on top of* the green zone. When one
    straddles an end of the zone it hides that edge, so the zone comes back
    short; we rebuild the missing edge from the reference width.
    """
    rows = strip.shape[0]
    thresh = rows * 0.5

    # Is the bar even still on screen? The zone tracker accepts the neutral-grey
    # alarm state, which a grey dock floor also satisfies, so "I can see a zone"
    # is no longer proof on its own. The track's dark background is: it covers
    # >=55 % of the strip throughout a minigame and collapses once the bar goes.
    if track_min_frac and track_mask(strip, colors).mean() < track_min_frac:
        return None

    zcols = zone_mask_tracking(strip, colors).sum(axis=0)
    fcols = fish_mask(strip, colors).sum(axis=0)

    zx = np.flatnonzero(zcols > thresh)
    if len(zx) < 4:
        return None

    zone_l = float(zx.min())
    zone_r = float(zx.max())

    fx = np.flatnonzero(fcols > rows * 0.25)
    fish_l = fish_r = None
    if len(fx) >= 4:
        # Largest contiguous block, not min..max. A stray matched pixel
        # elsewhere -- or a broad per-machine capture -- would otherwise stretch
        # the fish span across the whole bar and drop its centre between two
        # blobs. The tile is one solid block, so the biggest run is the fish.
        breaks = np.flatnonzero(np.diff(fx) > 4)
        starts = np.concatenate(([0], breaks + 1))
        ends = np.concatenate((breaks, [len(fx) - 1]))
        a, b = max(zip(starts, ends), key=lambda s: fx[s[1]] - fx[s[0]])
        fish_l, fish_r = float(fx[a]), float(fx[b])

    if fish_l is None and fish_template is not None:
        # Color missed the fish -- fall back to matching its picture by shape.
        m = find_fish_template(strip, fish_template, fish_tpl_thr)
        if m is not None:
            fish_l, fish_r = m

    chest = find_chest(strip, colors, chest_min_w) if chest_min_w else None
    chest_l, chest_r = chest if chest else (None, None)

    if zone_w_ref and (zone_r - zone_l) < zone_w_ref - 8:
        # A tile is clipping one end of the zone; restore it. Either the fish
        # or the chest can be the occluder.
        occluders = [(a, b) for a, b in ((fish_l, fish_r), (chest_l, chest_r))
                     if a is not None]
        left_hit = any(a <= zone_l + 6 for a, _ in occluders)
        right_hit = any(b >= zone_r - 6 for _, b in occluders)
        if left_hit and not right_hit:
            zone_l = zone_r - zone_w_ref
        elif right_hit and not left_hit:
            zone_r = zone_l + zone_w_ref

    off = geo.strip.left
    return BarState(
        zone_l=zone_l + off,
        zone_r=zone_r + off,
        fish_l=None if fish_l is None else fish_l + off,
        fish_r=None if fish_r is None else fish_r + off,
        chest_l=None if chest_l is None else chest_l + off,
        chest_r=None if chest_r is None else chest_r + off,
    )


def read_progress(img: np.ndarray, c: Colors | None = None) -> float | None:
    """Fraction 0..1 of the thin progress bar. `img` is a grab of geo.prog.

    Starts at 0.50 and reaches 1.0 after ~4.85 s of perfect tracking.
    """
    cols = progress_mask(img, c).sum(axis=0)
    xs = np.flatnonzero(cols > img.shape[0] * 0.3)
    if len(xs) < 3:
        return None
    return float(xs.max() + 1) / max(1, img.shape[1])


# --------------------------------------------------------------------------
# bite marker
# --------------------------------------------------------------------------

@dataclass
class BiteMarker:
    x: int          # bbox, absolute screen coords
    y: int
    w: int
    h: int
    area: int

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


def find_bite_marker(img: np.ndarray, colors: Colors, det: Detection,
                     origin: tuple[int, int] = (0, 0)) -> BiteMarker | None:
    """Locate the bite `!` billboard by *shape*, not by a raw color count.

    The old detector summed pink pixels inside a hard-coded BGR box over a fixed
    rectangle. That broke across characters and cameras for three reasons: the
    marker's on-screen size changes with zoom (so a pixel-count threshold is
    wrong at other scales), its height on screen changes with the character (so
    a fixed ROI clips it), and a narrow BGR box misses the marker whenever
    lighting or graphics settings render it a little lighter.

    The marker itself is a fixed game sprite: a bright **magenta-pink ring with
    an exclamation mark**. Two properties make it identifiable regardless of who
    is fishing or how the camera sits:

      * its hue is magenta-pink (OpenCV H ~= 160-178), which is distinct from a
        pure-red costume item like a candy cane (H ~= 0-8) — so hue in HSV, not
        an RGB box, and it survives brightness changes;
      * it forms one **compact, roughly square blob** (the ring closes up under a
        small morphological close). A character's stray red/pink bits show up as
        scattered specks that never form a blob this size or shape.

    Returns the marker's bounding box (in absolute coords via `origin`), or None.
    Size-relative thresholds keep it resolution independent.
    """
    h, w = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    pink = ((H >= colors.bite_hue_lo) & (H <= colors.bite_hue_hi)
            & (S >= colors.bite_sat_min) & (V >= colors.bite_val_min)).astype(np.uint8)

    # Close small gaps so the ring + "!" become one solid blob, without merging
    # distant specks (kernel stays small, ~0.4% of the search width).
    k = max(3, int(round(w * det.bite_close_frac))) | 1
    mask = cv2.morphologyEx(pink, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))

    n, labels, stats, _cent = cv2.connectedComponentsWithStats(mask, 8)
    area_floor = det.bite_min_area_frac * (w * h)

    min_dim = det.bite_max_dim_frac * w   # larger side must clear this
    ox, oy = origin
    best = None
    for i in range(1, n):
        x, y, bw, bh, area = (int(v) for v in stats[i])
        # Size is the decisive gate: the marker's ring/"!" is big; player-list
        # icons and color specks are small.
        if max(bw, bh) < min_dim:
            continue
        if area < area_floor:
            continue
        aspect = bw / max(1, bh)
        if not (det.bite_aspect_lo < aspect < det.bite_aspect_hi):
            continue
        # Closing can join scattered pixels along a wing into a wide streak.
        # For these shapes only, count the original pink pixels of this
        # component. Keep gap repair for the upright ! and its round ring.
        fill_area = area
        if bw >= 2 * bh:
            box = np.s_[y:y + bh, x:x + bw]
            fill_area = np.count_nonzero(pink[box] & (labels[box] == i))
        if fill_area / (bw * bh) < det.bite_fill_min:
            continue
        if best is None or area > best.area:
            best = BiteMarker(ox + x, oy + y, bw, bh, area)
    return best


# --------------------------------------------------------------------------
# cast charge meter
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# NPC shop UI
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class MenuButton:
    """A clickable centre of an Update 30 NPC menu row, relative to its grab."""

    x: float
    y: float


def _find_menu_panels(img: np.ndarray) -> list[MenuButton]:
    """Find the dark, full-width Update 30 button panels.

    White text alone is a weak row signal: the mouse cursor over the water can
    become a fake first row, and individual glyph strokes can form an evenly
    spaced three-row pattern. The actual action panels are much more stable —
    wide dark bands with a fixed button height. These centres remain useful
    when label detection finds no fuller stack; translucent backing can make
    only some panels separable, so they are not an early-return page proof.
    """
    h, w = img.shape[:2]
    if h < 30 or w < 60:
        return []
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Ocean/sky and the usual Fisherman backdrop are bright. A dialogue button
    # stays dark even with transparency, while a cursor or text cannot fill
    # nearly half of a menu row.
    dark_per_row = (gray < 90).sum(axis=1)
    active = dark_per_row >= max(30, int(w * 0.45))
    active = cv2.morphologyEx(active.astype(np.uint8)[:, None],
                              cv2.MORPH_CLOSE, np.ones((5, 1), np.uint8))[:, 0]
    min_h = max(18, int(h * 0.09))
    max_h = max(min_h + 1, int(h * 0.40))
    panels: list[MenuButton] = []
    start = None
    for y, on in enumerate(np.r_[active.astype(bool), False]):
        if on and start is None:
            start = y
        elif not on and start is not None:
            end = y
            if min_h <= end - start <= max_h:
                # The calibrated envelope contains this panel; its horizontal
                # centre is a label-independent and safely clickable target.
                panels.append(MenuButton(x=w * 0.5, y=(start + end - 1) * 0.5))
            start = None
    return panels if len(panels) >= 2 else []


def _hovered_menu_backing(img: np.ndarray) -> np.ndarray:
    """Only the bounded gray highlight of a hovered NPC action panel.

    Hovering raises the background above the dark-label threshold. Accept it
    only as a short neutral band with dark top/bottom borders, not as a general
    relaxation for gray scenery. Labels are still required by the caller.
    """
    h, w = img.shape[:2]
    mask = np.zeros((h, w), dtype=bool)
    if h < 20 or w < 40:
        return mask
    b, g, r = _split(img)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    light = ((gray >= 90) & (gray < 170)
             & (np.maximum.reduce((b, g, r)) - np.minimum.reduce((b, g, r)) <= 45))
    active = (light.sum(axis=1) >= max(30, int(w * .35))).astype(np.uint8)
    active = cv2.morphologyEx(active[:, None], cv2.MORPH_CLOSE,
                              np.ones((5, 1), dtype=np.uint8))[:, 0].astype(bool)
    start = None
    for y, on in enumerate(np.r_[active, False]):
        if on and start is None:
            start = y
        elif not on and start is not None:
            height = y - start
            if max(12, int(h * .025)) <= height <= h * .4:
                span = _row_span(light[start:y].mean(axis=0) >= .4)
                if span is not None and span[1] - span[0] >= w * .35:
                    left, right = span[0], span[1] + 1
                    pad = max(5, int(height * .2))
                    top = gray[max(0, start - pad):start, left:right]
                    bottom = gray[y:min(h, y + pad), left:right]
                    if (top.size and bottom.size
                            and (top < 90).mean(axis=1).max() >= .5
                            and (bottom < 90).mean(axis=1).max() >= .5):
                        mask[start:y, left:right] = True
            start = None
    return mask


def find_falling_menu_buttons(img: np.ndarray) -> list[MenuButton]:
    """Find the Update 30 NPC button stack without relying on a saved box.

    The new menu is a screen-space stack whose height changes with the number
    of choices: `Basic Bait / Back` sits lower than the four-item root menu.
    The old static "top button" therefore lands in empty space on short pages.
    Rather than attempting OCR, use the high-contrast white labels/icons and
    retain only two or more evenly-spaced rows in the lower-right UI region.
    This is intentionally a *positive* detector: uncertain frames return an
    empty list and cannot authorize a named action on an unconfirmed page.
    Dark panels are backing evidence only: dock/scenery bands can have the
    same shape. Every accepted row must contain visible label/icon pixels.
    This also lets a complete label stack survive merged translucent panels.
    """
    h, w = img.shape[:2]
    if h < 30 or w < 60:
        return []
    # A mastery/ability HUD can enter the right edge of a calibrated NPC box.
    # Its clipped words must not become menu rows. Use the actual capture
    # boundary, not the inner scan margin, and require dark backing so bright
    # water beyond a translucent menu is not mistaken for a clipped glyph.
    edge = img[:, w - 2:w]
    edge_white = (edge.min(axis=2) > 185).any(axis=1)
    edge_back = cv2.cvtColor(img[:, w - 18:w], cv2.COLOR_BGR2GRAY) < 90
    edge_dark = cv2.blur(edge_back.mean(axis=1).astype(np.float32)[:, None],
                        (1, 35))[:, 0] >= .25
    # A narrow ability HUD can leave some whole words after its clipped
    # headings were rejected. Those words alone look like a two-action page.
    # Suppress only their shared, persistent right-edge backing, and only
    # when at least two separate clipped text bands identify that backing.
    # Complete NPC labels elsewhere in the same capture remain eligible.
    clipped = (edge_white & edge_dark).astype(np.uint8)
    clipped = cv2.morphologyEx(clipped[:, None], cv2.MORPH_CLOSE,
                               np.ones((5, 1), np.uint8))[:, 0].astype(bool)
    transitions = np.diff(np.r_[False, clipped, False].astype(np.int8))
    clipped_bands = np.flatnonzero(transitions == -1) - np.flatnonzero(transitions == 1)
    hud_left = w
    if np.count_nonzero(clipped_bands >= 3) >= 2:
        persistent_dark = (cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) < 90).mean(axis=0) >= .75
        while hud_left and persistent_dark[hud_left - 1]:
            hud_left -= 1
        if not (18 <= w - hud_left <= w * .45):
            hud_left = w
    # The normal desktop UI is lower-right, but the supplied Update 30 footage
    # proves that Roblox's UI scale can make the exact same stack fill most of
    # the screen.  Scan the full possible panel region, then reject short
    # white bands (scoreboard text) below instead of hard-coding a corner.
    x0, x1 = int(w * 0.10), int(w * 0.98)
    y0, y1 = int(h * 0.02), int(h * 0.99)
    if x1 - x0 < 40 or y1 - y0 < 40:
        return []

    b, g, r = _split(img[y0:y1, x0:x1])
    # Label/icon white stays bright even though the menu panels themselves are
    # semi-transparent and take on whatever colour is behind the NPC.
    white = (b > 185) & (g > 185) & (r > 185)
    # Bright sky/water beyond a fading translucent panel can join several
    # labels into one long band. Retain white with nearby dark panel/letter
    # backing instead of projecting every bright background pixel into rows.
    gray = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    dark = gray < 90
    dark_support = cv2.boxFilter(dark.astype(np.float32), -1, (35, 35))
    # A bright border just outside a panel has dark support on only one side.
    # Actual label pixels sit between dark backing on their own scanline.
    enclosed = (np.maximum.accumulate(dark, axis=1) &
                np.maximum.accumulate(dark[:, ::-1], axis=1)[:, ::-1])
    hovered = _hovered_menu_backing(img[y0:y1, x0:x1])
    white &= ((dark_support >= 0.30) & enclosed) | hovered
    if hud_left < w:
        white[:, max(0, hud_left - x0):] = False
    counts = white.sum(axis=1)
    active = (counts >= max(7, int((x1 - x0) * 0.004))).astype(np.uint8)
    # Text has holes between glyphs. Join those vertically, but not separate
    # buttons (their centres are roughly 7-9% of the window height apart).
    join = max(3, (h // 150) | 1)
    active = cv2.morphologyEx(active[:, None], cv2.MORPH_CLOSE,
                              np.ones((join, 1), np.uint8))[:, 0].astype(bool)

    bands: list[MenuButton] = []
    band_pixels: list[tuple[np.ndarray, np.ndarray]] = []
    start = None
    min_white = max(80, int(h * w * 0.00012))
    for i, on in enumerate(np.r_[active, False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            end = i
            # A pointer over the last label extends its white band slightly.
            # Keep it eligible; regular row spacing below remains required.
            if h * 0.008 <= end - start <= h * 0.20:
                ys, xs = np.where(white[start:end])
                if np.count_nonzero(edge_white[y0 + start:y0 + end]
                                    & edge_dark[y0 + start:y0 + end]) >= 3:
                    # A complete label well left of a locally removed HUD is
                    # still usable at the same height. Do not exempt nearby
                    # glyphs when only a thin sliver of that HUD was masked.
                    clear_of_hud = (hud_left < w and len(xs)
                                    and x0 + xs.max() < hud_left - max(12, int(w * .03)))
                    if not clear_of_hud:
                        start = None
                        continue
                # A player-list row can be white and evenly spaced too, but
                # it is much narrower than even the shortest NPC action. This
                # keeps the broad scan safe while allowing UI-scale changes.
                wide_enough = (len(xs) and xs.max() - xs.min() + 1 >=
                               max(30, int(w * 0.06)))
                if len(xs) >= min_white and wide_enough:
                    # Clicking on the label itself is a normal Roblox GUI
                    # click, and is more portable than guessing panel edges.
                    bands.append(MenuButton(
                        x=float(x0 + np.median(xs)),
                        y=float(y0 + start + np.median(ys)),
                    ))
                    band_pixels.append((x0 + xs, y0 + start + ys))
            start = None

    if len(bands) < 2:
        return []
    # Keep the longest run with *consistent* button spacing. A calibration or
    # debug overlay can paint a wide white label immediately above the menu;
    # accepting it as a fifth row shifts every live click by one. The real NPC
    # stack has one repeated pitch, regardless of Roblox's UI scale.
    best: list[MenuButton] = []
    min_gap, max_gap = h * 0.035, h * 0.34
    for first in range(len(bands) - 1):
        for last in range(first + 2, len(bands) + 1):
            # A bright piece of backdrop can join a label's vertical band and
            # pull its raw median far sideways. Recover label pixels near the
            # common column of the other rows, then validate the refined stack.
            anchor = float(np.median([band.x for band in bands[first:last]]))
            candidate = []
            for xs, ys in band_pixels[first:last]:
                keep = np.abs(xs - anchor) <= w * 0.30
                if (keep.sum() < min_white or
                        np.ptp(xs[keep]) + 1 < max(30, int(w * 0.06))):
                    continue  # unrelated highlight between genuine label rows
                candidate.append(MenuButton(float(np.median(xs[keep])),
                                             float(np.median(ys[keep]))))
            if len(candidate) < 2:
                continue
            gaps = [b.y - a.y for a, b in zip(candidate, candidate[1:])]
            if (any(gap < min_gap or gap > max_gap for gap in gaps)
                    or max(gaps) > min(gaps) * 1.35):
                continue
            if len(candidate) > len(best):
                best = candidate
    # A plain dark band is not a clickable UI witness. Returning panel-only
    # centres here used to keep a closed dialogue "open" over dark scenery
    # and redirect Nevermind retries into that scenery (issue #38).
    return best

def menu_button_count(img: np.ndarray) -> int:
    """Number of NPC dialogue buttons visible in `img` (a grab of the menu ROI).

    The buttons are light-grey right-aligned panels. Counting them tells us the
    dialogue is up *and* roughly which page we are on (main menu = 4, after
    'Shop' = 3). Used to wait for the dialogue instead of guessing a delay —
    the failure this replaced was clicking 'Shop' 0.3 s before the menu existed.
    """
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    m = ((g > 115) & (g < 210)).astype(np.uint8)
    kx = max(9, (img.shape[1] // 18) | 1)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, kx), np.uint8))
    n, _lbl, stats, _c = cv2.connectedComponentsWithStats(m, 8)
    min_w = img.shape[1] * 0.25
    return sum(1 for i in range(1, n)
               if stats[i][2] > min_w
               and img.shape[0] * 0.04 < stats[i][3] < img.shape[0] * 0.25
               and stats[i][4] > (img.shape[0] * img.shape[1]) * 0.012)


def craft_button_mask(img: np.ndarray, c: Colors | None = None) -> np.ndarray:
    """Warm-yellow Craft action, with an optional per-machine color sample."""
    b, g, r = _split(img)
    m = (r > 180) & (g > 150) & (b < 110)
    if c is not None and c.cap_craft_on:
        m = m | _near(img, c.cap_craft_bgr, c.cap_craft_tol)
    return m


def craft_window_open(img: np.ndarray, min_w_frac: float = 0.25,
                      c: Colors | None = None) -> bool:
    """True if the CRAFT window's yellow **Craft button** is in `img`.

    `img` is a grab of the band where that button sits (lower-middle of the
    window). Keying on the button rather than the window's title bar is
    deliberate: the title bar spans the *top-middle* of the screen, which is
    exactly where a terminal or editor tends to sit. In one failing run VS Code
    covered its left half, the bar measured 714 px instead of 1444, and the
    "is the craft window open?" check said no for the whole timeout while the
    window was plainly open.

    The Craft button is low and central — clear of the usual window furniture —
    and it is the thing we are about to click anyway, so seeing it is the right
    precondition. Measured 302-304 px wide against a ~768 px band.

    Update 30's yellow Fisherman name banner can occupy this same band after
    crafting. It is long and thin, not a compact button; width alone kept the
    window falsely "open" on the Basic Bait / Back page (issue #55).
    """
    m = craft_button_mask(img, c).astype(np.uint8)
    if not m.any():
        return False
    n, _lbl, stats, _c = cv2.connectedComponentsWithStats(m, 8)
    for x, y, width, height, area in stats[1:]:
        # A horizontally clipped name banner can look like a compact button.
        # Require both ends to be visible before trusting its aspect ratio.
        # Top clipping remains supported by the existing lower-screen band.
        if (x > 0 and x + width < img.shape[1]
                and width > img.shape[1] * min_w_frac and height >= 4
                and 1.5 <= width / height <= 8.0
                and area >= width * height * .25):
            return True
    return False


def dialogue_header_mask(img: np.ndarray, c: Colors | None = None) -> np.ndarray:
    """Warm-yellow Update 30 dialogue header, optionally widened by a sample."""
    b, g, r = _split(img)
    # The header is a left-to-right glow, not one flat swatch: its dim edge in
    # a lossless Update 30 capture is only about BGR (11,64,81), while the
    # centre reaches (59,237,255). Keep the colour relation broad enough to
    # cover both ends; the long lower-screen span is the anti-false-positive
    # guard, not a brittle single-pixel threshold.
    m = ((r > 70) & (g > 50) & (b < 130)
         & (r >= g) & (r > b + 30) & (g > b + 20))
    if c is not None and c.cap_dialogue_on:
        m = m | _near(img, c.cap_dialogue_bgr, c.cap_dialogue_tol)
    # A bright green fishing-progress bar can otherwise satisfy the broad
    # yellow relation after video compression. A true warm-yellow header is
    # never greener than it is red, including a user-calibrated sample.
    return m & (r >= g)


def update30_dialogue_present(img: np.ndarray, c: Colors | None = None) -> bool:
    """Whether the new bottom catch/dialogue card is visibly covering the UI.

    Its broad yellow name/header strip is a stable witness. Restrict the scan
    to the lower half and require a long horizontal run, which excludes the
    small yellow HUD buttons and the CRAFT action button.
    """
    h, w = img.shape[:2]
    mask = dialogue_header_mask(img, c)
    y0, y1 = int(h * 0.52), int(h * 0.92)
    min_width = max(20, int(w * 0.18))
    # A valid card header is a band, not one coloured scanline. This excludes
    # the fishing progress bar and horizontal item/HUD highlights, both of
    # which previously made ``wait_popup_clear`` burn its full timeout before
    # selling or buying bait.
    min_header_rows = max(8, int(h * 0.008))
    consecutive = 0
    for y in range(y0, min(y1, h)):
        span = _row_span(mask[y], max_gap=max(4, w // 240), min_fill=0.45)
        # The player health/energy HUD has a similarly warm lower-left bar.
        # A catch card's title is centred; accepting only the central 50% of
        # the game keeps the intentionally broad glow mask from seeing the HUD.
        centered = (span is not None and span[0] >= int(w * 0.25)
                    and span[1] <= int(w * 0.75))
        if centered and span[1] - span[0] + 1 >= min_width:
            consecutive += 1
            if consecutive >= min_header_rows:
                return True
        else:
            consecutive = 0
    return False


def legacy_catch_card_present(img: np.ndarray) -> bool:
    """Look for the two left-aligned catch-detail lines in the calibrated ROI.

    This is a structural detector, not OCR. Blue water alone is insufficient:
    two similarly sized white text lines must sit over blue panel backing.
    Keep both Species and Weight inside the ROI, with a small margin.
    """
    h, w = img.shape[:2]
    if h < 30 or w < 60:
        return False
    from .legacy_menu import find_legacy_menu
    if find_legacy_menu(img) is not None:
        return False
    scale = min(1., 960 / w, 480 / h)
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = img.shape[:2]
    b, g, r = _split(img)
    panel = (b > r + 25) & (b < 210) & (g < 160) & (r < 140)
    white = cv2.inRange(img, (215, 215, 215), (255, 255, 255))
    # Join letters and short word gaps without joining the two lines.
    join = max(9, min(31, h // 12)) | 1
    words = cv2.morphologyEx(white, cv2.MORPH_CLOSE, np.ones((3, join), np.uint8))
    contours, _ = cv2.findContours(words, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    lines = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if not (0 < x and 0 < y and x + width < w and y + height < h
                and 8 <= height <= h * .4 and 4 * height <= width <= 24 * height):
            continue
        pad = max(2, height // 4)
        backing = panel[max(0, y-pad):min(h, y+height+pad),
                        max(0, x-pad):min(w, x+width+pad)]
        if float(backing.mean()) >= .45:
            lines.append((x, y, width, height))
    lines.sort(key=lambda row: row[1])
    for i, (x, y, width, height) in enumerate(lines):
        for bx, by, bw, bh in lines[i+1:]:
            if (abs(x - bx) <= max(3, .35 * min(height, bh))
                    and .75 <= height / bh <= 1.33
                    and 1.25 <= (by - y) / max(height, bh) <= 2.3):
                return True
    return False


def dialogue_overlay_frac(img: np.ndarray) -> float:
    """How much of `img` is a dialogue panel (0..1).

    Every popup the game puts over the middle of the screen — the
    Species/Weight catch card, the NPC dialogue, the "new recipe" note — is the
    same dark, blue-dominant, very flat panel. Measured over the centre band:
    ~0.57-0.65 while one is up, <0.01 with a clear view of the water.
    """
    b, g, r = _split(img)
    panel = (b > r + 25) & (b < 170) & (g < 120) & (r < 90)
    return float(panel.mean())


def learn_button_present(img: np.ndarray, navy_min: float = 0.45,
                         white_min: float = 0.01) -> bool:
    """True if the recipe note's `Learn` button is in `img`.

    `img` is a grab of the button's ROI. This popup is the one that never times
    out — it sits there until Learn is clicked — so it has to be recognised
    rather than waited out. The button is a navy panel carrying white text;
    requiring both keeps plain scenery from matching.
    """
    b, g, r = _split(img)
    navy = (b > 70) & (b < 160) & (g > 30) & (g < 100) & (r < 70) & (b > r + 45)
    if float(navy.mean()) < navy_min:
        return False
    white = (b > 200) & (g > 200) & (r > 200)
    return float(white.mean()) >= white_min


def charge_meter_score(img: np.ndarray) -> int:
    """Green pixels in the busiest column of `img` — the cast-meter signal.

    While you hold to cast, a thin bright-green bar (~(16,249,31)) fills next to
    the character and stays lit for the whole hold. It is a solid ~13x240 px bar
    (at 4K), so the column it occupies carries ~240 green pixels while nothing
    else in the play area exceeds a handful. Measured: 0 when not charging,
    240-250 while charging. `img` should be a central crop that excludes the
    left/right HUD, whose health/energy bars are also green.
    """
    b, g, r = _split(img)
    m = (g > 150) & (g > b + 80) & (g > r + 80)
    if not m.any():
        return 0
    return int(m.sum(axis=0).max())
