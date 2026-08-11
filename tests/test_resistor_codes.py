import pytest

from toolkit.utils.resistor_codes import (
    digit_colors, multiplier_colors,
    color_names, digit_from_name, mult_from_name, tol_from_name, hex_from_name,
    decode_bands, bands_for_value, compute_bands_from_value,
    decode_smd, format_ohms_si, tolerance_bounds,
    eia96_codes, eia96_multipliers,
)


class TestColourTables:
    def test_digit_colours_are_zero_to_nine_in_order(self):
        assert [value for _n, _h, value in digit_colors] == list(range(10))

    def test_lookups_by_name(self):
        assert digit_from_name('Black') == 0
        assert digit_from_name('White') == 9
        assert digit_from_name('Gold') is None          # not a digit colour
        assert mult_from_name('Red') == pytest.approx(100)
        assert mult_from_name('Gold') == pytest.approx(0.1)
        assert tol_from_name('Gold') == pytest.approx(0.05)
        assert tol_from_name('None') == pytest.approx(0.20)

    def test_colour_names_helper(self):
        assert color_names(digit_colors)[0] == 'Black'
        assert len(color_names(multiplier_colors)) == len(multiplier_colors)

    def test_swatches(self):
        assert hex_from_name('Red') == '#FF0000'
        assert hex_from_name('None') == ''              # nothing to draw
        assert hex_from_name('not a colour') == '#333'


class TestDecodeBands:
    @pytest.mark.parametrize('bands, ohms, tolerance', [
        (['Brown', 'Black', 'Red', 'Gold'], 1000.0, 0.05),
        (['Yellow', 'Violet', 'Red', 'Gold'], 4700.0, 0.05),
        (['Brown', 'Black', 'Black', 'Gold'], 10.0, 0.05),
        (['Red', 'Red', 'Silver', 'Silver'], 0.22, 0.10),
    ])
    def test_four_band(self, bands, ohms, tolerance):
        value, tol = decode_bands(bands)
        assert value == pytest.approx(ohms)
        assert tol == pytest.approx(tolerance)

    @pytest.mark.parametrize('bands, ohms, tolerance', [
        (['Brown', 'Black', 'Black', 'Brown', 'Brown'], 1000.0, 0.01),
        (['Red', 'Violet', 'Black', 'Black', 'Brown'], 270.0, 0.01),
        (['Yellow', 'Violet', 'Black', 'Red', 'Brown'], 47000.0, 0.01),
    ])
    def test_five_band(self, bands, ohms, tolerance):
        value, tol = decode_bands(bands)
        assert value == pytest.approx(ohms)
        assert tol == pytest.approx(tolerance)

    def test_six_band_reads_like_five_band_plus_tempco(self):
        five = decode_bands(['Brown', 'Black', 'Black', 'Brown', 'Brown'])
        six = decode_bands(['Brown', 'Black', 'Black', 'Brown', 'Brown', 'Red'])
        assert six == five

    @pytest.mark.parametrize('bands', [
        [], ['Brown'], ['Brown', 'Black'], ['Brown', 'Black', 'Red'],
        ['Brown', 'Black', 'Red', 'Gold', 'Brown', 'Red', 'Red'],
    ])
    def test_unsupported_band_counts_raise(self, bands):
        with pytest.raises(ValueError):
            decode_bands(bands)

    def test_incomplete_selection_raises(self):
        with pytest.raises(ValueError):
            decode_bands(['Gold', 'Black', 'Red', 'Gold'])   # Gold is not a digit


