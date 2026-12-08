"""Issue #53: measure the rail, including its dim unfilled progress section."""
from types import SimpleNamespace
import unittest
from unittest import mock

import cv2
import numpy as np

from bloxfish.capture import Rect
from bloxfish.config import Config
from bloxfish.engine import FishingEngine
from bloxfish.vision import find_bar, find_bar_by_strip, progress_bar_present, read_bar, read_progress


def reel_image(scale=1., grey=False, dim=True, fill=.62, gap=0):
    """A separate playfield and rounded two-tone rail over colored scenery."""
    image = np.full((230, 1100, 3), (135, 90, 55), dtype=np.uint8)
    image[65:156, 95:1005] = (8, 7, 9)
    image[70:130, 100:1000] = (34, 34, 34)
    image[73:127, 390:640] = (89, 89, 89) if grey else (16, 150, 21)
    image[73:127, 480:550] = (133, 153, 16)
    image[140:152, 100:1000] = (12, 18, 13) if dim else (19, 61, 25)
    image[140:152, 100:100+round(900*fill)] = (85, 240, 100)
    if gap:
        # A stale F8 rectangle intersects the progress strip at the old edge.
        image[65:156, 680:680+gap] = (238, 211, 34)
    if scale != 1.:
        image = cv2.resize(image, None, fx=scale, fy=scale,
                           interpolation=cv2.INTER_NEAREST)
    return image


