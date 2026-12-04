from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pikepdf as p

from color_picker.andruck import (build_final_color, default_final_path,
                                  save_final_color)
from color_picker.color_variants import generate_variants
from color_picker.session import clear_session, load_session, save_session
from test_release.sample import vector_sample


class CP004Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = vector_sample()

    def test_final_output_is_exclusive_and_never_overwrites_source(self):
        output = build_final_color(self.data, 0, [0], (0, 36, 96, 22))
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Job.pdf'
            source.write_bytes(self.data)
            target = default_final_path(source)
            save_final_color(output, target, source)
            self.assertEqual(source.read_bytes(), self.data)
            self.assertEqual(default_final_path(source).name, 'Job_COLOR_01.pdf')
            with self.assertRaises(FileExistsError):
                save_final_color(output, target, source)

    def test_session_round_trip_and_clear(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'session.json'
            payload = {'source': str(Path(folder) / 'probe.pdf'), 'variants': [{'number': 1, 'cmyk': [0, 36, 96, 22]}]}
            save_session(payload, path)
            self.assertEqual(load_session(path), payload)
            clear_session(path)
            self.assertIsNone(load_session(path))

    def test_variant_steps_are_reduced_for_follow_up_prints(self):
        first_all = generate_variants((0, 36, 96, 22), step=5, count=24)
        self.assertEqual(len(first_all), 24)
        self.assertEqual(len({variant.cmyk for variant in first_all}), 24)
        for variant in first_all:
            self.assertTrue(all((value - base) % 5 == 0
                                for value, base in zip(variant.cmyk, (0, 36, 96, 22))))
        first = generate_variants((0, 36, 96, 22), step=5)
        second = generate_variants(first[0].cmyk, step=2)
        third = generate_variants(second[0].cmyk, step=1)
        self.assertEqual(len(first), len(second),)
        self.assertNotEqual(first[1].cmyk, second[1].cmyk)
        self.assertNotEqual(second[1].cmyk, third[1].cmyk)


if __name__ == '__main__':
    unittest.main()
