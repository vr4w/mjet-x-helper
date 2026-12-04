"""Independent page preservation and rejection tests."""
from io import BytesIO
from pathlib import Path
import math
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

import fitz
import pikepdf as p

from color_picker.andruck import build_andruck, build_final_color, _verify_other_pages
from color_picker.color_variants import generate_variants
from test_release.sample import vector_sample


class PageGuardTests(unittest.TestCase):
    def test_unrelated_second_page_still_blocks_generic_profile(self):
        with p.open(BytesIO(vector_sample())) as pdf:
            pdf.add_blank_page()
            out = BytesIO()
            pdf.save(out)
        with self.assertRaises(ValueError):
            build_final_color(out.getvalue(), 0, [0], (10, 20, 30, 40))

    def test_secondary_page_content_resource_and_box_changes_detected(self):
        with p.open(BytesIO(vector_sample())) as src:
            src.pages.append(src.pages[0])
            buf = BytesIO()
            src.save(buf)
        for part in ('content', 'resource', 'box'):
            with self.subTest(part=part), p.open(BytesIO(buf.getvalue())) as src, p.open(BytesIO(buf.getvalue())) as dst:
                _verify_other_pages(src, dst)
                page = dst.pages[1]
                if part == 'content':
                    page.Contents = dst.make_stream(b'q Q')
                elif part == 'resource':
                    page.Resources = p.Dictionary()
                else:
                    page.TrimBox = [0, 0, 24, 24]
                with self.assertRaisesRegex(ValueError, 'Seite 2'):
                    _verify_other_pages(src, dst)
