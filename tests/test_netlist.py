import pytest

from toolkit.workbench.model import document, component, wire
from toolkit.workbench.netlist import build_netlist, find_floating_nets


def divider_document():
    """12 V source, 1k over 2k, ground on the source's negative terminal."""
    doc = document()
    doc.add_component(component('voltage_source', 'V1', 100, 200, '12', rotation=270))
    doc.add_component(component('resistor', 'R1', 220, 170, '1k'))
    doc.add_component(component('resistor', 'R2', 220, 230, '2k'))
    doc.add_component(component('ground', 'GND1', 100, 240, '', rotation=90))
    doc.add_wire(wire([(100, 170), (200, 170)]))
    doc.add_wire(wire([(240, 170), (280, 170), (280, 230), (240, 230)]))
    doc.add_wire(wire([(200, 230), (100, 230)]))
    return doc


class TestPinGeometry:
    def test_unrotated_pins_sit_at_the_declared_offsets(self):
        part = component('resistor', 'R1', 100, 100)
        assert part.pin_positions() == [(80.0, 100.0), (120.0, 100.0)]

    @pytest.mark.parametrize('rotation, expected', [
        (0, [(80.0, 100.0), (120.0, 100.0)]),
        (90, [(100.0, 80.0), (100.0, 120.0)]),
        (180, [(120.0, 100.0), (80.0, 100.0)]),
        (270, [(100.0, 120.0), (100.0, 80.0)]),
    ])
    def test_rotation(self, rotation, expected):
        part = component('resistor', 'R1', 100, 100, rotation=rotation)
        assert part.pin_positions() == expected

    def test_mirroring_swaps_the_two_ends(self):
        part = component('resistor', 'R1', 100, 100, mirrored=True)
        assert part.pin_positions() == [(120.0, 100.0), (80.0, 100.0)]

    def test_rotation_wraps_around(self):
        a = component('resistor', 'R1', 100, 100, rotation=450)
        b = component('resistor', 'R1', 100, 100, rotation=90)
        assert a.pin_positions() == b.pin_positions()

    def test_pins_stay_on_the_grid(self):
        for rotation in (0, 90, 180, 270):
            part = component('voltage_source', 'V1', 100, 100, rotation=rotation)
            for x, y in part.pin_positions():
                assert x % 10 == 0 and y % 10 == 0


class TestNetExtraction:
    def test_divider_has_three_nets(self):
        result = build_netlist(divider_document())
        assert len(result.nets) == 3
        assert result.ground_net is not None
        assert not result.warnings

    def test_pins_joined_by_a_wire_share_a_net(self):
        result = build_netlist(divider_document())
        # R1's right pin and R2's right pin are joined by the tap wire
        assert result.net_of('R1', 1) == result.net_of('R2', 1)
        # and neither is the source's positive net
        assert result.net_of('R1', 1) != result.net_of('V1', 1)

    def test_pins_touching_directly_share_a_net(self):
        doc = document()
        doc.add_component(component('resistor', 'R1', 100, 100))
        doc.add_component(component('resistor', 'R2', 140, 100))   # R1 pin1 == R2 pin0
        result = build_netlist(doc)
        assert result.net_of('R1', 1) == result.net_of('R2', 0)

    def test_a_wire_polyline_is_a_single_net(self):
        doc = document()
        doc.add_component(component('resistor', 'R1', 100, 100))
        doc.add_component(component('resistor', 'R2', 100, 300))
        doc.add_wire(wire([(120, 100), (200, 100), (200, 300), (120, 300)]))
        result = build_netlist(doc)
        assert result.net_of('R1', 1) == result.net_of('R2', 1)

    def test_separate_wires_stay_separate(self):
        doc = document()
        doc.add_component(component('resistor', 'R1', 100, 100))
        doc.add_component(component('resistor', 'R2', 100, 300))
        doc.add_wire(wire([(120, 100), (200, 100)]))
        doc.add_wire(wire([(120, 300), (200, 300)]))
        result = build_netlist(doc)
        assert result.net_of('R1', 1) != result.net_of('R2', 1)

    def test_multiple_ground_symbols_collapse_to_one_reference(self):
        doc = document()
        doc.add_component(component('resistor', 'R1', 100, 100))
        doc.add_component(component('resistor', 'R2', 100, 300))
        doc.add_component(component('ground', 'GND1', 90, 100, '', rotation=180))
        doc.add_component(component('ground', 'GND2', 90, 300, '', rotation=180))
        result = build_netlist(doc)
        # both grounds end up on the same net even though no wire joins them
        assert result.net_of('GND1', 0) == result.net_of('GND2', 0) == result.ground_net


