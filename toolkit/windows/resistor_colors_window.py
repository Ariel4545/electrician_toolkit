from typing import Optional, List

import customtkinter as ctk
from tkinter import filedialog
from toolkit.windows.smart_entry import SmartEntry
from toolkit.windows.tool_window import tool_window
from toolkit.utils.resistor_codes import (
    digit_colors, multiplier_colors, tolerance_colors, tempco_colors,
    color_names, hex_from_name, format_ohms_si, tolerance_bounds,
    decode_bands, bands_for_value, decode_smd
)
try:
    from PIL import Image
    import io
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

class resistor_colors_window(tool_window):
    def __init__(self, master_root):
        super().__init__(master_root, "Resistor Calculator", "900x600")

        # state
        self.auto_compute_enabled = ctk.BooleanVar(value=True)
        self.segmented_mode = ctk.StringVar(value="5")
        self.mode_text = ctk.StringVar(value="Forward")
        self.reverse_mode_text = ctk.StringVar(value="5")
        self.reverse_value_text = ctk.StringVar(value="")
        self.reverse_tolerance_text = ctk.StringVar(value="5%")
        self.reverse_found_bands: List[str] = []
        
        self.smd_code_text = ctk.StringVar(value="")
        self.smd_type = ctk.StringVar(value="Auto")

        self._on_change_after: Optional[str] = None
        self._smd_change_after: Optional[str] = None
        self._resize_after: Optional[str] = None

        # Tabview
        self.tab_ctrl = ctk.CTkTabview(self)
        self.tab_ctrl.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        
        self.tab_tht = self.tab_ctrl.add("Color Bands (THT)")
        self.tab_smd = self.tab_ctrl.add("SMD Codes")
        
        self._setup_tht_tab()
        self._setup_smd_tab()
        
        self.band_option_widgets: List[ctk.CTkComboBox] = []
        self.render_color_selectors()

        # binds
        self.bind("<KeyRelease>", lambda _e: self._on_any_change())
        self.reverse_value_entry.bind("<Return>", lambda _e: self.find_bands_for_value())
        self.canvas.bind("<Configure>", lambda e: self.update_color_preview())
        
        self.smd_code_entry.bind("<KeyRelease>", lambda _e: self._on_smd_change())

        self._install_responsive_layout()

    def _setup_tht_tab(self):
        parent = self.tab_tht
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(3, weight=1)

        # header
        ctk.CTkLabel(parent, text="Through-Hole Resistor Color Codes", font=ctk.CTkFont(size=18, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 6))

        # info
        self.info_label = ctk.CTkLabel(
            parent,
            text="Select band colors or reverse-search by value.",
            wraplength=560, anchor="w", justify="left"
        )
        self.info_label.grid(row=1, column=0, sticky="we")

        # selectors + preview row
        top_row = ctk.CTkFrame(parent)
        top_row.grid(row=2, column=0, sticky="nsew", pady=(6, 6))
        top_row.grid_columnconfigure(0, weight=1)
        top_row.grid_columnconfigure(1, weight=1)

        # selectors panel
        self.selectors_frame = ctk.CTkFrame(top_row)
        self.selectors_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.selectors_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self.selectors_frame, text="Band count:").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        self.segmented = ctk.CTkSegmentedButton(
            self.selectors_frame,
            values=["4", "5", "6"],
            variable=self.segmented_mode,
            command=lambda _=None: self.render_color_selectors(),
        )
        self.segmented.grid(row=0, column=1, sticky="we", padx=6, pady=6)

        self._selectors_inner = ctk.CTkFrame(self.selectors_frame)
        self._selectors_inner.grid(row=1, column=0, columnspan=2, sticky="nsew")
        self.selectors_frame.grid_rowconfigure(1, weight=1)

        # preview panel
        self.preview_frame = ctk.CTkFrame(top_row)
        self.preview_frame.grid(row=0, column=1, sticky="nsew", padx=(0, 0))
        self.preview_frame.grid_columnconfigure(0, weight=1)
        self.preview_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(self.preview_frame, text="Visual Preview", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w", padx=6, pady=(6, 2)
        )
        
        self.canvas = ctk.CTkCanvas(self.preview_frame, bg="#2b2b2b", highlightthickness=0)
        self.canvas.grid(row=1, column=0, sticky="nsew", padx=6, pady=6)
        
        # actions
        self.actions_row = ctk.CTkFrame(self.preview_frame)
        self.actions_row.grid(row=2, column=0, sticky="we", padx=6, pady=(0, 6))
        self.actions_row.grid_columnconfigure(4, weight=1)

        self.button_compute = ctk.CTkButton(self.actions_row, text="Compute", command=self.compute_resistor_value)
        self.button_compute.grid(row=0, column=0, padx=4)
        self.button_reset = ctk.CTkButton(self.actions_row, text="Reset", command=self.reset_selectors)
        self.button_reset.grid(row=0, column=1, padx=4)
        self.checkbox_auto_compute = ctk.CTkCheckBox(self.actions_row, text="Auto-compute", variable=self.auto_compute_enabled)
        self.checkbox_auto_compute.grid(row=0, column=2, padx=4)
        ctk.CTkButton(self.actions_row, text="Save Image", command=lambda: self.save_diagram(self.canvas), width=80, fg_color="green").grid(row=0, column=3, padx=4)
        self.button_copy = ctk.CTkButton(self.actions_row, text="Copy", width=60, command=lambda: self.copy_to_clipboard("both"))
        self.button_copy.grid(row=0, column=4, padx=4, sticky="e")

        # output
        self.result_label = ctk.CTkLabel(parent, text="Result:", anchor="w")
        self.result_label.grid(row=3, column=0, sticky="we", pady=(4, 0))
        self.output_textbox = ctk.CTkTextbox(parent, height=120)
        self.output_textbox.grid(row=4, column=0, sticky="nsew", pady=(0, 6))

        # reverse search tools
        self.reverse_frame = ctk.CTkFrame(parent)
        self.reverse_frame.grid(row=5, column=0, sticky="we")
        for c in range(0, 8):
            self.reverse_frame.grid_columnconfigure(c, weight=0)
        self.reverse_frame.grid_columnconfigure(5, weight=1)

        # Fix the bug by instantiating reverse_title first
        self.reverse_title = ctk.CTkLabel(self.reverse_frame, text="Reverse Band Search", font=ctk.CTkFont(weight="bold"))
        self.reverse_title.grid(row=0, column=0, columnspan=8, sticky="w", padx=6, pady=(6, 2))

        ctk.CTkLabel(self.reverse_frame, text="Target (Ω):").grid(row=1, column=0, sticky="e", padx=6, pady=4)
        self.reverse_value_entry = SmartEntry(self.reverse_frame, textvariable=self.reverse_value_text, min_val=0)
        self.reverse_value_entry.configure(placeholder_text="e.g. 4.7k")
        self.reverse_value_entry.grid(row=1, column=1, sticky="we", padx=6, pady=4)

        ctk.CTkLabel(self.reverse_frame, text="Tol:").grid(row=1, column=2, sticky="e", padx=6)
        self.reverse_tolerance_menu = ctk.CTkComboBox(
            self.reverse_frame,
            values=["0.05%", "0.1%", "0.25%", "0.5%", "1%", "2%", "5%", "10%", "20%"],
            variable=self.reverse_tolerance_text,
            state="readonly", width=80
        )
        self.reverse_tolerance_menu.grid(row=1, column=3, sticky="we", padx=6)

        ctk.CTkLabel(self.reverse_frame, text="Bands:").grid(row=1, column=4, sticky="e", padx=6)
        self.reverse_mode_segmented = ctk.CTkSegmentedButton(self.reverse_frame, values=["4", "5", "6"], variable=self.reverse_mode_text, width=80)
        self.reverse_mode_segmented.grid(row=1, column=5, sticky="w", padx=6)

        self.button_find_bands = ctk.CTkButton(self.reverse_frame, text="Find", width=60, command=self.find_bands_for_value)
        self.button_find_bands.grid(row=1, column=6, padx=6)
        self.button_apply_found = ctk.CTkButton(self.reverse_frame, text="Apply", width=60, command=self._apply_found_safe)
        self.button_apply_found.grid(row=1, column=7, padx=6)

        self.reverse_found_label = ctk.CTkLabel(self.reverse_frame, text="Found: —", anchor="w")
        self.reverse_found_label.grid(row=2, column=0, columnspan=8, sticky="we", padx=6, pady=(0, 6))

        self.footer_note = ctk.CTkLabel(parent, text="Note: 4-band uses 2 significant digits; 5/6-band uses 3.", anchor="w")
        self.footer_note.grid(row=6, column=0, sticky="we")

    def _setup_smd_tab(self):
        parent = self.tab_smd
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)
        
        ctk.CTkLabel(parent, text="SMD Resistor Code Calculator", font=ctk.CTkFont(size=18, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 6))
        
        # Input Area
        input_frame = ctk.CTkFrame(parent)
        input_frame.grid(row=1, column=0, sticky="ew", pady=10)
        input_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(input_frame, text="SMD Code:").grid(row=0, column=0, padx=10, pady=10, sticky="e")
        self.smd_code_entry = ctk.CTkEntry(input_frame, textvariable=self.smd_code_text, placeholder_text="e.g. 103, 4702, 01C", font=ctk.CTkFont(size=16))
        self.smd_code_entry.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        
        ctk.CTkLabel(input_frame, text="Type:").grid(row=0, column=2, padx=10, pady=10, sticky="e")
        self.smd_type_menu = ctk.CTkOptionMenu(input_frame, variable=self.smd_type, values=["Auto", "3-Digit", "4-Digit", "EIA-96"], command=lambda _: self._on_smd_change())
        self.smd_type_menu.grid(row=0, column=3, padx=10, pady=10, sticky="ew")
        
        # Split Panels
        content = ctk.CTkFrame(parent, fg_color="transparent")
        content.grid(row=2, column=0, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=1)
        
        # Visual Panel
        vis_frame = ctk.CTkFrame(content)
        vis_frame.grid(row=0, column=0, sticky="nsew", padx=(0,5))
        vis_frame.grid_rowconfigure(1, weight=1)
        vis_frame.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(vis_frame, text="Visual").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        ctk.CTkButton(vis_frame, text="Save", command=lambda: self.save_diagram(self.smd_canvas), width=60, height=24, fg_color="green").grid(row=0, column=1, sticky="e", padx=5, pady=5)
        self.smd_canvas = ctk.CTkCanvas(vis_frame, bg="#2b2b2b", highlightthickness=0)
        self.smd_canvas.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        self.smd_canvas.bind("<Configure>", lambda e: self._draw_smd_visual())

        # Result Panel
        res_frame = ctk.CTkFrame(content)
        res_frame.grid(row=0, column=1, sticky="nsew", padx=(5,0))
        res_frame.grid_columnconfigure(0, weight=1)
        res_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(res_frame, text="Result").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        self.smd_result_box = ctk.CTkTextbox(res_frame, font=ctk.CTkFont(size=14))
        self.smd_result_box.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        
        ctk.CTkLabel(parent, text="Supported: 3-digit (Standard), 4-digit (Precision), EIA-96 (1% Precision)", text_color="gray").grid(row=3, column=0, sticky="w", pady=5)

    def render_color_selectors(self):
        for child in self._selectors_inner.winfo_children():
            child.destroy()
        self.band_option_widgets.clear()

        try:
            bands = int(self.segmented_mode.get())
        except Exception:
            bands = 5

        row = 0
        ctk.CTkLabel(self._selectors_inner, text=f"{bands}-band selection", font=ctk.CTkFont(weight="bold")).grid(
            row=row, column=0, columnspan=2, sticky="w", padx=6, pady=(6, 2)
        )
        row += 1

        def add_selector(label_text: str, values: List[str], default_idx: int = 0) -> ctk.CTkComboBox:
            nonlocal row
            ctk.CTkLabel(self._selectors_inner, text=label_text).grid(row=row, column=0, sticky="e", padx=6, pady=4)
            # CTkComboBox is not a ttk.Combobox and never emits <<ComboboxSelected>>,
            # so the selection callback has to go through its own command hook.
            cb = ctk.CTkComboBox(self._selectors_inner, values=values, state="readonly",
                                 command=lambda _value=None: self._on_any_change())
            cb.grid(row=row, column=1, sticky="we", padx=6, pady=4)
            try:
                cb.set(values[default_idx])
            except Exception:
                pass
            self.band_option_widgets.append(cb)
            row += 1
            return cb

        if bands == 4:
            add_selector("Digit 1", color_names(digit_colors), 1)
            add_selector("Digit 2", color_names(digit_colors), 0)
            add_selector("Multiplier", color_names(multiplier_colors), 3)
            add_selector("Tolerance", color_names(tolerance_colors), 7)
        elif bands == 5:
            add_selector("Digit 1", color_names(digit_colors), 1)
            add_selector("Digit 2", color_names(digit_colors), 0)
            add_selector("Digit 3", color_names(digit_colors), 0)
            add_selector("Multiplier", color_names(multiplier_colors), 2)
            add_selector("Tolerance", color_names(tolerance_colors), 1)
        else:
            add_selector("Digit 1", color_names(digit_colors), 1)
            add_selector("Digit 2", color_names(digit_colors), 0)
            add_selector("Digit 3", color_names(digit_colors), 0)
            add_selector("Multiplier", color_names(multiplier_colors), 2)
            add_selector("Tolerance", color_names(tolerance_colors), 1)
            add_selector("Tempco", color_names(tempco_colors), 0)

        self._selectors_inner.grid_columnconfigure(1, weight=1)
        self.update_color_preview()
        self._on_any_change()

    def _on_any_change(self, *_):
        try:
            if self._on_change_after is not None:
                self.after_cancel(self._on_change_after)
        except Exception:
            pass
        try:
            self._on_change_after = self.after(120, self._perform_recompute_safe)
        except Exception:
            pass

    def _perform_recompute_safe(self):
        self._on_change_after = None
        try:
            self.update_color_preview()
        except Exception:
            pass
        try:
            if self.auto_compute_enabled.get():
                self.compute_resistor_value()
        except Exception:
            pass

    def update_color_preview(self):
        self.canvas.delete("all")
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 10 or h < 10: return

        bands = [cb.get() for cb in self.band_option_widgets]
        if not bands: return
        self._draw_resistor(w, h, bands)

    def _draw_resistor(self, w, h, band_names):
        body_color = "#e5cfa8"
        if len(band_names) >= 5 and band_names[4] not in ("Gold", "Silver", "None"):
             body_color = "#7da5c9"
        
        cx, cy = w / 2, h / 2
        body_w = w * 0.6
        body_h = h * 0.4
        x1, y1 = cx - body_w/2, cy - body_h/2
        x2, y2 = cx + body_w/2, cy + body_h/2
        
        # Leads
        self.canvas.create_line(0, cy, x1, cy, width=4, fill="#b0b0b0")
        self.canvas.create_line(x2, cy, w, cy, width=4, fill="#b0b0b0")
        
        # Body
        rad = body_h * 0.2
        self.canvas.create_rectangle(x1, y1, x2, y2, fill=body_color, outline=body_color)
        self.canvas.create_oval(x1-rad, y1, x1+rad, y2, fill=body_color, outline=body_color)
        self.canvas.create_oval(x2-rad, y1, x2+rad, y2, fill=body_color, outline=body_color)
        
        n_bands = len(band_names)
        if n_bands == 4:
            positions = [0.25, 0.4, 0.55, 0.8]
        elif n_bands == 5:
            positions = [0.15, 0.3, 0.45, 0.6, 0.85]
        else:
            positions = [0.15, 0.3, 0.45, 0.6, 0.75, 0.9]
            
        for i, name in enumerate(band_names):
            c = hex_from_name(name)
            if not c: continue
            px = x1 + positions[i] * body_w
            bw = body_w * 0.08
            self.canvas.create_rectangle(px - bw/2, y1, px + bw/2, y2, fill=c, outline=c)

    def compute_resistor_value(self):
        bands = [cb.get() for cb in self.band_option_widgets]
        if not bands:
            return
        count = len(bands)
        try:
            value, tol = decode_bands(bands)

            v_str = format_ohms_si(value)
            lo, hi = tolerance_bounds(value, tol)
            tol_pct = tol * 100.0

            lines = [
                f"Value: {v_str}",
                f"Tolerance: ±{tol_pct:.2f}%",
                f"Bounds: {format_ohms_si(lo)} … {format_ohms_si(hi)}",
                f"Bands: {' | '.join(bands)}",
            ]
            if count == 6:
                lines.append(f"Tempco: {bands[5]}")

            self.result_label.configure(text=f"Result: {v_str}  (±{tol_pct:.2f}%)")
            self.output_textbox.delete("1.0", "end")
            self.output_textbox.insert("end", "\n".join(lines))
        except Exception as e:
            self.result_label.configure(text="Result: —")
            self.output_textbox.delete("1.0", "end")
            self.output_textbox.insert("end", f"Error: {e}")

    def find_bands_for_value(self):
        value = self.reverse_value_entry.get_value()
        if value is None:
            self.reverse_found_bands = []
            self.reverse_found_label.configure(text="Found: invalid value")
            return
        try:
            bands = int(self.reverse_mode_text.get())
        except Exception:
            bands = 5

        names = bands_for_value(value, bands, self.reverse_tolerance_text.get())

        self.reverse_found_bands = names
        self.reverse_found_label.configure(text=f"Found: {' | '.join(names)}")

    def _apply_found_safe(self):
        try:
            self.apply_found_bands_to_selectors(self.reverse_found_bands)
        except Exception:
            pass

    def apply_found_bands_to_selectors(self, bands):
        try:
            widgets = self.band_option_widgets
        except Exception:
            return
        if not widgets or not bands:
            return
        n = min(len(widgets), len(bands))
        for i in range(n):
            try:
                widgets[i].set(bands[i])
            except Exception:
                pass
        for j in range(n, len(widgets)):
            try:
                widgets[j].set("")
            except Exception:
                pass
        self._on_any_change()

    def copy_bands_to_clipboard(self):
        try:
            return self.copy_to_clipboard("bands")
        except Exception:
            pass

    def copy_result_to_clipboard(self):
        try:
            return self.copy_to_clipboard("result")
        except Exception:
            pass

    def copy_to_clipboard(self, what: str = "both"):
        header = ""
        details = ""
        try:
            header = self.result_label.cget("text")
        except Exception:
            header = ""
        try:
            details = self._safe_widget_get_text(self.output_textbox)
        except Exception:
            details = ""
        bands_str = ""
        try:
            if self.band_option_widgets:
                names = [w.get() for w in self.band_option_widgets]
                bands_str = " | ".join(n for n in names if n)
            elif self.reverse_found_bands:
                if isinstance(self.reverse_found_bands, (list, tuple)):
                    bands_str = " | ".join(map(str, self.reverse_found_bands))
                else:
                    bands_str = str(self.reverse_found_bands)
        except Exception:
            pass

        if what == "result":
            text = (header + ("\n" + details if details else "")).strip()
        elif what == "bands":
            text = f"Bands: {bands_str}".strip() if bands_str else ""
        else:
            parts = []
            if header:
                parts.append(header)
            if details:
                parts.append(details)
            if bands_str:
                parts.append(f"Bands: {bands_str}")
            text = "\n".join(parts).strip()

        try:
            self.clipboard_clear()
            self.clipboard_append(text)
        except Exception:
            try:
                self.winfo_toplevel().clipboard_clear()
                self.winfo_toplevel().clipboard_append(text)
            except Exception:
                pass

    def _safe_widget_get_text(self, widget) -> str:
        if not widget:
            return ""
        for rng in (("1.0", "end"), ("0.0", "end")):
            try:
                val = widget.get(*rng)
                if isinstance(val, str):
                     return val.strip()
            except Exception:
                pass
        try:
            return str(widget.cget("text")).strip()
        except Exception:
            pass
        for getter in ("get", "get_value"):
            try:
                v = getattr(widget, getter)()
                return (v if isinstance(v, str) else str(v)).strip()
            except Exception:
                pass
        return ""

    def reset_selectors(self):
        try:
            m = int(self.segmented_mode.get())
        except Exception:
            m = 5
        self.segmented_mode.set(str(m))
        self.render_color_selectors()
        self.result_label.configure(text="Result:")
        self.output_textbox.delete("1.0", "end")

    def fill_example_values(self, band_count: int = 5):
        self.segmented_mode.set(str(band_count))
        self.render_color_selectors()
        presets = {
            4: ["Brown", "Black", "Red", "Gold"],
            5: ["Brown", "Black", "Black", "Brown", "Brown"],
            6: ["Red", "Violet", "Brown", "Red", "Brown", "None"],
        }
        vals = presets.get(band_count)
        if not vals:
            return
        for i, name in enumerate(vals):
            try:
                self.band_option_widgets[i].set(name)
            except Exception:
                pass
        self.update_color_preview()
        try:
            if self.auto_compute_enabled.get():
                self.compute_resistor_value()
        except Exception:
            pass

    def _install_responsive_layout(self):
        # <Configure> fires on every pixel of a resize drag, so coalesce the events and
        # skip the widget churn entirely when the computed wrap width has not moved.
        self._last_wraplength = None

        def _apply_wraplength():
            self._resize_after = None
            try:
                width = self.winfo_width()
            except Exception:
                width = 800
            wrap = max(260, int(width * 0.45))
            if wrap == self._last_wraplength:
                return
            self._last_wraplength = wrap
            for attr in ("header_label", "info_label", "footer_note", "reverse_title", "reverse_found_label"):
                try:
                    lbl = getattr(self, attr, None)
                    if lbl:
                        lbl.configure(wraplength=wrap)
                except Exception:
                    pass

        def _on_resize(_e=None):
            try:
                if self._resize_after is not None:
                    self.after_cancel(self._resize_after)
            except Exception:
                pass
            try:
                self._resize_after = self.after(80, _apply_wraplength)
            except Exception:
                pass

        try:
            self.bind("<Configure>", _on_resize)
            _apply_wraplength()
        except Exception:
            pass

    # ------------------ SMD LOGIC ------------------
    def _on_smd_change(self):
        try:
            if self._smd_change_after:
                self.after_cancel(self._smd_change_after)
        except Exception:
            pass
        self._smd_change_after = self.after(200, self._compute_smd)
    
    def _compute_smd(self):
        text = self.smd_code_text.get().upper().strip()
        mode = self.smd_type.get()

        self.smd_result_box.configure(state="normal")
        self.smd_result_box.delete("1.0", "end")
        self._draw_smd_visual()

        if not text:
            self.smd_result_box.configure(state="disabled")
            return

        try:
            decoded = decode_smd(text, mode)
            if decoded is not None:
                value_ohm, tol_str, desc = decoded
                fmt_val = format_ohms_si(value_ohm)
                res = f"Value: {fmt_val}\nTolerance: {tol_str}\nType: {desc}"
                self.smd_result_box.insert("end", res)
            else:
                self.smd_result_box.insert("end", "Unknown Code or Format")

        except Exception as e:
            self.smd_result_box.insert("end", f"Error: {e}")

        self.smd_result_box.configure(state="disabled")

    def _draw_smd_visual(self):
        c = self.smd_canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 10: return
        
        cx, cy = w/2, h/2
        bw = w * 0.6
        bh = h * 0.4
        
        x1, y1 = cx - bw/2, cy - bh/2
        x2, y2 = cx + bw/2, cy + bh/2
        
        c.create_rectangle(x1, y1, x2, y2, fill="#1a1a1a", outline="#333", width=2)
        term_w = bw * 0.15
        c.create_rectangle(x1, y1, x1+term_w, y2, fill="#C0C0C0", outline="#888")
        c.create_rectangle(x2-term_w, y1, x2, y2, fill="#C0C0C0", outline="#888")
        
        code = self.smd_code_text.get().upper().strip()
        if code:
            c.create_text(cx, cy, text=code, fill="white", font=("Arial", int(bh * 0.5), "bold"))

    def save_diagram(self, canvas):
        if not HAS_PIL:
            print("Error: PIL not installed.")
            return

        file_path = filedialog.asksaveasfilename(defaultextension=".png",
                                                 filetypes=[("PNG Image", "*.png")])
        if not file_path: return

        try:
            ps_data = canvas.postscript(colormode="color")
            img = Image.open(io.BytesIO(ps_data.encode("utf-8")))
            img.save(file_path, "png")
        except Exception as e:
            print(f"Save diagram error: {e}")
