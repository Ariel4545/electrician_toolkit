import pytest

from toolkit.workbench.model import document, component, wire
from toolkit.workbench.netlist import build_netlist
from toolkit.workbench.solver import solve_dc, annotate_lit_parts, led_series_ohms
from toolkit.workbench import examples


def source_and_ground(doc, volts='12'):
    """A vertical source at x=100 with its negative terminal grounded."""
    doc.add_component(component('voltage_source', 'V1', 100, 200, volts, rotation=270))
    doc.add_component(component('ground', 'GND1', 100, 240, '', rotation=90))
    return doc


class TestKnownCircuits:
    def test_voltage_divider(self):
        doc = examples.voltage_divider()
        result = solve_dc(doc)
        assert result.ok, result.error

        nets = build_netlist(doc)
        assert result.voltage_of(nets.net_of('V1', 1)) == pytest.approx(12.0)
        assert result.voltage_of(nets.net_of('R1', 1)) == pytest.approx(8.0)
        assert result.voltage_of(nets.ground_net) == pytest.approx(0.0)

    def test_divider_currents_and_power(self):
        doc = examples.voltage_divider()
        result = solve_dc(doc)
        expected_current = 12.0 / 3000.0
        # Sign follows each part's own pin 0 -> pin 1 axis, and R2 is placed with
        # pin 0 at the ground end, so its reported current is negative. The
        # magnitude is the same series current, and the KCL test below proves the
        # signs are mutually consistent.
        assert result.current_of('R1') == pytest.approx(expected_current)
        assert abs(result.current_of('R2')) == pytest.approx(expected_current)
        assert result.part_results['R1']['power'] == pytest.approx(expected_current ** 2 * 1000)
        assert result.part_results['R2']['power'] == pytest.approx(expected_current ** 2 * 2000)

    def test_series_parallel_ladder(self):
        doc = examples.series_parallel_ladder()
        result = solve_dc(doc)
        assert result.ok, result.error

        nets = build_netlist(doc)
        # 100 R in series with 200||300 = 120 R
        expected_mid = 10.0 * 120.0 / 220.0
        assert result.voltage_of(nets.net_of('R1', 1)) == pytest.approx(expected_mid)
        assert result.current_of('R2') == pytest.approx(expected_mid / 200.0)
        assert result.current_of('R3') == pytest.approx(expected_mid / 300.0)
        # the parallel branch currents must add up to the series current
        assert result.current_of('R1') == pytest.approx(
            result.current_of('R2') + result.current_of('R3'))

    def test_kirchhoff_current_law_holds_at_every_node(self):
        doc = examples.series_parallel_ladder()
        result = solve_dc(doc)
        nets = build_netlist(doc)

        totals = {}
        for ref_des, info in result.part_results.items():
            for pin_index, sign in ((0, -1.0), (1, +1.0)):
                net_id = nets.net_of(ref_des, pin_index)
                if net_id is None or net_id == nets.ground_net:
                    continue
                totals[net_id] = totals.get(net_id, 0.0) + sign * info['current']
        for net_id, total in totals.items():
            assert total == pytest.approx(0.0, abs=1e-9), f'KCL violated at net {net_id}'

    def test_current_source_into_a_resistor(self):
        doc = source_and_ground(document())
        doc.remove([doc.component_by_ref('V1')])
        doc.add_component(component('current_source', 'I1', 100, 200, '10m', rotation=270))
        doc.add_component(component('resistor', 'R1', 200, 200, '1k', rotation=90))
        doc.add_wire(wire([(100, 170), (200, 170), (200, 180)]))
        doc.add_wire(wire([(200, 220), (200, 290), (100, 290), (100, 230)]))

        result = solve_dc(doc)
        assert result.ok, result.error
        nets = build_netlist(doc)
        assert result.voltage_of(nets.net_of('R1', 0)) == pytest.approx(10.0, rel=1e-5)

    def test_ammeter_reports_the_branch_current(self):
        doc = source_and_ground(document(), '5')
        doc.add_component(component('ammeter', 'MA1', 200, 170, ''))
        doc.add_component(component('resistor', 'R1', 300, 200, '250', rotation=90))
        doc.add_wire(wire([(100, 170), (170, 170)]))
        doc.add_wire(wire([(230, 170), (300, 170), (300, 180)]))
        doc.add_wire(wire([(300, 220), (300, 290), (100, 290), (100, 230)]))

        result = solve_dc(doc)
        assert result.ok, result.error
        assert abs(result.current_of('MA1')) == pytest.approx(5.0 / 250.0)
        # an ammeter is a short, so it drops nothing
        assert result.part_results['MA1']['voltage'] == pytest.approx(0.0, abs=1e-9)


