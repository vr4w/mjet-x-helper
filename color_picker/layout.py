"""Conservative, bounded placement of labeled rectangles in PDF coordinates."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    def overlaps(self, other):
        return self.x0 < other.x1 and other.x0 < self.x1 and self.y0 < other.y1 and other.y0 < self.y1

    def contains(self, other):
        return self.x0 <= other.x0 and other.x1 <= self.x1 and self.y0 <= other.y0 and other.y1 <= self.y1


def place_variants(page, original, occupied, width, height, count=12, gap=4, preferred=None):
    """Place footprint rectangles; caller includes labels and all obstacles.

    Raises instead of producing an incomplete placement. Rectangles must use
    the same coordinate space and include any required safety margins.
    """
    if (width <= 0 or height <= 0 or gap < 0 or count < 0
            or not all(math.isfinite(x) for x in (width, height, gap))):
        raise ValueError('Ungültige Abmessungen')
    obstacles = list(occupied) + [original]
    free = [page]
    for obstacle in obstacles:
        free = _subtract(free, _expand(obstacle, gap))
    result = []
    envelope = original
    for _ in range(count):
        candidates = []
        for space in free:
            if space.x1 - space.x0 < width or space.y1 - space.y0 < height:
                continue
            xs = {space.x0, space.x1 - width,
                  max(space.x0, min(space.x1 - width, original.x0))}
            ys = {space.y0, space.y1 - height,
                  max(space.y0, min(space.y1 - height, original.y0))}
            if preferred is not None:
                xs.update((max(space.x0, min(space.x1 - width, preferred.x0)),
                           max(space.x0, min(space.x1 - width, preferred.x1 - width)),
                           max(space.x0, min(space.x1 - width, (preferred.x0 + preferred.x1 - width) / 2))))
                ys.update((max(space.y0, min(space.y1 - height, preferred.y0)),
                           max(space.y0, min(space.y1 - height, preferred.y1 - height)),
                           max(space.y0, min(space.y1 - height, (preferred.y0 + preferred.y1 - height) / 2))))
            for x in xs:
                for y in ys:
                    box = Rect(x, y, x + width, y + height)
                    combined = Rect(min(envelope.x0, x), min(envelope.y0, y),
                                    max(envelope.x1, box.x1), max(envelope.y1, box.y1))
                    area = (combined.x1 - combined.x0) * (combined.y1 - combined.y0)
                    distance = ((x + width/2 - (original.x0 + original.x1)/2)**2
                                + (y + height/2 - (original.y0 + original.y1)/2)**2)
                    preference = 0 if preferred is None or preferred.contains(box) else 1
                    candidates.append((preference, area, distance, y, x, box, combined))
        if not candidates:
            raise ValueError('Nicht genug freie Fläche für alle Varianten und Beschriftungen')
        chosen_item = min(candidates, key=lambda item: item[:5])
        chosen, envelope = chosen_item[5:]
        result.append(chosen)
        free = _subtract(free, _expand(chosen, gap))
    return result


def _expand(rect, gap):
    return Rect(rect.x0-gap, rect.y0-gap, rect.x1+gap, rect.y1+gap)


def _subtract(spaces, obstacle):
    # Maximal free rectangles keep the search tied to actual obstacle edges,
    # rather than crossing hundreds of unrelated X/Y coordinates on busy PDFs.
    remaining = set()
    for space in spaces:
        if not space.overlaps(obstacle):
            remaining.add(space)
            continue
        parts = (Rect(space.x0, space.y0, obstacle.x0, space.y1),
                 Rect(obstacle.x1, space.y0, space.x1, space.y1),
                 Rect(space.x0, space.y0, space.x1, obstacle.y0),
                 Rect(space.x0, obstacle.y1, space.x1, space.y1))
        for part in parts:
            if (part.x1 > part.x0 and part.y1 > part.y0
                    and part.x0 >= space.x0 and part.x1 <= space.x1
                    and part.y0 >= space.y0 and part.y1 <= space.y1):
                remaining.add(part)
    return [rect for rect in sorted(remaining, key=lambda r: (r.y0, r.x0, r.y1, r.x1))
            if not any(other != rect and other.x0 <= rect.x0 and other.y0 <= rect.y0
                       and other.x1 >= rect.x1 and other.y1 >= rect.y1 for other in remaining)]