class TestDiagnostics:
    def test_missing_ground_is_reported(self):
        doc = divider_document()
        doc.remove([doc.component_by_ref('GND1')])
        result = build_netlist(doc)
        assert result.ground_net is None
        assert any('No ground' in w for w in result.warnings)

    def test_dangling_pin_is_reported(self):
        doc = divider_document()
        doc.add_component(component('resistor', 'R9', 600, 600, '1k'))
        result = build_netlist(doc)
        assert any('R9' in w and 'not connected' in w for w in result.warnings)

    def test_net_with_no_path_to_ground_is_reported(self):
        doc = divider_document()
        # a resistor pair off on its own, connected to each other but not to ground
        doc.add_component(component('resistor', 'R8', 600, 600, '1k'))
        doc.add_component(component('resistor', 'R9', 680, 600, '1k'))
        doc.add_wire(wire([(620, 600), (660, 600)]))
        result = build_netlist(doc)
        floating = find_floating_nets(doc, result)
        assert floating
        assert any('no DC path to ground' in w for w in result.warnings)

    def test_a_healthy_circuit_has_no_floating_nets(self):
        doc = divider_document()
        result = build_netlist(doc)
        assert find_floating_nets(doc, result) == set()

    def test_an_open_switch_does_not_float_a_node_that_still_reaches_ground(self):
        # The node between the switch and the resistor still has a DC path to
        # ground through the resistor itself, so it is at 0 V, not floating.
        doc = self._switched_branch('open')
        result = build_netlist(doc)
        assert find_floating_nets(doc, result) == set()

    def test_an_open_switch_floats_a_stub_with_no_other_return_path(self):
        doc = self._switched_branch('open', dead_end=True)
        result = build_netlist(doc)
        assert find_floating_nets(doc, result), 'the stub behind an open switch should float'

        doc.component_by_ref('S1').value_text = 'closed'
        result = build_netlist(doc)
        # closing the switch reconnects the stub to the source, hence to ground
        assert find_floating_nets(doc, result) == set()

    def _switched_branch(self, state, dead_end=False):
        doc = document()
        doc.add_component(component('voltage_source', 'V1', 100, 200, '5', rotation=270))
        doc.add_component(component('switch', 'S1', 200, 170, state))
        doc.add_component(component('resistor', 'R1', 300, 200, '1k', rotation=90))
        doc.add_component(component('ground', 'GND1', 100, 240, '', rotation=90))
        doc.add_wire(wire([(100, 170), (180, 170)]))
        doc.add_wire(wire([(220, 170), (300, 170), (300, 180)]))
        if not dead_end:
            doc.add_wire(wire([(300, 220), (300, 290), (100, 290), (100, 230)]))
        else:
            doc.add_wire(wire([(100, 230), (100, 290)]))
        return doc


class TestDocument:
    def test_ref_des_allocation_reuses_freed_numbers(self):
        doc = document()
        for _ in range(3):
            doc.add_component(component('resistor', doc.next_ref_des('R'), 0, 0))
        assert [c.ref_des for c in doc.components] == ['R1', 'R2', 'R3']
        doc.remove([doc.component_by_ref('R2')])
        assert doc.next_ref_des('R') == 'R2'

    def test_prefixes_are_numbered_independently(self):
        doc = document()
        doc.add_component(component('resistor', doc.next_ref_des('R'), 0, 0))
        assert doc.next_ref_des('C') == 'C1'

    def test_json_round_trip_preserves_everything(self):
        import json
        original = divider_document()
        restored = document.from_dict(json.loads(json.dumps(original.to_dict())))
        assert len(restored.components) == len(original.components)
        assert len(restored.wires) == len(original.wires)
        for before, after in zip(original.components, restored.components):
            assert (before.kind, before.ref_des, before.x, before.y,
                    before.value_text, before.rotation, before.mirrored) == \
                   (after.kind, after.ref_des, after.x, after.y,
                    after.value_text, after.rotation, after.mirrored)

    def test_value_text_is_preserved_exactly(self):
        part = component('resistor', 'R1', 0, 0, '4k7')
        assert part.value_text == '4k7'
        assert part.value() == pytest.approx(4700.0)
        restored = component.from_dict(part.to_dict())
        assert restored.value_text == '4k7'

    def test_unparseable_value_falls_back_to_the_default(self):
        part = component('resistor', 'R1', 0, 0, 'not a number')
        assert part.value(default=None) is None
        assert part.value(default=7.0) == 7.0

    def test_unknown_component_kinds_are_skipped_on_load(self):
        data = divider_document().to_dict()
        data['components'].append({'kind': 'flux_capacitor', 'ref_des': 'FC1', 'x': 0, 'y': 0})
        restored = document.from_dict(data)
        assert restored.component_by_ref('FC1') is None
        assert len(restored.components) == 4

    def test_bounds_cover_every_item(self):
        doc = divider_document()
        min_x, min_y, max_x, max_y = doc.bounds()
        for part in doc.components:
            assert min_x <= part.x <= max_x and min_y <= part.y <= max_y

    def test_empty_document(self):
        doc = document()
        assert doc.is_empty()
        assert doc.bounds() is None
