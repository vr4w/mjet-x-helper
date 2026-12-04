"""Independent Ghostscript plates for the synthetic machine test."""

from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

import fitz
from color_picker.andruck import build_andruck, build_final_color
from color_picker.color_variants import generate_variants
from test_release.sample import vector_sample


@unittest.skipUnless(
    shutil.which("gs"), "Ghostscript CLI für unabhängige Plattenprüfung erforderlich"
)
class PlateTest(unittest.TestCase):
    def test_selected_fill_and_control_on_process_and_spot_plates(self):
        src = vector_sample()
        proof = build_andruck(src, 0, [0], generate_variants((0, 36, 96, 22), count=24))
        final = build_final_color(src, 0, [0], (55, 0, 20, 10))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name, data in [
                ("original", src),
                ("proof", proof.data),
                ("final", final),
            ]:
                (root / f"{name}.pdf").write_bytes(data)
                subprocess.run(
                    [
                        "gs",
                        "-q",
                        "-dSAFER",
                        "-dBATCH",
                        "-dNOPAUSE",
                        "-sDEVICE=tiffsep",
                        "-r72",
                        f"-sOutputFile={name}.tif",
                        f"{name}.pdf",
                    ],
                    cwd=root,
                    check=True,
                    timeout=30,
                )

            def plate(name, separation):
                with fitz.open(root / f"{name}({separation}).tif") as doc:
                    return doc[0].get_pixmap(colorspace=fitz.csGRAY)

            original = plate("original", "DG-Orange")
            self.assertEqual(original.samples, plate("proof", "DG-Orange").samples)
            corrected = plate("final", "DG-Orange")
            for pos, before, after in [
                ((72, 157), 0, 255),
                ((80, 167), 255, 255),
                ((326, 160), 0, 0),
            ]:
                self.assertEqual(original.pixel(*pos), (before,))
                self.assertEqual(corrected.pixel(*pos), (after,))
            for ink, expected in [
                ("Cyan", 115),
                ("Magenta", 255),
                ("Yellow", 204),
                ("Black", 230),
            ]:
                pixels = plate("final", ink)
                self.assertLessEqual(abs(pixels.pixel(72, 157)[0] - expected), 1)
                self.assertEqual(pixels.pixel(80, 167), (255,))
