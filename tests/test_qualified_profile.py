"""Exercise the fixed-input qualification with generated artwork only."""
from io import BytesIO
import unittest
from unittest.mock import patch

import pikepdf as p

from color_picker import qualified_profile as profile
from color_picker.andruck import build_andruck, build_final_color
from color_picker.color_variants import generate_variants
from test_release.sample import vector_sample


class QualifiedInputTests(unittest.TestCase):
    def setUp(self):
        block = b'/Brand cs 1 scn /Ink gs q 1 0 0 1 0 0 cm 50 50 m 80 50 l 80 70 l h f Q'
        with p.open(BytesIO(vector_sample())) as pdf:
            page = pdf.pages[0]
            page.Resources.ExtGState = p.Dictionary(Ink=p.Dictionary(
                OP=False, op=False, OPM=1, ca=1, CA=1, BM=p.Name.Normal, SMask=p.Name('/None')))
            page.Contents = pdf.make_stream(b'q 0 0 510 420 re W n ' + block + b' Q')
            pdf.add_blank_page()
            output = BytesIO()
            pdf.save(output)
            self.source = output.getvalue()
            operators = p.unparse_content_stream(p.parse_content_stream(pdf.make_stream(block)))
        identity = profile._identifier(b'MJET-X evaluated input v1', self.source)
        operation = profile._identifier(b'MJET-X evaluated operation v1', operators)
        for override in (patch.object(profile, 'QUALIFIED', {identity}),
                         patch.object(profile, 'QUALIFIED_OPERATION', operation)):
            override.start()
            self.addCleanup(override.stop)

    def test_proof_and_final_preserve_second_page(self):
        variants = generate_variants((10, 30, 70, 5), count=24)
        proof = build_andruck(self.source, 0, [0], variants)
        final = build_final_color(self.source, 0, [0], (10, 20, 30, 40))
        with p.open(BytesIO(self.source)) as src:
            for data in (proof.data, final):
                with p.open(BytesIO(data)) as dst:
                    self.assertEqual(len(dst.pages), 2)
                    self.assertEqual(src.pages[1].Contents.read_bytes(), dst.pages[1].Contents.read_bytes())
            with p.open(BytesIO(final)) as dst:
                self.assertEqual(dst.pages[0].Contents.read_bytes(), src.pages[0].Contents.read_bytes()
                                 .replace(b'/Brand cs 1 scn', b'0.1 0.2 0.3 0.4 k'))

    def test_modified_input_wrong_selection_or_unqualified_operation_is_blocked(self):
        for data, page, indices in ((self.source + b'\n', 0, [0]), (self.source, 1, [0]),
                                    (self.source, 0, [1])):
            with self.assertRaises(ValueError):
                build_final_color(data, page, indices, (10, 20, 30, 40))
        with patch.object(profile, 'QUALIFIED_OPERATION', ''), self.assertRaises(ValueError):
            build_final_color(self.source, 0, [0], (10, 20, 30, 40))
