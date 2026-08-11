import customtkinter as ctk
from toolkit.utils.electric_utils import format_si_unit, copy_text_to_clipboard, show_error_dialog
from toolkit.utils.parsing import parse_value
from toolkit.windows.tool_window import tool_window
from toolkit.canvas.canvas_view import diagram_canvas
from toolkit.canvas.export import save_canvas_image
from toolkit.canvas import symbols


class equivalent_resistance_window(tool_window):
    def __init__(self, master_root):
        super().__init__(master_root, 'Equivalent Resistance')

        # layout
        self.content_frame = ctk.CTkFrame(self, corner_radius=8)
        self.content_frame.grid(row=0, column=0, sticky='nsew', padx=12, pady=12)
        self.content_frame.grid_columnconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(10, weight=1)

        # state
        self.mode_text = ctk.StringVar(value='Series')
        self.resistances_text = ctk.StringVar()
        self.auto_compute_enabled = ctk.BooleanVar(value=False)

        # values list builder state
        self.values_list = []
        self.single_value_text = ctk.StringVar()

        # header
        self.header_label = ctk.CTkLabel(self.content_frame, text='Compute equivalent resistance from a list')
        self.header_label.grid(row=0, column=0, sticky='w', padx=6, pady=(0, 6))

        # entry prompt
        self.label_prompt = ctk.CTkLabel(self.content_frame, text='Resistances list (Ω) - comma or space separated')
        self.label_prompt.grid(row=1, column=0, sticky='w', padx=6, pady=(2, 2))
        self.entry_values = ctk.CTkEntry(
            self.content_frame,
            textvariable=self.resistances_text,
            placeholder_text='Examples: 10, 20, 47k   or   2.2k 330 1M   or   4R7 1k 220'
        )
        self.entry_values.grid(row=2, column=0, sticky='we', padx=6, pady=(0, 6))

        # mode + actions row
        self.controls_row = ctk.CTkFrame(self.content_frame)
        self.controls_row.grid(row=3, column=0, sticky='we', padx=6, pady=(0, 6))
        self.controls_row.grid_columnconfigure(0, weight=1)
        self.segmented_mode = ctk.CTkSegmentedButton(self.controls_row, values=['Series', 'Parallel'],
                                                     variable=self.mode_text,
                                                     command=lambda _v=None: self._on_mode_changed())
        self.segmented_mode.grid(row=0, column=0, sticky='w', padx=0, pady=0)

        self.button_compute = ctk.CTkButton(self.controls_row, text='Compute', command=self.compute_equivalent_resistance)
        self.button_compute.grid(row=0, column=1, padx=(8, 0))
        self.button_reset = ctk.CTkButton(self.controls_row, text='Reset', command=self.reset_form)
        self.button_reset.grid(row=0, column=2, padx=8)
        self.checkbox_auto_compute = ctk.CTkCheckBox(
            self.controls_row,
            text='Auto-compute',
            variable=self.auto_compute_enabled,
            command=self._maybe_auto_compute
        )
        self.checkbox_auto_compute.grid(row=0, column=3, padx=8, sticky='e')

        # list builder (optional, friendlier UI)
        self.list_builder_frame = ctk.CTkFrame(self.content_frame)
        self.list_builder_frame.grid(row=4, column=0, sticky='we', padx=6, pady=(2, 6))
        self.list_builder_frame.grid_columnconfigure(1, weight=1)

        self.label_add_single = ctk.CTkLabel(self.list_builder_frame, text='Add single value (supports k/M/R):')
        self.label_add_single.grid(row=0, column=0, padx=(0, 6), pady=(0, 4), sticky='w')
        self.entry_single_value = ctk.CTkEntry(self.list_builder_frame, textvariable=self.single_value_text, placeholder_text='e.g., 4R7 or 330 or 2.2k or 1M')
        self.entry_single_value.grid(row=0, column=1, sticky='we', padx=(0, 6), pady=(0, 4))
        self.button_add_single = ctk.CTkButton(self.list_builder_frame, text='Add', width=80, command=self.add_single_value_to_list)
        self.button_add_single.grid(row=0, column=2, padx=(0, 6), pady=(0, 4))

        self.values_toolbar_row = ctk.CTkFrame(self.list_builder_frame)
        self.values_toolbar_row.grid(row=1, column=0, columnspan=3, sticky='we', pady=(0, 4))
        self.button_remove_last = ctk.CTkButton(self.values_toolbar_row, text='Remove last', command=self.remove_last_value)
        self.button_remove_last.pack(side='left', padx=4)
        self.button_clear_list = ctk.CTkButton(self.values_toolbar_row, text='Clear list', command=self.clear_values_list)
        self.button_clear_list.pack(side='left', padx=4)
        self.button_sort_asc = ctk.CTkButton(self.values_toolbar_row, text='Sort ↑', command=lambda: self.sort_values_list(True))
        self.button_sort_asc.pack(side='left', padx=4)
        self.button_sort_desc = ctk.CTkButton(self.values_toolbar_row, text='Sort ↓', command=lambda: self.sort_values_list(False))
        self.button_sort_desc.pack(side='left', padx=4)
        self.button_apply_list_to_entry = ctk.CTkButton(self.values_toolbar_row, text='Apply to input', command=self.apply_list_to_main_entry)
        self.button_apply_list_to_entry.pack(side='right', padx=4)

        self.values_preview_textbox = ctk.CTkTextbox(self.list_builder_frame, height=70)
        self.values_preview_textbox.grid(row=2, column=0, columnspan=3, sticky='we', padx=(0, 6))

        # status/result
        self.result_label = ctk.CTkLabel(self.content_frame, text='Result: ')
        self.result_label.grid(row=5, column=0, sticky='w', padx=6, pady=(2, 2))

        self.status_label = ctk.CTkLabel(self.content_frame, text='', text_color='orange')
        self.status_label.grid(row=6, column=0, sticky='w', padx=6, pady=(0, 4))

        # quick stats
        self.stats_row = ctk.CTkFrame(self.content_frame)
        self.stats_row.grid(row=7, column=0, sticky='we', padx=6, pady=(0, 6))
        self.label_count = ctk.CTkLabel(self.stats_row, text='Count: 0')
        self.label_count.pack(side='left', padx=6)
        self.label_min = ctk.CTkLabel(self.stats_row, text='Min: —')
        self.label_min.pack(side='left', padx=6)
        self.label_max = ctk.CTkLabel(self.stats_row, text='Max: —')
        self.label_max.pack(side='left', padx=6)

        # network diagram
        self.network_frame = ctk.CTkFrame(self.content_frame)
        self.network_frame.grid(row=8, column=0, sticky='nsew', padx=6, pady=(0, 6))
        self.network_canvas = diagram_canvas(self.network_frame, redraw_handler=self.draw_network, height=150)
        self.network_canvas.pack(fill='both', expand=True)
        self.content_frame.grid_rowconfigure(8, weight=1)

        # last computed network, so a resize or theme switch repaints it
        self.network_values = []
        self.network_equivalent = None

        # details output
        self.output_textbox = ctk.CTkTextbox(self.content_frame, height=180)
        self.output_textbox.grid(row=10, column=0, sticky='nsew', padx=6, pady=(0, 6))

        # footer
        self.footer_row = ctk.CTkFrame(self.content_frame)
        self.footer_row.grid(row=11, column=0, sticky='we', padx=6, pady=(0, 6))
        self.button_copy = ctk.CTkButton(self.footer_row, text='Copy Results', command=self.copy_result_to_clipboard)
        self.button_copy.pack(side='right', padx=6)
        self.button_save_diagram = ctk.CTkButton(
            self.footer_row,
            text='Save Diagram',
            command=lambda: save_canvas_image(self.network_canvas, self,
                                              'Save Resistor Network', 'resistor_network')
        )
        self.button_save_diagram.pack(side='right', padx=6)
        self.button_open_workbench = ctk.CTkButton(
            self.footer_row, text='Open in Workbench', command=self.open_in_workbench)
        self.button_open_workbench.pack(side='right', padx=6)

        # keybinds
        try:
            self.bind('<Return>', lambda event: self.compute_equivalent_resistance())
            self.bind('<Escape>', lambda event: self.reset_form())
        except Exception:
            pass

    def _on_mode_changed(self):
        self.network_canvas.request_redraw()
        self._maybe_auto_compute()

    def _maybe_auto_compute(self):
        if self.auto_compute_enabled.get():
            self.compute_equivalent_resistance()

    # ---------- list builder helpers ----------
    def add_single_value_to_list(self):
        token = (self.single_value_text.get() or '').strip()
        if not token:
            return
        try:
            value_ohms = self.parse_one_resistance(token)
            self.values_list.append(value_ohms)
            self.single_value_text.set('')
            self.refresh_values_preview()
            self._maybe_auto_compute()
        except Exception as parse_error:
            show_error_dialog(str(parse_error))

    def remove_last_value(self):
        if self.values_list:
            self.values_list.pop()
            self.refresh_values_preview()
            self._maybe_auto_compute()

    def clear_values_list(self):
        self.values_list = []
        self.refresh_values_preview()
        self._maybe_auto_compute()

    def sort_values_list(self, ascending: bool = True):
        try:
            self.values_list = sorted(self.values_list, reverse=(not ascending))
            self.refresh_values_preview()
            self._maybe_auto_compute()
        except Exception:
            pass

    def refresh_values_preview(self):
        try:
            self.values_preview_textbox.delete('1.0', 'end')
            if not self.values_list:
                return
            lines = [format_si_unit(v, 'Ω') for v in self.values_list]
            self.values_preview_textbox.insert('end', ', '.join(lines))
            # update quick stats
            self.label_count.configure(text=f'Count: {len(self.values_list)}')
            self.label_min.configure(text=f'Min: {format_si_unit(min(self.values_list), "Ω")}')
            self.label_max.configure(text=f'Max: {format_si_unit(max(self.values_list), "Ω")}')
        except Exception:
            pass

    def apply_list_to_main_entry(self):
        try:
            if not self.values_list:
                return
            join_text = ', '.join([format_si_unit(v, 'Ω').replace(' Ω', '') for v in self.values_list])
            self.resistances_text.set(join_text)
            self._maybe_auto_compute()
        except Exception:
            pass

    # ---------- parsing ----------
    def parse_resistances(self, raw_text: str):
        """
        Parse a comma or space separated list of resistances into floats (ohms).
        Suffix handling lives in utils.parsing.parse_value, which already covers
        SI suffixes (1k, 2.2u) and resistor notation (4R7, 1K2, 2M2).
        """
        if not raw_text or not raw_text.strip():
            return []

        normalized = raw_text.replace(',', ' ')
        tokens = [t for t in normalized.split(' ') if t.strip()]
        return [self.parse_one_resistance(token) for token in tokens]

    def parse_one_resistance(self, token: str) -> float:
        piece = (token or '').strip()
        if not piece:
            raise ValueError('Empty resistance token.')
        try:
            return parse_value(piece)
        except Exception:
            raise ValueError(f'Invalid resistance: "{token}"')

    # ---------- compute ----------
    def compute_equivalent_resistance(self):
        self.status_label.configure(text='')
        self.output_textbox.delete('1.0', 'end')

        raw_values_text = (self.resistances_text.get() or '').strip()
        values_from_entry = []
        if raw_values_text:
            try:
                values_from_entry = self.parse_resistances(raw_values_text)
            except Exception as parse_error:
                self.status_label.configure(text=str(parse_error))
                show_error_dialog(str(parse_error))
                return

        # Merge with list-builder values if present
        values_all = []
        if self.values_list:
            values_all.extend(self.values_list)
        if values_from_entry:
            values_all.extend(values_from_entry)

        if not values_all:
            self.result_label.configure(text='Result: ')
            self.status_label.configure(text='Enter or add one or more resistances to compute.')
            self._clear_network()
            return

        try:
            calculation_mode = self.mode_text.get().strip().lower()
            details_lines = []
            details_lines.append('Details')
            details_lines.append('-------')

            # Pretty list of inputs
            values_formatted = [format_si_unit(v, 'Ω') for v in values_all]
            details_lines.append('Input values: ' + ', '.join(values_formatted))
            details_lines.append('Mode: ' + ('Series' if calculation_mode.startswith('s') else 'Parallel'))

            if calculation_mode.startswith('s'):
                equivalent_value = sum(values_all)
                details_lines.append('Computation: R_eq = Σ R_i')
            else:
                inverse_sum = 0.0
                for resistance_value in values_all:
                    if resistance_value <= 0:
                        raise ValueError('All resistances must be > 0 for parallel calculation.')
                    inverse_sum += 1.0 / resistance_value
                equivalent_value = float('inf') if inverse_sum == 0 else (1.0 / inverse_sum)
                details_lines.append('Computation: 1/R_eq = Σ (1/R_i)')

            formatted_result = format_si_unit(equivalent_value, 'Ω')
            self.result_label.configure(text='Result: ' + formatted_result)

            # feed the network diagram
            self.network_values = list(values_all)
            self.network_equivalent = equivalent_value
            self.network_canvas.request_redraw()

            # Quick stats block
            count_value = len(values_all)
            min_value = min(values_all)
            max_value = max(values_all)
            self.label_count.configure(text=f'Count: {count_value}')
            self.label_min.configure(text=f'Min: {format_si_unit(min_value, "Ω")}')
            self.label_max.configure(text=f'Max: {format_si_unit(max_value, "Ω")}')

            # Hints
            if not calculation_mode.startswith('s') and count_value >= 2:
                smallest = min_value
                if equivalent_value < smallest * 0.9:
                    details_lines.append('Tip: Parallel equivalent is notably lower than the smallest resistor.')

            # Write details
            self.output_textbox.insert('end', '\n'.join(details_lines))

        except Exception as compute_error:
            error_text = str(compute_error)
            self.status_label.configure(text=error_text)
            show_error_dialog(error_text)

    # ---------- network diagram ----------
    def _clear_network(self):
        self.network_values = []
        self.network_equivalent = None
        self.network_canvas.request_redraw()

    def draw_network(self):
        """
        Draw the actual network being solved: a series chain, or a parallel ladder
        between two rails. Falls back to a hint when nothing has been computed yet.
        """
        canvas = self.network_canvas
        canvas.delete("all")
        if not canvas.is_ready():
            return

        p = canvas.palette
        w, h = canvas.winfo_width(), canvas.winfo_height()
        values = self.network_values

        if not values:
            canvas.create_text(w / 2, h / 2, text='Compute to see the resistor network',
                               fill=p['muted'], font=('Arial', 10))
            return

        is_series = self.mode_text.get().strip().lower().startswith('s')
        # Beyond a dozen parts the symbols stop being readable, so summarise instead
        shown = values[:12]
        truncated = len(values) - len(shown)

        if is_series:
            self._draw_series_chain(canvas, p, w, h, shown)
        else:
            self._draw_parallel_ladder(canvas, p, w, h, shown)

        if self.network_equivalent is not None:
            canvas.create_text(w / 2, h - 12,
                               text=f'R_eq = {format_si_unit(self.network_equivalent, "Ω")}',
                               fill=p['highlight'], font=('Arial', 11, 'bold'))
        if truncated > 0:
            canvas.create_text(w - 8, 12, text=f'+{truncated} more', anchor='e',
                               fill=p['muted'], font=('Arial', 9))

    def _draw_series_chain(self, canvas, p, w, h, values):
        y = h / 2 - 8
        margin = 30
        span = max(w - 2 * margin, 60)
        slot = span / len(values)
        body = min(slot * 0.62, 52)

        first_cx = margin + slot * 0.5
        last_cx = margin + slot * (len(values) - 0.5)
        symbols.draw_wire(canvas, [(margin - 18, y), (first_cx - body / 2, y)], p)
        for index, value in enumerate(values):
            cx = margin + slot * (index + 0.5)
            symbols.draw_resistor(canvas, cx, y, 0, p, length=body, height=13)
            symbols.draw_label(canvas, cx, y - 18, format_si_unit(value, 'Ω'), p,
                               anchor='s', size=8)
            if index < len(values) - 1:
                symbols.draw_wire(canvas, [(cx + body / 2, y), (cx + slot - body / 2, y)], p)
        symbols.draw_wire(canvas, [(last_cx + body / 2, y), (margin + span + 18, y)], p)

    def _draw_parallel_ladder(self, canvas, p, w, h, values):
        margin = 44
        top_y = 26
        bottom_y = h - 34
        span = max(w - 2 * margin, 60)
        slot = span / len(values)
        body = min(bottom_y - top_y - 24, 46)

        # the two rails every branch hangs between
        symbols.draw_wire(canvas, [(margin - 20, top_y), (margin + span, top_y)], p)
        symbols.draw_wire(canvas, [(margin - 20, bottom_y), (margin + span, bottom_y)], p)

        for index, value in enumerate(values):
            cx = margin + slot * (index + 0.5)
            mid_y = (top_y + bottom_y) / 2
            symbols.draw_wire(canvas, [(cx, top_y), (cx, mid_y - body / 2)], p)
            symbols.draw_wire(canvas, [(cx, mid_y + body / 2), (cx, bottom_y)], p)
            symbols.draw_resistor(canvas, cx, mid_y, 90, p, length=body, height=13)
            symbols.draw_junction(canvas, cx, top_y, p, radius=2.5)
            symbols.draw_junction(canvas, cx, bottom_y, p, radius=2.5)
            symbols.draw_label(canvas, cx + 11, mid_y, format_si_unit(value, 'Ω'), p,
                               anchor='w', size=8)

    # ---------- workbench handoff ----------
    def open_in_workbench(self):
        """Build the current network as a real circuit and open it in the workbench."""
        if not self.network_values:
            self.status_label.configure(text='Compute a network first.')
            return

        from toolkit.workbench.model import document, component, wire
        from toolkit.windows.workbench_window import workbench_window

        values = self.network_values[:12]
        is_series = self.mode_text.get().strip().lower().startswith('s')
        doc = document()

        if is_series:
            # one chain of resistors along a row, ends brought back to a 1 V source
            x = 200
            for index, value_ohms in enumerate(values):
                doc.add_component(component('resistor', f'R{index + 1}', x, 100, f'{value_ohms:g}'))
                if index:
                    doc.add_wire(wire([(x - 20, 100), (x - 60, 100)]))
                x += 80
            right_edge = x - 80 + 20
            doc.add_component(component('voltage_source', 'V1', 100, 160, '1', rotation=270))
            doc.add_component(component('ground', 'GND1', 100, 200, '', rotation=90))
            doc.add_wire(wire([(100, 130), (100, 100), (180, 100)]))
            doc.add_wire(wire([(right_edge, 100), (right_edge, 220), (100, 220), (100, 190)]))
        else:
            # every resistor bridges the same pair of rails
            x = 200
            for index, value_ohms in enumerate(values):
                doc.add_component(component('resistor', f'R{index + 1}', x, 160,
                                            f'{value_ohms:g}', rotation=90))
                doc.add_wire(wire([(x, 140), (x, 100)]))
                doc.add_wire(wire([(x, 180), (x, 220)]))
                if index:
                    doc.add_wire(wire([(x, 100), (x - 80, 100)]))
                    doc.add_wire(wire([(x, 220), (x - 80, 220)]))
                x += 80
            doc.add_component(component('voltage_source', 'V1', 100, 160, '1', rotation=270))
            doc.add_component(component('ground', 'GND1', 100, 260, '', rotation=90))
            doc.add_wire(wire([(100, 130), (100, 100), (200, 100)]))
            doc.add_wire(wire([(100, 190), (100, 250)]))
            doc.add_wire(wire([(100, 250), (100, 220), (200, 220)]))

        bench = workbench_window(self.master)
        bench.load_document(doc)
        bench.focus()

    # ---------- misc UI ----------
    def reset_form(self):
        self.resistances_text.set('')
        self.mode_text.set('Series')
        self.values_list = []
        self.refresh_values_preview()
        self._clear_network()
        self.result_label.configure(text='Result: ')
        self.status_label.configure(text='')
        try:
            self.output_textbox.delete('1.0', 'end')
        except Exception:
            pass
        # reset quick stats
        self.label_count.configure(text='Count: 0')
        self.label_min.configure(text='Min: —')
        self.label_max.configure(text='Max: —')

    def fill_example_values(self, mode_name: str = 'Series'):
        # Provide curated examples for both modes (entry + list builder)
        if str(mode_name).lower().startswith('p'):
            self.mode_text.set('Parallel')
            self.values_list = [self.parse_one_resistance(x) for x in ['220', '330', '470']]
            self.resistances_text.set('220, 330, 470')
        else:
            self.mode_text.set('Series')
            self.values_list = [self.parse_one_resistance(x) for x in ['1k', '2.2k', '330']]
            self.resistances_text.set('1k, 2.2k, 330')
        self.refresh_values_preview()
        self.compute_equivalent_resistance()

    def copy_result_to_clipboard(self):
        try:
            header_text = self.result_label.cget('text') or ''
            details_text = self.output_textbox.get('1.0', 'end').strip()
            preview_text = self.values_preview_textbox.get('1.0', 'end').strip()
            final_text = header_text.strip()
            if preview_text:
                final_text += '\nList: ' + preview_text
            if details_text:
                final_text = final_text + '\n' + details_text
            copy_text_to_clipboard(self, final_text)
        except Exception as copy_error:
            show_error_dialog(str(copy_error))