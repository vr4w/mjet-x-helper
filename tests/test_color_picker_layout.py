import unittest

from color_picker.layout import Rect, place_variants


class LayoutTests(unittest.TestCase):
    def test_positions_are_bounded_and_do_not_overlap(self):
        page = Rect(0, 0, 500, 500)
        original = Rect(200, 200, 240, 240)
        obstacle = Rect(100, 100, 150, 150)
        positions = place_variants(page, original, [obstacle], 40, 50)
        self.assertEqual(len(positions), 12)
        for i, box in enumerate(positions):
            self.assertTrue(0 <= box.x0 < box.x1 <= 500)
            self.assertTrue(0 <= box.y0 < box.y1 <= 500)
            self.assertFalse(box.overlaps(original))
            self.assertFalse(box.overlaps(obstacle))
            self.assertTrue(all(not box.overlaps(other) for other in positions[:i]))

    def test_insufficient_space_raises(self):
        with self.assertRaisesRegex(ValueError, 'Nicht genug'):
            place_variants(Rect(0, 0, 20, 20), Rect(0, 0, 10, 10), [], 15, 15)

    def test_prefers_proximity(self):
        positions = place_variants(Rect(0, 0, 500, 500), Rect(200, 200, 240, 240), [], 40, 50, count=1)
        self.assertLessEqual(min(abs(positions[0].x1 - 200), abs(positions[0].x0 - 240),
                                 abs(positions[0].y1 - 200), abs(positions[0].y0 - 240)), 4)

    def test_prefers_a_free_user_area_when_it_fits(self):
        preferred = Rect(300, 300, 480, 480)
        positions = place_variants(Rect(0, 0, 500, 500), Rect(200, 200, 240, 240), [],
                                   40, 50, count=2, preferred=preferred)
        self.assertTrue(preferred.contains(positions[0]))
        self.assertTrue(preferred.contains(positions[1]))

    def test_start_24_footprints(self):
        page = Rect(0, 0, 500, 500)
        original = Rect(200, 200, 240, 240)
        obstacle = Rect(100, 100, 150, 150)
        positions = place_variants(page, original, [obstacle], 40, 50, count=24)
        self.assertEqual(len(positions), 24)
        for box in positions:
            self.assertEqual(40, box.x1 - box.x0)
            self.assertEqual(50, box.y1 - box.y0)
            self.assertTrue(page.contains(box))
            self.assertFalse(box.overlaps(original))
            self.assertFalse(box.overlaps(obstacle))
        for i, box in enumerate(positions):
            self.assertTrue(all(not box.overlaps(other) for other in positions[:i]))

    def test_followup_12_footprints(self):
        page = Rect(0, 0, 500, 500)
        original = Rect(200, 200, 240, 240)
        obstacle = Rect(100, 100, 150, 150)
        positions = place_variants(page, original, [obstacle], 40, 50, count=12)
        self.assertEqual(len(positions), 12)
        for box in positions:
            self.assertEqual(40, box.x1 - box.x0)
            self.assertEqual(50, box.y1 - box.y0)
            self.assertTrue(page.contains(box))
            self.assertFalse(box.overlaps(original))
            self.assertFalse(box.overlaps(obstacle))
        for i, box in enumerate(positions):
            self.assertTrue(all(not box.overlaps(other) for other in positions[:i]))

    def test_preferred_area_contains_footprints(self):
        page = Rect(0, 0, 500, 500)
        original = Rect(200, 200, 240, 240)
        obstacle = Rect(100, 100, 150, 150)
        preferred = Rect(300, 300, 480, 480)
        positions = place_variants(page, original, [obstacle], 40, 50, count=2, preferred=preferred)
        self.assertEqual(len(positions), 2)
        for box in positions:
            self.assertTrue(preferred.contains(box))

    def test_blocked_preferred_area_falls_back(self):
        page = Rect(0, 0, 500, 500)
        original = Rect(200, 200, 240, 240)
        preferred = Rect(300, 300, 480, 480)
        positions = place_variants(page, original, [preferred], 40, 50, count=2, preferred=preferred)
        self.assertEqual(len(positions), 2)
        for box in positions:
            self.assertTrue(page.contains(box))
            self.assertFalse(box.overlaps(original))
            self.assertFalse(box.overlaps(preferred))
        for i, box in enumerate(positions):
            self.assertTrue(all(not box.overlaps(other) for other in positions[:i]))

    def test_small_preferred_area_in_large_free_rectangle(self):
        target = Rect(43, 61, 58, 76)
        result = place_variants(Rect(0, 0, 100, 100), Rect(0, 0, 5, 5),
                                [], 15, 15, count=1, preferred=target)
        self.assertEqual(result, [target])
