import math

# Schematic symbol primitives shared by the workbench and the calculator diagrams.
#
# Every symbol is drawn in a local frame that runs along +x from (-length/2, 0) to
# (+length/2, 0), then rotated by `angle` degrees about (x, y). Pin coordinates use
# the same convention, so a symbol and its pins always agree.


def rotate_point(px, py, angle_deg, ox=0.0, oy=0.0):
    """Rotate (px, py) about (ox, oy) by angle_deg, clockwise on a screen y-down axis."""
    rad = math.radians(angle_deg)
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    dx, dy = px - ox, py - oy
    return ox + dx * cos_a - dy * sin_a, oy + dx * sin_a + dy * cos_a


def _place(x, y, angle, points, mirrored=False):
    """Map local frame points to absolute canvas coordinates."""
    placed = []
    for lx, ly in points:
        if mirrored:
            lx = -lx
        rx, ry = rotate_point(lx, ly, angle)
        placed.append((x + rx, y + ry))
    return placed


def _flat(points):
    out = []
    for px, py in points:
        out.extend((px, py))
    return out


def pin_positions(x, y, angle, length, mirrored=False):
    """The two endpoint coordinates of a two-terminal symbol."""
    return _place(x, y, angle, [(-length / 2.0, 0.0), (length / 2.0, 0.0)], mirrored)


def draw_lead(canvas, x, y, angle, from_x, to_x, palette, tags=(), mirrored=False, width=2):
    points = _place(x, y, angle, [(from_x, 0.0), (to_x, 0.0)], mirrored)
    return canvas.create_line(*_flat(points), fill=palette['wire'], width=width, tags=tags)


def draw_wire(canvas, points, palette, tags=(), width=2, colour=None):
    if len(points) < 2:
        return None
    return canvas.create_line(*_flat(points), fill=colour or palette['wire'], width=width, tags=tags)


def draw_junction(canvas, x, y, palette, tags=(), radius=3.5, colour=None):
    fill = colour or palette['wire']
    return canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                              fill=fill, outline=fill, tags=tags)


def draw_resistor(canvas, x, y, angle, palette, tags=(), length=40, height=12,
                  mirrored=False, style='iec', colour=None):
    """
    IEC box resistor (default) or ANSI zigzag.
    """
    outline = colour or palette['outline']
    items = []
    body = length * 0.55
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -body / 2.0, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, body / 2.0, length / 2.0, palette, tags, mirrored))

    if style == 'ansi':
        peaks = [(-body / 2.0, 0.0)]
        steps = 6
        for i in range(steps):
            px = -body / 2.0 + body * (i + 0.5) / steps
            peaks.append((px, (height / 2.0) if i % 2 == 0 else -(height / 2.0)))
        peaks.append((body / 2.0, 0.0))
        items.append(canvas.create_line(*_flat(_place(x, y, angle, peaks, mirrored)),
                                        fill=outline, width=2, tags=tags))
    else:
        corners = [(-body / 2.0, -height / 2.0), (body / 2.0, -height / 2.0),
                   (body / 2.0, height / 2.0), (-body / 2.0, height / 2.0)]
        items.append(canvas.create_polygon(*_flat(_place(x, y, angle, corners, mirrored)),
                                           fill=palette['fill'], outline=outline, width=2, tags=tags))
    return items


def draw_capacitor(canvas, x, y, angle, palette, tags=(), length=40, height=14,
                   mirrored=False, polarised=False, colour=None):
    outline = colour or palette['outline']
    items = []
    gap = 4.0
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -gap / 2.0, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, gap / 2.0, length / 2.0, palette, tags, mirrored))

    left = _place(x, y, angle, [(-gap / 2.0, -height / 2.0), (-gap / 2.0, height / 2.0)], mirrored)
    items.append(canvas.create_line(*_flat(left), fill=outline, width=2, tags=tags))

    if polarised:
        # curved negative plate, drawn as a shallow arc of segments
        curve = [(gap / 2.0 + 2.0 * math.sin(math.pi * t / 10.0), -height / 2.0 + height * t / 10.0)
                 for t in range(11)]
        items.append(canvas.create_line(*_flat(_place(x, y, angle, curve, mirrored)),
                                        fill=outline, width=2, tags=tags))
    else:
        right = _place(x, y, angle, [(gap / 2.0, -height / 2.0), (gap / 2.0, height / 2.0)], mirrored)
        items.append(canvas.create_line(*_flat(right), fill=outline, width=2, tags=tags))
    return items


