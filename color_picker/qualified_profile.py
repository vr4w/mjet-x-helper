"""Eligibility and operation checks for historically qualified fixed inputs.

The allowlist contains opaque qualification identifiers. Artwork, ink names,
recipes, file names and paths are obtained from the open document at runtime.
"""
from hashlib import sha256

import fitz
import pikepdf as p

from .vector_profile import IsolationError


QUALIFIED = frozenset((
    "f07811055638efdca969ec60ea68b99d50bc61a0eb5944b7b1ad93154b50b495",
    "a009060b1592e587f0016a1a8071cbdad05821052d20eeab384a282b950759fd",
))
QUALIFIED_OPERATION = "e84f61e5270a052492a29b0ce952b63483e94a9a0e99aa1fad1428e30dc71388"


def qualifies(data):
    return _identifier(b"MJET-X evaluated input v1", data) in QUALIFIED


def _identifier(domain, data):
    return sha256(domain + bytes(1) + sha256(data).digest()).hexdigest()


def require(condition):
    if not condition:
        raise IsolationError("Bitte ausschließlich den qualifizierten Füllpfad auswählen.")


def qualified_fill(engine, page_number, indices):
    require(page_number == 0 and qualifies(engine.data) and len(indices) == 1)
    page = engine.pdf.pages[0]
    objects = engine.objects(0)
    index = indices[0]
    require(type(index) is int and 0 <= index < len(objects))
    target = objects[index]
    require(target.kind == "fill-path" and target.color.kind == "Separation")
    require(sum(o.color.name == target.color.name for o in objects) == 1)
    ops = list(p.parse_content_stream(page))
    keys = [str(op.operator) for op in ops]
    require(keys[:4] == ["q", "re", "W", "n"] and keys.count("W") == 1 and "W*" not in keys)
    for start, key in enumerate(keys):
        if key != "cs" or keys[start:start + 5] != ["cs", "scn", "gs", "q", "cm"]:
            continue
        space = page.Resources.ColorSpace[ops[start].operands[0]]
        if space[0] != p.Name.Separation or str(space[1])[1:] != target.color.name:
            continue
        end = start + 5
        while end < len(ops) and keys[end] in ("m", "l", "c", "h"):
            end += 1
        require(keys[end:end + 2] == ["f", "Q"])
        require(_identifier(b"MJET-X evaluated operation v1",
                            p.unparse_content_stream(ops[start:end + 2])) == QUALIFIED_OPERATION)
        gs = page.Resources.ExtGState[ops[start + 2].operands[0]]
        require(not gs.op and not gs.OP and gs.OPM == 1 and gs.ca == gs.CA == 1
                and gs.BM == p.Name.Normal and gs.SMask == p.Name("/None"))
        return (fitz.Rect(target.bounds), p.unparse_content_stream(ops[1:4] + [ops[start + 2]]) + b"\n",
                p.unparse_content_stream([ops[start + 4]]), p.unparse_content_stream(ops[start + 5:end + 1]),
                ops, start, start + 2)
    require(False)
