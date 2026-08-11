import json
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from toolkit.windows.tool_window import tool_window
from toolkit.windows.smart_entry import SmartEntry
from toolkit.canvas.canvas_view import schematic_canvas
from toolkit.canvas.export import save_canvas_image
from toolkit.canvas import symbols
from toolkit.utils.parsing import format_value
from toolkit.workbench.model import document, component, wire
from toolkit.workbench.library import (
    part_library, palette_order, default_value_for, prefix_for, unit_for, label_for,
    is_switch_closed
)
from toolkit.workbench.solver import solve_dc, annotate_lit_parts
from toolkit.workbench.examples import example_circuits

grid_size = 10
autosave_file_name = 'autosave.json'
solve_debounce_ms = 150
undo_depth = 60


class workbench_window(tool_window):
    """
    Schematic capture with a live DC operating point, in the spirit of the old
    Electronics Workbench: drop parts on a grid, wire them up, and watch node
    voltages and branch currents update as you edit.
    """

    def __init__(self, master_root):
        super().__init__(master_root, 'Electronics Workbench', '1180x760')
        self.minsize(900, 600)

        # document and editing state
        self.doc = document()
        self.mode = 'select'
        self.place_kind = None
        self.selection = []
        self.undo_stack = []
        self.redo_stack = []
        self.result = None
        self.probe_net = None

        self._solve_after = None
        self._drag = None
        self._pending_wire = []
        self._cursor_world = (0, 0)
        self._current_file = None

        # overlay toggles
        self.show_voltages = ctk.BooleanVar(value=True)
        self.show_currents = ctk.BooleanVar(value=True)
        self.show_power = ctk.BooleanVar(value=False)
        self.show_labels = ctk.BooleanVar(value=True)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_layout()
        self._install_bindings()

        self.load_example(0)
        self.after(150, self.canvas.request_redraw)
        self.after(2000, self._autosave_tick)

    # ------------------------------------------------------------------ layout
    def _build_layout(self):
        root_frame = ctk.CTkFrame(self, corner_radius=0, fg_color='transparent')
        root_frame.grid(row=0, column=0, sticky='nsew')
        root_frame.grid_rowconfigure(1, weight=1)
        root_frame.grid_columnconfigure(1, weight=1)

        # palette
        self.palette_frame = ctk.CTkScrollableFrame(root_frame, width=150, label_text='Parts')
        self.palette_frame.grid(row=1, column=0, sticky='nsew', padx=(6, 3), pady=3)
        self.palette_buttons = {}
        for kind in palette_order:
            spec = part_library[kind]
            button = ctk.CTkButton(
                self.palette_frame,
                text=f"{spec['icon']}  {spec['label']}",
                anchor='w', height=32,
                command=lambda k=kind: self.start_placing(k),
            )
            button.pack(fill='x', padx=4, pady=3)
            self.palette_buttons[kind] = button

        ctk.CTkButton(self.palette_frame, text='✎  Wire', anchor='w', height=32,
                      fg_color=('gray70', 'gray30'),
                      command=lambda: self.set_mode('wire')).pack(fill='x', padx=4, pady=(12, 3))
        ctk.CTkButton(self.palette_frame, text='↖  Select', anchor='w', height=32,
                      fg_color=('gray70', 'gray30'),
                      command=lambda: self.set_mode('select')).pack(fill='x', padx=4, pady=3)

        # canvas
        self.canvas = schematic_canvas(root_frame, grid_size=grid_size,
                                       redraw_handler=self.redraw)
        self.canvas.grid(row=1, column=1, sticky='nsew', padx=3, pady=3)

        # after the canvas: the toolbar's overlay checkboxes call back into it
        self._build_toolbar(root_frame)
        self._build_side_panel(root_frame)

        # status strip
        self.status_label = ctk.CTkLabel(root_frame, text='', anchor='w', height=24)
        self.status_label.grid(row=2, column=0, columnspan=3, sticky='we', padx=10, pady=(0, 4))

    def _build_toolbar(self, parent):
        bar = ctk.CTkFrame(parent, height=42)
        bar.grid(row=0, column=0, columnspan=3, sticky='we', padx=6, pady=(6, 3))

        for text, command in (('New', self.new_document), ('Open', self.open_document),
                              ('Save', self.save_document), ('Export', self.export_image)):
            ctk.CTkButton(bar, text=text, width=62, command=command).pack(side='left', padx=(6, 0), pady=6)

        self.example_menu = ctk.CTkOptionMenu(
            bar, width=190, values=[name for name, _builder in example_circuits],
            command=self._on_example_selected)
        self.example_menu.pack(side='left', padx=(12, 0), pady=6)
        self.example_menu.set(example_circuits[0][0])

        for text, command in (('↶', self.undo), ('↷', self.redo)):
            ctk.CTkButton(bar, text=text, width=36, command=command).pack(side='left', padx=(6, 0), pady=6)

        ctk.CTkButton(bar, text='Fit', width=44,
                      command=self.fit_view).pack(side='left', padx=(12, 0), pady=6)
        self.zoom_label = ctk.CTkLabel(bar, text='100%', width=48)
        self.zoom_label.pack(side='left', padx=(4, 0))

        for label, variable in (('V', self.show_voltages), ('I', self.show_currents),
                                ('P', self.show_power), ('Labels', self.show_labels)):
            ctk.CTkCheckBox(bar, text=label, variable=variable, width=30,
                            command=self.canvas.request_redraw).pack(side='right', padx=6, pady=6)

    def _build_side_panel(self, parent):
        panel = ctk.CTkFrame(parent, width=270)
        panel.grid(row=1, column=2, sticky='nsew', padx=(3, 6), pady=3)
        panel.grid_propagate(False)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(2, weight=1)

        # properties of the selected part
        props = ctk.CTkFrame(panel)
        props.grid(row=0, column=0, sticky='we', padx=6, pady=6)
        props.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(props, text='Properties', font=ctk.CTkFont(weight='bold')).grid(
            row=0, column=0, columnspan=2, sticky='w', padx=6, pady=(6, 4))

        self.prop_kind_label = ctk.CTkLabel(props, text='Nothing selected', text_color='gray60')
        self.prop_kind_label.grid(row=1, column=0, columnspan=2, sticky='w', padx=6)

        ctk.CTkLabel(props, text='Name').grid(row=2, column=0, sticky='e', padx=6, pady=4)
        self.prop_ref_text = ctk.StringVar()
        self.prop_ref_entry = ctk.CTkEntry(props, textvariable=self.prop_ref_text)
        self.prop_ref_entry.grid(row=2, column=1, sticky='we', padx=6, pady=4)
        self.prop_ref_entry.bind('<Return>', lambda event: self.apply_properties())
        self.prop_ref_entry.bind('<FocusOut>', lambda event: self.apply_properties())

        self.prop_value_caption = ctk.CTkLabel(props, text='Value')
        self.prop_value_caption.grid(row=3, column=0, sticky='e', padx=6, pady=4)
        self.prop_value_text = ctk.StringVar()
        self.prop_value_entry = SmartEntry(props, textvariable=self.prop_value_text,
                                           command=self.apply_properties)
        self.prop_value_entry.grid(row=3, column=1, sticky='we', padx=6, pady=4)
        self.prop_value_entry.bind('<FocusOut>', lambda event: self.apply_properties())

        button_row = ctk.CTkFrame(props, fg_color='transparent')
        button_row.grid(row=4, column=0, columnspan=2, sticky='we', padx=6, pady=(2, 8))
        ctk.CTkButton(button_row, text='Rotate', width=64,
                      command=self.rotate_selection).pack(side='left', padx=2)
        ctk.CTkButton(button_row, text='Mirror', width=64,
                      command=self.mirror_selection).pack(side='left', padx=2)
        ctk.CTkButton(button_row, text='Delete', width=64, fg_color=('#c0392b', '#8e2b22'),
                      command=self.delete_selection).pack(side='left', padx=2)

        self.switch_button = ctk.CTkButton(props, text='Toggle switch', command=self.toggle_switch)
        self.switch_button.grid(row=5, column=0, columnspan=2, sticky='we', padx=6, pady=(0, 8))
        self.switch_button.grid_remove()

        # measured values
        ctk.CTkLabel(panel, text='Measurements', font=ctk.CTkFont(weight='bold')).grid(
            row=1, column=0, sticky='w', padx=12, pady=(4, 2))
        self.results_box = ctk.CTkTextbox(panel, wrap='none')
        self.results_box.grid(row=2, column=0, sticky='nsew', padx=6, pady=(0, 6))

    # --------------------------------------------------------------- bindings
    def _install_bindings(self):
        self.canvas.bind('<Button-1>', self._on_click)
        self.canvas.bind('<B1-Motion>', self._on_drag)
        self.canvas.bind('<ButtonRelease-1>', self._on_release)
        self.canvas.bind('<Motion>', self._on_motion)
        self.canvas.bind('<Button-3>', lambda event: self.cancel_action())
        self.canvas.bind('<Double-Button-1>', self._on_double_click)

        # middle-drag pans
        self.canvas.bind('<Button-2>', self._on_pan_start)
        self.canvas.bind('<B2-Motion>', self._on_pan_move)

        # wheel zoom; X11 reports buttons 4 and 5 instead of <MouseWheel>
        self.canvas.bind('<MouseWheel>', self._on_wheel)
        self.canvas.bind('<Button-4>', lambda event: self._zoom_at(event, 1.1))
        self.canvas.bind('<Button-5>', lambda event: self._zoom_at(event, 1 / 1.1))

        for sequence, handler in (
            ('<Escape>', lambda event: self.cancel_action()),
            ('<Delete>', lambda event: self.delete_selection()),
            ('<BackSpace>', lambda event: self.delete_selection()),
            ('<Control-z>', lambda event: self.undo()),
            ('<Control-y>', lambda event: self.redo()),
            ('<Control-Z>', lambda event: self.redo()),
            ('<Control-d>', lambda event: self.duplicate_selection()),
            ('<Control-a>', lambda event: self.select_all()),
            ('<Control-s>', lambda event: self.save_document()),
            ('<Control-o>', lambda event: self.open_document()),
            ('<Control-Key-0>', lambda event: self.fit_view()),
            ('r', lambda event: self.rotate_selection()),
            ('m', lambda event: self.mirror_selection()),
            ('w', lambda event: self.set_mode('wire')),
            ('v', lambda event: self.set_mode('select')),
        ):
            self.bind(sequence, self._guard_key(handler))

    def _guard_key(self, handler):
        """Swallow shortcuts while a text field has focus, so typing 'r' works."""
        def wrapped(event):
            try:
                focused = self.focus_get()
            except Exception:
                focused = None
            if focused is not None and isinstance(focused, (ctk.CTkEntry, ctk.CTkTextbox)):
                return None
            if focused is not None and focused.winfo_class() in ('Entry', 'Text', 'TEntry'):
                return None
            handler(event)
            return 'break'
        return wrapped

    # ------------------------------------------------------------------ modes
    def set_mode(self, mode, place_kind=None):
        self.mode = mode
        self.place_kind = place_kind
        for kind, button in self.palette_buttons.items():
            button.configure(border_width=2 if (mode == 'place' and kind == place_kind) else 0)
        if mode != 'wire':
            self._pending_wire = []
        cursors = {'select': 'arrow', 'wire': 'crosshair', 'place': 'plus'}
        try:
            self.canvas.configure(cursor=cursors.get(mode, 'arrow'))
        except Exception:
            pass
        self._update_status()
        self.canvas.request_redraw()

    def start_placing(self, kind):
        self.set_mode('place', kind)

    def commit_wire(self):
        """Turn the points clicked so far into a wire. A single point is discarded."""
        points = self._pending_wire
        self._pending_wire = []
        if len(points) < 2:
            self.canvas.request_redraw()
            return False
        self.push_undo()
        self.doc.add_wire(wire(points))
        self._after_change(record=False)
        return True

    def cancel_action(self):
        """Escape finishes the wire being drawn, then drops back to select mode."""
        if self.mode == 'wire' and self._pending_wire:
            self.commit_wire()
            # stay in wire mode so several wires can be drawn in a row
            self._update_status()
            return
        self._drag = None
        self.set_mode('select')

    # ------------------------------------------------------------------ undo
    def push_undo(self):
        self.undo_stack.append(self.doc.copy())
        if len(self.undo_stack) > undo_depth:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(self.doc.copy())
        self.doc = self.undo_stack.pop()
        self.selection = []
        self._after_change(record=False)

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(self.doc.copy())
        self.doc = self.redo_stack.pop()
        self.selection = []
        self._after_change(record=False)

    # ------------------------------------------------------------- selection
    def select_all(self):
        self.selection = list(self.doc.components) + list(self.doc.wires)
        self._sync_properties()
        self.canvas.request_redraw()

    def selected_component(self):
        parts = [item for item in self.selection if isinstance(item, component)]
        return parts[0] if len(parts) == 1 else None

    def delete_selection(self):
        if not self.selection:
            return
        self.push_undo()
        self.doc.remove(self.selection)
        self.selection = []
        self._after_change(record=False)

    def duplicate_selection(self):
        parts = [item for item in self.selection if isinstance(item, component)]
        if not parts:
            return
        self.push_undo()
        copies = []
        for part in parts:
            clone = component(part.kind, self.doc.next_ref_des(prefix_for(part.kind)),
                              part.x + grid_size * 4, part.y + grid_size * 4,
                              part.value_text, part.rotation, part.mirrored)
            copies.append(self.doc.add_component(clone))
        self.selection = copies
        self._after_change(record=False)

    def rotate_selection(self):
        parts = [item for item in self.selection if isinstance(item, component)]
        if not parts:
            return
        self.push_undo()
        for part in parts:
            part.rotation = (part.rotation + 90) % 360
        self._after_change(record=False)

    def mirror_selection(self):
        parts = [item for item in self.selection if isinstance(item, component)]
        if not parts:
            return
        self.push_undo()
        for part in parts:
            part.mirrored = not part.mirrored
        self._after_change(record=False)

    def toggle_switch(self):
        part = self.selected_component()
        if part is None or part.kind != 'switch':
            return
        self.push_undo()
        part.value_text = 'open' if is_switch_closed(part) else 'closed'
        self._after_change(record=False)

    # --------------------------------------------------------------- pointer
    def _world_of(self, event):
        return self.canvas.screen_to_world(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))

    def _snapped_world(self, event):
        return self.canvas.snap_point(*self._world_of(event))

    def _hit_component(self, event):
        tag = self.canvas.tag_at(event.x, event.y, 'ref:', halo=6)
        return self.doc.component_by_ref(tag[4:]) if tag else None

    def _hit_wire(self, event):
        tag = self.canvas.tag_at(event.x, event.y, 'wire:', halo=6)
        if not tag:
            return None
        index = int(tag[5:])
        return self.doc.wires[index] if 0 <= index < len(self.doc.wires) else None

    def _on_click(self, event):
        self.focus_set()
        world = self._snapped_world(event)

        if self.mode == 'place' and self.place_kind:
            self.push_undo()
            part = component(self.place_kind,
                             self.doc.next_ref_des(prefix_for(self.place_kind)),
                             world[0], world[1],
                             default_value_for(self.place_kind))
            self.doc.add_component(part)
            self.selection = [part]
            self._after_change(record=False)
            return

        if self.mode == 'wire':
            self._pending_wire.append(world)
            self.canvas.request_redraw()
            return

        # select mode
        part = self._hit_component(event)
        hit_wire = self._hit_wire(event) if part is None else None
        additive = bool(event.state & 0x0001)  # shift

        if part is not None or hit_wire is not None:
            target = part if part is not None else hit_wire
            if additive:
                if target in self.selection:
                    self.selection.remove(target)
                else:
                    self.selection.append(target)
            elif target not in self.selection:
                self.selection = [target]
            self._drag = {'kind': 'move', 'origin': world, 'moved': False}
            self.probe_net = self._net_at(part, hit_wire)
        else:
            if not additive:
                self.selection = []
            self.probe_net = None
            self._drag = {'kind': 'rubber', 'origin': world}

        self._sync_properties()
        self._update_results()
        self.canvas.request_redraw()

    def _on_double_click(self, event):
        """In wire mode this ends the wire; otherwise it edits the part under the cursor."""
        if self.mode == 'wire':
            self.commit_wire()
            return
        part = self._hit_component(event)
        if part is None:
            return
        self.selection = [part]
        self._sync_properties()
        if part.kind == 'switch':
            self.toggle_switch()
        else:
            self.prop_value_entry.focus_set()
            self.prop_value_entry.select_range(0, 'end')

    def _on_drag(self, event):
        if self._drag is None:
            return
        world = self._snapped_world(event)

        if self._drag['kind'] == 'move':
            dx = world[0] - self._drag['origin'][0]
            dy = world[1] - self._drag['origin'][1]
            if dx == 0 and dy == 0:
                return
            if not self._drag['moved']:
                # only record undo once the drag actually starts moving something
                self.push_undo()
                self._drag['moved'] = True
            for item in self.selection:
                if isinstance(item, component):
                    item.x += dx
                    item.y += dy
                elif isinstance(item, wire):
                    item.points = [(px + dx, py + dy) for px, py in item.points]
            self._drag['origin'] = world
            # skip the grid and overlay layers while dragging to keep it responsive
            self.redraw(fast=True)

        elif self._drag['kind'] == 'rubber':
            self._drag['current'] = world
            self.redraw(fast=True)

    def _on_release(self, event):
        if self._drag is None:
            return
        if self._drag['kind'] == 'rubber' and 'current' in self._drag:
            self._select_in_rect(self._drag['origin'], self._drag['current'],
                                 additive=bool(event.state & 0x0001))
        moved = self._drag.get('moved')
        self._drag = None
        self._sync_properties()
        if moved:
            self._after_change(record=False)
        else:
            self.canvas.request_redraw()

    def _select_in_rect(self, start, end, additive=False):
        x1, x2 = sorted((start[0], end[0]))
        y1, y2 = sorted((start[1], end[1]))
        found = []
        for part in self.doc.components:
            if x1 <= part.x <= x2 and y1 <= part.y <= y2:
                found.append(part)
        for wire_item in self.doc.wires:
            if wire_item.points and all(x1 <= px <= x2 and y1 <= py <= y2
                                        for px, py in wire_item.points):
                found.append(wire_item)
        self.selection = (self.selection + found) if additive else found

    def _on_motion(self, event):
        self._cursor_world = self._snapped_world(event)
        if self.mode in ('wire', 'place'):
            self.canvas.request_redraw()

    def _on_pan_start(self, event):
        self._drag = {'kind': 'pan', 'origin': (event.x, event.y)}

    def _on_pan_move(self, event):
        if self._drag is None or self._drag['kind'] != 'pan':
            return
        self.canvas.pan_by(event.x - self._drag['origin'][0], event.y - self._drag['origin'][1])
        self._drag['origin'] = (event.x, event.y)

    def _on_wheel(self, event):
        self._zoom_at(event, 1.1 if event.delta > 0 else 1 / 1.1)

    def _zoom_at(self, event, factor):
        self.canvas.zoom_by(factor, focus_screen=(event.x, event.y))
        self.zoom_label.configure(text=f'{self.canvas.zoom * 100:.0f}%')

    def fit_view(self):
        self.canvas.fit_to_bounds(self.doc.bounds())
        self.zoom_label.configure(text=f'{self.canvas.zoom * 100:.0f}%')

    def _net_at(self, part, hit_wire):
        """Which net the click landed on, for the probe readout."""
        if self.result is None or self.result.netlist is None:
            return None
        if part is not None:
            return self.result.netlist.net_of(part.ref_des, 0)
        if hit_wire is not None and hit_wire.points:
            target = hit_wire.points[0]
            for other in self.doc.components:
                for index, pin in enumerate(other.pin_positions()):
                    if abs(pin[0] - target[0]) < 0.5 and abs(pin[1] - target[1]) < 0.5:
                        return self.result.netlist.net_of(other.ref_des, index)
        return None

    # ------------------------------------------------------------- solving
    def _after_change(self, record=True):
        if record:
            self.push_undo()
        self._sync_properties()
        self.schedule_solve()
        self.canvas.request_redraw()

    def schedule_solve(self):
        try:
            if self._solve_after is not None:
                self.after_cancel(self._solve_after)
        except Exception:
            pass
        try:
            self._solve_after = self.after(solve_debounce_ms, self.solve_now)
        except Exception:
            self.solve_now()

    def solve_now(self):
        self._solve_after = None
        try:
            self.result = solve_dc(self.doc)
            if self.result.ok:
                annotate_lit_parts(self.doc, self.result)
        except Exception as solve_error:
            self.result = None
            self.status_label.configure(text=f'Solver error: {solve_error}')
        self._update_results()
        self._update_status()
        self.canvas.request_redraw()

    def _update_status(self):
        mode_text = {'select': 'Select', 'wire': 'Wire (click points, Esc to finish)',
                     'place': f'Place {label_for(self.place_kind or "")} (Esc to stop)'}[self.mode]
        parts = len(self.doc.components)
        pieces = [mode_text, f'{parts} parts', f'{len(self.doc.wires)} wires']

        if self.result is not None:
            if not self.result.ok:
                pieces.append(f'⚠ {self.result.error}')
            elif self.result.warnings:
                pieces.append(f'⚠ {self.result.warnings[0]}')
            else:
                pieces.append('✓ solved')
        self.status_label.configure(text='   ·   '.join(pieces))

    def _update_results(self):
        self.results_box.delete('1.0', 'end')
        if self.result is None:
            return

        lines = []
        if not self.result.ok:
            lines.append(self.result.error)
        else:
            if self.probe_net is not None:
                probe_v = self.result.voltage_of(self.probe_net)
                if probe_v is not None:
                    lines.append(f'Probe: net {self.probe_net} = {format_value(probe_v, "V")}')
                    lines.append('')

            part = self.selected_component()
            if part is not None:
                info = self.result.part_results.get(part.ref_des)
                if info:
                    lines.append(f'{part.ref_des} ({label_for(part.kind)})')
                    lines.append(f'  V = {format_value(info["voltage"], "V")}')
                    lines.append(f'  I = {format_value(info["current"], "A")}')
                    lines.append(f'  P = {format_value(info["power"], "W")}')
                    lines.append('')

            lines.append('Node voltages')
            for net_id in sorted(self.result.node_voltages):
                marker = ' (gnd)' if net_id == self.result.netlist.ground_net else ''
                lines.append(f'  net {net_id}{marker}: '
                             f'{format_value(self.result.node_voltages[net_id], "V")}')

            lines.append('')
            lines.append('Branch currents')
            for ref_des in sorted(self.result.part_results):
                info = self.result.part_results[ref_des]
                lines.append(f'  {ref_des}: {format_value(info["current"], "A")}')

        if self.result.warnings:
            lines.append('')
            lines.append('Warnings')
            for warning in self.result.warnings:
                lines.append(f'  • {warning}')

        self.results_box.insert('end', '\n'.join(lines))

    # ---------------------------------------------------------- properties
    def _sync_properties(self):
        part = self.selected_component()
        if part is None:
            count = len(self.selection)
            self.prop_kind_label.configure(
                text='Nothing selected' if count == 0 else f'{count} items selected')
            self.prop_ref_text.set('')
            self.prop_value_text.set('')
            self.switch_button.grid_remove()
            return

        self.prop_kind_label.configure(text=f'{label_for(part.kind)}  ·  {part.rotation}°'
                                            + ('  mirrored' if part.mirrored else ''))
        self.prop_ref_text.set(part.ref_des)
        self.prop_value_text.set(part.value_text)
        unit = unit_for(part.kind)
        self.prop_value_caption.configure(text=f'Value ({unit})' if unit else 'Value')

        if part.kind == 'switch':
            self.switch_button.configure(
                text='Switch is CLOSED' if is_switch_closed(part) else 'Switch is OPEN')
            self.switch_button.grid()
        else:
            self.switch_button.grid_remove()

    def apply_properties(self):
        part = self.selected_component()
        if part is None:
            return
        new_ref = self.prop_ref_text.get().strip()
        new_value = self.prop_value_text.get().strip()
        if new_ref == part.ref_des and new_value == part.value_text:
            return

        if new_ref and new_ref != part.ref_des:
            clash = self.doc.component_by_ref(new_ref)
            if clash is not None and clash is not part:
                self.status_label.configure(text=f'Name {new_ref} is already used.')
                self.prop_ref_text.set(part.ref_des)
            else:
                self.push_undo()
                part.ref_des = new_ref
        if new_value != part.value_text:
            self.push_undo()
            part.value_text = new_value

        self._sync_properties()
        self.schedule_solve()
        self.canvas.request_redraw()

    # ------------------------------------------------------------- drawing
    def redraw(self, fast=False):
        canvas = self.canvas
        if not canvas.is_ready():
            return
        palette = canvas.palette

        canvas.delete('wire')
        canvas.delete('part')
        canvas.delete('overlay')
        canvas.delete('handle')
        if not fast:
            canvas.draw_grid('grid')

        selected_ids = set(id(item) for item in self.selection)

        # wires
        for index, wire_item in enumerate(self.doc.wires):
            if len(wire_item.points) < 2:
                continue
            screen_points = [canvas.world_to_screen(px, py) for px, py in wire_item.points]
            colour = palette['selection'] if id(wire_item) in selected_ids else palette['wire']
            symbols.draw_wire(canvas, screen_points, palette,
                              tags=('wire', f'wire:{index}'), colour=colour,
                              width=max(2, int(2 * canvas.zoom)))

        # junction dots wherever three or more things meet
        for point in self._junction_points():
            sx, sy = canvas.world_to_screen(*point)
            symbols.draw_junction(canvas, sx, sy, palette, tags=('wire',),
                                  radius=max(2.5, 3.5 * canvas.zoom))

        # components
        for part in self.doc.components:
            self._draw_component(part, id(part) in selected_ids)

        if not fast:
            self._draw_overlay()

        # in-progress wire and placement ghost
        if self.mode == 'wire' and self._pending_wire:
            preview = [canvas.world_to_screen(*p) for p in self._pending_wire]
            preview.append(canvas.world_to_screen(*self._cursor_world))
            symbols.draw_wire(canvas, preview, palette, tags=('handle',),
                              colour=palette['accent'], width=2)
        elif self.mode == 'place' and self.place_kind:
            sx, sy = canvas.world_to_screen(*self._cursor_world)
            ghost = component(self.place_kind, '', self._cursor_world[0], self._cursor_world[1])
            part_library[self.place_kind]['draw'](canvas, sx, sy, 0, palette,
                                                  ('handle',), False, ghost, None)

        # rubber band
        if self._drag is not None and self._drag.get('kind') == 'rubber' and 'current' in self._drag:
            x1, y1 = canvas.world_to_screen(*self._drag['origin'])
            x2, y2 = canvas.world_to_screen(*self._drag['current'])
            canvas.create_rectangle(x1, y1, x2, y2, outline=palette['accent'],
                                    dash=(3, 3), tags=('handle',))

    def _draw_component(self, part, selected):
        canvas = self.canvas
        palette = canvas.palette
        sx, sy = canvas.world_to_screen(part.x, part.y)
        tags = ('part', f'ref:{part.ref_des}')
        state = self.result.part_results.get(part.ref_des) if self.result and self.result.ok else None

        spec = part_library[part.kind]
        spec['draw'](canvas, sx, sy, part.rotation, palette, tags, part.mirrored, part, state)

        if selected:
            min_x, min_y, max_x, max_y = part.bounds(margin=14)
            x1, y1 = canvas.world_to_screen(min_x, min_y)
            x2, y2 = canvas.world_to_screen(max_x, max_y)
            canvas.create_rectangle(x1, y1, x2, y2, outline=palette['selection'],
                                    dash=(3, 2), tags=('handle',))

        # pin dots make it obvious where a wire has to land
        for pin_x, pin_y in part.pin_positions():
            px, py = canvas.world_to_screen(pin_x, pin_y)
            symbols.draw_junction(canvas, px, py, palette, tags=tags,
                                  radius=max(1.5, 2.0 * canvas.zoom), colour=palette['muted'])

        if self.show_labels.get():
            caption = part.ref_des
            if part.value_text and part.kind != 'ground':
                unit = unit_for(part.kind)
                suffix = unit.split()[0] if unit else ''
                caption = f'{part.ref_des}  {part.value_text}{suffix}'
            cx, cy, anchor = self._caption_position(part, sx, sy, side=-1)
            symbols.draw_label(canvas, cx, cy, caption, palette,
                               tags=('part',), anchor=anchor, size=8)

    def _caption_position(self, part, sx, sy, side=-1):
        """
        Put captions clear of the symbol: above/below a horizontal part, left/right
        of a vertical one. `side` is -1 for the first caption and +1 for the second.
        """
        offset = 24 * max(self.canvas.zoom, 0.6)
        if part.rotation % 180 == 0:
            return sx, sy + side * offset, ('s' if side < 0 else 'n')
        return sx + side * offset, sy, ('e' if side < 0 else 'w')

    def _junction_points(self):
        """Grid points where three or more wire ends or pins coincide."""
        counts = {}
        for wire_item in self.doc.wires:
            for point in wire_item.points:
                key = (round(point[0], 3), round(point[1], 3))
                counts[key] = counts.get(key, 0) + 1
        for part in self.doc.components:
            for pin in part.pin_positions():
                key = (round(pin[0], 3), round(pin[1], 3))
                counts[key] = counts.get(key, 0) + 1
        return [point for point, count in counts.items() if count >= 3]

    def _draw_overlay(self):
        if self.result is None or not self.result.ok:
            return
        canvas = self.canvas
        palette = canvas.palette

        if self.show_voltages.get():
            for net_id, voltage in self.result.node_voltages.items():
                anchor = self._net_anchor(net_id)
                if anchor is None:
                    continue
                sx, sy = canvas.world_to_screen(*anchor)
                symbols.draw_label(canvas, sx + 10, sy - 13,
                                   format_value(voltage, 'V'), palette,
                                   tags=('overlay',), anchor='w',
                                   colour=palette['voltage'], size=8, weight='bold')

        for part in self.doc.components:
            info = self.result.part_results.get(part.ref_des)
            if not info:
                continue
            pins = part.pin_positions()
            if len(pins) < 2:
                continue
            sx, sy = canvas.world_to_screen(part.x, part.y)
            captions = []
            if self.show_currents.get():
                captions.append(format_value(info['current'], 'A'))
            if self.show_power.get():
                captions.append(format_value(info['power'], 'W'))
            if captions:
                # opposite side from the ref-des caption so the two never collide
                cx, cy, anchor = self._caption_position(part, sx, sy, side=1)
                symbols.draw_label(canvas, cx, cy, '  '.join(captions),
                                   palette, tags=('overlay',), anchor=anchor,
                                   colour=palette['current'], size=8, weight='bold')

    def _net_anchor(self, net_id):
        """A world point to hang a net's voltage label on."""
        if self.result is None or self.result.netlist is None:
            return None
        members = self.result.netlist.nets.get(net_id)
        if not members:
            return None
        ref_des, pin_index = sorted(members)[0]
        part = self.doc.component_by_ref(ref_des)
        if part is None:
            return None
        pins = part.pin_positions()
        return pins[pin_index] if pin_index < len(pins) else None

    # ------------------------------------------------------------ documents
    def new_document(self):
        self.push_undo()
        self.doc = document()
        self.selection = []
        self._current_file = None
        self.title('Electronics Workbench')
        self._after_change(record=False)

    def load_example(self, index):
        name, builder = example_circuits[index]
        try:
            self.example_menu.set(name)
        except Exception:
            pass
        self.push_undo()
        self.doc = builder()
        self.selection = []
        self._current_file = None
        self.after(60, self.fit_view)
        self._after_change(record=False)

    def _on_example_selected(self, name):
        for index, (example_name, _builder) in enumerate(example_circuits):
            if example_name == name:
                self.load_example(index)
                return

    def open_document(self):
        path = filedialog.askopenfilename(
            parent=self, title='Open Circuit',
            filetypes=[('Workbench Circuit', '*.etwb'), ('JSON', '*.json'), ('All files', '*.*')])
        if not path:
            return
        try:
            with open(path, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
            loaded = document.from_dict(data)
        except Exception as load_error:
            messagebox.showerror('Open Failed', f'Could not read that circuit:\n{load_error}',
                                 parent=self)
            return
        self.push_undo()
        self.doc = loaded
        self.selection = []
        self._current_file = path
        self.title(f'Electronics Workbench - {os.path.basename(path)}')
        self.after(60, self.fit_view)
        self._after_change(record=False)

    def save_document(self):
        path = filedialog.asksaveasfilename(
            parent=self, title='Save Circuit', defaultextension='.etwb',
            initialfile=os.path.basename(self._current_file or 'circuit.etwb'),
            filetypes=[('Workbench Circuit', '*.etwb'), ('JSON', '*.json'), ('All files', '*.*')])
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8') as handle:
                json.dump(self.doc.to_dict(), handle, indent=2)
        except Exception as save_error:
            messagebox.showerror('Save Failed', f'Could not write that file:\n{save_error}',
                                 parent=self)
            return
        self._current_file = path
        self.title(f'Electronics Workbench - {os.path.basename(path)}')
        self.status_label.configure(text=f'Saved to {os.path.basename(path)}')

    def export_image(self):
        save_canvas_image(self.canvas, self, 'Export Schematic', 'schematic')

    def _autosave_tick(self):
        """Keep a recoverable copy on disk; failures here must never interrupt editing."""
        try:
            if not self.doc.is_empty():
                with open(autosave_file_name, 'w', encoding='utf-8') as handle:
                    json.dump(self.doc.to_dict(), handle)
        except Exception:
            pass
        try:
            self.after(30000, self._autosave_tick)
        except Exception:
            pass

    # ---------------------------------------------------------- integration
    def load_document(self, doc):
        """Used by other tools to hand a circuit over to the workbench."""
        self.push_undo()
        self.doc = doc
        self.selection = []
        self._current_file = None
        self.after(60, self.fit_view)
        self._after_change(record=False)