def draw_inductor(canvas, x, y, angle, palette, tags=(), length=40, height=10,
                  mirrored=False, colour=None):
    outline = colour or palette['outline']
    items = []
    body = length * 0.6
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -body / 2.0, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, body / 2.0, length / 2.0, palette, tags, mirrored))

    # four half-loops approximated with line segments so no arc rotation is needed
    humps = 4
    hump_w = body / humps
    path = []
    for i in range(humps):
        cx = -body / 2.0 + hump_w * (i + 0.5)
        for step in range(9):
            theta = math.pi * step / 8.0
            path.append((cx - (hump_w / 2.0) * math.cos(theta), -height * math.sin(theta)))
    items.append(canvas.create_line(*_flat(_place(x, y, angle, path, mirrored)),
                                    fill=outline, width=2, tags=tags))
    return items


def draw_voltage_source(canvas, x, y, angle, palette, tags=(), length=44, radius=11,
                        mirrored=False, colour=None):
    """
    Circular DC source. The + terminal is the one at +x in the local frame.
    """
    outline = colour or palette['outline']
    items = []
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -radius, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, radius, length / 2.0, palette, tags, mirrored))
    items.append(canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                    fill=palette['fill'], outline=outline, width=2, tags=tags))
    plus = _place(x, y, angle, [(radius * 0.45, 0.0)], mirrored)[0]
    minus = _place(x, y, angle, [(-radius * 0.45, 0.0)], mirrored)[0]
    items.append(canvas.create_text(plus[0], plus[1], text='+', fill=outline,
                                    font=('Arial', 10, 'bold'), tags=tags))
    items.append(canvas.create_text(minus[0], minus[1], text='−', fill=outline,
                                    font=('Arial', 10, 'bold'), tags=tags))
    return items


def draw_battery(canvas, x, y, angle, palette, tags=(), length=44, mirrored=False, colour=None):
    outline = colour or palette['outline']
    items = []
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -6.0, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, 6.0, length / 2.0, palette, tags, mirrored))
    long_plate = _place(x, y, angle, [(6.0, -10.0), (6.0, 10.0)], mirrored)
    short_plate = _place(x, y, angle, [(-6.0, -5.0), (-6.0, 5.0)], mirrored)
    items.append(canvas.create_line(*_flat(long_plate), fill=outline, width=2, tags=tags))
    items.append(canvas.create_line(*_flat(short_plate), fill=outline, width=3, tags=tags))
    return items


def draw_current_source(canvas, x, y, angle, palette, tags=(), length=44, radius=11,
                        mirrored=False, colour=None):
    outline = colour or palette['outline']
    items = []
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -radius, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, radius, length / 2.0, palette, tags, mirrored))
    items.append(canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                    fill=palette['fill'], outline=outline, width=2, tags=tags))
    arrow = _place(x, y, angle, [(-radius * 0.6, 0.0), (radius * 0.6, 0.0)], mirrored)
    items.append(canvas.create_line(*_flat(arrow), fill=outline, width=2, arrow='last', tags=tags))
    return items


def draw_ground(canvas, x, y, angle, palette, tags=(), length=20, mirrored=False, colour=None):
    """Ground symbol whose single pin sits at the -x end of the local frame."""
    outline = colour or palette['outline']
    items = []
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, 0.0, palette, tags, mirrored))
    for index, half_width in enumerate((9.0, 6.0, 3.0)):
        bar = _place(x, y, angle,
                     [(index * 4.0, -half_width), (index * 4.0, half_width)], mirrored)
        items.append(canvas.create_line(*_flat(bar), fill=outline, width=2, tags=tags))
    return items


def draw_switch(canvas, x, y, angle, palette, tags=(), length=40, closed=False,
                mirrored=False, colour=None):
    outline = colour or palette['outline']
    items = []
    gap = 14.0
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -gap / 2.0, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, gap / 2.0, length / 2.0, palette, tags, mirrored))
    items.append(draw_junction(canvas, *_place(x, y, angle, [(-gap / 2.0, 0.0)], mirrored)[0],
                               palette=palette, tags=tags, radius=2.5, colour=outline))
    items.append(draw_junction(canvas, *_place(x, y, angle, [(gap / 2.0, 0.0)], mirrored)[0],
                               palette=palette, tags=tags, radius=2.5, colour=outline))
    blade_end = (gap / 2.0, 0.0) if closed else (gap / 2.0 - 2.0, -9.0)
    blade = _place(x, y, angle, [(-gap / 2.0, 0.0), blade_end], mirrored)
    items.append(canvas.create_line(*_flat(blade), fill=outline, width=2, tags=tags))
    return items


