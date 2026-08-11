import math
import customtkinter as ctk
from tkinter import messagebox

# Single SI formatter for the whole toolkit. It lives in utils.parsing; the two
# names are re-exported here so the existing format_si_unit call sites are unchanged.
from toolkit.utils.parsing import format_value as format_value
from toolkit.utils.parsing import format_si_unit as format_si_unit

app_title_text = 'Electrician Toolkit (CustomTkinter)'

awg_reference_map = {
    # ohms per 1000 ft at ~20°C (approx.)
    # awg: { 'area_mm2': y, 'ohms_per_1000ft_cu': a, 'ohms_per_1000ft_al': b, 'ampacity_est_a': c }
    14: {'area_mm2': 2.08, 'ohms_per_1000ft_cu': 2.525, 'ohms_per_1000ft_al': 4.016, 'ampacity_est_a': 15},
    12: {'area_mm2': 3.31, 'ohms_per_1000ft_cu': 1.588, 'ohms_per_1000ft_al': 2.525, 'ampacity_est_a': 20},
    10: {'area_mm2': 5.26, 'ohms_per_1000ft_cu': 0.999, 'ohms_per_1000ft_al': 1.588, 'ampacity_est_a': 30},
    8:  {'area_mm2': 8.37, 'ohms_per_1000ft_cu': 0.6282, 'ohms_per_1000ft_al': 0.999, 'ampacity_est_a': 40},
    6:  {'area_mm2': 13.3, 'ohms_per_1000ft_cu': 0.3953, 'ohms_per_1000ft_al': 0.6282, 'ampacity_est_a': 55},
    4:  {'area_mm2': 21.1, 'ohms_per_1000ft_cu': 0.2485, 'ohms_per_1000ft_al': 0.3953, 'ampacity_est_a': 70},
    3:  {'area_mm2': 26.7, 'ohms_per_1000ft_cu': 0.1970, 'ohms_per_1000ft_al': 0.3133, 'ampacity_est_a': 85},
    2:  {'area_mm2': 33.6, 'ohms_per_1000ft_cu': 0.1563, 'ohms_per_1000ft_al': 0.2485, 'ampacity_est_a': 95},
    1:  {'area_mm2': 42.4, 'ohms_per_1000ft_cu': 0.1239, 'ohms_per_1000ft_al': 0.1970, 'ampacity_est_a': 110},
    0:  {'area_mm2': 53.5, 'ohms_per_1000ft_cu': 0.0983, 'ohms_per_1000ft_al': 0.1563, 'ampacity_est_a': 125},
    -1: {'area_mm2': 67.4, 'ohms_per_1000ft_cu': 0.0779, 'ohms_per_1000ft_al': 0.1239, 'ampacity_est_a': 150},  # 2/0
    -2: {'area_mm2': 85.0, 'ohms_per_1000ft_cu': 0.0618, 'ohms_per_1000ft_al': 0.0983, 'ampacity_est_a': 175},  # 3/0
    -3: {'area_mm2': 107.2,'ohms_per_1000ft_cu': 0.0490, 'ohms_per_1000ft_al': 0.0779, 'ampacity_est_a': 200},  # 4/0
}
awg_order_desc = sorted(awg_reference_map.keys(), reverse=True)

band_color_table = [
    ('Black', 0, 1, None),
    ('Brown', 1, 10, '±1%'),
    ('Red', 2, 100, '±2%'),
    ('Orange', 3, 1_000, None),
    ('Yellow', 4, 10_000, None),
    ('Green', 5, 100_000, '±0.5%'),
    ('Blue', 6, 1_000_000, '±0.25%'),
    ('Violet', 7, 10_000_000, '±0.1%'),
    ('Gray', 8, 100_000_000, '±0.05%'),
    ('White', 9, 1_000_000_000, None),
    ('Gold', None, 0.1, '±5%'),
    ('Silver', None, 0.01, '±10%'),
]

common_breakers_a = [15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 125, 150, 175, 200]

# E24 series base decade (1.0 .. 9.1), used by the divider solver and the workbench
e24_base_series = [
    1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4,
    2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2,
    6.8, 7.5, 8.2, 9.1
]


