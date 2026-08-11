import io
import math
import os
from tkinter import filedialog, messagebox

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# One exporter for every canvas in the toolkit.
#
# The PostScript -> Pillow route needs Ghostscript installed, which most machines do
# not have, and the old per-window copies of it failed silently. SVG is written
# directly from the canvas item list, so it always works; PNG stays available and
# now explains itself when Ghostscript is missing.


def _hex_colour(canvas, colour_text, default=None):
    """
    Resolve any Tk colour ('white', 'gray60', '#1e1e1e') to '#rrggbb'.
    Returns None for the empty colour, which means 'transparent' in Tk.
    """
    if colour_text in (None, ''):
        return default
    try:
        r, g, b = canvas.winfo_rgb(colour_text)
        return '#{:02x}{:02x}{:02x}'.format(r >> 8, g >> 8, b >> 8)
    except Exception:
        return default


def _escape(text) -> str:
    return (str(text)
            .replace('&', '&amp;')
            .replace('<', '&lt;')
            .replace('>', '&gt;')
            .replace('"', '&quot;'))


def _font_parts(canvas, item):
    """(family, size px, weight, style) from a Tk font spec."""
    family, size, weight, slant = 'Arial', 10, 'normal', 'normal'
    try:
        spec = canvas.itemcget(item, 'font')
        if not spec:
            return family, size, weight, slant
        parts = list(canvas.tk.splitlist(spec))
        if parts:
            family = str(parts[0])
        if len(parts) > 1:
            try:
                size = abs(int(float(parts[1])))
            except (TypeError, ValueError):
                pass
        for extra in parts[2:]:
            extra = str(extra).lower()
            if extra == 'bold':
                weight = 'bold'
            elif extra == 'italic':
                slant = 'italic'
    except Exception:
        pass
    return family, size, weight, slant


_ANCHOR_X = {
    'w': 'start', 'nw': 'start', 'sw': 'start',
    'center': 'middle', 'n': 'middle', 's': 'middle',
    'e': 'end', 'ne': 'end', 'se': 'end',
}
_ANCHOR_Y = {
    'n': 'hanging', 'ne': 'hanging', 'nw': 'hanging',
    'center': 'middle', 'e': 'middle', 'w': 'middle',
    's': 'auto', 'se': 'auto', 'sw': 'auto',
}


def _arc_path(coords, start_deg, extent_deg, style):
    """Tk arc bounding box + angles as an SVG path."""
    x1, y1, x2, y2 = coords
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    rx, ry = abs(x2 - x1) / 2.0, abs(y2 - y1) / 2.0
    if rx == 0 or ry == 0:
        return ''

    # Tk angles run counter-clockwise from 3 o'clock; screen y grows downwards.
    def point_at(deg):
        rad = math.radians(deg)
        return cx + rx * math.cos(rad), cy - ry * math.sin(rad)

    # A full circle cannot be expressed as a single SVG arc segment
    if abs(extent_deg) >= 359.99:
        sx, sy = point_at(start_deg)
        ox, oy = point_at(start_deg + 180.0)
        return (f'M {sx:.2f} {sy:.2f} A {rx:.2f} {ry:.2f} 0 1 1 {ox:.2f} {oy:.2f} '
                f'A {rx:.2f} {ry:.2f} 0 1 1 {sx:.2f} {sy:.2f} Z')

    sx, sy = point_at(start_deg)
    ex, ey = point_at(start_deg + extent_deg)
    large_arc = 1 if abs(extent_deg) > 180.0 else 0
    # positive Tk extent is counter-clockwise on screen, which is SVG sweep 0
    sweep = 0 if extent_deg > 0 else 1

    arc = f'A {rx:.2f} {ry:.2f} 0 {large_arc} {sweep} {ex:.2f} {ey:.2f}'
    if style == 'pieslice':
        return f'M {cx:.2f} {cy:.2f} L {sx:.2f} {sy:.2f} {arc} Z'
    if style == 'chord':
        return f'M {sx:.2f} {sy:.2f} {arc} Z'
    return f'M {sx:.2f} {sy:.2f} {arc}'


