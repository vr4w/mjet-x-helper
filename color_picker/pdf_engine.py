"""Original content colors, conservatively aligned with MuPDF paint bounds."""
from dataclasses import dataclass, replace
from io import BytesIO
from pathlib import Path
import re

import fitz
import pikepdf
import math


@dataclass(frozen=True)
class Color:
    kind: str
    name: str = ""
    cmyk: tuple | None = None
    note: str = ""
    source: str = "PDF"


@dataclass
class PaintObject:
    kind: str
    bounds: tuple
    color: Color


def selection_rect(start, end, zoom):
    if zoom <= 0:
        raise ValueError("Zoom muss positiv sein")
    return fitz.Rect(min(start[0], end[0]) / zoom,
                     min(start[1], end[1]) / zoom,
                     max(start[0], end[0]) / zoom,
                     max(start[1], end[1]) / zoom)


def _decode_pdf_name(value):
    text = str(value)
    if text.startswith('/'):
        text = text[1:]
    return re.sub(r'#([0-9A-Fa-f]{2})', lambda match: chr(int(match.group(1), 16)), text)


def _tint_to_cmyk(fn, values):
    if str(fn.get('/FunctionType')) != '2' or len(values) != 1:
        return None
    domain = list(fn.get('/Domain', [0, 1]))
    t = max(float(domain[0]), min(float(domain[1]), float(values[0])))
    factor = t ** float(fn.get('/N', 1))
    c0, c1 = list(fn.get('/C0', [])), list(fn.get('/C1', []))
    if len(c0) != 4 or len(c1) != 4:
        return None
    result = [float(a) + factor * (float(b) - float(a)) for a, b in zip(c0, c1)]
    ranges = list(fn.get('/Range', []))
    if len(ranges) == 8:
        result = [max(float(ranges[2 * i]), min(float(ranges[2 * i + 1]), value))
                  for i, value in enumerate(result)]
    return tuple(value * 100 for value in result)


def _color(space, values, resources):
    if '/DefaultCMYK' in resources.get('/ColorSpace', {}) and str(space) == '/DeviceCMYK':
        return Color('Nicht unterstützt', note='DefaultCMYK überschreibt DeviceCMYK')
    value = resources.get('/ColorSpace', {}).get(str(space), space)
    name = str(value)
    if name == '/DeviceCMYK' and len(values) == 4:
        return Color('CMYK', cmyk=tuple(float(v) * 100 for v in values), source='PDF-CMYK')
    if isinstance(value, pikepdf.Array) and str(value[0]) == '/Separation':
        spot = _decode_pdf_name(value[1])
        if spot in ('All', 'None'):
            return Color('Nicht unterstützt', spot, note='Technische Separation, keine einzelne Druckfarbe', source='PDF')
        fn = value[3]
        # Only the unambiguous exponential interpolation into DeviceCMYK is supported.
        result = _tint_to_cmyk(fn, values) if str(value[2]) == '/DeviceCMYK' else None
        if result is not None:
            return Color('Separation', spot, result,
                         f'Tonwert {float(values[0]) * 100:g}%', source='PDF-TintTransform')
        return Color('Separation', spot, note='CMYK nicht eindeutig ableitbar', source='PDF')
    if isinstance(value, pikepdf.Array) and str(value[0]) == '/DeviceN':
        names, alternate, fn = value[1], value[2], value[3]
        if str(alternate) == '/DeviceCMYK' and len(names) == 1:
            result = _tint_to_cmyk(fn, values)
            if result is not None:
                return Color('DeviceN', _decode_pdf_name(names[0]), result,
                             'Eindeutiger DeviceN-TintTransform', source='PDF-TintTransform')
        return Color('DeviceN', note='Mehrkanal-DeviceN ohne eindeutige CMYK-Umrechnung', source='PDF')
    if isinstance(value, pikepdf.Array) and str(value[0]) == '/ICCBased':
        profile = bytes(value[1].read_bytes()) if hasattr(value[1], 'read_bytes') else None
        return Color('ICCBased', note='ICC-Profil vorhanden; Umrechnung wird geprüft', source='PDF-ICC')
    if str(value) == '/Lab':
        return Color('Lab', note='Lab erkannt; ICC-Profil erforderlich', source='PDF-Lab')
    return Color('Nicht unterstützt', note=f'Farbraum {str(value)[:100]}', source='PDF')


