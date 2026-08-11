import math

import pytest

from toolkit.utils.parsing import parse_value, format_value


class TestParseValue:
    @pytest.mark.parametrize('text, expected', [
        ('0', 0.0),
        ('220', 220.0),
        ('2.5', 2.5),
        ('-47', -47.0),
        ('1e-9', 1e-9),
        ('1.5E3', 1500.0),
    ])
    def test_plain_numbers(self, text, expected):
        assert parse_value(text) == pytest.approx(expected)

    @pytest.mark.parametrize('text, expected', [
        ('1k', 1e3),
        ('4.7k', 4700.0),
        ('1K', 1e3),
        ('2M', 2e6),
        ('1G', 1e9),
        ('1T', 1e12),
        ('5m', 5e-3),
        ('2.2u', 2.2e-6),
        ('2.2µ', 2.2e-6),
        ('100n', 100e-9),
        ('10p', 10e-12),
        ('1f', 1e-15),
        ('1meg', 1e6),
    ])
    def test_si_suffixes(self, text, expected):
        assert parse_value(text) == pytest.approx(expected)

    def test_case_distinguishes_mega_from_milli(self):
        assert parse_value('1M') == pytest.approx(1e6)
        assert parse_value('1m') == pytest.approx(1e-3)

    @pytest.mark.parametrize('text, expected', [
        ('4R7', 4.7),
        ('1k2', 1200.0),
        ('1K2', 1200.0),
        ('2M2', 2.2e6),
        ('4M7', 4.7e6),
        ('0R5', 0.5),
    ])
    def test_resistor_notation(self, text, expected):
        assert parse_value(text) == pytest.approx(expected)

    @pytest.mark.parametrize('text, expected', [
        ('120V', 120.0),
        ('10A', 10.0),
        ('47Ω', 47.0),
        ('47 ohm', 47.0),
        ('47 Ohm', 47.0),
        ('60Hz', 60.0),
        ('5 volt', 5.0),
    ])
    def test_units_are_stripped(self, text, expected):
        assert parse_value(text) == pytest.approx(expected)

    def test_whitespace_is_tolerated(self):
        assert parse_value('  4.7k  ') == pytest.approx(4700.0)

    @pytest.mark.parametrize('text', ['', '   ', 'abc', 'k', '--5'])
    def test_bad_input_raises_without_a_default(self, text):
        with pytest.raises(ValueError):
            parse_value(text)

    @pytest.mark.parametrize('text', ['', 'abc', 'k'])
    def test_default_is_returned_instead_of_raising(self, text):
        assert parse_value(text, default=1.5) == 1.5

    def test_numeric_input_passes_through(self):
        assert parse_value(12) == 12.0
        assert parse_value(1.25) == 1.25

    def test_zero_default_is_honoured(self):
        # a falsy default must not be mistaken for "no default given"
        assert parse_value('', default=0.0) == 0.0


class TestFormatValue:
    @pytest.mark.parametrize('value, unit, expected', [
        (0, 'Ω', '0 Ω'),
        (1, 'Ω', '1 Ω'),
        (4.7, 'Ω', '4.7 Ω'),
        (1500, 'Hz', '1.5 kHz'),
        (4700, 'Ω', '4.7 kΩ'),
        (2.2e6, 'Ω', '2.2 MΩ'),
        (1e9, 'Ω', '1 GΩ'),
        (1e12, 'Ω', '1 TΩ'),
        (0.5, 'A', '500 mA'),
        (2.2e-6, 'F', '2.2 µF'),
        (100e-9, 'F', '100 nF'),
        (1e-12, 'F', '1 pF'),
    ])
    def test_si_formatting(self, value, unit, expected):
        assert format_value(value, unit) == expected

    def test_negative_values_keep_their_sign(self):
        assert format_value(-4700, 'Ω') == '-4.7 kΩ'

    def test_unit_may_be_omitted(self):
        assert format_value(4700) == '4.7k'

    @pytest.mark.parametrize('text', ['4.7k', '2.2u', '1M', '330', '10n'])
    def test_round_trips_through_parse_value(self, text):
        original = parse_value(text)
        assert parse_value(format_value(original)) == pytest.approx(original)

    def test_precision_is_configurable(self):
        assert format_value(1234.5678, 'Ω', precision=6) == '1.23457 kΩ'

    def test_non_finite_input_does_not_raise(self):
        # the formatter is used in live redraws, so it must never throw
        assert isinstance(format_value(float('nan'), 'Ω'), str)
        assert isinstance(format_value(math.inf, 'Ω'), str)
