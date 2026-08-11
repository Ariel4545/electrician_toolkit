import re
from typing import Optional, List, Tuple

# Colour tables aligned with common resistor standards.
# Each entry is (name, hex swatch, value).
digit_colors = [
    ("Black", "#000000", 0),
    ("Brown", "#8B4513", 1),
    ("Red", "#FF0000", 2),
    ("Orange", "#FF8C00", 3),
    ("Yellow", "#FFD700", 4),
    ("Green", "#008000", 5),
    ("Blue", "#0000FF", 6),
    ("Violet", "#8A2BE2", 7),
    ("Gray", "#808080", 8),
    ("White", "#FFFFFF", 9),
]

multiplier_colors = [
    ("Silver", "#C0C0C0", 1e-2),
    ("Gold", "#D4AF37", 1e-1),
    ("Black", "#000000", 1e0),
    ("Brown", "#8B4513", 1e1),
    ("Red", "#FF0000", 1e2),
    ("Orange", "#FF8C00", 1e3),
    ("Yellow", "#FFD700", 1e4),
    ("Green", "#008000", 1e5),
    ("Blue", "#0000FF", 1e6),
    ("Violet", "#8A2BE2", 1e7),
    ("Gray", "#808080", 1e8),
    ("White", "#FFFFFF", 1e9),
]

tolerance_colors = [
    ("None", None, 0.20),
    ("Brown", "#8B4513", 0.01),
    ("Red", "#FF0000", 0.02),
    ("Green", "#008000", 0.005),
    ("Blue", "#0000FF", 0.0025),
    ("Violet", "#8A2BE2", 0.001),
    ("Gray", "#808080", 0.0005),
    ("Gold", "#D4AF37", 0.05),
    ("Silver", "#C0C0C0", 0.10),
]

tempco_colors = [
    ("None", None, None),
    ("Brown", "#8B4513", 100),
    ("Red", "#FF0000", 50),
    ("Orange", "#FF8C00", 15),
    ("Yellow", "#FFD700", 25),
    ("Blue", "#0000FF", 10),
    ("Violet", "#8A2BE2", 5),
]

# Tolerance dropdown text -> band colour name
tolerance_text_to_color = {
    "0.05%": "Gray",
    "0.1%": "Violet",
    "0.25%": "Blue",
    "0.5%": "Green",
    "1%": "Brown",
    "2%": "Red",
    "5%": "Gold",
    "10%": "Silver",
    "20%": "None",
}

eia96_codes = {
    '01': 100, '02': 102, '03': 105, '04': 107, '05': 110, '06': 113, '07': 115, '08': 118, '09': 121, '10': 124,
    '11': 127, '12': 130, '13': 133, '14': 137, '15': 140, '16': 143, '17': 147, '18': 150, '19': 154, '20': 158,
    '21': 162, '22': 165, '23': 169, '24': 174, '25': 178, '26': 182, '27': 187, '28': 191, '29': 196, '30': 200,
    '31': 205, '32': 210, '33': 215, '34': 221, '35': 226, '36': 232, '37': 237, '38': 243, '39': 249, '40': 255,
    '41': 261, '42': 267, '43': 274, '44': 280, '45': 287, '46': 294, '47': 301, '48': 309, '49': 316, '50': 324,
    '51': 332, '52': 340, '53': 348, '54': 357, '55': 365, '56': 374, '57': 383, '58': 392, '59': 402, '60': 412,
    '61': 422, '62': 432, '63': 442, '64': 453, '65': 464, '66': 475, '67': 487, '68': 499, '69': 511, '70': 523,
    '71': 536, '72': 549, '73': 562, '74': 576, '75': 590, '76': 604, '77': 619, '78': 634, '79': 649, '80': 665,
    '81': 681, '82': 698, '83': 715, '84': 732, '85': 750, '86': 768, '87': 787, '88': 806, '89': 825, '90': 845,
    '91': 866, '92': 887, '93': 909, '94': 931, '95': 953, '96': 976
}
eia96_multipliers = {
    'Y': 0.01, 'X': 0.1, 'A': 1, 'B': 10, 'C': 100, 'D': 1000, 'E': 10000, 'F': 100000
}


def color_names(options) -> List[str]:
    return [n for (n, _hex, _v) in options]


def digit_from_name(name: str) -> Optional[int]:
    for n, _hex, v in digit_colors:
        if n == name:
            return int(v)
    return None


def mult_from_name(name: str) -> Optional[float]:
    for n, _hex, v in multiplier_colors:
        if n == name:
            return float(v)
    return None


def tol_from_name(name: str) -> Optional[float]:
    for n, _hex, v in tolerance_colors:
        if n == name:
            return float(v)
    return None


def hex_from_name(name: str) -> str:
    """
    Swatch colour for a band name, searching every table.
    Returns '' for the explicit "None" band so callers can skip drawing it.
    """
    for table in (digit_colors, multiplier_colors, tolerance_colors, tempco_colors):
        for n, hex_value, _v in table:
            if n == name:
                return hex_value or ""
    return "#333" if name != "None" else ""


def format_ohms_si(ohms: Optional[float]) -> str:
    if ohms is None:
        return "—"
    v = abs(ohms)
    if v >= 1e9:
        return f"{ohms/1e9:.6g} GΩ"
    if v >= 1e6:
        return f"{ohms/1e6:.6g} MΩ"
    if v >= 1e3:
        return f"{ohms/1e3:.6g} kΩ"
    if v >= 1:
        return f"{ohms:.6g} Ω"
    if v >= 1e-3:
        return f"{ohms/1e-3:.6g} mΩ"
    if v >= 1e-6:
        return f"{ohms/1e-6:.6g} µΩ"
    return f"{ohms:.6g} Ω"