def canvas_to_svg(canvas) -> str:
    """
    Serialise the current canvas contents to an SVG document.
    Handles the item types the toolkit draws: line, rectangle, oval, polygon, arc, text.
    """
    try:
        width = max(int(canvas.winfo_width()), 1)
        height = max(int(canvas.winfo_height()), 1)
    except Exception:
        width, height = 800, 600

    background = _hex_colour(canvas, canvas.cget('bg'), '#ffffff')

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="{background}"/>',
    ]

    for item in canvas.find_all():
        try:
            if canvas.itemcget(item, 'state') == 'hidden':
                continue
        except Exception:
            pass

        kind = canvas.type(item)
        coords = canvas.coords(item)
        if not coords and kind != 'text':
            continue

        def cfg(option, default=''):
            try:
                return canvas.itemcget(item, option)
            except Exception:
                return default

        try:
            line_width = float(cfg('width') or 1)
        except (TypeError, ValueError):
            line_width = 1.0

        if kind == 'line':
            stroke = _hex_colour(canvas, cfg('fill'), '#000000')
            if stroke is None:
                continue
            points = ' '.join(f'{coords[i]:.2f},{coords[i + 1]:.2f}'
                              for i in range(0, len(coords) - 1, 2))
            out.append(f'<polyline points="{points}" fill="none" stroke="{stroke}" '
                       f'stroke-width="{line_width:.2f}" stroke-linecap="round"/>')
            # Tk arrowheads have no SVG equivalent; draw them as small triangles
            arrow = cfg('arrow') or 'none'
            if arrow in ('last', 'both') and len(coords) >= 4:
                out.append(_arrow_head(coords[-4], coords[-3], coords[-2], coords[-1], stroke))
            if arrow in ('first', 'both') and len(coords) >= 4:
                out.append(_arrow_head(coords[2], coords[3], coords[0], coords[1], stroke))

        elif kind == 'rectangle':
            x1, y1, x2, y2 = coords[:4]
            fill = _hex_colour(canvas, cfg('fill')) or 'none'
            stroke = _hex_colour(canvas, cfg('outline')) or 'none'
            out.append(f'<rect x="{min(x1, x2):.2f}" y="{min(y1, y2):.2f}" '
                       f'width="{abs(x2 - x1):.2f}" height="{abs(y2 - y1):.2f}" '
                       f'fill="{fill}" stroke="{stroke}" stroke-width="{line_width:.2f}"/>')

        elif kind == 'oval':
            x1, y1, x2, y2 = coords[:4]
            fill = _hex_colour(canvas, cfg('fill')) or 'none'
            stroke = _hex_colour(canvas, cfg('outline')) or 'none'
            out.append(f'<ellipse cx="{(x1 + x2) / 2.0:.2f}" cy="{(y1 + y2) / 2.0:.2f}" '
                       f'rx="{abs(x2 - x1) / 2.0:.2f}" ry="{abs(y2 - y1) / 2.0:.2f}" '
                       f'fill="{fill}" stroke="{stroke}" stroke-width="{line_width:.2f}"/>')

        elif kind == 'polygon':
            fill = _hex_colour(canvas, cfg('fill')) or 'none'
            stroke = _hex_colour(canvas, cfg('outline')) or 'none'
            points = ' '.join(f'{coords[i]:.2f},{coords[i + 1]:.2f}'
                              for i in range(0, len(coords) - 1, 2))
            out.append(f'<polygon points="{points}" fill="{fill}" stroke="{stroke}" '
                       f'stroke-width="{line_width:.2f}"/>')

        elif kind == 'arc':
            try:
                start = float(cfg('start') or 0)
                extent = float(cfg('extent') or 90)
            except (TypeError, ValueError):
                start, extent = 0.0, 90.0
            style = cfg('style') or 'pieslice'
            path = _arc_path(coords[:4], start, extent, style)
            if not path:
                continue
            stroke = _hex_colour(canvas, cfg('outline')) or 'none'
            fill = 'none' if style == 'arc' else (_hex_colour(canvas, cfg('fill')) or 'none')
            out.append(f'<path d="{path}" fill="{fill}" stroke="{stroke}" '
                       f'stroke-width="{line_width:.2f}"/>')

        elif kind == 'text':
            text_value = cfg('text')
            if not text_value:
                continue
            x, y = coords[0], coords[1]
            fill = _hex_colour(canvas, cfg('fill'), '#000000')
            family, size, weight, slant = _font_parts(canvas, item)
            anchor = (cfg('anchor') or 'center').lower()
            text_anchor = _ANCHOR_X.get(anchor, 'middle')
            baseline = _ANCHOR_Y.get(anchor, 'middle')
            lines = str(text_value).split('\n')
            out.append(f'<text x="{x:.2f}" y="{y:.2f}" fill="{fill}" '
                       f'font-family="{_escape(family)}" font-size="{size}" '
                       f'font-weight="{weight}" font-style="{slant}" '
                       f'text-anchor="{text_anchor}" dominant-baseline="{baseline}">')
            if len(lines) == 1:
                out[-1] += _escape(lines[0]) + '</text>'
            else:
                # centre a multi-line block on the anchor point
                first_offset = -(len(lines) - 1) * size * 0.6
                for index, line in enumerate(lines):
                    dy = first_offset if index == 0 else size * 1.2
                    out.append(f'<tspan x="{x:.2f}" dy="{dy:.2f}">{_escape(line)}</tspan>')
                out.append('</text>')

    out.append('</svg>')
    return '\n'.join(out)


