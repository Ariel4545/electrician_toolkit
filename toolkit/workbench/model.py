import math
from typing import List, Optional

from toolkit.utils.parsing import parse_value

# Schematic document model. Coordinates are in world units and always land on the
# grid; the canvas applies zoom and pan on top, so the document never changes when
# the view does.

document_format_version = 1


class component:
    """
    One placed part: what it is, where it sits and what it is worth.

    `value_text` keeps whatever the user typed ('4k7', '2.2k', '12'); parse_value
    turns it into a number on demand, so the entry round-trips exactly.
    """

    def __init__(self, kind: str, ref_des: str, x: float, y: float,
                 value_text: str = '', rotation: int = 0, mirrored: bool = False):
        self.kind = kind
        self.ref_des = ref_des
        self.x = float(x)
        self.y = float(y)
        self.value_text = value_text
        self.rotation = int(rotation) % 360
        self.mirrored = bool(mirrored)

    def value(self, default: Optional[float] = None) -> Optional[float]:
        try:
            return parse_value(self.value_text)
        except Exception:
            return default

    def pin_offsets(self):
        from toolkit.workbench.library import part_library
        return part_library[self.kind]['pins']

    def pin_positions(self) -> List[tuple]:
        """
        Absolute world coordinates of each pin, after rotation and mirroring.
        Kept on the grid by construction: offsets are grid multiples and rotation
        is a multiple of 90 degrees.
        """
        radians = math.radians(self.rotation)
        cos_a, sin_a = math.cos(radians), math.sin(radians)
        points = []
        for offset_x, offset_y in self.pin_offsets():
            local_x = -offset_x if self.mirrored else offset_x
            rotated_x = local_x * cos_a - offset_y * sin_a
            rotated_y = local_x * sin_a + offset_y * cos_a
            points.append((round(self.x + rotated_x, 6), round(self.y + rotated_y, 6)))
        return points

    def bounds(self, margin: float = 24.0):
        xs = [self.x] + [p[0] for p in self.pin_positions()]
        ys = [self.y] + [p[1] for p in self.pin_positions()]
        return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin

    def to_dict(self) -> dict:
        return {
            'kind': self.kind,
            'ref_des': self.ref_des,
            'x': self.x,
            'y': self.y,
            'value_text': self.value_text,
            'rotation': self.rotation,
            'mirrored': self.mirrored,
        }

    @staticmethod
    def from_dict(data: dict) -> 'component':
        return component(
            kind=data['kind'],
            ref_des=data.get('ref_des', '?'),
            x=data.get('x', 0),
            y=data.get('y', 0),
            value_text=data.get('value_text', ''),
            rotation=data.get('rotation', 0),
            mirrored=data.get('mirrored', False),
        )

    def __repr__(self):
        return f'<component {self.ref_des} {self.kind} at ({self.x}, {self.y})>'


class wire:
    """A polyline connecting grid points. Two wires touching at a point are one net."""

    def __init__(self, points=None):
        self.points = [(float(px), float(py)) for px, py in (points or [])]

    def segments(self):
        return list(zip(self.points, self.points[1:]))

    def bounds(self, margin: float = 8.0):
        if not self.points:
            return None
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin

    def to_dict(self) -> dict:
        return {'points': [list(p) for p in self.points]}

    @staticmethod
    def from_dict(data: dict) -> 'wire':
        return wire([tuple(p) for p in data.get('points', [])])

    def __repr__(self):
        return f'<wire {len(self.points)} points>'


class document:
    """The whole schematic: components plus wires, with save/load."""

    def __init__(self):
        self.components: List[component] = []
        self.wires: List[wire] = []

    # ---------- editing ----------
    def add_component(self, part) -> component:
        self.components.append(part)
        return part

    def add_wire(self, new_wire) -> wire:
        self.wires.append(new_wire)
        return new_wire

    def remove(self, items) -> None:
        wanted = set(id(item) for item in items)
        self.components = [c for c in self.components if id(c) not in wanted]
        self.wires = [w for w in self.wires if id(w) not in wanted]

    def next_ref_des(self, prefix: str) -> str:
        """Lowest unused number for a prefix, so deleting R2 frees R2 again."""
        used = set()
        for part in self.components:
            if part.ref_des.startswith(prefix):
                suffix = part.ref_des[len(prefix):]
                if suffix.isdigit():
                    used.add(int(suffix))
        number = 1
        while number in used:
            number += 1
        return f'{prefix}{number}'

    def component_by_ref(self, ref_des: str) -> Optional[component]:
        for part in self.components:
            if part.ref_des == ref_des:
                return part
        return None

    def is_empty(self) -> bool:
        return not self.components and not self.wires

    def bounds(self):
        """World rectangle enclosing everything, or None when the sheet is empty."""
        boxes = [part.bounds() for part in self.components]
        boxes += [w.bounds() for w in self.wires if w.bounds() is not None]
        if not boxes:
            return None
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))

    # ---------- persistence ----------
    def to_dict(self) -> dict:
        return {
            'format': 'electrician_toolkit_workbench',
            'version': document_format_version,
            'components': [c.to_dict() for c in self.components],
            'wires': [w.to_dict() for w in self.wires],
        }

    @staticmethod
    def from_dict(data: dict) -> 'document':
        from toolkit.workbench.library import part_library
        loaded = document()
        for entry in data.get('components', []):
            # skip parts this build does not know rather than failing the whole load
            if entry.get('kind') in part_library:
                loaded.add_component(component.from_dict(entry))
        for entry in data.get('wires', []):
            loaded.add_wire(wire.from_dict(entry))
        return loaded

    def copy(self) -> 'document':
        """Deep copy, used for the undo stack."""
        return document.from_dict(self.to_dict())
