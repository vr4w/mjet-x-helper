"""PDF work in a separate process. Only immutable inputs and finished pixels cross over."""
import fitz
from .andruck import build_andruck
from .color_variants import round_variants


def render_proof(data, page, hit, area, base, number, rows, zoom):
    variants = rows if rows is not None else round_variants(base, number)
    result = build_andruck(data, page, [hit], variants, preferred_area=area)
    with fitz.open(stream=result.data,filetype='pdf') as proof:
        image = proof[page].get_pixmap(matrix=fitz.Matrix(zoom,zoom),alpha=False).tobytes('ppm')
    return result,image