def _arrow_head(from_x, from_y, tip_x, tip_y, colour, size=8.0, spread=0.38):
    angle = math.atan2(tip_y - from_y, tip_x - from_x)
    left = (tip_x - size * math.cos(angle - spread), tip_y - size * math.sin(angle - spread))
    right = (tip_x - size * math.cos(angle + spread), tip_y - size * math.sin(angle + spread))
    return (f'<polygon points="{tip_x:.2f},{tip_y:.2f} {left[0]:.2f},{left[1]:.2f} '
            f'{right[0]:.2f},{right[1]:.2f}" fill="{colour}"/>')


def save_canvas_svg(canvas, file_path) -> None:
    with open(file_path, 'w', encoding='utf-8') as handle:
        handle.write(canvas_to_svg(canvas))


def save_canvas_png(canvas, file_path) -> None:
    """
    Render via PostScript and Pillow. Raises RuntimeError with an actionable message
    when Pillow or Ghostscript is unavailable.
    """
    if not HAS_PIL:
        raise RuntimeError('PNG export needs the Pillow package (pip install pillow).\n'
                           'SVG export works without it.')
    ps_data = canvas.postscript(colormode='color')
    try:
        image = Image.open(io.BytesIO(ps_data.encode('utf-8')))
        image.load()
    except Exception as render_error:
        raise RuntimeError('PNG export needs Ghostscript installed to rasterise the '
                           'canvas, and it could not be run.\n'
                           'Install Ghostscript, or save as SVG instead - that needs '
                           f'nothing extra.\n\nDetails: {render_error}')
    image.save(file_path, 'png')


def save_canvas_image(canvas, parent_window=None, dialog_title='Save Diagram',
                      default_name='diagram') -> bool:
    """
    Ask for a destination and write the canvas as SVG or PNG, chosen by extension.
    Returns True when a file was written.
    """
    file_path = filedialog.asksaveasfilename(
        parent=parent_window,
        defaultextension='.svg',
        initialfile=f'{default_name}.svg',
        filetypes=[('SVG Vector Image', '*.svg'), ('PNG Image', '*.png'), ('All files', '*.*')],
        title=dialog_title,
    )
    if not file_path:
        return False

    try:
        if file_path.lower().endswith('.png'):
            save_canvas_png(canvas, file_path)
        else:
            save_canvas_svg(canvas, file_path)
    except Exception as save_error:
        messagebox.showerror('Save Failed', str(save_error), parent=parent_window)
        return False

    messagebox.showinfo('Saved', f'Diagram saved to {os.path.basename(file_path)}',
                        parent=parent_window)
    return True
