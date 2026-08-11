import customtkinter as ctk
from toolkit.canvas.theme import canvas_palette, register_theme_listener, unregister_theme_listener


class diagram_canvas(ctk.CTkCanvas):
    """
    A CTkCanvas that knows how to repaint itself.

    Tk fires <Configure> on every pixel of a resize drag, so the redraw handler is
    coalesced through an `after` timer instead of running per event. The background
    tracks the appearance mode, and the palette is handed to the redraw handler so
    drawing code never hardcodes a colour.
    """

    def __init__(self, master, redraw_handler=None, debounce_ms: int = 60, **kwargs):
        kwargs.setdefault('highlightthickness', 0)
        kwargs.setdefault('bd', 0)
        super().__init__(master, **kwargs)

        self.palette = canvas_palette()
        self.redraw_handler = redraw_handler
        self.debounce_ms = debounce_ms
        self._redraw_after = None
        self._last_size = (0, 0)

        self.configure(bg=self.palette['background'])
        self.bind('<Configure>', self._on_configure)

        # Repaint when the user flips Light/Dark in Settings
        self._theme_callback = self._on_appearance_change
        register_theme_listener(self._theme_callback, self)
        self.bind('<Destroy>', self._on_destroy, add='+')

    # ---------- redraw plumbing ----------
    def set_redraw_handler(self, handler):
        self.redraw_handler = handler

    def request_redraw(self):
        """Schedule a repaint, collapsing bursts of calls into one."""
        try:
            if self._redraw_after is not None:
                self.after_cancel(self._redraw_after)
        except Exception:
            pass
        try:
            self._redraw_after = self.after(self.debounce_ms, self.redraw_now)
        except Exception:
            self.redraw_now()

    def redraw_now(self):
        self._redraw_after = None
        if self.redraw_handler is None:
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        try:
            self.redraw_handler()
        except Exception:
            pass

    def is_ready(self, min_width: int = 50, min_height: int = 20) -> bool:
        """True once the widget has a usable size; drawing before that is wasted."""
        try:
            return self.winfo_width() >= min_width and self.winfo_height() >= min_height
        except Exception:
            return False

    def _on_configure(self, event=None):
        size = (self.winfo_width(), self.winfo_height())
        if size == self._last_size:
            return
        self._last_size = size
        self.request_redraw()

    # ---------- hit testing ----------
    def items_at(self, sx, sy, halo: int = 4):
        return self.find_overlapping(sx - halo, sy - halo, sx + halo, sy + halo)

    def items_in_rect(self, x1, y1, x2, y2):
        return self.find_enclosed(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))

    def tag_at(self, sx, sy, prefix: str, halo: int = 4):
        """First tag starting with `prefix` on any item near a screen point."""
        for item in reversed(self.items_at(sx, sy, halo)):
            for tag in self.gettags(item):
                if tag.startswith(prefix):
                    return tag
        return None

    # ---------- theming ----------
    def _on_appearance_change(self, _mode=None):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self.palette = canvas_palette()
        try:
            self.configure(bg=self.palette['background'])
        except Exception:
            pass
        self.request_redraw()

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        unregister_theme_listener(self._theme_callback)
        try:
            if self._redraw_after is not None:
                self.after_cancel(self._redraw_after)
        except Exception:
            pass
        self._redraw_after = None


class schematic_canvas(diagram_canvas):
    """
    A diagram_canvas with a world coordinate system: zoom, pan and grid snapping.

    World units are schematic units; screen units are pixels. Components store world
    coordinates, so zooming never rewrites the document.
    """

    min_zoom = 0.25
    max_zoom = 4.0

    def __init__(self, master, grid_size: int = 10, **kwargs):
        super().__init__(master, **kwargs)
        self.grid_size = grid_size
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.show_grid = True

    # ---------- coordinate transforms ----------
    def world_to_screen(self, wx, wy):
        return wx * self.zoom + self.pan_x, wy * self.zoom + self.pan_y

    def screen_to_world(self, sx, sy):
        if self.zoom == 0:
            return sx, sy
        return (sx - self.pan_x) / self.zoom, (sy - self.pan_y) / self.zoom

    def event_to_world(self, event):
        return self.screen_to_world(self.canvasx(event.x), self.canvasy(event.y))

    def snap(self, value):
        return round(value / self.grid_size) * self.grid_size

    def snap_point(self, wx, wy):
        return self.snap(wx), self.snap(wy)

    # ---------- view control ----------
    def set_zoom(self, zoom, focus_screen=None):
        """
        Change zoom, keeping the world point under `focus_screen` pixel-stable.
        """
        zoom = max(self.min_zoom, min(self.max_zoom, zoom))
        if zoom == self.zoom:
            return
        if focus_screen is None:
            focus_screen = (self.winfo_width() / 2.0, self.winfo_height() / 2.0)
        anchor_world = self.screen_to_world(*focus_screen)
        self.zoom = zoom
        self.pan_x = focus_screen[0] - anchor_world[0] * zoom
        self.pan_y = focus_screen[1] - anchor_world[1] * zoom
        self.request_redraw()

    def zoom_by(self, factor, focus_screen=None):
        self.set_zoom(self.zoom * factor, focus_screen)

    def pan_by(self, dx, dy):
        self.pan_x += dx
        self.pan_y += dy
        self.request_redraw()

    def reset_view(self):
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.request_redraw()

    def fit_to_bounds(self, bounds, margin: int = 40):
        """Fit a (min_x, min_y, max_x, max_y) world rectangle into the viewport."""
        if not bounds:
            self.reset_view()
            return
        min_x, min_y, max_x, max_y = bounds
        span_x = max(max_x - min_x, 1.0)
        span_y = max(max_y - min_y, 1.0)
        view_w = max(self.winfo_width() - 2 * margin, 50)
        view_h = max(self.winfo_height() - 2 * margin, 50)
        self.zoom = max(self.min_zoom, min(self.max_zoom, min(view_w / span_x, view_h / span_y)))
        centre_x = (min_x + max_x) / 2.0
        centre_y = (min_y + max_y) / 2.0
        self.pan_x = self.winfo_width() / 2.0 - centre_x * self.zoom
        self.pan_y = self.winfo_height() / 2.0 - centre_y * self.zoom
        self.request_redraw()

    # ---------- layers ----------
    def clear_layer(self, layer: str):
        """Erase one tagged layer, leaving the rest of the drawing intact."""
        self.delete(layer)

    def draw_grid(self, layer: str = 'grid'):
        self.delete(layer)
        if not self.show_grid:
            return
        width = self.winfo_width()
        height = self.winfo_height()
        step = self.grid_size * self.zoom
        # Below ~6 px a grid is visual noise and costs a line per pixel column
        if step < 6:
            return

        colour = self.palette['grid']
        major_colour = self.palette['grid_major']

        start_wx = self.snap(self.screen_to_world(0, 0)[0]) - self.grid_size
        start_wy = self.snap(self.screen_to_world(0, 0)[1]) - self.grid_size

        wx = start_wx
        while True:
            sx = self.world_to_screen(wx, 0)[0]
            if sx > width:
                break
            is_major = (round(wx / self.grid_size) % 5 == 0)
            self.create_line(sx, 0, sx, height, fill=major_colour if is_major else colour, tags=layer)
            wx += self.grid_size

        wy = start_wy
        while True:
            sy = self.world_to_screen(0, wy)[1]
            if sy > height:
                break
            is_major = (round(wy / self.grid_size) % 5 == 0)
            self.create_line(0, sy, width, sy, fill=major_colour if is_major else colour, tags=layer)
            wy += self.grid_size

        self.tag_lower(layer)
