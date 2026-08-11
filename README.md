# ⚡ Electrician Toolkit v0.06

[![Python Version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![GUI Framework](https://img.shields.io/badge/GUI-CustomTkinter-indigo?style=for-the-badge&logo=python&logoColor=white)](https://github.com/tomschimansky/CustomTkinter)
[![License](https://img.shields.io/badge/License-GPL--3.0-green?style=for-the-badge)](LICENSE)

A premium, desktop-grade suite of utility tools designed for electricians, electronics engineers, students, and makers. Built with Python 3 and CustomTkinter, the toolkit provides an intuitive, high-fidelity experience featuring real-time value validation, dynamic physical calculations, interactive visual plots, and professional image exporters.

---

## ✨ Features (v0.06)

### 🖥️ Central Dashboard
* **Dynamic Sidebar**: Categorized tabs for **Simulation**, **Calculators**, and **References**.
* **Responsive Card Grid**: Hover micro-animations, color cues, and unified typography.
* **Polished Upgrade Path**: Remaining locked features (Oscilloscope, Logic Analyzer) map to stylized upgrade modals that clearly articulate the upcoming roadmap.
* **System Settings**: Real-time Light/Dark/System theme toggles and a custom DPI scaling slider (ranging from `80%` to `200%`).

### 🔬 Electronics Workbench
* **Schematic Capture**: Drag parts from the palette onto a snapping grid, wire them into a circuit, then rotate, mirror, duplicate and delete with undo/redo behind it all.
* **Live DC Simulation**: Every edit re-solves the circuit by Modified Nodal Analysis (NumPy) and overlays **node voltages**, **branch currents** and **power** directly on the schematic. Lamps and LEDs light up when they conduct.
* **Parts**: Resistor, Capacitor, Inductor, DC Voltage Source, DC Current Source, Ground, Switch, LED, Lamp, Voltmeter and Ammeter. Capacitors are open circuits at DC, inductors are shorts, and LEDs use a piecewise forward-drop model.
* **Honest Diagnostics**: Missing ground, dangling pins, nets with no return path and contradictory sources are reported in plain language instead of a traceback.
* **Navigation**: `Ctrl`+wheel zooms about the cursor, middle-drag pans, `Fit` frames the sheet.
* **Persistence**: Save and load `.etwb` circuits, periodic autosave, and SVG/PNG export. Three worked examples ship in the toolbar.

### ⚡ Ohm's Law Calculator
* Solve for **Voltage (V)**, **Current (I)**, **Resistance (Ω)**, or **Power (W)** by providing any two inputs.
* Real-time calculation feedback as you type (Auto-compute toggles).
* **Ohm's Wheel Plotter**: Generates a dynamic, interactive quad-formula arc chart highlighting the exact formulas used for your output. Hover a quadrant to spotlight it; click to copy that quantity's formulas.
* **Image Export**: Save SVG or PNG diagrams to disk.

### 🔋 Power Calculator
* Computes complex **DC**, **AC Single-phase**, and **AC Three-phase** calculations.
* **Continuous Load Breaker Suggestions**: Recommends appropriate breaker amperages using typical continuous safety ratios.
* **Real-time Power Triangle Arc**: Visualizes Active Power ($P$), Reactive Power ($Q$), and Apparent Power ($S$) on a vector canvas.
* **Energy Cost Estimator**: Calculates billing costs (Hourly, Daily, Monthly, Yearly) based on usage time and unit rates.
* **Image Export**: Export and save your power triangles as SVG or PNG.

### 🎨 Resistor & SMD Decoder
* **Through-Hole Resistors (THT)**: Decodes **4-band**, **5-band**, and **6-band** color bands.
* **Reverse Band Finder**: Enter a target resistance (e.g., `4k7`) and tolerance to instantly compute the corresponding band sequence.
* **SMD Chip Resistor Decoder**: Decodes **3-digit** (standard), **4-digit** (precision), and **EIA-96** (1% precision) chip codes, drawing a visual representation of the chip resistor with terminals.
* **Image Export**: Export THT and SMD visual previews directly as SVG or PNG.

### 📉 Voltage Drop Calculator
* **Wire Voltage Loss Estimator**: Compute the voltage drop based on material (Copper, Aluminum), wire gauge (AWG), phase (Single, Three-phase), and length.
* **Smart AWG Suggestion**: Automatically calculates the recommended AWG to satisfy a target percentage voltage drop.
* **Reverse Calculations**: Displays max one-way length for an allowed target drop %.
* **Detailed Readout**: Offers resistance calculation (Line R one-way), absolute drop, and percentage drop estimation.
* **Conductor Run Diagram**: Draws the source, the two conductors and the load, with a drop bar scaled to a 0–10% window and marks at the 3% and 5% guidance thresholds. The run turns amber past 3% and red past 5%.

### 🕸️ Equivalent Resistance Calculator
* **Series and Parallel Computation**: Easily switch between series and parallel equivalent resistance modes.
* **Advanced Parsing**: Fast string parsing supports SI unit prefixes (e.g. `1k`, `4M7`, `330`, `2.2k`) mixed in comma or space-separated lists.
* **Live List Builder**: Visually add, clear, and sort resistors dynamically before evaluating the equivalent network resistance.
* **Intelligent Feedback**: Gives quick statistic summaries (Count, Min, Max values) alongside computational warnings (e.g., parallel equivalents lower than minimum).
* **Network Diagram**: Draws the actual series chain or parallel ladder being solved, annotated with R_eq.
* **Open in Workbench**: Rebuilds the network as a live circuit in the Workbench, where the solver independently confirms the same R_eq.

---

## 🛠️ Tech Stack & Directory Architecture

* **GUI Engine**: CustomTkinter (high-fidelity Tkinter wrappers).
* **Scientific Computing**: NumPy (Modified Nodal Analysis in the Workbench solver).
* **Image Processing**: Pillow, used only for optional PNG export. SVG export is written directly from the canvas and needs no third-party library.

All diagrams share one canvas engine (`toolkit/canvas/`): resize events are coalesced into a single redraw, and colours are resolved from the active appearance mode, so every diagram follows the Light/Dark switch in Settings.

Every module resolves under a single `toolkit.*` import path; `main_menu.py` puts only the
project root on `sys.path`.

```text
electrician_toolkit/
├── main_menu.py                # Root launcher
├── requirements.txt            # Runtime dependencies
├── requirements-dev.txt        # Test dependencies (pytest)
├── pytest.ini                  # Test configuration
├── LICENSE                     # GPL-3.0
├── README.md                   # Project documentation
├── tests/                      # Headless tests: no display required
│   ├── test_parsing.py         # SI parsing and formatting
│   ├── test_electric_utils.py  # AWG tables, breakers, E24, voltage drop
│   ├── test_resistor_codes.py  # Band decode, reverse search, SMD codes
│   ├── test_netlist.py         # Pin geometry, net extraction, diagnostics
│   └── test_solver.py          # DC solver against known-answer circuits
└── toolkit/                    # Core package directory
    ├── utils/                  # Calculation and parsing algorithms
    │   ├── parsing.py          # SI suffix parsing/formatting ("1k2", "4u7")
    │   ├── electric_utils.py   # AWG tables, breakers, E24, voltage-drop maths
    │   └── resistor_codes.py   # Colour bands, reverse search, SMD decode
    ├── canvas/                 # Shared drawing engine
    │   ├── theme.py            # Palette resolved from the appearance mode
    │   ├── canvas_view.py      # Debounced canvas + zoom/pan/grid schematic canvas
    │   ├── symbols.py          # Reusable schematic symbol primitives
    │   └── export.py           # SVG (built in) and PNG (via Pillow) export
    ├── workbench/              # Circuit simulation, free of any tkinter import
    │   ├── model.py            # Components, wires, document, save/load
    │   ├── library.py          # Parts palette and DC stamp behaviour
    │   ├── netlist.py          # Union-find net extraction and diagnostics
    │   ├── solver.py           # Modified Nodal Analysis DC solver
    │   └── examples.py         # Worked example circuits
    └── windows/                # GUI top-level frames and windows
        ├── smart_entry.py      # Real-time validating input field
        ├── tool_window.py      # Base class for tool windows
        ├── dashboard_window.py # Central sidebar dashboard
        ├── workbench_window.py # Electronics Workbench
        ├── ohms_law_window.py  # Ohm's Law Calculator & Wheel
        ├── power_calculator_window.py      # Power Calculator & Triangle
        ├── resistor_colors_window.py       # Colour decoder & SMD code solver
        ├── voltage_drop_window.py          # Wire voltage loss estimator
        ├── voltage_divider_window.py       # Voltage divider & resistor finder
        └── equivalent_resistance_window.py # Equivalent resistance calculator
```

---

## 🚀 Installation & Running

Ensure you have **Python 3.10+** installed.

### Option A: Standard Setup (Pip)

1. Clone or copy this directory.
2. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the application:
   ```bash
   python3 main_menu.py
   ```

### Option B: High-Performance Setup (uv)

If you are using the modern, ultra-fast Python package manager **`uv`**, run the application directly in a fully-compliant sandbox:
```bash
uv run main_menu.py
```

---

## 🧪 Running the Tests

The test suite covers the calculation and simulation logic and imports no GUI code, so it
runs headlessly:

```bash
pip install -r requirements-dev.txt
python3 -m pytest
```

---

## 🖥️ Platform-Specific Tips (Linux Mint / Ubuntu Cinnamon)

On Linux distributions using fractional scaling (such as Linux Mint Cinnamon), Tkinter auto-scaling can sometimes read broken scale factors. 
* **Scaling Reset**: The toolkit automatically resets default scaling to a razor-sharp standard `1.0` (100%) at launch to prevent text distortions.
* **Custom Zoom**: If widgets look too small on high-resolution screens (like 4K), navigate to **Settings** in the sidebar and increase **UI Scaling** to a clean, crisp factor (e.g., `120%`, `150%`, or `200%`).

