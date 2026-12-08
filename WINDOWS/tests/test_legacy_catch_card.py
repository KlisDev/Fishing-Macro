"""Replay a privacy-cropped real Legacy catch card, without game input."""
from pathlib import Path
import unittest
from unittest import mock

import cv2
import numpy as np

from bloxfish import shop, vision
from bloxfish.capture import Rect
from test_current_dialogue import make_engine
from test_npc_route_recovery import clock_for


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
        # A saved dock color from a previous version cannot qualify the text.
        white = cv2.inRange(frame, (215,) * 3, (255,) * 3)
        original = frame.copy()
        frame[white == 0] = (88, 88, 88)
        engine.cfg.colors.cap_dialogue_on = True
        engine.cfg.colors.cap_dialogue_bgr = (88, 88, 88)
        self.assertFalse(shop.popup_up(engine))
        frame[:] = original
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


class LegacyRestockPopupTests(unittest.TestCase):
    def card_engine(self):
        card = read(ASSETS / "popup.png")
        h, w = card.shape[:2]
        frame = np.zeros((2*h, 2*w, 3), np.uint8)
        frame[h//2:h//2+h, w//2:w//2+w] = card
        engine = make_engine(frame)
        engine.cfg.select_layout("legacy")
        d = engine.cfg.dialog
        d.left = d.top = .20
        d.right = d.bottom = .80
        d.clear_timeout = .48
        engine.cfg.shop.menu_left = d.learn_left = .82
        engine.cfg.shop.menu_right = d.learn_right = 1.
        engine._shift_lock = engine._shift_lock_verified = True
        engine._look_for_bar = mock.Mock(return_value=None)
        engine.mouse.position = mock.Mock(return_value=(w, h))
        engine.mouse.click = mock.Mock()
        return engine

    def test_clear_card_after_one_or_two_confirmed_dismissals(self):
        for needed in (1, 2):
            with self.subTest(needed=needed):
                e = self.card_engine()
                times = []
                def click():
                    times.append(e.clock.now)
                    if len(times) == needed:
                        e.screen.image[:] = 0
                e.mouse.click.side_effect = click
                with clock_for(e):
                    self.assertTrue(shop.wait_popup_clear(e))
                self.assertEqual(len(times), needed)
                self.assertGreaterEqual(times[0], e.cfg.dialog.clear_timeout)
                self.assertGreaterEqual(e.clock.now - times[-1], e.cfg.dialog.after_clear)
                e.keyboard.tap.assert_not_called()
                e.mouse.move_to.assert_not_called()

    def test_stuck_card_stops_restock_without_npc_input(self):
        e = self.card_engine()
        e.stop = mock.Mock(side_effect=lambda: setattr(e, "_alive", lambda: False))
        with clock_for(e):
            self.assertFalse(shop.buy(e, 10))
        self.assertEqual(e.mouse.click.call_count, 2)
        e.stop.assert_called_once()
        e.mouse.click_at.assert_not_called()
        e.keyboard.tap.assert_not_called()
        self.assertFalse(any("interaction range" in str(line) for line in e.log.call_args_list))

    def test_clear_screen_and_normally_fading_card_need_no_click(self):
        for fade_at in (0, .12):
            with self.subTest(fade_at=fade_at):
                e = self.card_engine()
                grab = e.screen.grab
                def fading(rect):
                    if e.clock.now >= fade_at:
                        e.screen.image[:] = 0
                    return grab(rect)
                e.screen.grab = fading
                with clock_for(e):
                    self.assertTrue(shop.wait_popup_clear(e))
                e.mouse.click.assert_not_called()

    def test_no_second_click_if_stopped_or_the_menu_changes(self):
        for change in ("stop", "menu", "uncertain", "learn", "craft", "reel", "capture"):
            with self.subTest(change=change):
                e = self.card_engine()
                def clicked():
                    return e.mouse.click.called
                e._alive = lambda: not (change == "stop" and clicked())
                e._look_for_bar.side_effect = lambda: True if change == "reel" and clicked() else None
                def menu():
                    if clicked():
                        if change == "capture":
                            raise OSError("capture failed")
                        if change == "menu":
                            return ((100, 100), (100, 150))
                        if change == "uncertain":
                            return None
                    return ()
                with clock_for(e), \
                        mock.patch.object(shop, "_menu_page_signature", side_effect=lambda _: menu()), \
                        mock.patch.object(shop, "learn_up", side_effect=lambda _: change == "learn" and clicked()), \
                        mock.patch.object(shop, "craft_up", side_effect=lambda _: change == "craft" and clicked()):
                    self.assertFalse(shop.wait_popup_clear(e))
                e.mouse.click.assert_called_once()
                e.keyboard.tap.assert_not_called()

    def test_no_dismissal_with_new_layout_or_unverified_cursor(self):
        for case in ("new", "unverified", "free", "unavailable", "outside card"):
            with self.subTest(case=case):
                e = self.card_engine()
                if case == "new":
                    e.cfg.select_layout("new")
                elif case == "unverified":
                    e._shift_lock_verified = False
                elif case == "free":
                    e.mouse.position.return_value = (12, 12)
                elif case == "unavailable":
                    e.mouse.position.side_effect = OSError("cursor unavailable")
                else:
                    e.cfg.dialog.right = .49
                with clock_for(e), mock.patch.object(shop, "popup_up", return_value=True), \
                        mock.patch.object(shop, "learn_up", return_value=False):
                    self.assertFalse(shop.wait_popup_clear(e))
                e.mouse.click.assert_not_called()


if __name__ == "__main__":
    unittest.main()
