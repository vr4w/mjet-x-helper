from io import BytesIO
from pathlib import Path
import tempfile
import unittest

import fitz
import pikepdf as p
from color_picker.andruck import build_andruck, build_final_color
from color_picker.color_variants import generate_variants
from color_picker.session import load_session, save_session
from test_release.sample import vector_sample


class MachineProofTests(unittest.TestCase):
    def test_isolated_variants_and_final_plate(self):
        src = vector_sample()
        original = (0, 36, 96, 22)
        selected = (45, 2, 0, 10)
        for n, step in ((24, 5), (12, 2)):
            variants = generate_variants(original, step=step, count=n)
            proof = build_andruck(src, 0, [0], variants)
            self.assertEqual(len(proof.footprints), n)
            with p.open(BytesIO(proof.data)) as pdf, p.open(BytesIO(src)) as before:
                self.assertEqual(
                    pdf.pages[0].Contents[0].read_bytes(),
                    before.pages[0].Contents.read_bytes(),
                )
        out = build_final_color(src, 0, [0], selected)
        with p.open(BytesIO(out)) as doc:
            ops = p.parse_content_stream(doc.pages[0])
            self.assertEqual([str(i.operator) for i in ops].count("scn"), 1)
            self.assertEqual(str(ops[4].operator), "f*")
            self.assertEqual(tuple(float(x) * 100 for x in ops[1].operands), selected)
        with fitz.open(stream=src) as before, fitz.open(stream=out) as after:
            left, right = before[0].get_pixmap(), after[0].get_pixmap()
            self.assertNotEqual(left.pixel(72, 157), right.pixel(72, 157))
            for xy in ((80, 167), (326, 160), (225, 335), (10, 10)):
                self.assertEqual(left.pixel(*xy), right.pixel(*xy))

    def test_rejects_clip_rotation_shared_selection_and_color_overrides(self):
        src = vector_sample()
        for kind in ("clip", "rotate", "multiple", "default"):
            with self.subTest(kind=kind), p.open(BytesIO(src)) as pdf:
                page = pdf.pages[0]
                if kind == "clip":
                    page.Contents = pdf.make_stream(
                        b"q 0 0 20 20 re W n " + page.Contents.read_bytes() + b" Q"
                    )
                if kind == "rotate":
                    page.Rotate = 90
                if kind == "default":
                    page.Resources.ColorSpace.DefaultCMYK = p.Name.DeviceCMYK
                buf = BytesIO()
                pdf.save(buf)
                with self.assertRaises(ValueError):
                    build_final_color(
                        buf.getvalue(),
                        0,
                        [0, 1] if kind == "multiple" else [0],
                        (0, 0, 0, 10),
                    )

    def test_shared_form_only_changes_selected_invocation(self):
        from scripts.prove_pdf_isolation import fixture

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "form.pdf"
            fixture(file)
            with p.open(file) as template:
                template.pages[0].MediaBox = [0, 0, 800, 600]
                buf = BytesIO()
                template.save(buf)
            source = buf.getvalue()
            selected = (45, 2, 0, 10)
            out = build_final_color(source, 0, [0], selected)
            with p.open(BytesIO(source)) as before, p.open(BytesIO(out)) as after:
                left = before.pages[0]
                right = after.pages[0]
                self.assertEqual(
                    left.Resources.XObject.Mark.read_bytes(),
                    right.Resources.XObject.Mark.read_bytes(),
                )
                operators = list(p.parse_content_stream(right))
                self.assertEqual(
                    [
                        str(op.operands[0])
                        for op in operators
                        if str(op.operator) == "Do"
                    ],
                    ["/CPFinal", "/Mark"],
                )
            with fitz.open(stream=source) as before, fitz.open(stream=out) as after:
                original = before[0].get_drawings()
                changed = after[0].get_drawings()
                self.assertNotEqual(original[0]["fill"], changed[0]["fill"])
                self.assertEqual(original[1:], changed[1:])
            proof = build_andruck(source, 0, [0], generate_variants((0, 65, 95, 0)))
            self.assertEqual(len(proof.footprints), 12)

    def test_failed_session_write_preserves_previous_and_no_tempfile(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "session.json"
            save_session({"ok": 1}, path)
            with self.assertRaises(ValueError):
                save_session({"broken": float("nan")}, path)
            self.assertEqual(load_session(path), {"ok": 1})
            self.assertEqual(list(path.parent.iterdir()), [path])
            path.write_text("[]")
            self.assertIsNone(load_session(path))