def tolerance_bounds(value: float, tolerance: float) -> Tuple[float, float]:
    delta = abs(value) * float(tolerance)
    return value - delta, value + delta


def decode_bands(band_names) -> Tuple[float, float]:
    """
    Decode a 4, 5 or 6 band colour sequence into (ohms, tolerance fraction).
    Raises ValueError when the selection is incomplete or the band count is unsupported.
    """
    count = len(band_names)
    if count == 4:
        d1 = digit_from_name(band_names[0])
        d2 = digit_from_name(band_names[1])
        mult = mult_from_name(band_names[2])
        tol = tol_from_name(band_names[3])
        if None in (d1, d2, mult, tol):
            raise ValueError("Incomplete selection")
        return (d1 * 10 + d2) * mult, tol
    if count in (5, 6):
        d1 = digit_from_name(band_names[0])
        d2 = digit_from_name(band_names[1])
        d3 = digit_from_name(band_names[2])
        mult = mult_from_name(band_names[3])
        tol = tol_from_name(band_names[4])
        if None in (d1, d2, d3, mult, tol):
            raise ValueError("Incomplete selection")
        return (d1 * 100 + d2 * 10 + d3) * mult, tol
    raise ValueError("Unsupported band count")


def nearest_multiplier_color(ohms: float, digits: int) -> Tuple[str, float]:
    targets = (10.0, 99.9) if digits == 2 else (100.0, 999.9)
    best = None
    for n, _hex, m in multiplier_colors:
        sig = ohms / m
        if sig < targets[0]:
            dist = targets[0] - sig
        elif sig > targets[1]:
            dist = sig - targets[1]
        else:
            dist = 0.0
        if best is None or dist < best[0]:
            best = (dist, n, m)
    return best[1], best[2]


def compute_bands_from_value(ohms: float, bands: int) -> Tuple[List[str], float]:
    """
    Reverse lookup: pick the digit and multiplier bands that best represent a value.
    Returns (band names without tolerance, multiplier value).
    """
    if ohms <= 0:
        return [], 0.0

    if bands == 4:
        target_low, target_high, digits = 10.0, 99.9, 2
    else:
        target_low, target_high, digits = 100.0, 999.9, 3

    chosen = None
    for n, _hex, m in sorted(multiplier_colors, key=lambda x: x[2]):
        sig = ohms / m
        if target_low <= sig <= target_high:
            chosen = (n, m)
            break
    if chosen is None:
        chosen = nearest_multiplier_color(ohms, digits)
    mult_name, mult_val = chosen[0], chosen[1]

    sig_rounded = int(round(ohms / mult_val))

    if digits == 2 and sig_rounded >= 100:
        mult_name, mult_val = nearest_multiplier_color(ohms * 0.1, digits)
        sig_rounded = int(round(ohms / mult_val))
    if digits == 3 and sig_rounded >= 1000:
        mult_name, mult_val = nearest_multiplier_color(ohms * 0.1, digits)
        sig_rounded = int(round(ohms / mult_val))

    s = str(sig_rounded).zfill(digits)
    names = [digit_colors[int(ch)][0] for ch in s[:digits]]
    names.append(mult_name)
    return names, mult_val


def bands_for_value(ohms: float, bands: int, tolerance_text: str) -> List[str]:
    """
    Full band sequence for a target value, including the tolerance band
    (and a placeholder tempco band for the 6-band case).
    """
    names, _mult = compute_bands_from_value(ohms, bands)
    tol_name = tolerance_text_to_color.get((tolerance_text or '').strip(), "Gold")

    if bands == 4:
        names = names[:3]
        names.append(tol_name)
    elif bands in (5, 6):
        names = names[:4]
        names.append(tol_name)
        if bands == 6:
            names.append("None")
    return names


def decode_smd(code_text: str, mode: str = "Auto"):
    """
    Decode a surface-mount resistor code.
    Returns (ohms, tolerance text, description) or None when nothing matches.
    """
    text = (code_text or '').upper().strip()
    if not text:
        return None

    if mode in ("Auto", "EIA-96") and len(text) == 3 and text[:2].isdigit() and text[2].isalpha():
        code = text[:2]
        mult_char = text[2]
        if code in eia96_codes and mult_char in eia96_multipliers:
            base = eia96_codes[code]
            mult = eia96_multipliers[mult_char]
            return base * mult, "±1%", f"EIA-96: Code {code} ({base}) x {mult}"

    if mode in ("Auto", "3-Digit"):
        if re.fullmatch(r'\d{3}', text):
            value_ohm = (int(text[0]) * 10 + int(text[1])) * (10 ** int(text[2]))
            return value_ohm, "±5%", "3-Digit Standard"
        if 'R' in text and len(text) <= 4:
            try:
                return float(text.replace('R', '.')), "±5%", "3-Digit (R decimal)"
            except ValueError:
                pass

    if mode in ("Auto", "4-Digit") and re.fullmatch(r'\d{4}', text):
        value_ohm = (int(text[0]) * 100 + int(text[1]) * 10 + int(text[2])) * (10 ** int(text[3]))
        return value_ohm, "±1%", "4-Digit Precision"

    if 'R' in text:
        try:
            value_ohm = float(text.replace('R', '.'))
        except ValueError:
            return None
        if len(text) == 4:
            return value_ohm, "±1%", "4-Digit (R decimal)"
        return value_ohm, "±5%", "R decimal"

    return None