def _paints(stream, resources, state=None, depth=0):
    if depth > 25:
        raise ValueError('Form-Verschachtelung zu tief')
    state = dict(state or {'fill': Color('Nicht unterstützt', note='DeviceGray'),
                           'stroke': Color('Nicht unterstützt', note='DeviceGray'),
                           'fill_space': '/DeviceGray', 'stroke_space': '/DeviceGray', 'tr': 0})
    stack, result = [], []
    for instruction in pikepdf.parse_content_stream(stream):
        args, op = instruction.operands, str(instruction.operator)
        if op == 'q':
            stack.append(dict(state))
        elif op == 'Q':
            if not stack:
                raise ValueError('Ungültiger Grafikzustand')
            state = stack.pop()
        elif op in ('cs', 'CS'):
            target = 'fill' if op == 'cs' else 'stroke'
            state[target + '_space'] = args[0]
            state[target] = Color('Nicht unterstützt', note='Farbraum ohne expliziten Farbwert')
        elif op in ('k', 'K', 'g', 'G', 'rg', 'RG', 'sc', 'SC', 'scn', 'SCN'):
            target = 'fill' if op[0].islower() else 'stroke'
            space = {'k': '/DeviceCMYK', 'g': '/DeviceGray', 'rg': '/DeviceRGB'}.get(op.lower())
            if space:
                state[target + '_space'] = space
            state[target] = _color(state[target + '_space'], args, resources)
        elif op == 'Tr':
            state['tr'] = int(args[0])
        elif op == 'gs':
            gs = resources.get('/ExtGState', {}).get(str(args[0]), {})
            if '/Font' in gs:
                raise ValueError('ExtGState-Schrift nicht unterstützt')
        elif op == 'Tf':
            font = resources.get('/Font', {}).get(str(args[0]), {})
            if str(font.get('/Subtype')) == '/Type3':
                raise ValueError('Type3-Schrift nicht unterstützt')
        elif op in ('f', 'F', 'f*', 'B', 'B*', 'b', 'b*', 'S', 's'):
            if op not in ('S', 's'):
                result.append(('fill-path', state['fill']))
            if op in ('S', 's', 'B', 'B*', 'b', 'b*'):
                result.append(('stroke-path', state['stroke']))
        elif op in ('Tj', 'TJ', "'", '"'):
            mode = state['tr'] % 4
            if mode in (0, 2):
                result.append(('fill-text', state['fill']))
            if mode in (1, 2):
                result.append(('stroke-text', state['stroke']))
            if mode == 3:
                result.append(('ignore-text', Color('Nicht unterstützt', note='Unsichtbarer Text')))
        elif op == 'Do':
            obj = resources.get('/XObject', {}).get(str(args[0]))
            if obj is None:
                raise ValueError('XObject fehlt')
            if str(obj.get('/Subtype')) == '/Form':
                result.extend(_paints(obj, obj.get('/Resources', resources), state, depth + 1))
            else:
                result.append(('fill-image', Color('Nicht unterstützt', note='Bildobjekt')))
        elif op == 'sh':
            result.append(('fill-shade', Color('Nicht unterstützt', note='Shading/Verlauf')))
        elif op == 'INLINE IMAGE':
            result.append(('fill-image', Color('Nicht unterstützt', note='Inline-Bild')))
    return result