class ReelGeometryTests(unittest.TestCase):
    def assert_full_width(self, image, scale=1., finder=find_bar, origin=(0, 0)):
        cfg = Config()
        if finder is find_bar:
            geo = finder(image, origin, cfg.colors, cfg.detection, image.shape[1])
        else:
            geo = finder(image, origin, cfg.colors, cfg.detection,
                         round(image.shape[1]*.18), round(image.shape[1]*.99))
        self.assertIsNotNone(geo)
        self.assertAlmostEqual(geo.x0-origin[0], 100*scale, delta=2*scale)
        self.assertAlmostEqual(geo.x1-origin[0], 1000*scale, delta=2*scale)
        self.assertIsNotNone(geo.prog)
        self.assertGreater(geo.prog.height, 2)
        return geo

    def test_dim_unfilled_rail_is_full_width_at_multiple_scales(self):
        for scale in (.75, 1., 2., 3.):
            for grey in (False, True):
                with self.subTest(scale=scale, grey=grey):
                    self.assert_full_width(reel_image(scale, grey=grey), scale)

    def test_filled_fraction_does_not_change_track_width(self):
        for fill in (.35, .5, .62, .9):
            with self.subTest(fill=fill):
                self.assert_full_width(reel_image(fill=fill))

    def test_small_debug_break_does_not_split_progress_at_high_dpi(self):
        self.assert_full_width(reel_image(scale=2., gap=6), 2.)

    def test_nearby_green_scenery_does_not_move_the_left_edge(self):
        image = reel_image(scale=2.)
        image[280:304, 174:180] = (85, 240, 100)
        self.assert_full_width(image, 2.)

    def test_progress_first_finder_also_measures_dim_full_rail(self):
        for grey in (False, True):
            with self.subTest(grey=grey):
                self.assert_full_width(reel_image(grey=grey), finder=find_bar_by_strip)

    def test_progress_stays_a_fraction_of_the_full_rail(self):
        image = reel_image(fill=.62)
        geo = self.assert_full_width(image)
        progress = read_progress(image[geo.prog.top:geo.prog.bottom,
                                       geo.prog.left:geo.prog.right])
        self.assertAlmostEqual(progress, .62, delta=.01)

    def test_known_dim_progress_strip_stays_live_below_half_fill(self):
        geo = self.assert_full_width(reel_image())
        for fill in (.2, .35, .5):
            with self.subTest(fill=fill):
                image = reel_image(fill=fill)
                crop = image[geo.prog.top:geo.prog.bottom,geo.prog.left:geo.prog.right]
                self.assertTrue(progress_bar_present(crop))

    def test_weak_green_alone_or_an_isolated_speck_cannot_keep_bar_alive(self):
        dim = np.full((12, 900, 3), (12,18,13), dtype=np.uint8)
        self.assertFalse(progress_bar_present(dim))
        dim[:, 15:25] = (85,240,100)
        self.assertFalse(progress_bar_present(dim))

    def test_offsets_and_crop_margins_do_not_change_width(self):
        image = reel_image()[40:180, 70:1030]
        cfg = Config()
        geo = find_bar(image, (-1830, 340), cfg.colors, cfg.detection, 1100)
        self.assertIsNotNone(geo)
        self.assertAlmostEqual(geo.x0, -1800, delta=2)
        self.assertAlmostEqual(geo.x1, -900, delta=2)

    def test_separated_green_scenery_does_not_bridge_into_a_rail(self):
        image = reel_image()
        image[135:160, 650:750] = (135, 90, 55)
        image[65:135, 650:750] = (135, 90, 55)
        cfg = Config()
        geo = find_bar(image, (0, 0), cfg.colors, cfg.detection, 1100)
        if geo is not None:
            self.assertLess(geo.width, 650)

    def test_a_wide_cyan_object_cannot_bridge_separate_progress_segments(self):
        image = reel_image()
        image[140:152, 680:780] = (238, 211, 34)
        cfg = Config()
        geo = find_bar(image, (0, 0), cfg.colors, cfg.detection, 1100)
        if geo is not None:
            self.assertLess(geo.width, 650)

    def test_dim_green_without_a_playfield_cannot_authorize_a_bar(self):
        cfg = Config()
        for only_dim in (False, True):
            image = reel_image()
            image[60:135] = (135, 90, 55)
            if only_dim:
                image[140:152, 100:1000] = (12, 18, 13)
            self.assertIsNone(find_bar(image, (0, 0), cfg.colors, cfg.detection, 1100))

    def test_widest_lock_is_full_even_if_every_early_frame_is_dim(self):
        cfg = Config()
        images = [reel_image(fill=fill) for fill in (.5, .52, .54, .56, .58)]
        geometries = [find_bar(image, (0, 0), cfg.colors, cfg.detection, 1100)
                      for image in images]
        engine = SimpleNamespace(cfg=cfg, _alive=lambda: True,
                                 _look_for_bar=mock.Mock(side_effect=geometries[1:]))
        locked = FishingEngine._acquire_widest(engine, geometries[0])
        self.assertAlmostEqual(locked.width, 900, delta=2)

    def test_bait_label_can_leave_either_half_of_a_live_strip_visible(self):
        cfg = Config()
        for left in (500, 570):
            with self.subTest(left=left):
                frame = reel_image(grey=True, dim=False)
                frame[140:152, left:left+30] = (235, 235, 235)
                geo = find_bar(frame, (0, 0), cfg.colors, cfg.detection, 1100)
                self.assertIsNotNone(geo)  # still a live fight for the cast guard
                self.assertTrue(geo.partial_width)
                self.assertLess(geo.width, 600)
                guard = find_bar_by_strip(frame, (0, 0), cfg.colors, cfg.detection, 198, 1089)
                self.assertIsNotNone(guard)
                self.assertTrue(guard.partial_width)

    def test_red_low_progress_fill_can_still_acquire_a_live_reel(self):
        cfg = Config()
        frame = reel_image(grey=True, dim=False)
        frame[140:152, 100:250] = (40, 55, 200)
        geo = find_bar(frame, (0, 0), cfg.colors, cfg.detection, 1100)
        self.assertIsNotNone(geo)
        self.assertFalse(geo.partial_width)

    def test_optional_divider_is_not_required_to_track_an_intact_reel(self):
        frame = reel_image()
        frame[130:140] = (68, 54, 50)
        geo = self.assert_full_width(frame)
        self.assertIsNone(geo.divider_row)
        self.assertFalse(geo.partial_width)
        self.assertFalse(geo.divider_missing(frame[geo.full.top:geo.full.bottom,
                                                   geo.full.left:geo.full.right]))

    def test_grey_floor_above_thin_outline_stays_out_of_the_alarm_zone(self):
        cfg = Config()
        for scale in (1., 2.):
            with self.subTest(scale=scale):
                frame = reel_image(grey=True)
                frame[:69] = (89, 89, 89)
                frame[69, 95:1005] = (8, 7, 9)
                frame = cv2.resize(frame, None, fx=scale, fy=scale,
                                   interpolation=cv2.INTER_NEAREST)
                geo = find_bar(frame, (0, 0), cfg.colors, cfg.detection, frame.shape[1])
                self.assertIsNotNone(geo)
                self.assertFalse(geo.partial_width)
                self.assertGreaterEqual(geo.y0, 70*scale)
                self.assertAlmostEqual(geo.zone_w, 250*scale, delta=4*scale)

    def _play_reel(self, cfg, scene, origin=(0, 0)):
        """Drive the production reel loop with frames from a synthetic desktop."""
        from bloxfish import engine as engine_mod

        cfg.timing.control_hz = 0
        engine = object.__new__(FishingEngine)
        engine.cfg = cfg
        engine.window = engine.bar_search = Rect(*origin, 1100, 230)
        engine.zone_track = None
        engine.stats = engine_mod.Stats()
        engine.mouse = mock.Mock()
        engine.controller = mock.Mock()
        engine.controller.accel = 2.
        engine.controller.step.return_value = SimpleNamespace(error=0., hold=True)
        engine.log = mock.Mock()
        engine.running = engine._stop = False
        engine._fish_tpl = None
        engine._dump_diag = mock.Mock()
        now = 0.
        grabs = []

        def sleep(dt):
            nonlocal now
            now += dt

        def grab(rect):
            sleep(.02)
            grabs.append((now, rect))
            frame = scene(now, rect, engine)
            x, y = rect.left - origin[0], rect.top - origin[1]
            return frame[y:y + rect.height, x:x + rect.width]

        engine.screen = SimpleNamespace(grab=grab)
        with mock.patch.object(engine_mod, 'time', SimpleNamespace(
                perf_counter=lambda: now, sleep=sleep)), \
             mock.patch.object(engine_mod.shop_mod, 'flick_rod') as flick:
            finished = engine._reel()
        engine.mouse.release.assert_called_once()
        return SimpleNamespace(engine=engine, grabs=grabs, finished=finished,
                               elapsed=now, flick=flick)

    def test_reel_waits_for_whole_strip_and_ignores_floor_afterwards(self):
        cfg = Config()
        cfg.detection.bar_lock_frames = 1
        cfg.chest.enabled = False
        live = reel_image(grey=True, dim=False, fill=.99)
        blocked = live.copy()
        blocked[140:152, 570:600] = (235, 235, 235)
        hidden_divider = live.copy()
        hidden_divider[130:140] = (48, 48, 48)
        hidden_progress = live.copy()
        hidden_progress[140:152] = (48, 48, 48)
        floor = np.full_like(live, (34, 34, 34))
        floor[:, 350:650] = (89, 89, 89)
        floor[:, 450:510] = (133, 153, 16)

        def scene(now, _rect, _engine):
            if now < .4:
                return blocked
            if now < .6:
                return live
            if now < .7:
                return hidden_divider
            if now < .8:
                return hidden_progress
            return floor
        # The dock satisfies the old read even with the track coverage check.
        geo = find_bar(live, (0, 0), cfg.colors, cfg.detection, 1100)
        strip = floor[geo.y0:geo.y1, geo.x0:geo.x1]
        floor_state = read_bar(strip, geo, cfg.colors, geo.zone_w,
                               track_min_frac=cfg.detection.bar_track_min_frac)
        self.assertIsNotNone(floor_state)
        self.assertIsNotNone(floor_state.fish_c)
        run = self._play_reel(cfg, scene)
        self.assertTrue(run.finished)
        steering_times = [call.args[0] for call in run.engine.controller.step.call_args_list]
        self.assertTrue(steering_times)
        self.assertGreaterEqual(min(steering_times), .4)
        self.assertTrue(any(.6 <= t < .7 for t in steering_times))
        self.assertTrue(any(.7 <= t < .8 for t in steering_times))
        self.assertLess(max(steering_times), .8)
        self.assertLess(run.elapsed, 4.)
        run.flick.assert_not_called()
        self.assertFalse(any(rect.width == 1100 and rect.height < 230 for _, rect in run.grabs))

    def test_short_lock_recovers_from_either_side_and_keeps_the_original_deadline(self):
        cfg = Config()
        cfg.timing.max_reel_seconds = 1.5
        cfg.chest.enabled = False
        full = reel_image(grey=True, dim=False, fill=.97)
        for hidden in (slice(None, 555), slice(555, None)):
            with self.subTest(hidden=hidden):
                fragment = full.copy()
                fragment[:, hidden] = (135, 90, 55)
                run = self._play_reel(cfg, lambda t, _r, _e: fragment if t < .22 else full,
                                      origin=(-1920, 32))
                self.assertFalse(run.finished)  # still a live fight at the configured cap
                self.assertLess(run.elapsed, 1.7)
                probes = [t for t, r in run.grabs if r.width == 1100 and r.height < 230]
                self.assertEqual(len(probes), 2)
                self.assertGreater(probes[1] - probes[0], .3)
                self.assertTrue(any(430 < r.width < 480 for t, r in run.grabs if t < probes[0]))
                self.assertTrue(any(895 <= r.width <= 905 for t, r in run.grabs if t > probes[1]))
                run.flick.assert_not_called()

    def test_short_lock_can_recover_after_the_opening_if_the_fish_leaves_its_crop(self):
        cfg = Config()
        cfg.timing.max_reel_seconds = 3.
        full = reel_image(grey=True, dim=False, fill=.97)
        short = full.copy()
        short[:, :555] = (135, 90, 55)
        short[73:127, 720:790] = (133, 153, 16)
        run = self._play_reel(cfg, lambda t, _r, _e: short if t < 1.75 else full)
        corrected_at = next(t for t, r in run.grabs if 895 <= r.width <= 905)
        self.assertGreater(corrected_at, 1.75)
        self.assertLess(corrected_at, 2.8)

    def test_unconfirmed_or_misaligned_wider_readings_cannot_change_a_short_lock(self):
        cfg = Config()
        cfg.timing.max_reel_seconds = 1.6
        full = reel_image(grey=True, dim=False, fill=.97)
        short = full.copy()
        short[:, :555] = (135, 90, 55)
        different_ends = full.copy()
        different_ends[:, 920:] = (135, 90, 55)
        alternating = full.copy()
        alternating[:, :220] = (135, 90, 55)
        for case, second in (("different row", np.roll(full, 20, axis=0)),
                             ("neither end aligns", different_ends),
                             ("inconsistent widths", alternating)):
            with self.subTest(case=case):
                probes = []

                def scene(now, rect, _engine):
                    if rect.width == 1100 and rect.height < 230:
                        probes.append(now)
                        return full if len(probes) % 2 else second
                    return short

                run = self._play_reel(cfg, scene)
                self.assertGreaterEqual(len(probes), 2)
                self.assertEqual(run.engine.controller.reset.call_count, 1)

    def test_width_correction_preserves_an_active_chest_in_screen_coordinates(self):
        cfg = Config()
        cfg.timing.max_reel_seconds = 1.9
        cfg.chest.hold = .95
        full = reel_image(grey=True, dim=False, fill=.97)
        full[73:127, 480:550] = (89, 89, 89)
        full[73:127, 720:790] = (133, 153, 16)
        full[73:127, 575:625] = (30, 155, 220)
        short = full.copy()
        short[:, :555] = (135, 90, 55)
        run = self._play_reel(cfg, lambda t, _r, _e: short if t < .22 else full)
        corrected_at = next(t for t, r in run.grabs if 895 <= r.width <= 905)
        # The same chest is near the left end of the short crop but slightly
        # right of center on the full track. It must only be chased once.
        steps = [call.args for call in run.engine.controller.step.call_args_list]
        self.assertTrue(any(target < .13 for t, _, target, *_ in steps if t < corrected_at))
        self.assertTrue(any(abs(target - .555) < .01 for t, _, target, *_ in steps if t >= corrected_at))
        messages = [call.args[0] for call in run.engine.log.call_args_list]
        self.assertEqual(sum('[chest] grabbing' in msg for msg in messages), 1)

    def test_stop_during_a_width_probe_releases_input(self):
        cfg = Config()
        short = reel_image(grey=True, dim=False)
        short[:, :555] = (135, 90, 55)

        def scene(_now, rect, engine):
            if rect.width == 1100 and rect.height < 230:
                engine._stop = True
            return short

        run = self._play_reel(cfg, scene)
        self.assertFalse(run.finished)
        self.assertTrue(run.engine._stop)
        self.assertEqual(run.engine.controller.reset.call_count, 1)
        self.assertLess(run.elapsed, .6)
        run.flick.assert_not_called()


if __name__ == '__main__':
    unittest.main()
