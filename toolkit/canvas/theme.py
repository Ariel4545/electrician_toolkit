import customtkinter as ctk

# Every canvas in the toolkit pulls its colours from here, so a Light/Dark switch in
# Settings repaints the diagrams too instead of leaving them stuck on a dark background.

dark_palette = {
    'background': '#1e1e1e',
    'grid': '#2c2c2c',
    'grid_major': '#3a3a3a',
    'wire': '#aaaaaa',
    'outline': '#ffffff',
    'fill': '#1e1e1e',
    'label': '#cccccc',
    'muted': '#777777',
    'accent': '#3B8ED0',
    'highlight': '#f1c40f',
    'selection': '#f1c40f',
    'ok': '#2ecc71',
    'warning': '#e67e22',
    'error': '#e74c3c',
    'voltage': '#f1c40f',
    'current': '#3498db',
    'power': '#e74c3c',
}

light_palette = {
    'background': '#fbfbfb',
    'grid': '#e6e6e6',
    'grid_major': '#d0d0d0',
    'wire': '#444444',
    'outline': '#1a1a1a',
    'fill': '#fbfbfb',
    'label': '#333333',
    'muted': '#8a8a8a',
    'accent': '#1F6AA5',
    'highlight': '#b8860b',
    'selection': '#b8860b',
    'ok': '#1e8449',
    'warning': '#b9770e',
    'error': '#c0392b',
    'voltage': '#b8860b',
    'current': '#1F6AA5',
    'power': '#c0392b',
}


def current_appearance_mode() -> str:
    """'Dark' or 'Light', with 'System' already resolved by CustomTkinter."""
    try:
        mode = ctk.get_appearance_mode()
    except Exception:
        return 'Dark'
    return 'Light' if str(mode).lower().startswith('light') else 'Dark'


def canvas_palette() -> dict:
    """Colour dictionary for the appearance mode that is active right now."""
    return light_palette if current_appearance_mode() == 'Light' else dark_palette


def register_theme_listener(callback, widget=None) -> bool:
    """
    Call `callback` whenever the appearance mode changes.
    Returns False when CustomTkinter offers no tracker to hook into, in which case
    the caller simply keeps the colours it already has.
    """
    try:
        from customtkinter.windows.widgets.appearance_mode import appearance_mode_tracker
        appearance_mode_tracker.AppearanceModeTracker.add(callback, widget)
        return True
    except Exception:
        return False


def unregister_theme_listener(callback) -> None:
    try:
        from customtkinter.windows.widgets.appearance_mode import appearance_mode_tracker
        appearance_mode_tracker.AppearanceModeTracker.remove(callback)
    except Exception:
        pass