def draw_led(canvas, x, y, angle, palette, tags=(), length=40, size=10,
             mirrored=False, lit=False, colour=None):
    """Diode triangle plus cathode bar; anode is the -x pin."""
    outline = colour or palette['outline']
    items = []
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -size, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, size * 0.6, length / 2.0, palette, tags, mirrored))

    triangle = [(-size, -size * 0.8), (-size, size * 0.8), (size * 0.6, 0.0)]
    items.append(canvas.create_polygon(*_flat(_place(x, y, angle, triangle, mirrored)),
                                       fill=palette['ok'] if lit else palette['fill'],
                                       outline=outline, width=2, tags=tags))
    bar = _place(x, y, angle, [(size * 0.6, -size * 0.8), (size * 0.6, size * 0.8)], mirrored)
    items.append(canvas.create_line(*_flat(bar), fill=outline, width=2, tags=tags))

    # emission arrows
    for offset in (-3.0, 3.0):
        ray = _place(x, y, angle, [(offset - 2.0, -size - 2.0), (offset + 3.0, -size - 8.0)], mirrored)
        items.append(canvas.create_line(*_flat(ray),
                                        fill=palette['highlight'] if lit else palette['muted'],
                                        width=1, arrow='last', tags=tags))
    return items


def draw_lamp(canvas, x, y, angle, palette, tags=(), length=44, radius=11,
              mirrored=False, lit=False, colour=None):
    outline = colour or palette['outline']
    items = []
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -radius, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, radius, length / 2.0, palette, tags, mirrored))
    items.append(canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                    fill=palette['highlight'] if lit else palette['fill'],
                                    outline=outline, width=2, tags=tags))
    for a, b in (((-0.6, -0.6), (0.6, 0.6)), ((-0.6, 0.6), (0.6, -0.6))):
        cross = _place(x, y, angle, [(a[0] * radius, a[1] * radius), (b[0] * radius, b[1] * radius)], mirrored)
        items.append(canvas.create_line(*_flat(cross), fill=outline, width=1, tags=tags))
    return items


def draw_meter(canvas, x, y, angle, palette, tags=(), length=44, radius=11, letter='V',
               mirrored=False, colour=None):
    outline = colour or palette['outline']
    items = []
    items.append(draw_lead(canvas, x, y, angle, -length / 2.0, -radius, palette, tags, mirrored))
    items.append(draw_lead(canvas, x, y, angle, radius, length / 2.0, palette, tags, mirrored))
    items.append(canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                    fill=palette['fill'], outline=outline, width=2, tags=tags))
    items.append(canvas.create_text(x, y, text=letter, fill=outline,
                                    font=('Arial', 11, 'bold'), tags=tags))
    return items


def draw_label(canvas, x, y, text, palette, tags=(), anchor='w', colour=None,
               size=9, weight='normal'):
    return canvas.create_text(x, y, text=text, anchor=anchor,
                              fill=colour or palette['label'],
                              font=('Arial', size, weight), tags=tags)


def draw_arrow_label(canvas, x1, y1, x2, y2, text, palette, tags=(), colour=None, size=9):
    """A labelled vector, used for current flow and the power triangle."""
    line_colour = colour or palette['accent']
    items = [canvas.create_line(x1, y1, x2, y2, fill=line_colour, width=2, arrow='last', tags=tags)]
    if text:
        # offset the caption perpendicular to the vector so it never sits on the line
        dx, dy = x2 - x1, y2 - y1
        span = math.hypot(dx, dy) or 1.0
        offset = 10.0
        tx = (x1 + x2) / 2.0 + (-dy / span) * offset
        ty = (y1 + y2) / 2.0 + (dx / span) * offset
        items.append(canvas.create_text(tx, ty, text=text, fill=line_colour,
                                        font=('Arial', size, 'bold'), tags=tags))
    return items
