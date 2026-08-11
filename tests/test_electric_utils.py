import math

import pytest

from toolkit.utils.electric_utils import (
    awg_reference_map, awg_order_desc, get_awg_label, parse_awg_label,
    round_up_breaker_amps, find_nearest_e24, e24_base_series,
    get_ohms_per_1000ft, phase_multiplier,
    compute_drop_values, compute_max_one_way_length_for_target,
    safe_float,
)


class TestAwgLabels:
    @pytest.mark.parametrize('value, label', [
        (14, '14'), (12, '12'), (0, '0'), (-1, '2/0'), (-2, '3/0'), (-3, '4/0'),
    ])
    def test_label_round_trip(self, value, label):
        assert get_awg_label(value) == label
        assert parse_awg_label(label) == value

    def test_every_table_entry_round_trips(self):
        for value in awg_reference_map:
            assert parse_awg_label(get_awg_label(value)) == value

    def test_order_runs_from_thinnest_to_thickest(self):
        assert awg_order_desc[0] == 14
        assert awg_order_desc[-1] == -3
        # thicker conductor means lower resistance
        resistances = [awg_reference_map[v]['ohms_per_1000ft_cu'] for v in awg_order_desc]
        assert resistances == sorted(resistances, reverse=True)

    def test_aluminium_is_more_resistive_than_copper(self):
        for value, row in awg_reference_map.items():
            assert row['ohms_per_1000ft_al'] > row['ohms_per_1000ft_cu'], value


class TestBreakers:
    @pytest.mark.parametrize('current, expected', [
        (0, 15), (12, 15), (15, 15), (15.1, 20), (23, 25), (99, 100), (200, 200),
    ])
    def test_rounds_up_to_a_standard_size(self, current, expected):
        assert round_up_breaker_amps(current) == expected

    def test_beyond_the_table_returns_the_largest(self):
        assert round_up_breaker_amps(10_000) == 200


class TestE24:
    @pytest.mark.parametrize('target, expected', [
        (1000, 1000.0), (4700, 4700.0), (4600, 4700.0), (3.2, 3.3),
        (1.05, 1.0), (91_000, 91_000.0),
    ])
    def test_snaps_to_the_nearest_preferred_value(self, target, expected):
        assert find_nearest_e24(target) == pytest.approx(expected)

    def test_non_positive_input_falls_back_to_the_first_value(self):
        assert find_nearest_e24(0) == e24_base_series[0]
        assert find_nearest_e24(-5) == e24_base_series[0]

    def test_every_preferred_value_snaps_to_itself(self):
        for decade in (1, 10, 1000, 100_000):
            for base in e24_base_series:
                value = base * decade
                assert find_nearest_e24(value) == pytest.approx(value)


class TestVoltageDrop:
    def test_phase_multiplier(self):
        assert phase_multiplier('Single-phase') == 2.0
        assert phase_multiplier('Three-phase') == pytest.approx(math.sqrt(3.0))

    def test_material_selects_the_right_column(self):
        assert get_ohms_per_1000ft(12, 'Copper') == awg_reference_map[12]['ohms_per_1000ft_cu']
        assert get_ohms_per_1000ft(12, 'Aluminum') == awg_reference_map[12]['ohms_per_1000ft_al']

    def test_known_single_phase_run(self):
        # 12 AWG copper, 100 ft one way, 20 A, unity PF on a 120 V system
        drop_v, drop_pct, resistance = compute_drop_values(120, 20, 100, 12, 'Copper',
                                                          'Single-phase', 1.0)
        expected_r = awg_reference_map[12]['ohms_per_1000ft_cu'] / 1000.0 * 100
        assert resistance == pytest.approx(expected_r)
        assert drop_v == pytest.approx(2 * 20 * expected_r)
        assert drop_pct == pytest.approx(drop_v / 120 * 100)

    def test_three_phase_uses_root_three(self):
        single, _pct, _r = compute_drop_values(400, 10, 100, 10, 'Copper', 'Single-phase', 1.0)
        three, _pct, _r = compute_drop_values(400, 10, 100, 10, 'Copper', 'Three-phase', 1.0)
        assert three / single == pytest.approx(math.sqrt(3.0) / 2.0)

    def test_drop_scales_with_length_and_current(self):
        base, _p, _r = compute_drop_values(120, 10, 100, 12, 'Copper', 'Single-phase', 1.0)
        double_length, _p, _r = compute_drop_values(120, 10, 200, 12, 'Copper', 'Single-phase', 1.0)
        double_current, _p, _r = compute_drop_values(120, 20, 100, 12, 'Copper', 'Single-phase', 1.0)
        assert double_length == pytest.approx(2 * base)
        assert double_current == pytest.approx(2 * base)

    def test_zero_system_voltage_gives_zero_percent_not_a_crash(self):
        _v, pct, _r = compute_drop_values(0, 20, 100, 12, 'Copper', 'Single-phase', 1.0)
        assert pct == 0.0

    @pytest.mark.parametrize('phase', ['Single-phase', 'Three-phase'])
    @pytest.mark.parametrize('material', ['Copper', 'Aluminum'])
    def test_max_length_inverts_the_drop_formula(self, phase, material):
        drop_v, drop_pct, _r = compute_drop_values(240, 15, 150, 10, material, phase, 1.0)
        recovered = compute_max_one_way_length_for_target(240, 15, 10, material, phase,
                                                          1.0, drop_pct)
        assert recovered == pytest.approx(150.0)

    @pytest.mark.parametrize('current, target', [(0, 3.0), (-1, 3.0), (10, 0), (10, -2)])
    def test_max_length_rejects_unusable_inputs(self, current, target):
        assert compute_max_one_way_length_for_target(120, current, 12, 'Copper',
                                                     'Single-phase', 1.0, target) is None


class TestSafeFloat:
    @pytest.mark.parametrize('text, expected', [('1.5', 1.5), ('  7 ', 7.0), ('-3', -3.0)])
    def test_parses_plain_numbers(self, text, expected):
        assert safe_float(text) == expected

    @pytest.mark.parametrize('text', ['', '   ', None, 'abc', '4k7'])
    def test_returns_none_rather_than_raising(self, text):
        assert safe_float(text) is None
