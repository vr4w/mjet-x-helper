import hashlib
from pathlib import Path
import tempfile
import unittest

import fitz
import pikepdf

from color_picker.pdf_engine import Color, ColorResolver, PdfEngine, selection_rect


class ColorPickerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'objects.pdf'

    def tearDown(self):
        self.temp.cleanup()

    def fixture(self, content, rotation=0):
        pdf = pikepdf.Pdf.new()
        page = pdf.add_blank_page(page_size=(300, 300))
        function = pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[0, 0, 0, 0],
                                      C1=[0.1, 0.2, 0.3, 0.4], N=1)
        form = pdf.make_stream(b'0 1 0 0 k 0 0 20 20 re f')
        form.Type = pikepdf.Name('/XObject')
        form.Subtype = pikepdf.Name('/Form')
        form.BBox = [0, 0, 20, 20]
        form.Matrix = [2, 0, 0, 2, 100, 100]
        form.Resources = pikepdf.Dictionary()
        page.Resources = pikepdf.Dictionary(
            ColorSpace=pikepdf.Dictionary(Spot=pikepdf.Array([
                pikepdf.Name('/Separation'), pikepdf.Name('/Test Blue'),
                pikepdf.Name('/DeviceCMYK'), function])),
            XObject=pikepdf.Dictionary(Form=form),
            Font=pikepdf.Dictionary(F1=pikepdf.Dictionary(Type=pikepdf.Name('/Font'),
                Subtype=pikepdf.Name('/Type1'), BaseFont=pikepdf.Name('/Helvetica'))))
        page.Contents = pdf.make_stream(content)
        page.Rotate = rotation
        pdf.save(self.path)
        pdf.close()
        return PdfEngine(self.path)

    def selected(self, engine, rect=(0, 0, 300, 300)):
        self.addCleanup(engine.close)
        return engine.select(0, fitz.Rect(rect))

    def test_single_vector_cmyk(self):
        objects = self.selected(self.fixture(b'.2 .3 .4 .5 k 10 10 20 20 re f'))
        self.assertEqual(len(objects), 1)
        self.assertEqual(objects[0].color.cmyk, (20, 30, 40, 50))

    def test_multiple_related_paths(self):
        objects = self.selected(self.fixture(b'0 1 0 0 k 10 10 10 10 re f 30 10 10 10 re f'))
        self.assertEqual(len(objects), 2)
        self.assertEqual(len({o.color for o in objects}), 1)

    def test_spot_original_name_and_tint(self):
        color = self.selected(self.fixture(b'/Spot cs .5 scn 10 10 20 20 re f'))[0].color
        self.assertEqual(color.name, 'Test Blue')
        self.assertEqual(color.kind, 'Separation')
        self.assertEqual(color.cmyk, (5, 10, 15, 20))

    def test_pantone_reference_fallback(self):
        color = Color('Separation', 'PANTONE 145 C', note='CMYK nicht eindeutig ableitbar')
        resolved = ColorResolver({}).resolve(color)
        self.assertEqual(resolved.cmyk, (0, 36, 96, 22))
        self.assertEqual(resolved.source, 'PANTONE-Referenz')
        self.assertIn('nicht farbverbindlich', resolved.note)

    def test_mprint_recipe_has_priority_over_pdf_and_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            cct = Path(temp) / 'mprint.cct'
            cct.write_text('''<ColorTable><ColorEntry Name="PANTONE 145 C"><ColorOut><ComponentValues>1 2 3 4</ComponentValues></ColorOut></ColorEntry></ColorTable>''')
            resolved = ColorResolver({'single_color_dir': temp}).resolve(Color('Separation', 'PANTONE 145 C', (0, 36, 96, 22)))
        self.assertEqual(resolved.cmyk, (1, 2, 3, 4))
        self.assertEqual(resolved.source, 'MPRINT-Rezeptur')

    def test_multiple_colors(self):
        objects = self.selected(self.fixture(b'0 1 0 0 k 10 10 10 10 re f 1 0 0 0 k 30 10 10 10 re f'))
        self.assertEqual(len({o.color for o in objects}), 2)

    def test_empty_selection(self):
        self.assertEqual(self.selected(self.fixture(b'0 1 0 0 k 10 10 10 10 re f'), (100, 100, 110, 110)), [])

    def test_zoom_coordinates(self):
        self.assertEqual(tuple(selection_rect((60, 580), (20, 540), 2)), (10, 270, 30, 290))
        objects = self.selected(self.fixture(b'0 1 0 0 k 10 10 20 20 re f'),
                                selection_rect((20, 540), (60, 580), 2))
        self.assertEqual(len(objects), 1)

    def test_form_transform(self):
        objects = self.selected(self.fixture(b'/Form Do'), (100, 160, 140, 200))
        self.assertEqual(len(objects), 1)
        self.assertEqual(objects[0].color.cmyk, (0, 100, 0, 0))

    def test_text_color(self):
        objects = self.selected(self.fixture(b'0 1 0 0 k BT /F1 14 Tf 50 50 Td (Text) Tj ET'))
        self.assertEqual(objects[0].kind, 'fill-text')
        self.assertEqual(objects[0].color.cmyk, (0, 100, 0, 0))

    def test_rotation(self):
        objects = self.selected(self.fixture(b'0 1 0 0 k 10 10 20 20 re f', 90), (10, 10, 30, 30))
        self.assertEqual(len(objects), 1)

    def test_rgb_not_invented(self):
        color = self.selected(self.fixture(b'1 0 0 rg 10 10 20 20 re f'))[0].color
        self.assertIsNone(color.cmyk)
        self.assertEqual(color.kind, 'Nicht unterstützt')

    def test_outlined_letters_are_paths(self):
        objects = self.selected(self.fixture(b'0 1 0 0 k 10 10 m 20 30 l 30 10 l h f'))
        self.assertEqual(objects[0].kind, 'fill-path')
        self.assertEqual(objects[0].color.cmyk, (0, 100, 0, 0))

    def test_nested_form_and_graphics_state(self):
        engine = self.fixture(b'q 1 0 0 0 k /Form Do Q 0 0 1 0 k 10 10 10 10 re f')
        objects = self.selected(engine)
        self.assertEqual([o.color.cmyk for o in objects], [(0, 100, 0, 0), (0, 0, 100, 0)])

    def test_invisible_text_not_selected(self):
        objects = self.selected(self.fixture(b'BT /F1 14 Tf 3 Tr 50 50 Td (Text) Tj ET'))
        self.assertEqual(objects, [])

    def test_original_unchanged(self):
        engine = self.fixture(b'0 1 0 0 k 10 10 20 20 re f')
        before = hashlib.sha256(self.path.read_bytes()).digest()
        engine.render(0, 2)
        self.selected(engine)
        engine.close()
        self.assertEqual(before, hashlib.sha256(self.path.read_bytes()).digest())


if __name__ == '__main__':
    unittest.main()
