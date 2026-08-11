from toolkit.workbench.model import document, component, wire

# Ready-made circuits, so a new user has something to press Solve on immediately.
# Coordinates are grid multiples (grid = 10).


def voltage_divider() -> document:
    """12 V across 1k/2k: the tap should read 8 V."""
    doc = document()
    doc.add_component(component('voltage_source', 'V1', 100, 200, '12', rotation=270))
    doc.add_component(component('resistor', 'R1', 220, 170, '1k'))
    doc.add_component(component('resistor', 'R2', 220, 230, '2k'))
    doc.add_component(component('ground', 'GND1', 100, 240, '', rotation=90))
    doc.add_wire(wire([(100, 170), (200, 170)]))
    doc.add_wire(wire([(240, 170), (280, 170), (280, 230), (240, 230)]))
    doc.add_wire(wire([(200, 230), (100, 230)]))
    return doc


def series_parallel_ladder() -> document:
    """10 V into 100 R, feeding 200 R in parallel with 300 R."""
    doc = document()
    doc.add_component(component('voltage_source', 'V1', 100, 200, '10', rotation=270))
    doc.add_component(component('resistor', 'R1', 220, 170, '100'))
    doc.add_component(component('resistor', 'R2', 300, 230, '200', rotation=90))
    doc.add_component(component('resistor', 'R3', 380, 230, '300', rotation=90))
    doc.add_component(component('ground', 'GND1', 100, 240, '', rotation=90))
    doc.add_wire(wire([(100, 170), (200, 170)]))
    doc.add_wire(wire([(240, 170), (300, 170), (380, 170)]))
    doc.add_wire(wire([(300, 170), (300, 210)]))
    doc.add_wire(wire([(380, 170), (380, 210)]))
    doc.add_wire(wire([(300, 250), (300, 300), (380, 300), (380, 250)]))
    doc.add_wire(wire([(300, 300), (100, 300), (100, 230)]))
    return doc


def led_with_series_resistor() -> document:
    """5 V, 330 R and a 2 V LED, with an ammeter in the branch and a switch."""
    doc = document()
    doc.add_component(component('voltage_source', 'V1', 100, 200, '5', rotation=270))
    doc.add_component(component('switch', 'S1', 200, 170, 'closed'))
    doc.add_component(component('resistor', 'R1', 300, 170, '330'))
    doc.add_component(component('ammeter', 'MA1', 400, 230, '', rotation=90))
    doc.add_component(component('led', 'D1', 400, 320, '2.0', rotation=90))
    doc.add_component(component('ground', 'GND1', 100, 240, '', rotation=90))
    doc.add_wire(wire([(100, 170), (180, 170)]))
    doc.add_wire(wire([(220, 170), (280, 170)]))
    doc.add_wire(wire([(320, 170), (400, 170), (400, 200)]))
    doc.add_wire(wire([(400, 260), (400, 300)]))
    doc.add_wire(wire([(400, 340), (400, 380), (100, 380), (100, 230)]))
    return doc


example_circuits = [
    ('Voltage Divider', voltage_divider),
    ('Series / Parallel Ladder', series_parallel_ladder),
    ('LED + Series Resistor', led_with_series_resistor),
]
