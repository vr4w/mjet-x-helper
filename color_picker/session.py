"""Small, local persistence layer for an unfinished Color-Picker session."""
from __future__ import annotations

from hashlib import sha256
import math
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def session_path(config=None):
    configured = (config or {}).get('color_picker_session_path')
    return Path(configured).expanduser() if configured else Path.home() / '.mjet-x-helper' / 'color_picker_session.json'


def load_session(path=None):
    target = Path(path or session_path())
    try:
        value = json.loads(target.read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else None
    except (FileNotFoundError, OSError, ValueError, TypeError):
        return None


def save_session(data, path=None):
    target = Path(path or session_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile('w', encoding='utf-8', dir=target.parent,
                                prefix=f'.{target.name}.', delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target


def clear_session(path=None):
    try:
        Path(path or session_path()).unlink()
    except FileNotFoundError:
        pass

def valid_selection(saved, source, pages):
    """Validate versions with or without proof digest before restoring Tk state."""
    def recipe(values):
        return (isinstance(values, (tuple, list)) and len(values) == 4
                and all(type(v) in (float, int) and math.isfinite(v) and 0 <= v <= 100 for v in values))

    page = saved.get('page', 0)
    indices = saved.get('selected_indices')
    rows = saved.get('variants')
    area = saved.get('preferred_area')
    round_number = saved.get('andruck_number', 0)
    if (saved.get('source_sha256') != sha256(source).hexdigest()
            or type(page) is not int or not 0 <= page < pages
            or not isinstance(indices, list) or not indices
            or not all(type(i) is int and i >= 0 for i in indices)
            or len(set(indices)) != len(indices)
            or not isinstance(rows, list) or len(rows) not in (12, 24)
            or type(round_number) is not int or round_number < 0):
        return False
    pending = saved.get('pending_round', max(1, round_number))
    if type(pending) is not int or pending < 1:
        return False
    if area is not None and not valid_rect(area):
        return False
    if saved.get('base_cmyk') is not None and not recipe(saved['base_cmyk']):
        return False
    number = saved.get('selected_number', 1)
    if type(number) is not int or not 1 <= number <= len(rows):
        return False
    if saved.get('andruck_path') is not None and not isinstance(saved['andruck_path'], str):
        return False
    return all(isinstance(row, dict) and row.get('number') == i
               and isinstance(row.get('label'), str) and isinstance(row.get('group'), str)
               and recipe(row.get('cmyk')) for i, row in enumerate(rows, 1)) and (
                   len({tuple(row['cmyk']) for row in rows}) == len(rows))


def valid_rect(area):
    return (isinstance(area, (tuple, list)) and len(area) == 4
            and all(type(v) in (float, int) and math.isfinite(v) for v in area)
            and area[0] < area[2] and area[1] < area[3])

def export_session(data, path):
    """Serialize first; an existing named snapshot is never replaced."""
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    with Path(path).open('x', encoding='utf-8') as out:
        out.write(text)
