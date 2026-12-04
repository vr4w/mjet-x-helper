"""Small independent fills with a spot ink, a hole and a same-ink control."""

from io import BytesIO
import pikepdf as p


def vector_sample():
    with p.Pdf.new() as pdf:
        page = pdf.add_blank_page(page_size=(510, 420))
        fn = p.Dictionary(
            FunctionType=2,
            Domain=[0, 1],
            N=1,
            C0=[0, 0, 0, 0],
            C1=[0, 0.36, 0.96, 0.22],
        )
        page.Resources = p.Dictionary(
            ColorSpace=p.Dictionary(
                Brand=[p.Name.Separation, p.Name("/DG-Orange"), p.Name.DeviceCMYK, fn]
            )
        )
        page.Contents = pdf.make_stream(
            b"q /Brand cs 1 scn 70 240 30 25 re 77 247 16 11 re f* Q\n"
            b"q /Brand cs 1 scn 325 240 30 25 re f Q\n"
            b"q 1 .2 0 0 k 220 70 24 24 re f Q\n"
        )
        out = BytesIO()
        pdf.save(out)
        return out.getvalue()
