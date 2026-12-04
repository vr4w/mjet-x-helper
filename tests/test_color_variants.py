import unittest

from color_picker.color_variants import generate_variants


class ColorVariantTests(unittest.TestCase):
    samples = {
        'orange': (0, 60, 95, 0),
        'red': (0, 100, 100, 0),
        'green': (80, 0, 90, 0),
        'blue': (100, 50, 0, 0),
        'violet': (70, 80, 0, 0),
        'brown': (20, 70, 80, 30),
        'gray': (0, 0, 0, 50),
        'black': (0, 0, 0, 100),
        'light': (0, 2, 3, 0),
        'white': (0, 0, 0, 0),
        'edge': (100, 100, 100, 100),
    }

    def test_twelve_deterministic_unique_bounded_variants(self):
        for name, cmyk in self.samples.items():
            with self.subTest(name=name):
                first = generate_variants(cmyk)
                second = generate_variants(cmyk)
                self.assertEqual(len(first), 12)
                self.assertEqual(first, second)
                self.assertEqual(len({item.cmyk for item in first}), 12)
                for item in first:
                    self.assertTrue(all(0 <= value <= 100 for value in item.cmyk))
                self.assertEqual(first[0].cmyk, cmyk)
                self.assertTrue(first[0].original)

    def test_step_is_configurable(self):
        default = generate_variants(self.samples['orange'], step=5)
        fine = generate_variants(self.samples['orange'], step=2)
        self.assertNotEqual(default, fine)
        self.assertEqual(default[0].cmyk, fine[0].cmyk)

    def test_active_channels_are_preferred(self):
        variants = generate_variants((0, 70, 90, 0))
        self.assertTrue(all(item.cmyk[0] == 0 for item in variants))

    def test_invalid_step_rejected(self):
        with self.assertRaises(ValueError):
            generate_variants((0, 0, 0, 0), step=0)


if __name__ == '__main__':
    unittest.main()
