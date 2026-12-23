"""Bite marker checks on synthetic scenery and the bundled calibration image."""
from pathlib import Path
import unittest

import cv2
import numpy as np

from bloxfish.config import Config
from bloxfish.vision import find_bite_marker


PINK = (145, 90, 235)


class BiteMarkerTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config()
        self.roi = np.zeros((296, 563, 3), np.uint8)

    def detect(self):
        return find_bite_marker(self.roi, self.cfg.colors, self.cfg.detection)

    def draw_sparkles(self):
        # A diagonal wing edge like #72. Closing joins 68 scattered pixels
        # into a 33x16 component that previously passed the area and fill gates.
        for x in range(0, 34, 2):
            y = 40 + x * 12 // 32
            self.roi[y:y + 4, 20 + x] = PINK

    def test_scattered_wide_edge_is_not_a_bite(self):
        self.draw_sparkles()
        self.assertIsNone(self.detect())
        self.cfg.detection.bite_fill_min = .12
        self.assertIsNotNone(self.detect())

    def test_unrelated_pixels_in_same_box_do_not_count_toward_fill(self):
        self.draw_sparkles()
        self.roi[52:56, 20:24] = PINK
        self.assertIsNone(self.detect())

    def test_sparse_edge_does_not_hide_smaller_upright_marker(self):
        self.draw_sparkles()
        self.roi[100:132, 205:208] = PINK
        self.roi[100, 200:213] = PINK
        marker = self.detect()
        self.assertIsNotNone(marker)
        self.assertEqual((marker.x, marker.y), (200, 100))

    def test_dense_wide_candidate_still_uses_configured_aspect_limit(self):
        self.roi[40:56, 20:54] = PINK
        self.assertIsNotNone(self.detect())
        self.cfg.detection.bite_aspect_hi = 2
        self.assertIsNone(self.detect())

    def test_real_marker_at_multiple_scales(self):
        path = Path(__file__).resolve().parents[1] / "assets/gui/calib/bite.png"
        image = cv2.imread(str(path))
        self.assertIsNotNone(image)
        for scale in (.75, 1, 1.5, 2):
            with self.subTest(scale=scale):
                sample = cv2.resize(image, None, fx=scale, fy=scale)
                marker = find_bite_marker(sample, self.cfg.colors, self.cfg.detection)
                self.assertIsNotNone(marker)
                self.assertGreater(marker.h, marker.w)