class PdfEngine:
    def __init__(self, path=None, *, data=None):
        # A single immutable snapshot is shared by both libraries; never save the PDF.
        data = bytes(data) if data is not None else Path(path).read_bytes()
        self.data = data
        self.doc = fitz.open(stream=data, filetype='pdf')
        self._objects = {}
        try:
            self.pdf = pikepdf.Pdf.open(BytesIO(data))
            if self.doc.needs_pass:
                raise ValueError('Passwortgeschützte PDF wird nicht unterstützt')
        except Exception:
            self.doc.close()
            raise

    def close(self):
        self.pdf.close()
        if not self.doc.is_closed:
            self.doc.close()

    def render(self, page, zoom):
        return self.doc[page].get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)

    def objects(self, page):
        if page in self._objects:
            return self._objects[page]
        pdfpage = self.pdf.pages[page]
        bounds = self.doc[page].get_bboxlog()
        try:
            paints = _paints(pdfpage, pdfpage.Resources)
            aligned = len(paints) == len(bounds) and all(p[0] == b[0] for p, b in zip(paints, bounds))
        except Exception:
            aligned = False
        if not aligned:
            paints = [(kind, Color('Mehrdeutig', note='Objekt-/Farbzuordnung nicht sicher; keine CMYK-Angabe'))
                      for kind, _ in bounds]
        rotation = self.doc[page].rotation_matrix
        result = [PaintObject(kind, tuple(fitz.Rect(box) * rotation), color)
                  for (kind, box), (_, color) in zip(bounds, paints)]
        self._objects[page] = result
        return result

    def select(self, page, rect):
        if rect.is_empty:
            return []
        return [obj for obj in self.objects(page)
                if obj.kind != 'ignore-text' and fitz.Rect(obj.bounds).intersects(rect)]


class ColorResolver:
    """Resolve values without treating a screen approximation as production CMYK."""

    def __init__(self, config=None):
        from color_mixer import LocalColorReferenceProvider

        self.provider = LocalColorReferenceProvider(config or {})
        self.references = self.provider.colors()

    @staticmethod
    def _key(value):
        return ' '.join(str(value or '').casefold().replace('/', ' ').split())

    def resolve(self, color):
        name = self._key(color.name)
        if name:
            for item in self.references:
                if item.system == 'MPRINT' and self._key(item.name) == name:
                    return replace(color, cmyk=(item.c, item.m, item.y, item.k),
                                   source='MPRINT-Rezeptur',
                                   note='Eindeutige MPRINT-Farbrezeptur')
        if color.cmyk is not None:
            return color
        if name:
            query = color.name
            if color.kind == 'Separation' and 'pantone' not in name and 'hks' not in name:
                query = f'PANTONE {query}'
            matches = [item for item in self.provider.search(query, limit=10)
                       if self._key(item.name) == name or self._key(f'{item.system} {item.name}') == name
                       or (item.system == 'PANTONE' and self._key(f'{item.name}') == name)]
            if len(matches) == 1:
                item = matches[0]
                return replace(color, cmyk=(item.c, item.m, item.y, item.k),
                               source=f'{item.system}-Referenz',
                               note='Referenzwert – nicht farbverbindlich und nicht maschinell geprüft')
        if color.kind == 'Lab':
            return replace(color, note='Lab erkannt; ohne passendes ICC-Profil keine CMYK-Ausgabe')
        return color

    def manual(self, color, values):
        try:
            parsed = tuple(float(part.strip().replace(',', '.')) for part in values.split('/'))
        except ValueError:
            raise ValueError('Bitte vier CMYK-Werte als C/M/Y/K eingeben, z. B. 0/36/96/22')
        if len(parsed) != 4 or any(not math.isfinite(value) or not 0 <= value <= 100 for value in parsed):
            raise ValueError('CMYK-Werte müssen zwischen 0 und 100 liegen')
        return replace(color, cmyk=parsed, source='Manuelle Eingabe',
                       note='Nur für diese Auswahl; nicht in MPRINT oder PDF gespeichert')
