# -*- coding: utf-8 -*-
import customtkinter as ctk
from toolkit.windows.tool_window import tool_window
from toolkit.windows.smart_entry import SmartEntry
from toolkit.utils.parsing import format_value
from toolkit.utils.electric_utils import e24_base_series, find_nearest_e24
from toolkit.canvas.canvas_view import diagram_canvas
from toolkit.canvas.export import save_canvas_image
from toolkit.canvas import symbols

class voltage_divider_window(tool_window):
    def __init__(self, master_root):
        super().__init__(master_root, 'Voltage Divider Calculator', '700x550')
        
        self.tab_view = ctk.CTkTabview(self)
        self.tab_view.pack(fill='both', expand=True, padx=10, pady=10)
        
        self.tab_fwd = self.tab_view.add("Calculate Vout")
        self.tab_rev = self.tab_view.add("Find Resistors")

        # last drawn schematic values per tab
        self._fwd_drawn = None
        self._rev_drawn = None
        
        self._setup_forward_ui()
        self._setup_reverse_ui()

    # ------------------ FORWARD TAB ------------------
    def _setup_forward_ui(self):
        t = self.tab_fwd
        t.grid_columnconfigure(1, weight=1)
        
        # Variables
        self.fwd_vin = ctk.StringVar()
        self.fwd_r1 = ctk.StringVar()
        self.fwd_r2 = ctk.StringVar()
        
        self.fwd_vout = ctk.StringVar(value="---")
        self.fwd_current = ctk.StringVar(value="---")
        self.fwd_p1 = ctk.StringVar(value="---")
        self.fwd_p2 = ctk.StringVar(value="---")

        # Inputs
        ctk.CTkLabel(t, text="Source Voltage (Vin):").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        self.entry_fwd_vin = SmartEntry(t, textvariable=self.fwd_vin, placeholder_text="e.g. 5")
        self.entry_fwd_vin.grid(row=0, column=1, padx=5, pady=5, sticky='ew')
        
        ctk.CTkLabel(t, text="Resistor 1 (R1) Ω:").grid(row=1, column=0, padx=5, pady=5, sticky='e')
        self.entry_fwd_r1 = SmartEntry(t, textvariable=self.fwd_r1, placeholder_text="e.g. 1k", min_val=0)
        self.entry_fwd_r1.grid(row=1, column=1, padx=5, pady=5, sticky='ew')
        
        ctk.CTkLabel(t, text="Resistor 2 (R2) Ω:").grid(row=2, column=0, padx=5, pady=5, sticky='e')
        self.entry_fwd_r2 = SmartEntry(t, textvariable=self.fwd_r2, placeholder_text="e.g. 10k", min_val=0)
        self.entry_fwd_r2.grid(row=2, column=1, padx=5, pady=5, sticky='ew')
        
        ctk.CTkButton(t, text="Calculate", command=self._calc_forward).grid(row=3, column=0, columnspan=2, pady=10)
        action_row = ctk.CTkFrame(t, fg_color="transparent")
        action_row.grid(row=6, column=0, columnspan=2, pady=5)
        ctk.CTkButton(action_row, text="Save Schematic", command=lambda: self.save_schematic(self.fwd_canvas), fg_color="green").pack(side="left", padx=4)
        ctk.CTkButton(action_row, text="Open in Workbench", command=self.open_in_workbench).pack(side="left", padx=4)
        
        # Results
        res_frame = ctk.CTkFrame(t, fg_color="transparent")
        res_frame.grid(row=4, column=0, columnspan=2, pady=5, sticky='ew')
        res_frame.columnconfigure(1, weight=1)
        
        ctk.CTkLabel(res_frame, text="Vout:", font=("Arial", 14, "bold")).grid(row=0, column=0, sticky='e', padx=10)
        ctk.CTkLabel(res_frame, textvariable=self.fwd_vout, font=("Arial", 14, "bold"), text_color="#2ecc71").grid(row=0, column=1, sticky='w')
        
        ctk.CTkLabel(res_frame, text="Current:").grid(row=1, column=0, sticky='e', padx=10)
        ctk.CTkLabel(res_frame, textvariable=self.fwd_current).grid(row=1, column=1, sticky='w')
        
        ctk.CTkLabel(res_frame, text="Power (R1):").grid(row=2, column=0, sticky='e', padx=10)
        ctk.CTkLabel(res_frame, textvariable=self.fwd_p1).grid(row=2, column=1, sticky='w')
        
        ctk.CTkLabel(res_frame, text="Power (R2):").grid(row=3, column=0, sticky='e', padx=10)
        ctk.CTkLabel(res_frame, textvariable=self.fwd_p2).grid(row=3, column=1, sticky='w')

        # Canvas
        self.fwd_canvas = diagram_canvas(t, redraw_handler=self._draw_schematic_fwd, height=200)
        self.fwd_canvas.grid(row=5, column=0, columnspan=2, sticky='nsew', padx=5, pady=5)
        t.grid_rowconfigure(5, weight=1)

    def _calc_forward(self):
        try:
            vin = self.entry_fwd_vin.get_value()
            r1 = self.entry_fwd_r1.get_value()
            r2 = self.entry_fwd_r2.get_value()
            
            if r1 is None or r2 is None or vin is None:
                self.fwd_vout.set("Invalid Input")
                return
            
            total_r = r1 + r2
            if total_r == 0:
                self.fwd_vout.set("Short!")
                return
            
            vout = vin * (r2 / total_r)
            i = vin / total_r
            p1 = i*i * r1
            p2 = i*i * r2
            
            self.fwd_vout.set(f"{vout:.3g} V")
            self.fwd_current.set(format_value(i, "A"))
            self.fwd_p1.set(format_value(p1, "W"))
            self.fwd_p2.set(format_value(p2, "W"))
            
            self._draw_schematic_fwd(vin, r1, r2, vout)
            
        except Exception:
            self.fwd_vout.set("Error")

    # Each schematic remembers its last solved values so a resize or a theme switch
    # repaints the real circuit instead of falling back to the empty placeholder.
    def _draw_schematic_fwd(self, vin=None, r1=None, r2=None, vout=None):
        if vin is not None:
            self._fwd_drawn = (vin, r1, r2, vout)
        self._draw_schematic(self.fwd_canvas, *(self._fwd_drawn or (None, None, None, None)))

    def _draw_schematic_rev(self, vin=None, r1=None, r2=None, vout=None):
        if vin is not None:
            self._rev_drawn = (vin, r1, r2, vout)
        self._draw_schematic(self.rev_canvas, *(self._rev_drawn or (None, None, None, None)))

    # ------------------ REVERSE TAB ------------------
    def _setup_reverse_ui(self):
        t = self.tab_rev
        t.grid_columnconfigure(1, weight=1)
        
        # Vars
        self.rev_vin = ctk.StringVar()
        self.rev_vout = ctk.StringVar()

        # Inputs
        ctk.CTkLabel(t, text="Source Voltage (Vin):").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        self.entry_rev_vin = SmartEntry(t, textvariable=self.rev_vin, placeholder_text="e.g. 12")
        self.entry_rev_vin.grid(row=0, column=1, padx=5, pady=5, sticky='ew')
        
        ctk.CTkLabel(t, text="Target Vout:").grid(row=1, column=0, padx=5, pady=5, sticky='e')
        self.entry_rev_vout = SmartEntry(t, textvariable=self.rev_vout, placeholder_text="e.g. 3.3")
        self.entry_rev_vout.grid(row=1, column=1, padx=5, pady=5, sticky='ew')
        
        ctk.CTkButton(t, text="Find Components", command=self._calc_reverse).grid(row=2, column=0, columnspan=2, pady=10)
        ctk.CTkButton(t, text="Save Schematic", command=lambda: self.save_schematic(self.rev_canvas), fg_color="green").grid(row=5, column=0, columnspan=2, pady=5)
        
        # Results area
        self.rev_results = ctk.CTkTextbox(t, height=150)
        self.rev_results.grid(row=3, column=0, columnspan=2, sticky='nsew', padx=5, pady=5)
        t.grid_rowconfigure(3, weight=1)
        
        # Canvas
        self.rev_canvas = diagram_canvas(t, redraw_handler=self._draw_schematic_rev, height=150)
        self.rev_canvas.grid(row=4, column=0, columnspan=2, sticky='nsew', padx=5, pady=5)
        t.grid_rowconfigure(4, weight=1)

    def _calc_reverse(self):
        try:
            vin = self.entry_rev_vin.get_value()
            target = self.entry_rev_vout.get_value()
            
            if vin is None or target is None:
                self.rev_results.delete("1.0", "end")
                self.rev_results.insert("end", "Invalid Input")
                return
                
            if vin == 0:
                self.rev_results.delete("1.0", "end")
                self.rev_results.insert("end", "Vin cannot be 0")
                return

            ratio = target / vin # = R2 / (R1 + R2)
            if not (0 < ratio < 1):
                self.rev_results.delete("1.0", "end")
                self.rev_results.insert("end", "Vout must be between 0 and Vin")
                return
            
            # Find best pairs
            # Algorithm:
            # Check standard decades: 100, 1k, 10k, 100k
            # For each R2 in E24 (scaled), calculate ideal R1.
            # Snap R1 to E24 (scaled).
            # Calculate error.
            
            suggestions = []
            
            decades = [100, 1000, 10000, 100000] # Check these ranges for R2
            
            seen_pairs = set()
            
            for decade in decades:
                for base in e24_base_series:
                    r2_val = base * decade
                    
                    # ratio = r2 / (r1 + r2)  => r1 + r2 = r2 / ratio => r1 = (r2 / ratio) - r2
                    # r1 = r2 * (1/ratio - 1)
                    
                    r1_ideal = r2_val * ( (1.0/ratio) - 1.0 )
                    
                    # Find closest E24 for r1_ideal
                    r1_std = find_nearest_e24(r1_ideal)
                    
                    # Calculate actual Vout
                    actual_vout = vin * (r2_val / (r1_std + r2_val))
                    error_v = abs(actual_vout - target)
                    pct_error = (error_v / target) * 100 if target != 0 else 0
                    
                    pair_key = (r1_std, r2_val)
                    if pair_key in seen_pairs: continue
                    seen_pairs.add(pair_key)
                    
                    suggestions.append({
                        'R1': r1_std, 'R2': r2_val, 
                        'Vout': actual_vout, 'Error': pct_error
                    })
            
            # Sort by error
            suggestions.sort(key=lambda x: x['Error'])
            top = suggestions[:10]
            
            lines = [f"Target: {target} V (Vin: {vin} V)"]
            lines.append("-" * 30)
            
            for s in top:
                lines.append(f"R1: {format_value(s['R1'], 'Ω')}, R2: {format_value(s['R2'], 'Ω')}")
                lines.append(f"  -> Vout: {s['Vout']:.4f} V (Err: {s['Error']:.2f}%)")
                lines.append("-" * 20)
                
            self.rev_results.delete("1.0", "end")
            self.rev_results.insert("end", "\n".join(lines))
            
            # Draw schematic with best match
            if top:
                best = top[0]
                self._draw_schematic_rev(vin, best['R1'], best['R2'], best['Vout'])

        except Exception as e:
            self.rev_results.delete("1.0", "end")
            self.rev_results.insert("end", f"Error: {e}")

    # ------------------ SHARED DRAWING ------------------
    def _draw_schematic(self, canvas, vin=None, r1=None, r2=None, vout=None):
        canvas.delete("all")
        if not canvas.is_ready():
            return

        p = canvas.palette
        w, h = canvas.winfo_width(), canvas.winfo_height()
        x_line = w / 2
        y_start = 26
        y_end = h - 26
        c_out = p['ok']

        # Main Line
        symbols.draw_wire(canvas, [(x_line, y_start), (x_line, y_end)], p)

        # Vin
        symbols.draw_junction(canvas, x_line, y_start, p, colour=p['outline'])
        lbl_vin = f"{vin:.3g} V" if (vin is not None) else "Vin"
        symbols.draw_label(canvas, x_line, y_start - 12, lbl_vin, p,
                           anchor="s", colour=p['outline'], size=10, weight="bold")

        # R1 and R2 sit at the quarter points, tagged so a click focuses the matching entry
        y_r1 = y_start + (y_end - y_start) * 0.25
        y_r2 = y_start + (y_end - y_start) * 0.75

        for tag, y_pos, value, fallback in (("part_r1", y_r1, r1, "R1"), ("part_r2", y_r2, r2, "R2")):
            symbols.draw_resistor(canvas, x_line, y_pos, 90, p, tags=(tag,), length=46, height=14)
            label = f"{fallback} = {format_value(value, 'Ω')}" if value is not None else fallback
            symbols.draw_label(canvas, x_line + 16, y_pos, label, p, tags=(tag,), anchor="w")

        # Vout Tap
        y_tap = (y_start + y_end) / 2
        symbols.draw_junction(canvas, x_line, y_tap, p, colour=c_out)
        symbols.draw_wire(canvas, [(x_line, y_tap), (x_line + 34, y_tap)], p, colour=c_out)
        lbl_vout = f"{vout:.3g} V" if (vout is not None) else "Vout"
        symbols.draw_label(canvas, x_line + 39, y_tap, lbl_vout, p,
                           anchor="w", colour=c_out, size=10, weight="bold")

        # GND
        symbols.draw_ground(canvas, x_line, y_end, 90, p, length=8)

        canvas.configure(cursor="hand2")
        canvas.bind("<Button-1>", self._on_schematic_click)

    def _on_schematic_click(self, event):
        """Clicking R1 or R2 in the schematic focuses that input field."""
        canvas = event.widget
        tag = canvas.tag_at(event.x, event.y, "part_")
        if tag is None:
            return
        entry = None
        if canvas is self.fwd_canvas:
            entry = self.entry_fwd_r1 if tag == "part_r1" else self.entry_fwd_r2
        if entry is not None:
            entry.focus_set()
            entry.select_range(0, "end")

    def open_in_workbench(self):
        """Hand the current divider to the workbench as a real, solvable circuit."""
        vin = self.entry_fwd_vin.get_value()
        r1 = self.entry_fwd_r1.get_value()
        r2 = self.entry_fwd_r2.get_value()
        if vin is None or r1 is None or r2 is None:
            self.fwd_vout.set("Fill Vin, R1 and R2 first")
            return
        from toolkit.workbench.examples import voltage_divider
        from toolkit.windows.workbench_window import workbench_window

        doc = voltage_divider()
        doc.component_by_ref('V1').value_text = self.fwd_vin.get().strip()
        doc.component_by_ref('R1').value_text = self.fwd_r1.get().strip()
        doc.component_by_ref('R2').value_text = self.fwd_r2.get().strip()

        bench = workbench_window(self.master)
        bench.load_document(doc)
        bench.focus()

    def save_schematic(self, canvas):
        save_canvas_image(canvas, self, "Save Divider Schematic", "voltage_divider")
