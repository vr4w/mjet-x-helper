"""Assemble reviewed vector fragments, labels and collision-checked placements."""
from dataclasses import dataclass
from io import BytesIO
import math
import os
import re
import tempfile
from pathlib import Path

import fitz
import pikepdf as p

from .clipped_profile import clipped_fill
from .layout import Rect, place_variants
from .pdf_engine import PdfEngine
from .vector_profile import independent_fill, form_fill, final_form_stream
from .qualified_profile import qualifies, qualified_fill


FONT_SIZE = 3.0


@dataclass(frozen=True)
class Andruck:
    data: bytes
    footprints: tuple
    original: tuple
    labels: tuple
    variants: tuple


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(obj):
    """Compare resource meaning independent of indirect object numbers."""
    if isinstance(obj, p.Stream):
        return ('stream', obj.read_bytes(), canonical(p.Dictionary({
            k: v for k, v in obj.items() if k not in ('/Length', '/Filter', '/DecodeParms')})))
    if isinstance(obj, p.Dictionary):
        return tuple(sorted((k, canonical(v)) for k, v in obj.items()))
    if isinstance(obj, p.Array):
        return tuple(canonical(v) for v in obj)
    return str(obj)


def _number(value):
    return f'{value:.7f}'.rstrip('0').rstrip('.') or '0'


def _open_engine(data):
    try:
        return PdfEngine(data=data)
    except (RuntimeError, ValueError, p.PdfError) as exc:
        raise ValueError('Diese Datei ist nicht als lesbare PDF für die Ausgabe freigegeben.') from exc


def build_andruck(data, page_number, selected_indices, variants, preferred_area=None):
    """Build from a validated isolated fill and verify the resulting proof before returning it."""
    data = bytes(data)
    _require(len(variants) in (12, 24)
             and [v.number for v in variants] == list(range(1, len(variants) + 1)),
             'Es werden zwölf oder vierundzwanzig nummerierte Varianten benötigt.')
    _require(len({tuple(v.cmyk) for v in variants}) == len(variants),
             'Varianten dürfen keine doppelten Rezepturen enthalten.')
    for variant in variants:
        _require(len(variant.cmyk) == 4 and all(math.isfinite(v) and 0 <= v <= 100 for v in variant.cmyk),
                 'Ungültige CMYK-Rezeptur.')
    engine = _open_engine(data)
    try:
        objects = engine.objects(0)
        if qualifies(data):
            original, state, transform, path, _, _, _ = qualified_fill(engine, page_number, selected_indices)
        elif '/ExtGState' in engine.pdf.pages[0].Resources:
            original, state, transform, path, _, _, _ = clipped_fill(engine, page_number, selected_indices)
        elif '/XObject' in engine.pdf.pages[0].Resources:
            original, transform, path, _, _ = form_fill(engine, page_number, selected_indices)
            state = b''
        else:
            original, path, _, _, _ = independent_fill(engine, page_number, selected_indices)
            state = transform = b''
        pdf = engine.pdf
        page = pdf.pages[0]
        labels = tuple(f'{v.number:02d} | ' + '/'.join(f'{x:g}' for x in v.cmyk) for v in variants)
        font = fitz.Font('helv')
        label_width = max(font.text_length(label, fontsize=FONT_SIZE) for label in labels)
        width = max(original.width, label_width) + 1
        baseline = original.height + 2 + font.ascender * FONT_SIZE
        height = baseline - font.descender * FONT_SIZE + 1
        # Keep test marks inside trim, crop and media boundaries without changing them.
        available = engine.doc[0].rect & engine.doc[0].trimbox
        available = available + (1, 1, -1, -1)
        occupied = [Rect(*obj.bounds) for obj in objects]
        preferred = Rect(*preferred_area) if preferred_area else None
        placements = sorted(place_variants(Rect(*available), Rect(*original), occupied,
                                           width, height, count=len(variants), gap=3,
                                           preferred=preferred),
                            key=lambda box: (round(box.y0, 3), box.x0))
        # Copy resource dictionaries, never mutate an inherited/shared resource.
        resources = p.Dictionary({k: v for k, v in page.Resources.items()})
        fonts = p.Dictionary({k: v for k, v in resources.get('/Font', {}).items()})
        font_name = '/CPLabel'
        while font_name in fonts:
            font_name += 'X'
        # Embed MuPDF's bundled outline font, avoiding viewer font substitution.
        with fitz.open() as font_doc:
            font_page = font_doc.new_page()
            font_page.insert_font(fontname='CPLabel', fontbuffer=font.buffer)
            with p.open(BytesIO(font_doc.tobytes())) as font_pdf:
                fonts[font_name] = pdf.copy_foreign(font_pdf.pages[0].Resources.Font.CPLabel)
        resources.Font = fonts
        page.Resources = resources
        additions = []
        page_height = engine.doc[0].rect.height
        for variant, label, footprint in zip(variants, labels, placements):
            dx, dy = footprint.x0 - original.x0, original.y0 - footprint.y0
            recipe = ' '.join(_number(v / 100) for v in variant.cmyk).encode()
            drawing = (b'q\n' + state + f'1 0 0 1 {_number(dx)} {_number(dy)} cm\n'.encode()
                       + transform + b'\n' + recipe + b' k\n' + path + b'\nQ\n')
            # The bundled font is CID-keyed CFF: Identity-H expects glyph CIDs,
            # not literal WinAnsi bytes. Its copied ToUnicode map preserves text.
            encoded_label = ''.join(f'{font.has_glyph(ord(char)):04x}' for char in label).encode()
            text = (b'q\n' + state + b'0 0 0 1 k\nBT\n'
                    + f'{font_name} {FONT_SIZE} Tf\n1 0 0 1 {_number(footprint.x0 + .5)} '
                      f'{_number(page_height - footprint.y0 - baseline)} Tm\n'.encode()
                    + b'<' + encoded_label + b'> Tj\nET\nQ\n')
            additions.append(drawing + text)
        addition = b'\n' + b''.join(additions)
        page.contents_add(addition)
        output = BytesIO()
        pdf.save(output)
        result = Andruck(output.getvalue(), tuple(placements), tuple(original), labels, tuple(variants))
        _verify(data, result, addition, path)
        return result
    finally:
        engine.close()


