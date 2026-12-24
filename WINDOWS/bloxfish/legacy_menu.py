"""Read the Fisherman's fixed four-slot dialogue from a calibrated BGR crop."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class LegacyMenu:
    slots: tuple[int, ...]
    points: tuple[tuple[int, int], ...]


class IncompleteLegacyMenu(ValueError):
    """Button edges are visible, but their choices cannot yet be read."""


def _panel_edges(gray, cx, cy, pitch, *, textless=False):
    """Require panel borders behind the label. White scenery alone is insufficient."""
    h, w = gray.shape
    delta = max(1, round(.04 * pitch))
    margin = max(2, round(.12 * pitch))
    xs = slice(max(0, round(cx - 1.8 * pitch)), min(w, round(cx + 1.8 * pitch)))
    ys = slice(max(0, round(cy - .35 * pitch)), min(h, round(cy + .35 * pitch)))

    def edge(axis, position, span, sign):
        length = gray.shape[axis]
        lo = max(delta, round(position) - margin)
        hi = min(length - delta, round(position) + margin + 1)
        if lo >= hi:
            return False
        plane = gray if axis == 0 else gray.T
        change = sign * (plane[lo-delta:hi-delta, span] - plane[lo+delta:hi+delta, span])
        return change.size > 0 and np.any(np.mean(change > 5, axis=1) >= .52)

    top = edge(0, cy - .49 * pitch, xs, 1)
    bottom = edge(0, cy + .49 * pitch, xs, -1)
    if not (top or bottom):
        return False
    left = edge(1, cx - 2.26 * pitch, ys, 1)
    right = edge(1, cx + 2.26 * pitch, ys, -1)
    # A wave crossing a post can form a single corner. For an otherwise
    # blank slot in an absence check, look for a third side of the rectangle.
    if textless:
        return (top and bottom and (left or right)) or (left and right)
    return left or right


def legacy_column_clear(image, root, rows) -> bool:
    """Can two generic HUD rows be ruled out using this run's settled root?

    All points are crop-relative. Only test absence. A previous location must
    never supply a click target or identify the currently visible page.
    """
    if len(root) != 4 or len(rows) != 2:
        return False
    cx, top = root[0]
    bottom = root[-1][1]
    pitch = (bottom - top) / 3
    # Actual buttons extend 2.26 pitches either side and half a pitch
    # vertically. Both marks must be entirely on one side of a padded stack.
    xs, ys = zip(*rows)
    if not (max(xs) < cx - 2.6 * pitch or min(xs) > cx + 2.6 * pitch
            or max(ys) < top - .8 * pitch or min(ys) > bottom + .8 * pitch):
        return False
    # The generic reader can prefer a pair of HUD labels to a single
    # remaining choice. Veto partial buttons or label ink in any slot.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.int16)
    white = cv2.inRange(image, (185,) * 3, (255,) * 3)
    for x, y in root:
        center = white[max(0, round(y - .48 * pitch)):round(y + .48 * pitch),
                       max(0, round(x - 1.5 * pitch)):round(x + 1.5 * pitch)]
        if (np.count_nonzero(center.any(axis=0)) >= .75 * pitch
                or _panel_edges(gray, x, y, pitch, textless=not center.any())):
            return False
    return True


def find_legacy_menu(image: np.ndarray, *, strict: bool = False) -> LegacyMenu | None:
    """Locate centred labels on real buttons, allowing the middle slots to be empty.

    Every mapped page occupies the first and fourth slots. Their separation
    gives the scale even in a small window. All coordinates are relative to
    the original capture, never to the GUI thumbnail. No OCR or game language
    setting is required.
    """
    h, w = image.shape[:2]
    if h < 30 or w < 45:
        return None
    scale = min(1., 540 / h, 820 / w)
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    # White lettering remains bright over the tinted panel. A lower cutoff
    # can join text to waves; it also recovers anti-aliased text under a pointer.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.int16)
    partial = False
    for cutoff in (230, 185):
        try:
            match = _read_slots(image, gray, scale, cutoff)
        except IncompleteLegacyMenu:
            partial = True
            continue
        if match is not None:
            return match
    if strict and partial:
        raise IncompleteLegacyMenu("Some Legacy choices are unreadable. Include all four button edges.")
    return None


def _read_slots(image, gray, scale, cutoff):
    h, w = gray.shape
    white = cv2.inRange(image, (cutoff,) * 3, (255, 255, 255))
    # The crop spans four slots. The gap between words in "Sell Fish"
    # or "Basic Bait" can measure a third of the slot height.
    # The 540px image height limit bounds this horizontal kernel at 45px.
    join = max(5, round(h / 12)) | 1
    words = cv2.morphologyEx(white, cv2.MORPH_CLOSE, np.ones((3, join), np.uint8))
    contours, _ = cv2.findContours(words, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    labels = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if (x > 0 and y > 0 and x + width < w and y + height < h
                and 7 <= height <= h * .33 and 1.2 * height <= width <= 13 * height):
            labels.append((x + width / 2, y + height / 2, width, height))
    labels.sort(key=lambda item: item[1])
    if len(labels) < 2 or len(labels) > 60:
        return None
    best = None
    partial = False
    for i, top in enumerate(labels[:-1]):
        for bottom in labels[i+1:]:
            pitch = (bottom[1] - top[1]) / 3
            if not (.31 * pitch <= min(top[3], bottom[3])
                    and max(top[3], bottom[3]) <= .83 * pitch
                    and abs(top[0] - bottom[0]) <= max(3., .20 * pitch)):
                continue
            cx = (top[0] + bottom[0]) / 2
            if not (_panel_edges(gray, cx, top[1], pitch)
                    and _panel_edges(gray, cx, bottom[1], pitch)):
                continue
            partial = True
            slots, points = [], []
            for slot in range(4):
                cy = top[1] + slot * pitch
                nearby = [word for word in labels if abs(word[1] - cy) <= .16 * pitch
                          and abs(word[0] - cx) <= 2.1 * pitch]
                if not nearby:
                    # An unreadable label on a visible button is not an empty
                    # slot. Dropping it could turn root into a false Shop page.
                    if _panel_edges(gray, cx, cy, pitch):
                        break
                    continue
                if len(nearby) != 1:
                    break
                x, y, width, height = nearby[0]
                if (abs(x - cx) > max(3., .24 * pitch)
                        or not .31 * pitch <= height <= .83 * pitch
                        or width > 4.45 * pitch
                        or (slot in (1, 2) and not _panel_edges(gray, cx, y, pitch))):
                    break
                slots.append(slot)
                points.append((round(cx / scale), round(y / scale)))
            else:
                if slots in ([0, 3], [0, 1, 3], [0, 1, 2, 3]):
                    match = LegacyMenu(tuple(slots), tuple(points))
                    if best is not None and best != match:
                        raise IncompleteLegacyMenu("Multiple possible Legacy menus.")
                    best = match
    if partial and best is None:
        raise IncompleteLegacyMenu("Incomplete Legacy choices.")
    return best