class TestComponentModels:
    def _series_part_circuit(self, kind, value, volts='10'):
        doc = source_and_ground(document(), volts)
        doc.add_component(component(kind, 'X1', 200, 170, value))
        doc.add_component(component('resistor', 'R1', 300, 200, '100', rotation=90))
        doc.add_wire(wire([(100, 170), (180, 170)]))
        doc.add_wire(wire([(220, 170), (300, 170), (300, 180)]))
        doc.add_wire(wire([(300, 220), (300, 290), (100, 290), (100, 230)]))
        return doc

    def test_capacitor_is_open_at_dc(self):
        result = solve_dc(self._series_part_circuit('capacitor', '100n'))
        assert result.ok, result.error
        assert result.current_of('R1') == pytest.approx(0.0, abs=1e-9)

    def test_inductor_is_a_short_at_dc(self):
        result = solve_dc(self._series_part_circuit('inductor', '10m'))
        assert result.ok, result.error
        assert result.current_of('R1') == pytest.approx(10.0 / 100.0)

    @pytest.mark.parametrize('state, conducts', [
        ('open', False), ('closed', True), ('on', True), ('1', True), ('OFF', False),
    ])
    def test_switch_states(self, state, conducts):
        result = solve_dc(self._series_part_circuit('switch', state))
        assert result.ok, result.error
        expected = 10.0 / 100.0 if conducts else 0.0
        assert result.current_of('R1') == pytest.approx(expected, abs=1e-9)

    def test_lamp_behaves_as_a_resistor_and_lights(self):
        doc = source_and_ground(document(), '12')
        doc.add_component(component('lamp', 'LP1', 250, 200, '100', rotation=90))
        doc.add_wire(wire([(100, 170), (250, 170)]))
        doc.add_wire(wire([(250, 230), (250, 290), (100, 290), (100, 230)]))
        result = solve_dc(doc)
        annotate_lit_parts(doc, result)
        assert result.ok, result.error
        assert abs(result.current_of('LP1')) == pytest.approx(12.0 / 100.0)
        assert result.part_results['LP1']['lit']

    def test_zero_ohm_resistor_is_treated_as_a_wire(self):
        doc = source_and_ground(document(), '5')
        doc.add_component(component('resistor', 'R0', 200, 170, '0'))
        doc.add_component(component('resistor', 'R1', 300, 200, '50', rotation=90))
        doc.add_wire(wire([(100, 170), (180, 170)]))
        doc.add_wire(wire([(220, 170), (300, 170), (300, 180)]))
        doc.add_wire(wire([(300, 220), (300, 290), (100, 290), (100, 230)]))
        result = solve_dc(doc)
        assert result.ok, result.error
        assert result.current_of('R1') == pytest.approx(5.0 / 50.0)