def _verify_other_pages(src, dst):
    _require(len(src.pages) == len(dst.pages), 'Seitenzahl verändert.')
    for index in range(1, len(src.pages)):
        left, right = src.pages[index], dst.pages[index]
        keys = set(left.obj.keys()) - {'/Parent'}
        _require(keys == set(right.obj.keys()) - {'/Parent'} and
                 all(canonical(left.obj[key]) == canonical(right.obj[key]) for key in keys)
                 and canonical(left.Resources) == canonical(right.Resources),
                 f'Unbeteiligte Seite {index + 1} verändert.')


def _verify(source, result, addition, path):
    with p.open(BytesIO(source)) as src, p.open(BytesIO(result.data)) as dst:
        a, b = src.pages[0], dst.pages[0]
        _verify_other_pages(src, dst)
        _require(b.Contents[0].read_bytes() == a.Contents.read_bytes()
                 and b.Contents[1].read_bytes() == addition, 'Content-Prüfung fehlgeschlagen.')
        for key in a.obj.keys():
            if key not in ('/Parent', '/Contents', '/Resources'):
                _require(canonical(a.obj[key]) == canonical(b.obj[key]), f'Seiteneintrag verändert: {key}')
        for key, value in a.Resources.items():
            _require(canonical(value) == canonical(b.Resources[key]), 'Originalressource verändert.')
        # No original Font entry exists in the approved source. The only added
        # resource must be the independent label font.
        _require(set(b.Resources.keys()) - set(a.Resources.keys()) == {'/Font'},
                 'Unerwartete Ressourcenänderung.')
        instructions = p.parse_content_stream(b.Contents[1])
        recipes = [tuple(float(v) * 100 for v in i.operands)
                   for i in instructions if str(i.operator) == 'k']
        _require(len(recipes) == len(result.variants) * 2, 'Farboperatoren unvollständig.')
        for index, variant in enumerate(result.variants):
            _require(all(abs(a-b) < .0001 for a,b in zip(recipes[2*index], variant.cmyk))
                     and recipes[2*index+1] == (0, 0, 0, 100), 'Falsche DeviceCMYK-Rezeptur.')
        # Every copied path is an exact original operator sequence.
        path_instructions = p.parse_content_stream(p.Stream(src, path))
        path_size = len(path_instructions)
        for i, instruction in enumerate(instructions):
            if str(instruction.operator) in ('f', 'f*'):
                _require(p.unparse_content_stream(instructions[i-path_size+1:i+1]) == path,
                         'Originalpfad nicht exakt übernommen.')
    with fitz.open(stream=source, filetype='pdf') as src, fitz.open(stream=result.data, filetype='pdf') as dst:
        before, after = src[0].get_drawings(), dst[0].get_drawings()
        _require(after[:len(before)] == before and len(after) == len(before) + len(result.variants),
                 'Originalvektoren verändert oder Kopien fehlen.')
        original = fitz.Rect(result.original)
        for drawing, footprint in zip(after[len(before):], result.footprints):
            wanted = fitz.Rect(footprint.x0, footprint.y0,
                               footprint.x0 + original.width, footprint.y0 + original.height)
            _require(max(abs(a-b) for a,b in zip(drawing['rect'], wanted)) < .001,
                     'Objektgröße oder Position abweichend.')
        spans = dst[0].get_texttrace()
        _require(len(spans) == len(result.variants), 'Beschriftungen fehlen.')
        for span, label, footprint in zip(spans, result.labels, result.footprints):
            _require(''.join(chr(c[0]) for c in span['chars']) == label,
                     'Beschriftung/Nummer abweichend.')
            _require(fitz.Rect(footprint.x0, footprint.y0, footprint.x1, footprint.y1).contains(fitz.Rect(span['bbox'])),
                     'Beschriftung außerhalb der geprüften Fläche.')