def get_awg_label(awg_value: int) -> str:
    label_map = {-1: '2/0', -2: '3/0', -3: '4/0'}
    return str(awg_value) if awg_value >= 0 else label_map.get(awg_value, f'?({awg_value})')


def parse_awg_label(text_value: str) -> int:
    reverse_map = {'2/0': -1, '3/0': -2, '4/0': -3}
    if text_value in reverse_map:
        return reverse_map[text_value]
    return int(text_value)


def find_nearest_e24(target_ohms: float) -> float:
    """
    Snap an arbitrary resistance to the closest E24 preferred value in its decade.
    """
    if target_ohms <= 0:
        return e24_base_series[0]
    decade_value = 10 ** int(math.floor(math.log10(target_ohms)))
    normalized_value = target_ohms / decade_value
    closest_base = min(e24_base_series, key=lambda base_value: abs(base_value - normalized_value))
    return closest_base * decade_value


def safe_float(text_value: str):
    text_clean = (text_value or '').strip()
    if not text_clean:
        return None
    try:
        return float(text_clean)
    except Exception:
        return None


def show_error_dialog(message_text: str):
    messagebox.showerror('Input Error', message_text)


def copy_text_to_clipboard(window_root: ctk.CTk, text_value: str):
    try:
        window_root.clipboard_clear()
        window_root.clipboard_append(text_value)
        messagebox.showinfo('Copied', 'Results copied to clipboard.')
    except Exception:
        pass


def round_up_breaker_amps(requested_current_a: float) -> int:
    for breaker_value in common_breakers_a:
        if requested_current_a <= breaker_value:
            return breaker_value
    return common_breakers_a[-1]


def get_ohms_per_1000ft(awg_value: int, material_name: str) -> float:
    row = awg_reference_map[awg_value]
    return row['ohms_per_1000ft_cu'] if material_name == 'Copper' else row['ohms_per_1000ft_al']


def phase_multiplier(phase_name: str) -> float:
    # 2 for single-phase 2-wire (out-and-back), sqrt(3) for 3φ line-to-line
    return 2.0 if phase_name == 'Single-phase' else math.sqrt(3.0)


def compute_drop_values(system_voltage_v: float, load_current_a: float, length_one_way_ft: float,
                        awg_value: int, material_name: str, phase_name: str, power_factor_value: float):
    """
    Return (drop volts, drop percent, one-way line resistance) for a conductor run.
    """
    ohm_per_1000ft_value = get_ohms_per_1000ft(awg_value, material_name)
    resistance_one_way_ohm = (ohm_per_1000ft_value / 1000.0) * length_one_way_ft
    k_phase = phase_multiplier(phase_name)
    drop_volts_value = k_phase * load_current_a * resistance_one_way_ohm
    # Note: Proper drop includes reactance; if unavailable, PF scaling is a rough proxy.
    drop_volts_value *= max(0.0, min(1.0, power_factor_value or 1.0))
    drop_percent_value = (drop_volts_value / system_voltage_v) * 100.0 if system_voltage_v else 0.0
    return drop_volts_value, drop_percent_value, resistance_one_way_ohm


def compute_max_one_way_length_for_target(system_voltage_v: float, load_current_a: float, awg_value: int,
                                          material_name: str, phase_name: str, power_factor_value: float,
                                          target_drop_percent: float):
    """
    Invert the drop formula to estimate the maximum one-way length meeting a target drop percent.
    Returns None if inputs are not suitable.
    """
    try:
        if load_current_a <= 0 or target_drop_percent <= 0:
            return None
        ohm_per_1000ft_value = get_ohms_per_1000ft(awg_value, material_name)
        k_phase = phase_multiplier(phase_name)
        pf = max(0.0, min(1.0, power_factor_value or 1.0))
        # target drop volts
        vd_target_v = (target_drop_percent / 100.0) * system_voltage_v
        # vd = k * I * R_one_way * pf, with R_one_way = (ohms_per_1000ft/1000)*L1
        # Solve for L1:
        denom = k_phase * load_current_a * (ohm_per_1000ft_value / 1000.0) * (pf if pf > 0 else 1e-12)
        if denom <= 0:
            return None
        length_ft = vd_target_v / denom
        # Sanity clamp to avoid absurd values if pf ~ 0
        return max(0.0, float(length_ft))
    except Exception:
        return None
