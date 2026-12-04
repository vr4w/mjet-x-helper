from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz
import pikepdf as p

from color_picker.andruck import build_andruck, default_save_path, save_andruck
from color_picker.color_variants import generate_variants
from color_picker.layout import Rect, place_variants
from color_picker.andruck import canonical
from test_release.sample import vector_sample


class SaveAndLayoutTests(unittest.TestCase):
    def test_existing_targets_and_original_are_protected(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Job.pdf'
            source.write_bytes(b'original')
            result = type('Result', (), {'data': b'proof'})()
            candidate = default_save_path(source)
            self.assertEqual(candidate.name, 'Job_COLOR-PICKER_01.pdf')
            save_andruck(result, candidate, source)
            self.assertEqual(candidate.read_bytes(), b'proof')
            with self.assertRaises(FileExistsError):
                save_andruck(result, candidate, source)
            self.assertEqual(default_save_path(source).name, 'Job_COLOR-PICKER_02.pdf')
            with self.assertRaises(ValueError):
                save_andruck(result, source, source)
            self.assertEqual(source.read_bytes(), b'original')

    def test_footprint_with_label_must_fit(self):
        page = Rect(0, 0, 30, 30)
        original = Rect(0, 0, 5, 5)
        with self.assertRaisesRegex(ValueError, 'Nicht genug'):
            place_variants(page, original, [], 40, 20)

    def test_unknown_pdf_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'nicht.*freigegeben'):
            build_andruck(b'not the approved PDF', 0, [0], generate_variants((0, 36, 96, 22)))


class AndruckIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = vector_sample()
        cls.variants = generate_variants((0, 36, 96, 22))
        cls.result = build_andruck(cls.data, 0, [0], cls.variants)

    def test_twelve_original_vector_paths_and_cmyk_values(self):
        with p.open(BytesIO(self.data)) as src, p.open(BytesIO(self.result.data)) as dst:
            source_path = p.unparse_content_stream(p.parse_content_stream(src.pages[0])[3:6])
            instructions = p.parse_content_stream(dst.pages[0].Contents[1])
            fills = [i for i, op in enumerate(instructions) if str(op.operator) == 'f*']
            self.assertEqual(len(fills), 12)
            for end in fills:
                self.assertEqual(p.unparse_content_stream(instructions[end-2:end+1]), source_path)
            recipes = [tuple(float(v)*100 for v in op.operands)
                       for op in instructions if str(op.operator) == 'k']
            self.assertEqual(recipes[::2], [tuple(v.cmyk) for v in self.variants])
            self.assertEqual(recipes[1::2], [(0, 0, 0, 100)]*12)
            self.assertFalse(any(str(op.operator) in ('cs', 'scn', 'rg', 'Do')
                                 for op in instructions))

    def test_original_stream_resources_page_boxes_and_vectors_unchanged(self):
        self.assertTrue(self.data.startswith(b'%PDF'))
        with p.open(BytesIO(self.data)) as a, p.open(BytesIO(self.result.data)) as b:
            self.assertEqual(a.pages[0].Contents.read_bytes(), b.pages[0].Contents[0].read_bytes())
            for key, value in a.pages[0].Resources.items():
                self.assertEqual(canonical(value), canonical(b.pages[0].Resources[key]))
            for key in ('/MediaBox', '/CropBox', '/TrimBox', '/ArtBox', '/BleedBox'):
                self.assertEqual(a.pages[0].obj.get(key), b.pages[0].obj.get(key))
            font = b.pages[0].Resources.Font.CPLabel
            self.assertEqual(font.Subtype, p.Name.Type0)
            self.assertIn('/ToUnicode', font)
            self.assertIn('/FontFile3', font.DescendantFonts[0].FontDescriptor)
        with fitz.open(stream=self.data, filetype='pdf') as a, fitz.open(stream=self.result.data, filetype='pdf') as b:
            self.assertEqual(len(a), len(b))
            drawings = a[0].get_drawings()
            self.assertEqual(b[0].get_drawings()[:len(drawings)], drawings)
            for copy in b[0].get_drawings()[len(drawings):]:
                self.assertAlmostEqual(copy['rect'].width, drawings[0]['rect'].width, places=3)
                self.assertAlmostEqual(copy['rect'].height, drawings[0]['rect'].height, places=3)

    def test_labels_and_collision_free_footprints_inside_trim(self):
        with fitz.open(stream=self.data, filetype='pdf') as src, fitz.open(stream=self.result.data, filetype='pdf') as dst:
            occupied = [fitz.Rect(box) for _, box in src[0].get_bboxlog()]
            boxes = [fitz.Rect(b.x0, b.y0, b.x1, b.y1) for b in self.result.footprints]
            for i, box in enumerate(boxes):
                self.assertTrue(src[0].trimbox.contains(box))
                self.assertTrue(all(not box.intersects(other) for other in occupied + boxes[:i]))
            spans = dst[0].get_texttrace()
            self.assertEqual(len(spans), 12)
            for i, (span, box) in enumerate(zip(spans, boxes)):
                text = ''.join(chr(c[0]) for c in span['chars'])
                self.assertEqual(text, self.result.labels[i])
                self.assertTrue(text.startswith(f'{i+1:02d} | '))
                self.assertTrue(box.contains(fitz.Rect(span['bbox'])))

    def test_other_object_and_invalid_variants_rejected(self):
        with self.assertRaises(ValueError):
            build_andruck(self.data, 0, [0, 1], self.variants)
        with self.assertRaisesRegex(ValueError, 'zwölf'):
            build_andruck(self.data, 0, [0], self.variants[:-1])
        duplicate = list(self.variants)
        duplicate[-1] = replace(duplicate[-1], cmyk=duplicate[0].cmyk)
        with self.assertRaisesRegex(ValueError, 'doppelten'):
            build_andruck(self.data, 0, [0], duplicate)

    def test_no_room_aborts_without_partial_pdf(self):
        with patch('color_picker.andruck.place_variants',
                   side_effect=ValueError('Nicht genug freie Fläche')):
            with self.assertRaisesRegex(ValueError, 'Nicht genug'):
                build_andruck(self.data, 0, [0], self.variants)
        self.assertTrue(self.data.startswith(b'%PDF'))

    def test_rotated_or_changed_source_is_not_silently_processed(self):
        with p.open(BytesIO(self.data)) as document:
            document.pages[0].Rotate = 90
            changed = BytesIO()
            document.save(changed)
        with self.assertRaisesRegex(ValueError, 'freigegeben'):
            build_andruck(changed.getvalue(), 0, [0], self.variants)

    def test_saved_copy_keeps_original_unchanged(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'input.pdf'
            source.write_bytes(self.data)
            result = self.result
            target = default_save_path(source)
            save_andruck(result, target, source)
            self.assertEqual(source.read_bytes(), self.data)
            self.assertEqual(target.read_bytes(), result.data)


if __name__ == '__main__':
    unittest.main()
