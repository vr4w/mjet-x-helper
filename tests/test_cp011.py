from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import shutil
import unittest

import fitz
import pikepdf as p
from color_picker.andruck import build_andruck,build_final_color
from color_picker.color_variants import generate_variants,round_variants
from color_picker.pdf_engine import PdfEngine
from test_release.sample import vector_sample

RECIPE = (0,36,96,22)


def clipped_sample(dx=0,unsafe=None):
    with p.open(BytesIO(vector_sample())) as pdf:
        page = pdf.pages[0]
        gs = p.Dictionary(Type=p.Name.ExtGState, OP=False, op=False, ca=1, CA=1,
                          BM=p.Name.Normal,SMask=p.Name('/None'))
        page.Resources.ExtGState = p.Dictionary(Ink=gs)
        page.TrimBox = [8,12,499,390]
        instructions = (f'q 0 0 510 420 re W n /Ink gs /Brand cs 1 scn q 1 0 0 1 {dx} 0 cm '
                        '70 240 30 25 re 77 247 16 11 re f* 325 240 30 25 re f Q Q').encode()
        if unsafe=='overprint':
            gs.op = True
        if unsafe=='blend':
            gs.BM = p.Name.Multiply
        if unsafe=='clip':
            instructions = instructions.replace(b'510 420 re', b'500 420 re')
        if unsafe=='matrix':
            instructions = instructions.replace(b'1 0 0 1 ',b'2 0 0 1 ')
        if unsafe=='nestedclip':
            instructions = instructions.replace(b'/Ink gs',b'0 0 450 350 re W n /Ink gs')
        if unsafe=='inherited':
            del gs['/OP']
        page.Contents = pdf.make_stream(instructions)
        buf=BytesIO()
        pdf.save(buf)
        return buf.getvalue()


class StructuralProfileTests(unittest.TestCase):
    def test_exact_counts_even_on_pure_inks(self):
        for base in ((0,0,0,0),(0,0,0,100),(0,100,0,0),(0,0,0,17),RECIPE):
            for number,count in ((1,24),(2,12),(3,12)):
                rows = round_variants(base,number)
                self.assertEqual(len({v.cmyk for v in rows}),count)
                self.assertEqual([v.number for v in rows],list(range(1,count+1)))

    def test_different_translations_and_shared_ink(self):
        for dx in (2,15):
            src=clipped_sample(dx)
            for index in (0,1):
                with self.subTest(dx=dx,index=index):
                    proof=build_andruck(src,0,[index],generate_variants(RECIPE,count=24))
                    self.assertEqual(len(proof.footprints),24)
                    out=build_final_color(src,0,[index],(45,0,20,10))
                    with fitz.open(stream=src,filetype='pdf') as a, fitz.open(stream=out,filetype='pdf') as b:
                        old,new=a[0].get_drawings(),b[0].get_drawings()
                        self.assertEqual(old[1-index],new[1-index])
                        self.assertNotEqual(old[index]['fill'],new[index]['fill'])

    def test_unsafe_states_rejected_even_with_similar_paints(self):
        for issue in ('overprint','blend','clip','matrix','nestedclip','inherited'):
            src=clipped_sample(0,issue)
            with self.subTest(issue=issue):
                with self.assertRaisesRegex(ValueError,'freigegeben'):
                    build_andruck(src,0,[0],generate_variants(RECIPE,count=24))
                with self.assertRaisesRegex(ValueError,'freigegeben'):
                    build_final_color(src,0,[0],RECIPE)
