"""Replay a privacy-cropped real Legacy catch card, without game input."""
from pathlib import Path
import unittest
from unittest import mock

import cv2
import numpy as np

from bloxfish import shop, vision
from bloxfish.capture import Rect
from bloxfish.config import Colors
from test_current_dialogue import make_engine


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets/gui/calib/legacy"


def read(path):
    image = cv2.imread(str(path))
    if image is None:
        raise AssertionError(f"Missing image: {path}")
    return image


class LegacyCatchCardTests(unittest.TestCase):
    def test_real_card_at_multiple_scales(self):
        card = read(ASSETS / "popup.png")
        for scale in (.5, .75, 1, 1.5, 2):
            with self.subTest(scale=scale):
                image = cv2.resize(card, None, fx=scale, fy=scale)
                self.assertTrue(vision.legacy_catch_card_present(image))

    def test_actual_negative_captures(self):
        paths = [p for p in ASSETS.glob("*.png") if p.stem != "popup"]
        paths += list((ROOT / "tests/fixtures/legacy").glob("*.png"))
        paths += [ROOT / "assets/gui/calib/popup.png"]
        for path in paths:
            for scale in (.56, 1, 1.5):
                with self.subTest(image=path.name, scale=scale):
                    image = cv2.resize(read(path), None, fx=scale, fy=scale)
                    self.assertFalse(vision.legacy_catch_card_present(image))

    def test_no_text_one_line_or_missing_panel_is_not_a_card(self):
        card = read(ASSETS / "popup.png")
        self.assertFalse(vision.legacy_catch_card_present(card[:122]))
        self.assertFalse(vision.legacy_catch_card_present(card[125:]))
        blue = np.full_like(card, (140, 80, 10))
        self.assertFalse(vision.legacy_catch_card_present(blue))
        white = cv2.inRange(card, (215,) * 3, (255,) * 3)
        text_only = np.zeros_like(card)
        text_only[white > 0] = 255
        self.assertFalse(vision.legacy_catch_card_present(text_only))
        self.assertFalse(vision.legacy_catch_card_present(np.empty((0, 0, 3), np.uint8)))

    def test_optional_panel_sample_does_not_replace_text_proof(self):
        card = read(ASSETS / "popup.png")
        colors = Colors()
        colors.cap_dialogue_on = True
        colors.cap_dialogue_bgr = (140, 80, 10)
        self.assertTrue(vision.legacy_catch_card_present(card, colors))
        self.assertFalse(vision.legacy_catch_card_present(np.full_like(card, (140, 80, 10)), colors))

    def test_selected_layout_and_calibrated_area_control_runtime_detection(self):
        card = read(ASSETS / "popup.png")
        h, w = card.shape[:2]
        frame = np.zeros((h + 60, w + 80, 3), np.uint8)
        frame[30:30+h, 40:40+w] = card
        engine = make_engine(frame)
        engine.cfg.select_layout("legacy")
        engine.cfg.dialog.left = 40 / frame.shape[1]
        engine.cfg.dialog.right = (40+w) / frame.shape[1]
        engine.cfg.dialog.top = 30 / frame.shape[0]
        engine.cfg.dialog.bottom = (30+h) / frame.shape[0]
        engine.cfg.shop.menu_left = engine.cfg.shop.menu_top = 0
        engine.cfg.shop.menu_right = engine.cfg.shop.menu_bottom = 1
        for left, top in ((0, 0), (-1920, 32), (300, 120)):
            with self.subTest(origin=(left, top)):
                engine.window = Rect(left, top, frame.shape[1], frame.shape[0])
                def grab(rect):
                    return frame[rect.top-top:rect.bottom-top,
                                 rect.left-left:rect.right-left].copy()
                engine.screen.grab = grab
                self.assertTrue(shop.popup_up(engine))
        engine.cfg.dialog.bottom = (30+122) / frame.shape[0]
        self.assertFalse(shop.popup_up(engine))
        engine.cfg.select_layout("new")
        with mock.patch.object(shop, "legacy_catch_card_present") as legacy:
            self.assertFalse(shop.popup_up(engine))
            legacy.assert_not_called()
        engine.mouse.click_at.assert_not_called()
        engine.keyboard.tap.assert_not_called()

    def test_partial_shop_text_is_rejected_by_separate_full_menu_check(self):
        engine = make_engine(read(ASSETS / "shop.png"))
        engine.cfg.select_layout("legacy")
        engine.cfg.shop.menu_left = engine.cfg.shop.menu_top = 0
        engine.cfg.shop.menu_right = engine.cfg.shop.menu_bottom = 1
        with mock.patch.object(shop, "legacy_catch_card_present", return_value=True):
            self.assertFalse(shop.popup_up(engine))


if __name__ == "__main__":
    unittest.main()
