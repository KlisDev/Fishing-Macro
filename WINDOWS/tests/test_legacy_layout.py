"""Replay menu-only Roblox captures through the production reader and routes."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

import cv2
import numpy as np

from bloxfish import shop
from bloxfish.capture import Rect
from bloxfish.config import Config
from bloxfish.legacy_menu import find_legacy_menu
from test_current_dialogue import make_engine, root_menu
from test_npc_route_recovery import clock_for


WINDOWS = Path(__file__).resolve().parents[1]
ASSETS = WINDOWS / "assets/gui/calib/legacy"
FIXTURES = WINDOWS / "tests/fixtures/legacy"


def capture(name):
    path = (ASSETS if name in ("menu", "shop", "bait") else FIXTURES) / f"{name}.png"
    image = cv2.imread(str(path))
    if image is None:
        raise ValueError(f"Missing test capture {name}")
    return image


def replay(name):
    engine = make_engine(capture(name))
    engine.cfg.select_layout("legacy")
    engine.cfg.shop.menu_left = engine.cfg.shop.menu_top = 0
    engine.cfg.shop.menu_right = engine.cfg.shop.menu_bottom = 1
    return engine


def with_rod_hud(image):
    """Roomy calibration that also includes two complete ability labels."""
    frame = np.full((445, 525, 3), (180, 128, 62), dtype=np.uint8)
    frame[:282, :315] = image
    frame[305:, 305:] = 30
    for label, y in (("Mastery 100", 350), ("Treasure Rod", 415)):
        cv2.putText(frame, label, (332, y), cv2.FONT_HERSHEY_SIMPLEX,
                    .78, (255, 255, 255), 2, cv2.LINE_AA)
    return frame


def wide_replay():
    engine = replay("menu")
    engine.screen.image = with_rod_hud(capture("menu"))
    engine.window = Rect(0, 0, 525, 445)
    return engine


class MenuReplayTests(unittest.TestCase):
    def test_shop_only_area_blocks_interact_or_backward_probe_until_reset(self):
        # Issue #75: the saved region framed only Shop. The actual root had
        # four choices, yet each calibrated read returned zero rows.
        for already_open in (False, True):
            with self.subTest(already_open=already_open):
                closed = np.zeros((1032, 1920, 3), dtype=np.uint8)
                root = closed.copy()
                root[443:795, 1248:1862] = capture("root_wide")
                engine = make_engine(root if already_open else closed)
                engine.cfg.select_layout("legacy")
                cfg = engine.cfg.shop
                cfg.menu_left, cfg.menu_top = .679, .462
                cfg.menu_right, cfg.menu_bottom = .821, .531
                before = engine.cfg.calibration_values()
                engine.stop = mock.Mock()
                engine._alive = lambda: not engine.stop.called
                engine.mouse.click_at.side_effect = lambda *_: setattr(engine.screen, "image", root)
                with clock_for(engine), mock.patch.object(shop, "wait_popup_clear", return_value=True), \
                        mock.patch.object(shop, "set_rod"):
                    self.assertFalse(shop.open_npc_dialogue(engine))
                    self.assertEqual(shop._menu_page_signature(engine), ())
                    self.assertEqual(engine.mouse.click_at.call_count, 0 if already_open else 1)
                    engine.keyboard.tap.assert_not_called()
                    engine.stop.assert_called_once_with()
                    self.assertTrue(any("Reset selected" in c.args[0] for c in engine.log.call_args_list))
                    self.assertEqual(before, engine.cfg.calibration_values())
                    self.assertIsNone(getattr(engine, "_menu_page_witness", None))

                    engine.stop.reset_mock()
                    defaults = Config.layout_defaults("legacy").shop
                    cfg.menu_left, cfg.menu_top = defaults.menu_left, defaults.menu_top
                    cfg.menu_right, cfg.menu_bottom = defaults.menu_right, defaults.menu_bottom
                    engine.mouse.click_at.reset_mock()
                    engine.mouse.click_at.side_effect = lambda *_: setattr(engine.screen, "image", closed)
                    self.assertTrue(shop.open_npc_dialogue(engine))
                    self.assertTrue(shop.leave_dialogue(engine))
                    engine.mouse.click_at.assert_called_once()
                    x, y = engine.mouse.click_at.call_args.args
                    self.assertLess(abs(x - 1437), 8)
                    self.assertLess(abs(y - 689), 8)
                    engine.keyboard.tap.assert_not_called()

    def test_failed_secondary_capture_blocks_blind_legacy_approach(self):
        engine = make_engine(np.zeros((1032, 1920, 3), dtype=np.uint8))
        engine.cfg.select_layout("legacy")
        engine.cfg.shop.menu_bottom = .53
        engine.stop = mock.Mock()
        grab = engine.screen.grab

        def incomplete(rect):
            image = grab(rect)
            return image[:-1] if rect.height == 351 else image

        engine.screen.grab = incomplete
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear", return_value=True):
            self.assertFalse(shop.open_npc_dialogue(engine))
        engine.stop.assert_called_once_with()
        engine.mouse.click_at.assert_not_called()
        engine.keyboard.tap.assert_not_called()

    def test_custom_legacy_area_still_allows_bounded_probes_without_dialogue(self):
        engine = make_engine(np.zeros((1032, 1920, 3), dtype=np.uint8))
        engine.cfg.select_layout("legacy")
        engine.cfg.shop.menu_bottom = .71
        engine.cfg.shop.dialog_timeout = .1
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear", return_value=True), \
                mock.patch.object(shop, "set_rod"):
            self.assertFalse(shop.open_npc_dialogue(engine))
        self.assertEqual(engine.mouse.click_at.call_count, 3)
        self.assertEqual(engine.keyboard.tap.call_count, 2)

    def test_legacy_exit_and_later_sale_with_two_unrelated_hud_rows(self):
        engine = wide_replay()
        closed = with_rod_hud(capture("water"))
        self.assertEqual(len(shop.find_falling_menu_buttons(closed)), 2)
        # One Nevermind, then Interact / Shop / Sell Fish / Confirm.
        pages = iter(("water", "menu", "shop", "confirm", "water"))
        def click(*_):
            engine.screen.image = with_rod_hud(capture(next(pages)))
        engine.mouse.click_at.side_effect = click
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"), \
                mock.patch.object(shop, "set_rod"), mock.patch.object(shop, "set_shift_lock"):
            self.assertTrue(shop.leave_dialogue(engine))
            engine.mouse.click_at.assert_called_once()
            self.assertTrue(shop.sell(engine))
        self.assertEqual(engine.mouse.click_at.call_count, 5)
        engine.keyboard.tap.assert_not_called()

    def test_blank_corner_is_not_a_panel_but_partial_button_still_blocks_exit(self):
        engine = wide_replay()
        with clock_for(engine):
            self.assertTrue(shop.wait_for_menu_page(engine, "root", 1))
            # A dark area extending to the crop boundary forms one corner
            # of the first slot. Two HUD labels sit far below and to the right.
            frame = with_rod_hud(np.full_like(capture("water"), 130))
            frame[27:305, 26:] = 60
            engine.screen.image = frame
            self.assertIsNone(shop._menu_page_signature(engine))
            self.assertTrue(shop._wait_dialogue_closed(engine, .6))
            # A third edge closes the lower side of the blank button.
            frame[85:285] = 130
            self.assertFalse(shop._wait_dialogue_closed(engine, .6))
            # Even without edges, a single remaining label blocks the HUD exception.
            frame[:285] = 130
            cv2.putText(frame, "Shop", (115, 67), cv2.FONT_HERSHEY_SIMPLEX,
                        .9, (255, 255, 255), 2, cv2.LINE_AA)
            self.assertFalse(shop._wait_dialogue_closed(engine, .6))
        engine.mouse.click_at.assert_not_called()
        engine.keyboard.tap.assert_not_called()

    def test_hud_does_not_override_unreadable_buttons_or_missing_geometry(self):
        engine = wide_replay()
        engine.screen.image = with_rod_hud(capture("water"))
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"):
            self.assertFalse(shop.open_npc_dialogue(engine))
            engine.screen.image = with_rod_hud(capture("menu"))
            self.assertTrue(shop.wait_for_menu_page(engine, "root", 1))
            for name in ("menu", "transition"):
                engine.screen.image = with_rod_hud(capture(name))
                self.assertFalse(shop._wait_dialogue_closed(engine, .6))
            # Generic rows inside the learned column still block closure.
            engine.screen.image[:350, :420] = root_menu(rows=2)
            engine.screen.image[350:] = 130
            self.assertEqual(len(shop.find_falling_menu_buttons(engine.screen.image)), 2)
            self.assertFalse(shop._wait_dialogue_closed(engine, .6))
            engine.screen.image = with_rod_hud(capture("water"))
            engine.cfg.shop.menu_right = .98
            self.assertFalse(shop._wait_dialogue_closed(engine, .6))
            engine.cfg.shop.menu_right = 1
            engine.screen.grab = mock.Mock(return_value=capture("water"))
            self.assertFalse(shop._wait_dialogue_closed(engine, .6))
            engine.screen.grab = mock.Mock(side_effect=OSError("capture failed"))
            self.assertFalse(shop._wait_dialogue_closed(engine, .6))
        engine.mouse.click_at.assert_not_called()
        engine.keyboard.tap.assert_not_called()

    def test_transient_generic_rows_before_interact_require_sustained_clear_frames(self):
        engine = wide_replay()
        grab = engine.screen.grab
        times = []
        def observe(rect):
            times.append(engine.clock.now)
            if not engine.mouse.click_at.called and len(times) in (1, 3):
                return with_rod_hud(capture("water"))
            return grab(rect)
        engine.screen.image = np.zeros_like(engine.screen.image)
        engine.screen.grab = observe
        def click(*_):
            self.assertGreaterEqual(times[-1] - times[3], .24)
            engine.screen.image = with_rod_hud(capture("menu"))
        engine.mouse.click_at.side_effect = click
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"), \
                mock.patch.object(shop, "set_rod"), mock.patch.object(shop, "set_shift_lock"):
            self.assertTrue(shop.open_npc_dialogue(engine))
        engine.mouse.click_at.assert_called_once()
        engine.keyboard.tap.assert_not_called()

    def test_unconfirmed_preflight_never_clicks_through_capture_loss_or_cancellation(self):
        for failure in ("lost", "stopped"):
            with self.subTest(failure=failure):
                engine = wide_replay()
                def grab(rect):
                    if engine.clock.now == 0:
                        return with_rod_hud(capture("water"))
                    raise OSError("capture failed")
                engine.screen.grab = grab
                if failure == "stopped":
                    engine._alive = lambda: engine.clock.now < .05
                with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"):
                    self.assertFalse(shop.open_npc_dialogue(engine))
                engine.mouse.click_at.assert_not_called()
                engine.keyboard.tap.assert_not_called()

    def test_slot_occupancy_and_click_points_at_three_scales(self):
        for name, slots in {
                "menu": (0, 1, 2, 3), "root_hover": (0, 1, 2, 3), "root_wide": (0, 1, 2, 3),
                "shop": (0, 1, 3), "bait": (0, 3), "bait_clear": (0, 3), "confirm": (0, 3),
                "closed": (), "water": (), "transition": ()}.items():
            for scale in (.56, 1, 1.5):
                with self.subTest(name=name, scale=scale):
                    image = cv2.resize(capture(name), None, fx=scale, fy=scale,
                                       interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
                    found = find_legacy_menu(image)
                    self.assertEqual(found.slots if found else (), slots)
                    height, width = image.shape[:2]
                    offset = Rect(-1340, 37, width, height)
                    points = shop.menu_rows_for_layout(image, offset, "legacy")
                    for slot, (x, y) in zip(slots, points, strict=True):
                        cx, cy = (189, 68) if name == "root_wide" else (158, 55)
                        self.assertLess(abs(x - (offset.left + scale*cx)), max(4, scale*8))
                        self.assertLess(abs(y - (offset.top + scale*(cy + 59*slot))), max(4, scale*8))

    def test_tight_legacy_menu_reaches_buy_bait_without_clicking_sell(self):
        # #73: all four button outlines fit, but taking 16px off each end
        # splits "Sell Fish" into two words while the root still reads fine.
        engine = replay("menu")
        engine.cfg.shop.menu_top = 16 / 282
        engine.cfg.shop.menu_bottom = 266 / 282
        clicks = []
        pages = iter(("shop", "bait"))

        def click(x, y):
            clicks.append((x, y))
            engine.screen.image = capture(next(pages))

        engine.mouse.click_at.side_effect = click
        with clock_for(engine):
            for source, action, destination in (("root", "shop", "shop"),
                                                ("shop", "buy_bait", "bait")):
                self.assertTrue(shop._click_menu_action_until(
                    engine, source, action, done=lambda: False, tries=2,
                    wait=1, next_page=destination))
        self.assertEqual(len(clicks), 2)
        for x, y in clicks:
            self.assertLess(abs(x - 158), 8)
            self.assertLess(abs(y - 55), 8)
        engine.keyboard.tap.assert_not_called()

    def test_legacy_split_words_across_scales(self):
        for name, slots in (("menu", (0, 1, 2, 3)), ("shop", (0, 1, 3)),
                            ("bait_clear", (0, 3))):
            for scale in (.58, .69, 1.85, 1.91, 2):
                with self.subTest(name=name, scale=scale):
                    image = cv2.resize(capture(name), None, fx=scale, fy=scale,
                                       interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
                    found = find_legacy_menu(image)
                    self.assertEqual(found.slots if found else (), slots)

    def test_unrelated_words_cannot_prove_a_legacy_shop_page(self):
        engine = replay("shop")
        # Move the words apart, retaining both labels and the actual panel.
        frame = engine.screen.image
        original = frame.copy()
        frame[93:134, 68:250] = original[93:134, 40:41]
        frame[93:134, 69:139] = original[93:134, 78:148]
        frame[93:134, 170:247] = original[93:134, 161:238]
        with clock_for(engine):
            self.assertIsNone(shop._menu_page_signature(engine))
            self.assertFalse(shop.wait_for_menu_page(engine, "shop", .5))
            self.assertFalse(shop.click_menu_action(engine, "shop", "buy_bait"))
        engine.mouse.click_at.assert_not_called()

    def test_confirmed_legacy_in_new_mode_stops_before_any_input(self):
        engine = make_engine(capture("menu"))
        engine.stop = mock.Mock()
        engine._alive = lambda: not engine.stop.called
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"):
            self.assertFalse(shop.open_npc_dialogue(engine))
        engine.stop.assert_called_once()
        engine.mouse.click_at.assert_not_called()
        engine.keyboard.tap.assert_not_called()

    def test_unverified_four_rows_do_not_stop_legacy_during_shop_transition(self):
        engine = make_engine(root_menu())
        engine.cfg.select_layout("legacy")
        engine.cfg.shop.menu_left = engine.cfg.shop.menu_top = 0
        engine.cfg.shop.menu_right = engine.cfg.shop.menu_bottom = 1
        engine.stop = mock.Mock()
        engine._alive = lambda: not engine.stop.called
        # The generic detector sees four text rows, but cannot identify a
        # layout. This frame can't authorize an action or an approach.
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"):
            self.assertIsNone(shop._menu_page_signature(engine))
            self.assertFalse(shop.open_npc_dialogue(engine))
        engine.stop.assert_not_called()
        engine.mouse.click_at.assert_not_called()
        engine.keyboard.tap.assert_not_called()

        grab = engine.screen.grab
        show_shop_at = engine.clock.now + .25

        def grab_transition(rect):
            if engine.clock.now >= show_shop_at:
                engine.screen.image = np.zeros_like(engine.screen.image)
                engine.screen.image[:282, :315] = capture("shop")
            return grab(rect)

        engine.screen.grab = grab_transition
        with clock_for(engine):
            self.assertTrue(shop.wait_for_menu_page(engine, "shop", 1.2))
            self.assertTrue(shop.click_menu_action(engine, "shop", "buy_bait"))
        x, y = engine.mouse.click_at.call_args.args
        self.assertLess(abs(x - 158), 8)
        self.assertLess(abs(y - 55), 8)
        engine.mouse.click_at.assert_called_once()
        engine.stop.assert_not_called()
        engine.keyboard.tap.assert_not_called()

    def test_covered_text_cannot_authorize_a_shorter_page_or_a_walk(self):
        engine = replay("menu")
        # Cover Job Stats with samples from inside its panel, preserving all
        # four real button outlines as they would look with obscured text.
        engine.screen.image[154:192, 59:258] = engine.screen.image[154:192, 34:35]
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"):
            self.assertIsNone(shop._menu_page_signature(engine))
            self.assertFalse(shop.open_npc_dialogue(engine))
        engine.mouse.click_at.assert_not_called()
        engine.keyboard.tap.assert_not_called()

    def test_single_batch_stops_at_unreadable_shop_or_incomplete_bait_capture(self):
        for target, reason, clicks in (("shop", "Legacy choices are unreadable", 1),
                                       ("bait", "Incomplete Legacy menu capture", 2)):
            with self.subTest(page=target):
                engine = replay("menu")
                engine.cfg.shop.menu_page_settle = .65
                engine.stop = mock.Mock()
                engine._alive = lambda: not engine.stop.called
                pages = iter(("shop", "bait"))

                def click(x, y):
                    self.assertTrue(35 < y < 75)  # Shop or Buy Bait only
                    page = next(pages)
                    image = capture(page)
                    if page == target:
                        if page == "shop":
                            # Obscure Sell Fish while retaining its button outline.
                            image[95:133, 58:260] = image[95:133, 34:35]
                        else:
                            image = image[:-8]
                    engine.screen.image = image

                engine.mouse.click_at.side_effect = click
                with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"), \
                        mock.patch.object(shop, "craft_up", return_value=False), \
                        mock.patch.object(shop, "set_rod"), mock.patch.object(shop, "set_shift_lock", return_value=True):
                    self.assertFalse(shop.buy(engine, 10))
                self.assertEqual(engine.mouse.click_at.call_count, clicks)
                engine.keyboard.tap.assert_not_called()
                engine.stop.assert_called_once_with()
                self.assertTrue(any(f"{target} page not confirmed" in call.args[0]
                                    and reason in call.args[0] for call in engine.log.call_args_list))

    def test_buy_retries_a_dropped_back_and_charges_once(self):
        engine = replay("menu")
        stage = ["menu"]
        actions = []
        def click(x, y):
            current = stage[0]
            if current == "craft":
                actions.append("craft")
                current = "bait_clear"
            elif current == "menu" and 35 < y < 75:
                actions.append("shop")
                current = "shop"
            elif current == "shop" and 35 < y < 75:
                actions.append("buy")
                current = "bait"
            elif current == "bait" and 35 < y < 75:
                actions.append("basic")
                current = "craft"
            elif current == "bait_clear" and 211 < y < 251:
                actions.append("back")
                if actions.count("back") == 2:
                    current = "menu"
            elif current == "menu" and 211 < y < 251:
                actions.append("exit")
                current = "water"
            else:
                self.fail(f"Unexpected click on {current} at {(x, y)}")
            stage[0] = current
            engine.screen.image = capture("closed" if current == "craft" else current)
        engine.mouse.click_at.side_effect = click
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"), \
                mock.patch.object(shop, "craft_up", side_effect=lambda _: stage[0] == "craft"), \
                mock.patch.object(shop, "set_rod"), mock.patch.object(shop, "set_shift_lock", return_value=True):
            self.assertTrue(shop.buy(engine, 10))
        self.assertEqual(actions, ["shop", "buy", "basic", "craft", "back", "back", "exit"])
        engine.keyboard.tap.assert_not_called()

    def test_sale_targets_the_second_shop_row_and_confirms_once(self):
        engine = replay("menu")
        pages = iter([("shop", 55), ("confirm", 114), ("water", 55)])
        def click(x, y):
            next_page, expected_y = next(pages)
            self.assertLess(abs(158 - x), 8)
            self.assertLess(abs(expected_y - y), 8)
            engine.screen.image = capture(next_page)
        engine.mouse.click_at.side_effect = click
        with clock_for(engine), mock.patch.object(shop, "wait_popup_clear"), \
                mock.patch.object(shop, "set_rod"), mock.patch.object(shop, "set_shift_lock", return_value=True):
            self.assertTrue(shop.sell(engine))
        self.assertEqual(engine.mouse.click_at.call_count, 3)
        engine.keyboard.tap.assert_not_called()

    def test_no_calibrated_fallback_on_missing_legacy_page(self):
        engine = replay("water")
        self.assertFalse(shop.click_menu_action(engine, "confirm", "confirm"))
        shop.click_menu_item(engine, 0)
        engine.mouse.click_at.assert_not_called()


class CalibrationProfileTests(unittest.TestCase):
    def test_flat_file_seeds_legacy_once_and_preserves_shared_preferences(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sober.json"
            path.write_text(json.dumps({"shop": {"center": [.2, .3], "bait_per_purchase": 30},
                                        "detection": {"bite_top": .22, "fish_tpl_on": True},
                                        "colors": {"cap_fish_on": True, "cap_dialogue_on": True}}))
            new_template = path.with_name("fish_template.png")
            new_template.write_bytes(b"original")
            cfg = Config.load(path)
            self.assertFalse(cfg.layout_chosen)
            cfg.select_layout("legacy")
            self.assertEqual(cfg.detection.bite_top, .22)
            self.assertTrue(cfg.colors.cap_fish_on)
            self.assertFalse(cfg.colors.cap_dialogue_on)
            self.assertEqual(cfg.shop.center, Config().shop.center)
            self.assertEqual(cfg.template_bytes(), b"original")
            cfg.save()
            legacy_template = path.with_name("fish_template_legacy.png")
            self.assertEqual(legacy_template.read_bytes(), b"original")
            cfg.detection.bite_top = .38
            cfg.shop.center = (.32, .42)
            cfg.rod_slot = "7"
            cfg.stage_template(b"legacy capture")
            self.assertEqual(legacy_template.read_bytes(), b"original")
            cfg.save()
            cfg = Config.load(path)
            self.assertTrue(cfg.layout_chosen)
            self.assertEqual(cfg.ui_layout, "legacy")
            self.assertEqual(cfg.shop.center, (.32, .42))
            self.assertEqual(cfg.template_bytes(), b"legacy capture")
            self.assertEqual(json.loads(path.read_text())["shop"]["center"], [.2, .3])
            cfg.select_layout("new")
            self.assertEqual(cfg.detection.bite_top, .22)
            self.assertEqual(cfg.shop.center, (.2, .3))
            self.assertEqual(cfg.template_bytes(), b"original")
            self.assertEqual((cfg.rod_slot, cfg.shop.bait_per_purchase), ("7", 30))
            cfg.detection.bite_top = .15
            cfg.select_layout("legacy")
            self.assertEqual(cfg.detection.bite_top, .38)

    def test_failed_save_rolls_back_template_and_keeps_retryable_draft(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "config.json"
            cfg = Config.load(dest)
            cfg.stage_template(b"before")
            cfg.save()
            original = dest.read_bytes()
            cfg.stage_template(b"after")
            real_replace = Path.replace
            def unavailable(source, target):
                if target == dest:
                    raise PermissionError("config locked")
                return real_replace(source, target)
            with mock.patch.object(Path, "replace", unavailable), self.assertRaises(PermissionError):
                cfg.save()
            self.assertEqual(dest.read_bytes(), original)
            self.assertEqual(cfg.template_path().read_bytes(), b"before")
            self.assertEqual(cfg.template_bytes(), b"after")
            cfg.save()
            self.assertEqual(cfg.template_path().read_bytes(), b"after")

    def test_saved_layout_data_cannot_override_run_settings(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "prefs.json"
            path.write_text(json.dumps({"ui_layout": "legacy", "rod_slot": "4",
                                        "calibrations": {"legacy": {"rod_slot": "9",
                                          "shop": {"npc": "none", "menu_left": .55}}}}))
            cfg = Config.load(path)
            self.assertEqual((cfg.rod_slot, cfg.shop.npc, cfg.shop.menu_left), ("4", "fisherman", .55))


@unittest.skipUnless(os.environ.get("BLOXFISH_TEST_GUI") == "1", "opt-in real Tk UI test")
class LayoutEditorTests(unittest.TestCase):
    def test_choose_check_resize_and_switch_with_unsaved_edits(self):
        from PIL import Image
        import easy_run
        from easy_run import App, Calibrator, LEGACY_NPC_REFERENCES
        # Other UI suites destroy their Tcl interpreter. Its cached PhotoImage
        # handles cannot be reused by the fresh interpreter in this test.
        easy_run._IMAGE_CACHE.clear()
        easy_run._CALIB_IMAGE_CACHE.clear()
        easy_run._BLANK_IMG = None
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(Config, "load", return_value=Config.load(Path(td) / "gui.json")), \
                mock.patch.object(Calibrator, "shoot"), mock.patch.object(App, "_play_startup"):
            app = App()
            try:
                app.update()
                app._calibrate()
                app.update()
                time.sleep(.25)
                app.update()
                self.assertTrue(app._layout_dialog.winfo_ismapped())
                app._select_layout("legacy")
                editor = app._calib
                self.assertNotIn("menu_item3", editor.buttons)
                for key, reference in LEGACY_NPC_REFERENCES.items():
                    if key == "craft":
                        editor.select_color(key)
                    else:
                        editor.select(key)
                    self.assertEqual(editor._reference_key, f"legacy/{reference}")
                    editor._inspect_reference()
                    self.assertIsNotNone(editor._inspector)
                    editor._close_inspector()
                for key in ("bar_search", "bite", "meter"):
                    editor.select(key)
                    self.assertFalse(editor._reference_key.startswith("legacy/"))
                editor.select("learn")
                self.assertIn("first dialogue row", editor.d_do.cget("text"))
                self.assertIn("capture shows Shop", editor.d_img_note.cget("text"))
                editor.select("popup")
                self.assertIn("Species and Weight", editor.d_do.cget("text"))
                self.assertNotIn("Update 30", editor.guide_extra.cget("text"))
                self.assertNotIn("dialogue", editor.color_buttons)
                self.assertNotIn("dialogue", editor._color_keys)
                editor.select_color("dialogue")
                self.assertEqual(editor.sel, "popup")
                frame = capture("menu")
                editor._shot = Image.fromarray(frame[:, :, ::-1])
                editor.found = True
                editor.win = Rect(-1000, 42, *editor._shot.size)
                editor.cfg.shop.menu_left = editor.cfg.shop.menu_top = 0
                editor.cfg.shop.menu_right = editor.cfg.shop.menu_bottom = 1
                for width, height in ((900, 520), (1440, 900)):
                    editor.geometry(f"{width}x{height}")
                    app.update()
                    editor._fit()
                    editor.select("menu")
                    before = editor.cfg.calibration_values()
                    editor.check_menu_btn.invoke()
                    self.assertEqual(len(editor.canvas.find_withtag("menu_check")), 4)
                    self.assertEqual(before, editor.cfg.calibration_values())
                    self.assertEqual(editor._reference_key, "legacy/menu")
                for answer in (None, False):
                    app._choose_layout()
                    with mock.patch("easy_run.messagebox.askyesnocancel", return_value=answer):
                        app._select_layout("new")
                    self.assertEqual(app.cfg.ui_layout, "legacy" if answer is None else "new")
                app._choose_layout()
                app._select_layout("legacy")
                self.assertEqual(app._calib.cfg.shop.menu_left, .65)
                app._calib.cfg.shop.menu_left = .61
                app._choose_layout()
                with mock.patch("easy_run.messagebox.askyesnocancel", return_value=True):
                    app._select_layout("new")
                app._choose_layout()
                app._select_layout("legacy")
                self.assertEqual(app._calib.cfg.shop.menu_left, .61)
            finally:
                app.destroy()
