from toolkit.canvas import symbols

# The parts palette.
#
# Each entry declares how a part is drawn, where its pins sit and how the DC solver
# should stamp it. Pin offsets are in world units relative to the part origin and
# are grid multiples (grid = 10), so a placed part always lands on the grid.
#
# stamp values:
#   'resistor'        conductance between its two pins
#   'voltage_source'  fixed potential difference, current solved for
#   'current_source'  fixed current injection
#   'open'            not stamped at all (DC open circuit)
#   'short'           zero-volt source, which also yields the branch current
#   'switch'          short when closed, open when open
#   'led'             piecewise diode: forward drop plus series resistance
#   'ground'          forces its net to node 0

part_library = {
    'resistor': {
        'label': 'Resistor',
        'icon': '⎓',
        'prefix': 'R',
        'default_value': '1k',
        'unit': 'Ω',
        'pins': [(-20, 0), (20, 0)],
        'stamp': 'resistor',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_resistor(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=40, height=13),
    },
    'capacitor': {
        'label': 'Capacitor',
        'icon': '⊣⊢',
        'prefix': 'C',
        'default_value': '100n',
        'unit': 'F',
        'pins': [(-20, 0), (20, 0)],
        'stamp': 'open',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_capacitor(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=40, height=15),
    },
    'inductor': {
        'label': 'Inductor',
        'icon': '⌇',
        'prefix': 'L',
        'default_value': '10m',
        'unit': 'H',
        'pins': [(-20, 0), (20, 0)],
        'stamp': 'short',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_inductor(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=40, height=9),
    },
    'voltage_source': {
        'label': 'DC Source',
        'icon': '⊕',
        'prefix': 'V',
        'default_value': '12',
        'unit': 'V',
        # pin 0 is the negative terminal, pin 1 the positive one
        'pins': [(-30, 0), (30, 0)],
        'stamp': 'voltage_source',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_voltage_source(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=60, radius=13),
    },
    'current_source': {
        'label': 'Current Src',
        'icon': '⊙',
        'prefix': 'I',
        'default_value': '10m',
        'unit': 'A',
        # current is driven out of pin 1
        'pins': [(-30, 0), (30, 0)],
        'stamp': 'current_source',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_current_source(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=60, radius=13),
    },
    'ground': {
        'label': 'Ground',
        'icon': '⏚',
        'prefix': 'GND',
        'default_value': '',
        'unit': '',
        'pins': [(-10, 0)],
        'stamp': 'ground',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_ground(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=20),
    },
    'switch': {
        'label': 'Switch',
        'icon': '⭘',
        'prefix': 'S',
        'default_value': 'open',
        'unit': '',
        'pins': [(-20, 0), (20, 0)],
        'stamp': 'switch',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_switch(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=40,
            closed=is_switch_closed(part)),
    },
    'led': {
        'label': 'LED',
        'icon': '▶|',
        'prefix': 'D',
        'default_value': '2.0',
        'unit': 'V (Vf)',
        # pin 0 anode, pin 1 cathode
        'pins': [(-20, 0), (20, 0)],
        'stamp': 'led',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_led(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=40,
            lit=bool(state and state.get('lit'))),
    },
    'lamp': {
        'label': 'Lamp',
        'icon': '⊗',
        'prefix': 'LP',
        'default_value': '100',
        'unit': 'Ω',
        'pins': [(-30, 0), (30, 0)],
        'stamp': 'resistor',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_lamp(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=60, radius=13,
            lit=bool(state and state.get('lit'))),
    },
    'voltmeter': {
        'label': 'Voltmeter',
        'icon': 'Ⓥ',
        'prefix': 'MV',
        'default_value': '1M',
        'unit': 'Ω',
        'pins': [(-30, 0), (30, 0)],
        'stamp': 'resistor',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_meter(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=60, radius=13, letter='V'),
    },
    'ammeter': {
        'label': 'Ammeter',
        'icon': 'Ⓐ',
        'prefix': 'MA',
        'default_value': '',
        'unit': '',
        'pins': [(-30, 0), (30, 0)],
        'stamp': 'short',
        'draw': lambda canvas, x, y, angle, palette, tags, mirrored, part, state: symbols.draw_meter(
            canvas, x, y, angle, palette, tags=tags, mirrored=mirrored, length=60, radius=13, letter='A'),
    },
}

# Order the palette is presented in
palette_order = [
    'resistor', 'capacitor', 'inductor',
    'voltage_source', 'current_source', 'ground',
    'switch', 'led', 'lamp',
    'voltmeter', 'ammeter',
]


def is_switch_closed(part) -> bool:
    """A switch stores its state as text so it round-trips through the JSON document."""
    if part is None:
        return False
    return str(part.value_text).strip().lower() in ('closed', 'on', '1', 'true')


def default_value_for(kind: str) -> str:
    return part_library.get(kind, {}).get('default_value', '')


def prefix_for(kind: str) -> str:
    return part_library.get(kind, {}).get('prefix', 'U')


def unit_for(kind: str) -> str:
    return part_library.get(kind, {}).get('unit', '')


def label_for(kind: str) -> str:
    return part_library.get(kind, {}).get('label', kind)
