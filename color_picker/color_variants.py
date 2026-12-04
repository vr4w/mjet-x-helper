"""Deterministic, bounded CMYK suggestions for the local Color-Picker preview."""
from dataclasses import dataclass, replace


CHANNELS = ('C', 'M', 'Y', 'K')


@dataclass(frozen=True)
class ColorVariant:
    number: int
    label: str
    group: str
    cmyk: tuple[int, int, int, int]
    original: bool = False


def _clamp(value):
    return max(0, min(100, int(round(value))))


def _apply(base, deltas):
    return tuple(_clamp(value + deltas[index]) for index, value in enumerate(base))


def _variation(base, active, sign=1, amount=1):
    deltas = [0, 0, 0, 0]
    if active:
        for index in active:
            deltas[index] = sign * amount
    else:
        # A neutral white has no existing ink channel. K is the least surprising
        # neutral axis for a visible screen suggestion, never a machine setting.
        deltas[3] = sign * amount
    return _apply(base, deltas)


def _direction(base, direction, step):
    c, m, y, k = base
    delta = [0, 0, 0, 0]
    active_color = [i for i, value in enumerate(base[:3]) if value > 0]
    if direction == 'warm':
        if m > 0:
            delta[1] += step
        if y > 0:
            delta[2] += step
        if c > 0:
            delta[0] -= step
    elif direction == 'cool':
        if c > 0:
            delta[0] += step
        if m > 0:
            delta[1] -= step
        if y > 0:
            delta[2] -= step
    elif direction == 'strong':
        for index in active_color:
            delta[index] += step
        if not active_color and k > 0:
            delta[3] += step
    elif direction == 'soft':
        for index in active_color:
            delta[index] -= step
        if not active_color and k > 0:
            delta[3] -= step
    elif direction == 'dark':
        if k < 100:
            delta[3] += step
        else:
            for index in active_color:
                delta[index] += step
    return _apply(base, delta)


def _fallbacks(base, active, step):
    results = []
    axes = active or [3]
    for level in range(1, 30):
        for axis in axes:
            for sign in (-1, 1):
                deltas = [0, 0, 0, 0]
                deltas[axis] = sign * level * step
                candidate = _apply(base, deltas)
                if candidate != base and candidate not in results:
                    results.append(candidate)
        # Combined active channels create larger but still character-preserving
        # steps when single-channel bounds would leave too few choices.
        for left in range(len(axes)):
            for right in range(left + 1, len(axes)):
                for signs in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                    deltas = [0, 0, 0, 0]
                    deltas[axes[left]] = signs[0] * level * step
                    deltas[axes[right]] = signs[1] * level * step
                    candidate = _apply(base, deltas)
                    if candidate != base and candidate not in results:
                        results.append(candidate)
        if len(results) >= 60:
            return results
    return results


def generate_variants(cmyk, step=5, count=12):
    """Return bounded, unique suggestions using only multiples of ``step``.

    Labels describe a controlled direction, not a color-management guarantee.
    """
    if len(cmyk) != 4:
        raise ValueError('CMYK braucht vier Werte')
    step = int(step)
    if step <= 0 or count <= 0:
        raise ValueError('Schrittweite muss positiv sein')
    base = tuple(_clamp(value) for value in cmyk)
    active = [index for index, value in enumerate(base) if value > 0]
    proposals = [
        ('Ausgangsrezeptur', 'Ausgangsrezeptur', base, True),
        ('Heller', 'Helligkeit', _variation(base, active, -1, step)),
        ('Heller, deutlich', 'Helligkeit', _variation(base, active, -1, step * 2)),
        ('Dunkler', 'Helligkeit', _direction(base, 'dark', step)),
        ('Dunkler, kräftig', 'Helligkeit', _variation(base, active, 1, step * 2)),
        ('Wärmer', 'Farbcharakter', _direction(base, 'warm', step)),
        ('Kühler', 'Farbcharakter', _direction(base, 'cool', step)),
        ('Kräftiger', 'Sättigung', _direction(base, 'strong', step)),
        ('Dezenter', 'Sättigung', _direction(base, 'soft', step)),
        ('Warm und kräftig', 'Kombination', _apply(_direction(base, 'warm', step), [step if i < 3 and base[i] > 0 else 0 for i in range(4)])),
        ('Kühl und dezent', 'Kombination', _apply(_direction(base, 'cool', step), [-step if i < 3 and base[i] > 0 else 0 for i in range(4)])),
        ('Kontrastreich', 'Kombination', _direction(base, 'dark', step)),
    ]
    unique = []
    seen = set()
    for label, group, candidate, *original in proposals:
        if candidate in seen or not _uses_step(base, candidate, step):
            continue
        seen.add(candidate)
        unique.append(ColorVariant(len(unique) + 1, label, group, candidate, bool(original and original[0])))
    for candidate in _fallbacks(base, active, step):
        if len(unique) >= count:
            break
        if candidate in seen or not _uses_step(base, candidate, step):
            continue
        seen.add(candidate)
        unique.append(ColorVariant(len(unique) + 1, 'Tonwertstufe', 'Weitere Abstufung', candidate))
    # Pure extremes can mathematically have fewer than twelve distinct bounded
    # recipes without adding a new colorant. Return the maximum honest set.
    return unique[:count]


def _uses_step(base, candidate, step):
    return all((candidate[index] - base[index]) % step == 0 for index in range(4))


def round_variants(base, round_number):
    count = 24 if round_number == 1 else 12
    step = 5 if round_number == 1 else (2 if round_number == 2 else 1)
    rows = generate_variants(base, step=step, count=count)
    if len(rows) < count:
        used = {row.cmyk for row in rows}
        for finer in generate_variants(base, step=1, count=count):
            if finer.cmyk not in used:
                rows.append(replace(finer, number=len(rows) + 1))
                used.add(finer.cmyk)
                if len(rows) == count:
                    break
    if len(rows) != count:
        raise ValueError('Für diese Rezeptur fehlen eindeutige Farbvarianten.')
    return rows
