"""Isolate one vector fill inside a stationary full-page clip.

Content is accounted for from beginning to end. Only translations, ordinary
ink changes and bounded graphics states can surround independently painted paths.
"""
from decimal import Decimal
import math
import fitz
import pikepdf as p

from .vector_profile import IsolationError


def check(ok, reason):
    if not ok:
        raise IsolationError(f'Isolierte Ausgabe nicht freigegeben. {reason}')


def numbers(args, size):
    check(len(args) == size and all(type(v) in (int, float, Decimal) for v in args), 'Ungültige numerische Operanden.')
    values = tuple(float(v) for v in args)
    check(all(math.isfinite(v) for v in values), 'Nicht endliche Koordinaten.')
    return values


def clipped_fill(engine, page_number, indices):
    doc, pdf = engine.doc, engine.pdf
    check(page_number == 0 and len(doc) == 1, 'Dieses Vektorprofil erfordert eine einzelne Seite.')
    page = pdf.pages[0]
    check(not doc.is_repaired and not pdf.is_encrypted and not pdf.check_pdf_syntax(),
          'Beschädigte oder verschlüsselte Eingabe.')
    check(not any(k in pdf.Root for k in ('/AcroForm','/Perms','/OCProperties')) and
          not any(k in page.obj for k in ('/Group','/Annots','/UserUnit')) and doc[0].rotation == 0,
          'Rotation, interaktive Elemente oder Seitengruppen werden nicht unterstützt.')
    media = tuple(map(float,page.mediabox))
    check(media[:2] == (0,0) and tuple(map(float,page.cropbox)) == media and
          fitz.Rect(media).contains(fitz.Rect(list(map(float,page.trimbox)))) and
          isinstance(page.Contents, p.Stream), 'Seitenrahmen oder Inhaltsströme nicht eindeutig.')
    resources = page.Resources
    check(set(resources.keys()) <= {'/ColorSpace','/ExtGState','/ProcSet'} and
          '/DefaultCMYK' not in resources.get('/ColorSpace',{}), 'Zusätzliche Ressourcen oder CMYK-Überschreibung.')
    ops = list(p.parse_content_stream(page))
    keys = [str(op.operator) for op in ops]
    check(keys[:4] == ['q','re','W','n'] and keys[-1:] == ['Q'],
          'Ein unbewegter, rechteckiger Ganzseitenclip ist erforderlich.')
    x,y,w,h = numbers(ops[1].operands,4)
    check((min(x,x+w),min(y,y+h),max(x,x+w),max(y,y+h)) == media,
          'Der Clip beschneidet den Druckbogen.')
    objects = engine.objects(0)
    check(len(indices)==1 and type(indices[0]) is int and 0 <= indices[0]<len(objects),
          'Genau ein gefülltes Objekt auswählen.')
    target = indices[0]
    stack = []
    dx = dy = 0.
    state = None
    first = None
    selected = None
    count = 0
    arity = {'re':4,'m':2,'l':2,'c':6,'v':4,'y':4,'h':0}
    for pos in range(4,len(ops)-1):
        key, args = keys[pos], ops[pos].operands
        if key in arity:
            numbers(args,arity[key])
            if first is None:
                check(key in ('re','m'), 'Pfad ohne Anfangspunkt.')
                first = pos
        elif key in ('f','f*'):
            check(first is not None and not args and count < len(objects) and
                  objects[count].kind == 'fill-path', 'Füllpfad lässt sich nicht eindeutig zuordnen.')
            if count == target:
                obj = objects[count]
                check(doc[0].rect.contains(fitz.Rect(obj.bounds)) and not fitz.Rect(obj.bounds).is_empty,
                      'Der Zielpfad liegt nicht vollständig im Seitenclip.')
                check(obj.color.kind in ('CMYK','Separation'), 'Keine eindeutige Prozess- oder Volltonfarbe.')
                if state:
                    gs = resources.ExtGState[state]
                    check(not bool(gs.op) and not bool(gs.OP), 'Das ausgewählte Objekt überdruckt.')
                state_bytes = p.unparse_content_stream(ops[1:4]) + b'\n'
                if state:
                    state_bytes += p.unparse_content_stream([p.ContentStreamInstruction([p.Name(state)],p.Operator('gs'))])+b'\n'
                selected = (fitz.Rect(obj.bounds),state_bytes,
                            p.unparse_content_stream([p.ContentStreamInstruction([1,0,0,1,dx,dy],p.Operator('cm'))]),
                            p.unparse_content_stream(ops[first:pos+1]),ops,first,pos+1)
            first = None
            count += 1
        else:
            check(first is None, 'Grafikwechsel innerhalb eines offenen Pfades.')
            if key == 'q':
                stack.append((dx,dy,state))
            elif key == 'Q':
                check(bool(stack),'Unbalancierter Grafikzustand.')
                dx,dy,state = stack.pop()
            elif key == 'cm':
                matrix = numbers(args,6)
                check(matrix[:4] == (1,0,0,1), 'Skalierte oder gedrehte Objektmatrix.')
                dx += matrix[4]
                dy += matrix[5]
            elif key == 'gs':
                state = str(args[0])
                gs = resources.get('/ExtGState',{}).get(state)
                check(gs is not None and {'/OP','/op','/CA','/ca','/BM','/SMask'} <= set(gs.keys())
                      <= {'/Type','/OP','/op','/OPM','/CA','/ca','/BM','/SMask','/AIS','/SA'} and
                      gs.CA == gs.ca == 1 and gs.BM == p.Name.Normal and gs.SMask == p.Name('/None')
                      and not bool(gs.get('/AIS', False)), 'Unvollständiger Grafikzustand, Transparenz oder Maskierung.')
            elif key == 'cs':
                check(len(args)==1 and str(args[0]) in resources.get('/ColorSpace',{}), 'Unbekannter Farbraum.')
            elif key in ('k','scn'):
                check(all(0 <= v <= 1 for v in numbers(args,4 if key=='k' else 1)), 'Ungültiger Farbwert.')
            else:
                check(False,f'Zusätzlicher PDF-Operator {key} im Ganzseitenclip.')
    check(first is None and not stack and count == len(objects) and selected is not None,
          'Seiteninhalt oder Grafikzustand nicht vollständig zugeordnet.')
    return selected