class TestLed:
    def led_circuit(self, volts, reversed_led=False, series='330', vf='2.0'):
        doc = source_and_ground(document(), volts)
        doc.add_component(component('resistor', 'R1', 200, 170, series))
        doc.add_component(component('led', 'D1', 300, 200, vf,
                                    rotation=270 if reversed_led else 90))
        doc.add_wire(wire([(100, 170), (180, 170)]))
        doc.add_wire(wire([(220, 170), (300, 170), (300, 180)]))
        doc.add_wire(wire([(300, 220), (300, 290), (100, 290), (100, 230)]))
        return doc

    def test_forward_biased_led_conducts(self):
        doc = self.led_circuit('5')
        result = solve_dc(doc)
        annotate_lit_parts(doc, result)
        assert result.ok, result.error
        # (5 - 2) across 330 R plus the modelled series resistance
        assert result.current_of('D1') == pytest.approx(3.0 / (330 + led_series_ohms))
        assert result.part_results['D1']['lit']

    def test_reverse_biased_led_blocks(self):
        doc = self.led_circuit('5', reversed_led=True)
        result = solve_dc(doc)
        assert result.ok, result.error
        assert result.current_of('D1') == pytest.approx(0.0, abs=1e-9)
        assert not result.part_results['D1']['lit']

    def test_supply_below_the_forward_drop_leaves_it_dark(self):
        doc = self.led_circuit('1.5')
        result = solve_dc(doc)
        assert result.ok, result.error
        assert not result.part_results['D1']['lit']

    def test_higher_forward_drop_means_less_current(self):
        low = solve_dc(self.led_circuit('5', vf='1.8')).current_of('D1')
        high = solve_dc(self.led_circuit('5', vf='3.0')).current_of('D1')
        assert low > high > 0

    def test_led_example_circuit(self):
        doc = examples.led_with_series_resistor()
        result = solve_dc(doc)
        annotate_lit_parts(doc, result)
        assert result.ok, result.error
        assert result.part_results['D1']['lit']
        assert result.current_of('MA1') == pytest.approx(3.0 / (330 + led_series_ohms))

        # opening the switch stops everything
        doc.component_by_ref('S1').value_text = 'open'
        result = solve_dc(doc)
        assert result.current_of('MA1') == pytest.approx(0.0, abs=1e-9)


class TestFailureModes:
    def test_empty_document(self):
        result = solve_dc(document())
        assert not result.ok
        assert 'place some components' in result.error.lower()

    def test_missing_ground(self):
        doc = document()
        doc.add_component(component('voltage_source', 'V1', 100, 200, '5', rotation=270))
        doc.add_component(component('resistor', 'R1', 200, 170, '1k'))
        result = solve_dc(doc)
        assert not result.ok
        assert 'ground' in result.error.lower()

    def test_contradictory_sources_are_reported_not_silently_averaged(self):
        doc = document()
        doc.add_component(component('voltage_source', 'V1', 100, 200, '5', rotation=270))
        doc.add_component(component('voltage_source', 'V2', 200, 200, '9', rotation=270))
        doc.add_component(component('ground', 'GND1', 100, 240, '', rotation=90))
        doc.add_wire(wire([(100, 170), (200, 170)]))
        doc.add_wire(wire([(100, 230), (200, 230)]))
        result = solve_dc(doc)
        assert not result.ok
        assert 'unique solution' in result.error

    def test_floating_subcircuit_still_solves_the_rest(self):
        doc = examples.voltage_divider()
        doc.add_component(component('resistor', 'R9', 800, 800, '1k'))
        result = solve_dc(doc)
        assert result.ok, result.error
        nets = build_netlist(doc)
        assert result.voltage_of(nets.net_of('R1', 1)) == pytest.approx(8.0)
        assert result.warnings

    def test_a_missing_value_does_not_crash_the_solve(self):
        doc = examples.voltage_divider()
        doc.component_by_ref('R1').value_text = ''
        result = solve_dc(doc)
        assert result.ok or result.error

    def test_single_pin_parts_report_no_branch_current(self):
        result = solve_dc(examples.voltage_divider())
        assert 'GND1' not in result.part_results

    def test_open_switch_leaks_no_more_than_gmin(self):
        doc = examples.led_with_series_resistor()
        doc.component_by_ref('S1').value_text = 'open'
        result = solve_dc(doc)
        # the conditioning conductance must stay far below anything real
        assert abs(result.current_of('V1')) < 1e-9