def default_save_path(source):
    source = Path(source)
    number = 1
    while True:
        candidate = source.with_name(f'{source.stem}_COLOR-PICKER_{number:02d}.pdf')
        if not candidate.exists():
            return candidate
        number += 1


def save_andruck(result, target, source):
    target, source = Path(target), Path(source)
    _require(target.resolve() != source.resolve(), 'Die Originaldatei darf nicht überschrieben werden.')
    with target.open('xb') as handle:
        handle.write(result.data)


def default_final_path(source):
    source = Path(source)
    candidate = source.with_name(f'{source.stem}_COLOR.pdf')
    if not candidate.exists():
        return candidate
    number = 1
    while True:
        candidate = source.with_name(f'{source.stem}_COLOR_{number:02d}.pdf')
        if not candidate.exists():
            return candidate
        number += 1


def build_final_color(data, page_number, selected_indices, cmyk):
    """Return the reviewed source with its one proven spot operation as DeviceCMYK."""
    data = bytes(data)
    _require(len(cmyk) == 4 and all(math.isfinite(v) and 0 <= v <= 100 for v in cmyk),
             'Ungültige CMYK-Rezeptur.')
    engine = _open_engine(data)
    try:
        recipe = (' '.join(_number(v / 100) for v in cmyk) + ' k').encode()
        page = engine.pdf.pages[0]
        if qualifies(data):
            _, _, _, _, ops, first, _ = qualified_fill(engine, page_number, selected_indices)
            space = re.escape(ops[first].operands[0].unparse())
            pattern = rb"(?<!\S)" + space + rb"\s+cs\s+1\s+scn(?!\S)"
            stream, count = re.subn(pattern, recipe, page.Contents.read_bytes())
            _require(count == 1, 'Die qualifizierte Volltonoperation ist nicht eindeutig.')
        elif '/ExtGState' in page.Resources:
            _, _, _, path, ops, first, last = clipped_fill(engine, page_number, selected_indices)
            scoped = p.parse_content_stream(engine.pdf.make_stream(b'q ' + recipe + b'\n' + path + b'\nQ'))
            stream = p.unparse_content_stream(ops[:first] + list(scoped) + ops[last:])
        elif '/XObject' in page.Resources:
            stream = final_form_stream(engine, page_number, selected_indices, recipe)
        else:
            _, _, ops, first, last = independent_fill(engine, page_number, selected_indices)
            replacement = p.parse_content_stream(p.Stream(engine.pdf, recipe))
            stream = p.unparse_content_stream(ops[:first] + list(replacement) + ops[last:])
        original_stream = page.Contents.read_bytes()
        page.Contents = engine.pdf.make_stream(stream)
        output = BytesIO()
        engine.pdf.save(output)
        result = output.getvalue()
        _verify_final_color(data, result, original_stream, stream, selected_indices[0])
        return result
    finally:
        engine.close()


def _verify_final_color(source, output, original_stream, changed_stream, selected=None):
    with p.open(BytesIO(source)) as src, p.open(BytesIO(output)) as dst:
        _verify_other_pages(src, dst)
        _require(dst.pages[0].Contents.read_bytes() == changed_stream,
                 'Finale Farbänderung nicht eindeutig gespeichert.')
        for key, value in src.pages[0].Resources.items():
            copied = dst.pages[0].Resources[key]
            if key == '/XObject':
                for name, form in value.items():
                    _require(canonical(form) == canonical(copied[name]), 'Originalform verändert.')
            else:
                _require(canonical(value) == canonical(copied), 'Originalressource verändert.')
        for key in ('/MediaBox', '/CropBox', '/TrimBox', '/ArtBox', '/BleedBox'):
            _require(src.pages[0].obj.get(key) == dst.pages[0].obj.get(key),
                     f'Seitenrahmen verändert: {key}')
    with fitz.open(stream=source, filetype='pdf') as src, fitz.open(stream=output, filetype='pdf') as dst:
        before, after = src[0].get_drawings(), dst[0].get_drawings()
        _require(len(before) == len(after), 'Vektorgeometrie oder übrige Druckobjekte verändert.')
        for index, (left, right) in enumerate(zip(before, after)):
            if selected is not None and index != selected:
                _require(left == right, 'Unbeteiligtes Druckobjekt verändert.')
            _require(left['items'] == right['items'] and left['rect'] == right['rect']
                     and left['type'] == right['type'] and left['closePath'] == right['closePath'],
                     'Vektorgeometrie oder übrige Druckobjekte verändert.')
        _require(src[0].get_pixmap().width == dst[0].get_pixmap().width
                 and src[0].get_pixmap().height == dst[0].get_pixmap().height,
                 'Seitenabmessung verändert.')


def save_final_color(data, target, source):
    target, source = Path(target), Path(source)
    _require(target.resolve() != source.resolve(), 'Die Originaldatei darf nicht überschrieben werden.')
    with tempfile.NamedTemporaryFile(dir=target.parent,suffix='.tmp',delete=False) as handle:
        temp = Path(handle.name)
    try:
        with temp.open('wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name == 'nt':
            os.rename(temp,target)
        else:
            os.link(temp,target)
    finally:
        temp.unlink(missing_ok=True)
