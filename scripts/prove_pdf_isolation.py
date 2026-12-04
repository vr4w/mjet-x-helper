"""CP-003.1: narrow, read-only-input experiment, not a production PDF writer."""
from io import BytesIO
from pathlib import Path
import sys

import fitz
import pikepdf as p

from color_picker.pdf_engine import PdfEngine


SPOT = 'CP Orange'
RECIPE = b'.8 .25 0 .1 k'
MOVE = 128


def fixture(path):
    with p.Pdf.new() as pdf:
        page = pdf.add_blank_page(page_size=(416, 160))
        tint = p.Dictionary(FunctionType=2, Domain=[0, 1], N=1,
                            C0=[0, 0, 0, 0], C1=[0, .65, .95, 0])
        colors = p.Dictionary(Ink=[p.Name.Separation, p.Name('/' + SPOT), p.Name.DeviceCMYK, tint])
        form = pdf.make_stream(b'/Ink cs 1 scn 0 0 64 44 re 10 10 44 24 re f*\n'
                               b'0 0 0 1 k 0 -12 64 3 re f')
        form.Type, form.Subtype = p.Name.XObject, p.Name.Form
        form.Resources = p.Dictionary(ColorSpace=colors)
        form.BBox, form.Matrix = [-1, -14, 66, 46], [1.25, 0, 0, 1, 2, 0]
        page.Resources = p.Dictionary(XObject=p.Dictionary(Mark=form))
        page.Contents = pdf.make_stream(b'q 1 0 0 1 32 64 cm /Mark Do Q\n'
                                        b'q 1 0 0 1 288 64 cm /Mark Do Q')
        with path.open('xb') as out:
            pdf.save(out)


def check(condition, reason):
    if not condition:
        raise ValueError('Kein sicherer Nachweis: ' + reason)


def ops(stream):
    return [(str(i.operator), i.operands, i) for i in p.parse_content_stream(stream)]


def matrix(values):
    m = fitz.Matrix(*map(float, values))
    check(m.a > 0 and m.d > 0 and m.b == m.c == 0, 'nicht unterstützte Transformation')
    return m


def locate(page, hit, height):
    """Trace each permitted leaf from its individual Do invocation, not its name alone."""
    root = ops(page)
    matches = []
    check(len(root) % 4 == 0, 'unerwarteter Seitenzustand')
    for pos in range(0, len(root), 4):
        block = root[pos:pos + 4]
        check([op for op, _, _ in block] == ['q', 'cm', 'Do', 'Q'],
              'Seiteninhalt außerhalb des isolierten q/cm/Do/Q-Zustands')
        invocation = matrix(block[1][1])
        form = page.Resources.XObject[str(block[2][1][0])]
        check(form.Subtype == p.Name.Form and '/Group' not in form and '/OC' not in form,
              'keine einfache, sichtbare Form')
        fm = form.get('/Matrix', [1, 0, 0, 1, 0, 0])
        transform = matrix(fm) * invocation
        space = ink = None
        paths = []
        box = fitz.Rect()
        for index, (op, args, instr) in enumerate(ops(form)):
            if op == 'cs':
                space = form.Resources.ColorSpace[str(args[0])]
                ink = None
            elif op == 'scn':
                check(space is not None and space[0] == p.Name.Separation and list(args) == [1],
                      'kein eindeutiger Vollton')
                ink = str(space[1])[1:]
            elif op == 'k':
                space = ink = None
            elif op == 're':
                x, y, w, h = map(float, args)
                r = fitz.Rect(x, y, x + w, y + h)
                check(not r.is_empty and fitz.Rect(list(map(float, form.BBox))).contains(r),
                      'Form-BBox schneidet Geometrie')
                box |= r
                paths.append(instr)
            elif op in ('f', 'f*'):
                check(paths, 'leerer Pfad')
                b = box * transform
                screen = fitz.Rect(b.x0, height-b.y1, b.x1, height-b.y0)
                if ink == hit.color.name and max(abs(a-b) for a,b in zip(screen, hit.bounds)) < .001:
                    placement = p.unparse_content_stream([block[1][2]])
                    form_matrix = ' '.join(map(str, fm)).encode() + b' cm'
                    matches.append((pos+2, form.objgen, index, placement, form_matrix,
                                    p.unparse_content_stream(paths + [instr])))
                paths, box = [], fitz.Rect()
            else:
                raise ValueError(f'Kein sicherer Nachweis: Form-Operator {op} nicht freigegeben')
        check(not paths, 'offener Pfad')
    check(len(matches) == 1, 'keine eindeutige Operatorquelle')
    return matches[0]


def prove(source, output, area=fitz.Rect(32, 50, 116, 98)):
    engine = PdfEngine(source)
    try:
        page = engine.doc[0]
        pdfpage = engine.pdf.pages[0]
        check(page.rotation == 0 and list(pdfpage.mediabox) == [0, 0, 416, 160]
              and list(pdfpage.cropbox) == list(pdfpage.mediabox)
              and pdfpage.obj.get('/UserUnit', 1) == 1 and '/Annots' not in pdfpage.obj
              and '/ColorSpace' not in pdfpage.Resources and '/Group' not in pdfpage.obj,
              'Seite außerhalb des Testformats')
        hits = engine.select(0, area)
        check(len(hits) == 1 and hits[0].kind == 'fill-path' and hits[0].color.kind == 'Separation',
              'genau einen Vollton-Füllpfad auswählen')
        pos, ref, index, placement, fm, path = locate(pdfpage, hits[0], page.rect.height)
        dest = fitz.Rect(hits[0].bounds) + (MOVE, 0, MOVE, 0)
        check(page.rect.contains(dest) and not engine.select(0, dest), 'fester Testversatz nicht frei')
        # Append an independent paint; no writes to the shared Form or colorspace.
        pdfpage.contents_add(b'\nq 1 0 0 1 128 0 cm\n' + placement + b'\n' + fm + b'\n'
                             + RECIPE + b'\n' + path + b'\nQ\n')
        result = BytesIO()
        engine.pdf.save(result)
        with output.open('xb') as out:
            out.write(result.getvalue())
        return pos, ref, index
    finally:
        engine.close()


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / 'Original.pdf'
    fixture(source)
    print('Do-Index, Form-Referenz, Füllindex:', prove(source, folder / 'Vektorprobe.pdf'))
