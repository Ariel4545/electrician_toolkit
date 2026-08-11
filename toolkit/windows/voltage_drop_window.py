import customtkinter as ctk
from tkinter import messagebox
from toolkit.utils.electric_utils import (
    awg_order_desc, get_awg_label, parse_awg_label,
    safe_float, copy_text_to_clipboard, show_error_dialog,
    compute_drop_values, compute_max_one_way_length_for_target, phase_multiplier
)
from toolkit.windows.tool_window import tool_window
from toolkit.canvas.canvas_view import diagram_canvas
from toolkit.canvas.export import save_canvas_image
from toolkit.canvas import symbols


class voltage_drop_window(tool_window):
    def __init__(self, master_root):
        super().__init__(master_root, 'Voltage Drop Calculator')
        self.content_frame = ctk.CTkFrame(self, corner_radius=8)
        self.content_frame.grid(row=0, column=0, sticky='nsew', padx=12, pady=12)
        for column_index in range(4):
            self.content_frame.grid_columnconfigure(column_index, weight=1)

        self.system_voltage_text = ctk.StringVar()
        self.load_current_text = ctk.StringVar()
        self.length_one_way_feet_text = ctk.StringVar()
        self.power_factor_text = ctk.StringVar(value='1.0')
        self.material_text = ctk.StringVar(value='Copper')
        self.phase_text = ctk.StringVar(value='Single-phase')
        self.awg_choice_text = ctk.StringVar(value=get_awg_label(awg_order_desc[3]))
        self.target_drop_percent_text = ctk.StringVar(value='3.0')

        self.label_system_voltage = ctk.CTkLabel(self.content_frame, text='System Voltage (V)')
        self.label_system_voltage.grid(row=0, column=0, sticky='e', padx=6, pady=6)
        self.entry_system_voltage = ctk.CTkEntry(self.content_frame, textvariable=self.system_voltage_text)
        self.entry_system_voltage.grid(row=0, column=1, sticky='we', padx=6, pady=6)

        self.label_load_current = ctk.CTkLabel(self.content_frame, text='Load Current (A)')
        self.label_load_current.grid(row=1, column=0, sticky='e', padx=6, pady=6)
        self.entry_load_current = ctk.CTkEntry(self.content_frame, textvariable=self.load_current_text)
        self.entry_load_current.grid(row=1, column=1, sticky='we', padx=6, pady=6)

        self.label_length_feet = ctk.CTkLabel(self.content_frame, text='One-way Length (ft)')
        self.label_length_feet.grid(row=2, column=0, sticky='e', padx=6, pady=6)
        self.entry_length_feet = ctk.CTkEntry(self.content_frame, textvariable=self.length_one_way_feet_text)
        self.entry_length_feet.grid(row=2, column=1, sticky='we', padx=6, pady=6)

        self.label_material = ctk.CTkLabel(self.content_frame, text='Material')
        self.label_material.grid(row=0, column=2, sticky='e', padx=6, pady=6)
        self.option_material = ctk.CTkOptionMenu(
            self.content_frame,
            variable=self.material_text,
            values=['Copper', 'Aluminum'],
            command=lambda _v: self._maybe_compute()
        )
        self.option_material.grid(row=0, column=3, sticky='we', padx=6, pady=6)

        self.label_phase = ctk.CTkLabel(self.content_frame, text='Phase')
        self.label_phase.grid(row=1, column=2, sticky='e', padx=6, pady=6)
        self.option_phase = ctk.CTkOptionMenu(
            self.content_frame,
            variable=self.phase_text,
            values=['Single-phase', 'Three-phase'],
            command=lambda _v: self._maybe_compute()
        )
        self.option_phase.grid(row=1, column=3, sticky='we', padx=6, pady=6)

        self.label_power_factor = ctk.CTkLabel(self.content_frame, text='Power Factor')
        self.label_power_factor.grid(row=2, column=2, sticky='e', padx=6, pady=6)
        self.entry_power_factor = ctk.CTkEntry(self.content_frame, textvariable=self.power_factor_text)
        self.entry_power_factor.grid(row=2, column=3, sticky='we', padx=6, pady=6)

        self.label_awg = ctk.CTkLabel(self.content_frame, text='AWG')
        self.label_awg.grid(row=3, column=0, sticky='e', padx=6, pady=6)
        self.option_awg = ctk.CTkOptionMenu(
            self.content_frame,
            variable=self.awg_choice_text,
            values=[get_awg_label(x) for x in awg_order_desc],
            command=lambda _v: self._maybe_compute()
        )
        self.option_awg.grid(row=3, column=1, sticky='we', padx=6, pady=6)

        self.actions_frame = ctk.CTkFrame(self.content_frame)
        self.actions_frame.grid(row=3, column=2, columnspan=2, sticky='we', padx=6, pady=6)
        self.button_compute = ctk.CTkButton(self.actions_frame, text='Compute', command=self.compute_voltage_drop)
        self.button_compute.pack(side='left', padx=6)
        self.button_suggest_awg = ctk.CTkButton(self.actions_frame, text='Suggest AWG', command=self.suggest_awg_for_target_drop)
        self.button_suggest_awg.pack(side='left', padx=6)

        self.label_target_drop = ctk.CTkLabel(self.content_frame, text='Target Drop (%)')
        self.label_target_drop.grid(row=4, column=0, sticky='e', padx=6, pady=6)
        self.entry_target_drop = ctk.CTkEntry(self.content_frame, textvariable=self.target_drop_percent_text)
        self.entry_target_drop.grid(row=4, column=1, sticky='we', padx=6, pady=6)

        # conductor run diagram
        self.run_frame = ctk.CTkFrame(self.content_frame)
        self.run_frame.grid(row=5, column=0, columnspan=4, sticky='nsew', padx=6, pady=(6, 0))
        self.run_canvas = diagram_canvas(self.run_frame, redraw_handler=self._redraw_run, height=150)
        self.run_canvas.pack(fill='both', expand=True)
        self.content_frame.grid_rowconfigure(5, weight=1)

        # last computed run, so a resize or theme switch repaints it
        self.run_state = None

        self.output_textbox = ctk.CTkTextbox(self.content_frame, height=190)
        self.output_textbox.grid(row=6, column=0, columnspan=4, sticky='nsew', padx=6, pady=(6, 6))
        self.button_copy_results = ctk.CTkButton(
            self.content_frame,
            text='Copy Results',
            command=lambda: copy_text_to_clipboard(self, self.output_textbox.get('1.0', 'end').strip())
        )
        self.button_copy_results.grid(row=7, column=3, sticky='e', padx=6, pady=(0, 6))
        self.button_save_diagram = ctk.CTkButton(
            self.content_frame,
            text='Save Diagram',
            command=lambda: save_canvas_image(self.run_canvas, self,
                                              'Save Conductor Run', 'voltage_drop')
        )
        self.button_save_diagram.grid(row=7, column=2, sticky='e', padx=6, pady=(0, 6))
        self.content_frame.grid_rowconfigure(6, weight=1)

        # Quick keyboard bindings for smoother UX
        try:
            for widget in (
                self.entry_system_voltage, self.entry_load_current, self.entry_length_feet,
                self.entry_power_factor
            ):
                widget.bind('<Return>', lambda _e: self.compute_voltage_drop())
            self.entry_target_drop.bind('<Return>', lambda _e: self.suggest_awg_for_target_drop())
            # Recompute as user types when essential inputs are present
            for widget in (self.entry_system_voltage, self.entry_load_current, self.entry_length_feet, self.entry_power_factor):
                widget.bind('<KeyRelease>', lambda _e: self._maybe_compute())
        except Exception:
            pass

    def _parse_and_validate(self):
        """
        Parse inputs, validate ranges, and return a dict or raise ValueError with a friendly message.
        """
        system_voltage_v = safe_float(self.system_voltage_text.get())
        load_current_a = safe_float(self.load_current_text.get())
        length_one_way_ft = safe_float(self.length_one_way_feet_text.get())
        power_factor_value = safe_float(self.power_factor_text.get())
        if system_voltage_v is None or load_current_a is None or length_one_way_ft is None:
            raise ValueError('Please fill System Voltage, Load Current, and Length.')
        if system_voltage_v <= 0:
            raise ValueError('System Voltage must be greater than zero.')
        if load_current_a < 0:
            raise ValueError('Load Current cannot be negative.')
        if length_one_way_ft < 0:
            raise ValueError('Length cannot be negative.')
        # PF handling: clamp and warn once per compute if out-of-range
        pf = 1.0 if power_factor_value is None else power_factor_value
        clamped_pf = max(0.0, min(1.0, pf))
        if pf != clamped_pf:
            try:
                messagebox.showwarning('Power Factor', 'Power factor must be in [0, 1]. It was clamped to the nearest bound.')
            except Exception:
                pass
        return {
            'V': float(system_voltage_v),
            'I': float(load_current_a),
            'L1': float(length_one_way_ft),
            'pf': float(clamped_pf),
            'material': self.material_text.get(),
            'phase': self.phase_text.get(),
        }

    def _build_result_lines(self, vals, awg_value, include_sanity_note: bool = False):
        """
        Build the readout lines shared by the live preview and the explicit Compute action.
        """
        drop_volts_value, drop_percent_value, resistance_one_way_ohm = compute_drop_values(
            vals['V'], vals['I'], vals['L1'], awg_value, vals['material'], vals['phase'], vals['pf']
        )
        two_way_length_ft = phase_multiplier(vals['phase']) * vals['L1']
        lines_list = [
            f'Material: {vals["material"]}',
            f'AWG: {get_awg_label(awg_value)}',
            f'Phase: {vals["phase"]}, PF: {vals["pf"]:.3f}',
            f'One-way length: {vals["L1"]:.3f} ft (effective path ≈ {two_way_length_ft:.3f} ft)',
            f'Line R (one-way): {resistance_one_way_ohm:.6f} Ω',
            f'Voltage drop: {drop_volts_value:.3f} V ({drop_percent_value:.2f} %)',
            f'Estimated load voltage: {vals["V"] - drop_volts_value:.3f} V',
        ]
        if include_sanity_note and drop_volts_value > vals['V']:
            lines_list.append('Note: Computed drop exceeds system voltage; check inputs.')
        # Also show max allowable length for current AWG at target %, if target is set
        target_drop_percent = safe_float(self.target_drop_percent_text.get())
        if target_drop_percent and target_drop_percent > 0:
            max_len = compute_max_one_way_length_for_target(
                vals['V'], vals['I'], awg_value, vals['material'], vals['phase'], vals['pf'], target_drop_percent
            )
            if max_len is not None:
                lines_list.append(f'Max one-way length for {target_drop_percent:.2f}% target with this AWG: {max_len:.2f} ft')
        return lines_list, drop_volts_value, drop_percent_value

    def _show_result_lines(self, lines_list):
        self.output_textbox.delete('1.0', 'end')
        self.output_textbox.insert('end', '\n'.join(lines_list))

    def _maybe_compute(self):
        """
        Best-effort live recompute without modal errors; only updates when inputs are valid.
        """
        try:
            vals = self._parse_and_validate()
            awg_value = parse_awg_label(self.awg_choice_text.get())
            lines_list, drop_volts_value, drop_percent_value = self._build_result_lines(vals, awg_value)
            self._show_result_lines(lines_list)
            self._draw_run(vals, awg_value, drop_volts_value, drop_percent_value)
        except Exception:
            # silent for live updates
            pass

    def compute_voltage_drop(self):
        try:
            vals = self._parse_and_validate()
        except ValueError as ve:
            show_error_dialog(str(ve))
            return
        try:
            awg_value = parse_awg_label(self.awg_choice_text.get())
            lines_list, drop_volts_value, drop_percent_value = self._build_result_lines(
                vals, awg_value, include_sanity_note=True
            )
            self._show_result_lines(lines_list)
            self._draw_run(vals, awg_value, drop_volts_value, drop_percent_value)
        except Exception as compute_error:
            show_error_dialog(f'Error: {compute_error}')

    # ---------- conductor run diagram ----------
    def _draw_run(self, vals, awg_value, drop_volts_value, drop_percent_value):
        self.run_state = (dict(vals), awg_value, drop_volts_value, drop_percent_value)
        self.run_canvas.request_redraw()

    def _drop_severity_colour(self, palette, drop_percent_value):
        """Green under 3%, amber to 5%, red beyond - the usual branch-circuit guidance."""
        if drop_percent_value > 5.0:
            return palette['error']
        if drop_percent_value > 3.0:
            return palette['warning']
        return palette['ok']

    def _redraw_run(self):
        canvas = self.run_canvas
        canvas.delete('all')
        if not canvas.is_ready():
            return

        p = canvas.palette
        w, h = canvas.winfo_width(), canvas.winfo_height()

        if self.run_state is None:
            canvas.create_text(w / 2, h / 2, text='Compute to see the conductor run',
                               fill=p['muted'], font=('Arial', 10))
            return

        vals, awg_value, drop_volts_value, drop_percent_value = self.run_state
        severity = self._drop_severity_colour(p, drop_percent_value)

        left = 58
        right = w - 58
        y_top = 42
        y_bottom = h - 62
        if right <= left:
            return

        # source on the left, load on the right, conductors between them
        mid_y = (y_top + y_bottom) / 2
        symbols.draw_voltage_source(canvas, left, mid_y, 90, p, length=0, radius=15)
        symbols.draw_label(canvas, left - 20, mid_y, f'{vals["V"]:.6g} V', p,
                           anchor='e', colour=p['outline'], weight='bold')

        # source rails up and down to the two conductors
        symbols.draw_wire(canvas, [(left, mid_y - 15), (left, y_top), (right - 22, y_top)],
                          p, colour=severity, width=3)
        symbols.draw_wire(canvas, [(left, mid_y + 15), (left, y_bottom), (right - 22, y_bottom)],
                          p, colour=severity, width=3)

        # load
        symbols.draw_resistor(canvas, right - 22, (y_top + y_bottom) / 2, 90, p,
                              length=(y_bottom - y_top), height=16)
        symbols.draw_label(canvas, right - 4, (y_top + y_bottom) / 2,
                           f'{vals["I"]:.6g} A', p, anchor='w', weight='bold')

        # conductor annotations
        mid_x = (left + right) / 2
        symbols.draw_label(canvas, mid_x, y_top - 8,
                           f'{get_awg_label(awg_value)} AWG {vals["material"]}  -  '
                           f'{vals["L1"]:.6g} ft one-way  -  {vals["phase"]}',
                           p, anchor='s', size=9)

        # Drop bar over a 0-10% window: the 3% and 5% guidance marks are what matter,
        # and against a full 0-100% scale a typical drop is an invisible sliver.
        bar_scale_percent = 10.0
        bar_left, bar_right = left, right
        bar_y = h - 30
        bar_height = 12
        canvas.create_rectangle(bar_left, bar_y, bar_right, bar_y + bar_height,
                                fill=p['fill'], outline=p['muted'])
        filled = max(0.0, min(1.0, drop_percent_value / bar_scale_percent))
        if filled > 0:
            canvas.create_rectangle(bar_left, bar_y,
                                    bar_left + (bar_right - bar_left) * filled, bar_y + bar_height,
                                    fill=severity, outline=severity)
        # the 3% and 5% guidance marks
        for mark in (3.0, 5.0):
            mark_x = bar_left + (bar_right - bar_left) * (mark / bar_scale_percent)
            canvas.create_line(mark_x, bar_y - 3, mark_x, bar_y + bar_height + 3,
                               fill=p['label'], dash=(2, 2))
            canvas.create_text(mark_x, bar_y - 6, text=f'{mark:.0f}%', anchor='s',
                               fill=p['label'], font=('Arial', 7))
        canvas.create_text(bar_right, bar_y - 6, text=f'{bar_scale_percent:.0f}%+', anchor='se',
                           fill=p['muted'], font=('Arial', 7))

        canvas.create_text(bar_left, bar_y + bar_height + 4,
                           text=f'Drop {drop_volts_value:.3f} V ({drop_percent_value:.2f} %)',
                           anchor='nw', fill=severity, font=('Arial', 9, 'bold'))
        canvas.create_text(bar_right, bar_y + bar_height + 4,
                           text=f'Load sees {vals["V"] - drop_volts_value:.3f} V',
                           anchor='ne', fill=p['label'], font=('Arial', 9))

    def suggest_awg_for_target_drop(self):
        try:
            vals = self._parse_and_validate()
        except ValueError as ve:
            show_error_dialog(str(ve))
            return
        target_drop_percent = safe_float(self.target_drop_percent_text.get()) or 3.0
        if target_drop_percent <= 0:
            show_error_dialog('Target Drop must be greater than 0%.')
            return

        phase_name = vals['phase']
        material_name = vals['material']
        # Evaluate all available sizes and pick the smallest conductor that still meets the target (closest from below).
        candidates = []
        for awg_value in awg_order_desc:
            try:
                _, drop_percent_value, _ = compute_drop_values(
                    vals['V'], vals['I'], vals['L1'], awg_value, material_name, phase_name, vals['pf']
                )
            except Exception:
                continue
            if drop_percent_value <= target_drop_percent:
                candidates.append((drop_percent_value, awg_value))

        if not candidates:
            messagebox.showwarning('Suggestion', 'No AWG in table meets the target drop for given inputs.')
            return

        # Sort by percent ascending; pick the highest percent (closest to target) -> smallest acceptable conductor
        candidates.sort(key=lambda x: x[0])
        best_percent = max(p for (p, _g) in candidates)
        best_awg = [g for (p, g) in candidates if p == best_percent][0]

        # Optionally compute a "next thicker" for reference, if exists (lower drop percent)
        thicker_alternatives = [item for item in candidates if item[0] < best_percent]
        alt_line = ''
        if thicker_alternatives:
            alt_p, alt_awg = thicker_alternatives[-1]
            alt_line = f'\nAlternative (thicker): {get_awg_label(alt_awg)} ≈ {alt_p:.2f}% drop'

        self.awg_choice_text.set(get_awg_label(best_awg))
        self.compute_voltage_drop()
        try:
            # Append a brief note to the output for clarity
            current_text = self.output_textbox.get('1.0', 'end').strip()
            current_text += f'\n\nSuggested AWG for ≤ {target_drop_percent:.2f}%: {get_awg_label(best_awg)} (≈ {best_percent:.2f}%)'
            if alt_line:
                current_text += alt_line
            self.output_textbox.delete('1.0', 'end')
            self.output_textbox.insert('end', current_text)
        except Exception:
            pass