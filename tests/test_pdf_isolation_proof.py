from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import fitz
import pikepdf as p

from scripts.prove_pdf_isolation import fixture, prove


class ProofTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / 'source.pdf'
        self.out = Path(tmp.name) / 'proof.pdf'
        fixture(self.src)

    def test_only_new_vector_paint_changes(self):
        original = self.src.read_bytes()
        self.assertEqual(prove(self.src, self.out)[::2], (2, 4))
        self.assertEqual(original, self.src.read_bytes())
        with p.open(self.src) as src, p.open(self.out) as out:
            a, b = src.pages[0], out.pages[0]
            self.assertEqual(a.Contents.read_bytes(), b.Contents[0].read_bytes())
            form = b.Resources.XObject.Mark
            self.assertEqual(form.read_bytes(), a.Resources.XObject.Mark.read_bytes())
            self.assertEqual(form.Resources.ColorSpace.Ink, a.Resources.XObject.Mark.Resources.ColorSpace.Ink)
            new = p.parse_content_stream(b.Contents[1])
            self.assertEqual([str(i.operator) for i in new], ['q', 'cm', 'cm', 'cm', 'k', 're', 're', 'f*', 'Q'])
            self.assertEqual(list(map(float, new[4].operands)), [.8, .25, 0, .1])
            self.assertEqual(p.unparse_content_stream(new[5:8]),
                             p.unparse_content_stream(p.parse_content_stream(form)[2:5]))
        with fitz.open(self.src) as src, fitz.open(self.out) as out:
            before, after = src[0].get_bboxlog(), out[0].get_bboxlog()
            self.assertEqual(before, after[:-1])
            self.assertEqual(after[-1], ('fill-path', tuple(fitz.Rect(before[0][1]) + (128, 0, 128, 0))))

    def test_reject_clip_and_external_graphics_state(self):
        for op in (b'W n', b'/Overprint gs'):
            with self.subTest(op=op), p.open(self.src) as pdf:
                form = pdf.pages[0].Resources.XObject.Mark
                form.Resources.ExtGState = p.Dictionary(Overprint=p.Dictionary(op=True, OPM=1))
                form.write(form.read_bytes() + (b' 0 0 1 1 re ' if op == b'W n' else b' ') + op)
                unsafe = self.src.with_name('unsupported.pdf')
                pdf.save(unsafe)
                with self.assertRaises(ValueError):
                    prove(unsafe, self.out)
                self.assertFalse(self.out.exists())

    def test_reject_multiple_hits_and_overwrite(self):
        with self.assertRaises(ValueError):
            prove(self.src, self.out, fitz.Rect(0, 0, 416, 160))
        self.assertFalse(self.out.exists())
        with self.assertRaises(FileExistsError):
            prove(self.src, self.src)