class TestReverseLookup:
    @pytest.mark.parametrize('ohms, bands, expected', [
        (4700, 4, ['Yellow', 'Violet', 'Red', 'Gold']),
        (1000, 4, ['Brown', 'Black', 'Red', 'Gold']),
        (10, 4, ['Brown', 'Black', 'Black', 'Gold']),
    ])
    def test_four_band_reverse(self, ohms, bands, expected):
        assert bands_for_value(ohms, bands, '5%') == expected

    def test_five_band_reverse_has_a_tolerance_band(self):
        names = bands_for_value(4700, 5, '1%')
        assert len(names) == 5
        assert names[-1] == 'Brown'

    def test_six_band_reverse_pads_the_tempco_band(self):
        names = bands_for_value(4700, 6, '1%')
        assert len(names) == 6
        assert names[-1] == 'None'

    @pytest.mark.parametrize('ohms', [10, 47, 220, 1000, 4700, 100000, 2.2e6])
    @pytest.mark.parametrize('bands', [4, 5])
    def test_reverse_then_forward_returns_the_original(self, ohms, bands):
        names = bands_for_value(ohms, bands, '5%')
        value, _tol = decode_bands(names)
        assert value == pytest.approx(ohms)

    def test_unknown_tolerance_text_falls_back_to_gold(self):
        assert bands_for_value(4700, 4, 'not a tolerance')[-1] == 'Gold'

    def test_non_positive_value_returns_nothing(self):
        assert compute_bands_from_value(0, 4) == ([], 0.0)
        assert compute_bands_from_value(-10, 5) == ([], 0.0)


class TestSmdCodes:
    @pytest.mark.parametrize('code, ohms, tolerance', [
        ('103', 10000.0, '±5%'),
        ('220', 22.0, '±5%'),
        ('472', 4700.0, '±5%'),
        ('000', 0.0, '±5%'),
    ])
    def test_three_digit(self, code, ohms, tolerance):
        value, tol, _desc = decode_smd(code)
        assert value == pytest.approx(ohms)
        assert tol == tolerance

    @pytest.mark.parametrize('code, ohms', [
        ('4702', 47000.0), ('1001', 1000.0), ('1000', 100.0), ('1002', 10000.0),
    ])
    def test_four_digit(self, code, ohms):
        value, tol, _desc = decode_smd(code)
        assert value == pytest.approx(ohms)
        assert tol == '±1%'

    @pytest.mark.parametrize('code, ohms', [
        ('01C', 10000.0),    # 01 -> 100, C -> x100
        ('96A', 976.0),      # 96 -> 976, A -> x1
        ('01Y', 1.0),        # Y -> x0.01
        ('50D', 324000.0),   # 50 -> 324, D -> x1000
    ])
    def test_eia96(self, code, ohms):
        value, tol, desc = decode_smd(code)
        assert value == pytest.approx(ohms)
        assert tol == '±1%'
        assert 'EIA-96' in desc

    def test_eia96_is_case_insensitive(self):
        assert decode_smd('01c')[0] == pytest.approx(decode_smd('01C')[0])

    def test_eia96_table_is_complete(self):
        assert len(eia96_codes) == 96
        assert set(eia96_multipliers) == set('YXABCDEF')

    @pytest.mark.parametrize('code, ohms', [('4R7', 4.7), ('R47', 0.47), ('0R5', 0.5)])
    def test_r_decimal_notation(self, code, ohms):
        assert decode_smd(code)[0] == pytest.approx(ohms)

    def test_explicit_mode_restricts_the_interpretation(self):
        # 103 is a valid 3-digit code but not a 4-digit one
        assert decode_smd('103', '3-Digit')[0] == pytest.approx(10000.0)
        assert decode_smd('103', '4-Digit') is None

    @pytest.mark.parametrize('code', ['', '   ', 'ZZZ', 'hello', '99Q'])
    def test_unknown_codes_return_none(self, code):
        assert decode_smd(code) is None


class TestFormatting:
    @pytest.mark.parametrize('ohms, expected', [
        (None, '—'),
        (4.7, '4.7 Ω'),
        (470, '470 Ω'),
        (4700, '4.7 kΩ'),
        (2.2e6, '2.2 MΩ'),
        (1e9, '1 GΩ'),
        (0.05, '50 mΩ'),
    ])
    def test_format_ohms_si(self, ohms, expected):
        assert format_ohms_si(ohms) == expected

    def test_tolerance_bounds(self):
        low, high = tolerance_bounds(1000, 0.05)
        assert low == pytest.approx(950.0)
        assert high == pytest.approx(1050.0)

    def test_tolerance_bounds_of_zero_tolerance(self):
        assert tolerance_bounds(1000, 0.0) == (1000.0, 1000.0)
