"""Editable single-page artwork made of independently scoped vector fills."""

import math
import pikepdf as p
import fitz


class IsolationError(ValueError):
    """The selected object cannot be isolated with the supported output profiles."""


def require(ok):
    if not ok:
        raise IsolationError(
            "Diese PDF-Konstruktion ist nicht für die isolierte Ausgabe freigegeben."
        )


def editable_page(engine, page_number):
    require(
        page_number == 0
        and len(engine.doc) == 1
        and not engine.pdf.is_encrypted
        and not engine.doc.is_repaired
        and not engine.pdf.check_pdf_syntax()
    )
    page = engine.pdf.pages[0]
    require(
        not any(k in engine.pdf.Root for k in ("/AcroForm", "/Perms", "/OCProperties"))
        and not any(k in page.obj for k in ("/Group", "/Annots", "/UserUnit"))
        and engine.doc[0].rotation == 0
        and list(page.mediabox)[:2] == [0, 0]
        and list(page.cropbox) == list(page.mediabox) == list(page.trimbox)
        and isinstance(page.Contents, p.Stream)
        and "/DefaultCMYK" not in page.Resources.get("/ColorSpace", {})
    )
    return page


def independent_fill(engine, page_number, indices):
    """Trace one paint to its color operands without changing shared color resources."""
    page = editable_page(engine, page_number)
    require(set(page.Resources.keys()) <= {"/ColorSpace", "/ProcSet"})
    ops = list(p.parse_content_stream(page))
    keys = [str(x.operator) for x in ops]
    objects = engine.objects(0)
    indices = tuple(indices)
    require(
        len(indices) == 1 and type(indices[0]) is int and 0 <= indices[0] < len(objects)
    )
    target = indices[0]
    arity = {"re": 4, "m": 2, "l": 2, "h": 0, "c": 6}
    pos = 0
    count = 0
    selected = None
    while pos < len(ops):
        require(keys[pos] == "q" and not ops[pos].operands)
        start = pos + 1
        require(start < len(ops))
        if keys[start] == "k":
            recipe = ops[start].operands
            require(len(recipe) == 4 and all(0 <= float(v) <= 1 for v in recipe))
            path = start + 1
        else:
            require(
                keys[start : start + 2] == ["cs", "scn"]
                and len(ops[start].operands) == 1
                and list(ops[start + 1].operands) == [1]
            )
            path = start + 2
        end = path
        while end < len(ops) and keys[end] in arity:
            require(
                len(ops[end].operands) == arity[keys[end]]
                and all(math.isfinite(float(x)) for x in ops[end].operands)
            )
            end += 1
        require(
            end > path
            and keys[path] in ("m", "re")
            and end + 1 < len(ops)
            and keys[end] in ("f", "f*")
            and keys[end + 1] == "Q"
            and not ops[end].operands
            and not ops[end + 1].operands
            and count < len(objects)
        )
        obj = objects[count]
        require(
            obj.kind == "fill-path"
            and obj.color.kind in ("CMYK", "Separation")
            and obj.color.cmyk is not None
        )
        if count == target:
            selected = (
                fitz.Rect(obj.bounds),
                p.unparse_content_stream(ops[path : end + 1]),
                ops,
                start,
                path,
            )
        count += 1
        pos = end + 2
    require(count == len(objects) and selected is not None)
    return selected


def form_fill(engine, page_number, indices):
    """Prove a single Do invocation of a rectangle-only spot-color Form."""
    from scripts.prove_pdf_isolation import locate

    page = editable_page(engine, page_number)
    require(set(page.Resources.keys()) <= {"/XObject", "/ProcSet"})
    for form in page.Resources.XObject.values():
        require(
            isinstance(form, p.Stream)
            and form.get("/Subtype") == p.Name.Form
            and set(form.keys())
            <= {
                "/Length",
                "/Filter",
                "/DecodeParms",
                "/Type",
                "/Subtype",
                "/BBox",
                "/Matrix",
                "/Resources",
                "/FormType",
            }
            and form.get("/FormType", 1) == 1
            and "/Resources" in form
            and set(form.Resources.keys()) <= {"/ColorSpace", "/ProcSet"}
            and "/DefaultCMYK" not in form.Resources.get("/ColorSpace", {})
        )
    hits = engine.objects(0)
    indices = tuple(indices)
    require(
        len(indices) == 1 and type(indices[0]) is int and 0 <= indices[0] < len(hits)
    )
    hit = hits[indices[0]]
    require(
        hit.kind == "fill-path"
        and hit.color.kind == "Separation"
        and hit.color.cmyk is not None
    )
    pos, _, last, placement, matrix, path = locate(page, hit, engine.doc[0].rect.height)
    return fitz.Rect(hit.bounds), placement + b"\n" + matrix, path, pos, last


def final_form_stream(engine, page_number, indices, recipe):
    """Copy the selected Form, isolating the new ink in its own graphics state."""
    _, _, path, pos, last = form_fill(engine, page_number, indices)
    pdf = engine.pdf
    page = pdf.pages[0]
    page_ops = list(p.parse_content_stream(page))
    name = str(page_ops[pos].operands[0])
    xobjects = p.Dictionary({k: v for k, v in page.Resources.XObject.items()})
    src = xobjects[name]
    form_ops = list(p.parse_content_stream(src))
    length = len(p.parse_content_stream(pdf.make_stream(path)))
    first = last - length + 1
    isolated = p.parse_content_stream(
        pdf.make_stream(b"q " + recipe + b"\n" + path + b"\nQ")
    )
    clone = pdf.make_stream(
        p.unparse_content_stream(
            form_ops[:first] + list(isolated) + form_ops[last + 1 :]
        )
    )
    for key, value in src.items():
        if key not in ("/Length", "/Filter", "/DecodeParms"):
            clone[key] = value
    new_name = "/CPFinal"
    while new_name in xobjects:
        new_name += "X"
    xobjects[new_name] = clone
    resources = p.Dictionary({k: v for k, v in page.Resources.items()})
    resources.XObject = xobjects
    page.Resources = resources
    page_ops[pos] = p.ContentStreamInstruction([p.Name(new_name)], p.Operator("Do"))
    return p.unparse_content_stream(page_ops)
