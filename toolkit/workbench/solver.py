import numpy as np

from toolkit.workbench.library import part_library, is_switch_closed
from toolkit.workbench.netlist import build_netlist, find_floating_nets

# DC operating point by Modified Nodal Analysis.
#
# Unknown vector x = [node voltages for every net except ground | current through
# each voltage source]. Resistors stamp conductance into the top-left G block;
# voltage sources add a row and column pinning their pin-to-pin difference.
#
# Reactive parts take their DC limit: a capacitor is an open circuit, an inductor a
# short. LEDs are piecewise-linear and re-solved a few times until their on/off
# state stops changing.
#
# Sign convention, used consistently for every reported result:
#   voltage = V(pin 0) - V(pin 1)
#   current > 0 means conventional current flows through the part from pin 0 to pin 1
# For an LED pin 0 is the anode, so a lit LED reports positive current. For a source
# pin 1 is the positive terminal, so delivering power also reports positive current.

# Conductance from every node to ground. Standard SPICE trick: it keeps the matrix
# non-singular when part of the circuit floats, without visibly changing an answer.
gmin_siemens = 1e-12

# Series resistance of a conducting LED, and the current below which it counts as off
led_series_ohms = 10.0
led_max_passes = 6


class solve_result:
    """
    Outcome of one DC solve.

    node_voltages   {net_id: volts}, ground included at 0
    part_results    {ref_des: {'current', 'voltage', 'power', 'lit'}}
    warnings        connectivity notes carried over from the netlist
    error           message when no solution could be produced, else None
    """

    def __init__(self):
        self.node_voltages = {}
        self.part_results = {}
        self.warnings = []
        self.error = None
        self.netlist = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def voltage_of(self, net_id, default=None):
        return self.node_voltages.get(net_id, default)

    def current_of(self, ref_des, default=None):
        return self.part_results.get(ref_des, {}).get('current', default)

    def __repr__(self):
        if self.error:
            return f'<solve_result failed: {self.error}>'
        return f'<solve_result {len(self.node_voltages)} nodes, {len(self.part_results)} parts>'


def _conducting_stamp(part, led_states):
    """
    What this part looks like to the matrix right now.
    Returns (kind, value) where kind is 'resistor', 'voltage_source',
    'current_source', 'short' or None for 'do not stamp'.
    """
    spec = part_library.get(part.kind, {})
    stamp = spec.get('stamp')

    if stamp in (None, 'open', 'ground'):
        return None, 0.0

    if stamp == 'switch':
        return ('short', 0.0) if is_switch_closed(part) else (None, 0.0)

    if stamp == 'short':
        return 'short', 0.0

    if stamp == 'resistor':
        resistance = part.value(default=None)
        if resistance is None or resistance <= 0:
            # a 0 Ω resistor is a wire; a missing value should not kill the solve
            return ('short', 0.0) if resistance == 0 else (None, 0.0)
        return 'resistor', resistance

    if stamp == 'voltage_source':
        return 'voltage_source', part.value(default=0.0) or 0.0

    if stamp == 'current_source':
        return 'current_source', part.value(default=0.0) or 0.0

    if stamp == 'led':
        # forward-biased: a Vf source in series with a small resistance.
        # Modelled as a resistor plus a current source doing the same job, so the
        # LED never adds an unknown to the matrix.
        if led_states.get(part.ref_des, True):
            return 'led_on', part.value(default=2.0) or 2.0
        return None, 0.0

    return None, 0.0


def solve_dc(doc) -> solve_result:
    """
    Solve the document's DC operating point.
    Always returns a solve_result; check .ok before reading values.
    """
    result = solve_result()
    net_data = build_netlist(doc)
    result.netlist = net_data
    result.warnings = list(net_data.warnings)

    if not doc.components:
        result.error = 'Nothing to simulate: place some components first.'
        return result

    if net_data.ground_net is None:
        result.error = 'No ground: add a ground symbol so node voltages have a reference.'
        return result

    # nets other than ground become matrix rows
    node_index = {}
    for net_id in net_data.net_ids():
        if net_id != net_data.ground_net:
            node_index[net_id] = len(node_index)
    node_count = len(node_index)

    floating = find_floating_nets(doc, net_data)

    # LEDs start assumed conducting and are re-evaluated
    led_states = {part.ref_des: True for part in doc.components
                  if part_library.get(part.kind, {}).get('stamp') == 'led'}

    for _pass in range(led_max_passes):
        built = _build_and_solve(doc, net_data, node_index, node_count, led_states, floating)
        if built.get('error'):
            result.error = built['error']
            return result

        new_states = _reevaluate_leds(doc, built, led_states)
        if new_states == led_states:
            led_states = new_states
            break
        led_states = new_states
    else:
        result.warnings.append('LED operating points did not settle; showing the last iteration.')

    result.node_voltages = built['node_voltages']
    result.part_results = built['part_results']
    return result


def _net_voltage(net_id, node_index, solution, ground_net):
    if net_id is None or net_id == ground_net:
        return 0.0
    index = node_index.get(net_id)
    return 0.0 if index is None else float(solution[index])


def _build_and_solve(doc, net_data, node_index, node_count, led_states, floating):
    ground_net = net_data.ground_net

    # voltage-source-like parts each add one unknown current
    source_parts = []
    for part in doc.components:
        kind, _value = _conducting_stamp(part, led_states)
        if kind in ('voltage_source', 'short'):
            source_parts.append(part)
    source_index = {part.ref_des: index for index, part in enumerate(source_parts)}
    source_count = len(source_parts)

    size = node_count + source_count
    if size == 0:
        return {'node_voltages': {ground_net: 0.0}, 'part_results': {}}

    A = np.zeros((size, size), dtype=float)
    z = np.zeros(size, dtype=float)

    def node_row(net_id):
        if net_id is None or net_id == ground_net:
            return None
        return node_index.get(net_id)

    # gmin to ground everywhere keeps a floating subcircuit from making A singular.
    # Floating nets get the same tiny value as everything else on purpose: a stronger
    # tie conditions the matrix better but shows up as fake leakage in the readouts
    # (an open switch made its source report 5 nA instead of nothing).
    for index in range(node_count):
        A[index, index] += gmin_siemens
    for net_id in floating:
        index = node_row(net_id)
        if index is not None:
            A[index, index] += gmin_siemens

    for part in doc.components:
        kind, value = _conducting_stamp(part, led_states)
        if kind is None:
            continue

        net_a = net_data.net_of(part.ref_des, 0)
        net_b = net_data.net_of(part.ref_des, 1)
        row_a, row_b = node_row(net_a), node_row(net_b)

        if kind == 'resistor':
            conductance = 1.0 / value
            if row_a is not None:
                A[row_a, row_a] += conductance
            if row_b is not None:
                A[row_b, row_b] += conductance
            if row_a is not None and row_b is not None:
                A[row_a, row_b] -= conductance
                A[row_b, row_a] -= conductance

        elif kind == 'led_on':
            # Norton equivalent of (Vf source + led_series_ohms) between anode and cathode.
            # Branch current anode->cathode is (v_a - v_b - Vf)/Rs, so KCL leaves
            # +Vf/Rs on the anode's right-hand side and -Vf/Rs on the cathode's.
            conductance = 1.0 / led_series_ohms
            injection = value / led_series_ohms
            if row_a is not None:
                A[row_a, row_a] += conductance
                z[row_a] += injection
            if row_b is not None:
                A[row_b, row_b] += conductance
                z[row_b] -= injection
            if row_a is not None and row_b is not None:
                A[row_a, row_b] -= conductance
                A[row_b, row_a] -= conductance

        elif kind == 'current_source':
            # the arrow points pin 0 -> pin 1 inside the part, so current is
            # delivered out of pin 1 and drawn back into pin 0
            if row_b is not None:
                z[row_b] += value
            if row_a is not None:
                z[row_a] -= value

        elif kind in ('voltage_source', 'short'):
            branch = node_count + source_index[part.ref_des]
            # pin 1 is positive: V(pin1) - V(pin0) = value
            if row_b is not None:
                A[row_b, branch] += 1.0
                A[branch, row_b] += 1.0
            if row_a is not None:
                A[row_a, branch] -= 1.0
                A[branch, row_a] -= 1.0
            z[branch] = value if kind == 'voltage_source' else 0.0

    try:
        solution = np.linalg.solve(A, z)
    except np.linalg.LinAlgError:
        # A singular matrix here almost always means shorted or looped sources.
        # lstsq still returns something, but only a residual near zero means that
        # something actually satisfies the circuit equations.
        try:
            solution, *_ = np.linalg.lstsq(A, z, rcond=None)
        except Exception:
            return {'error': _singularity_message(doc, led_states)}
        if not np.all(np.isfinite(solution)):
            return {'error': _singularity_message(doc, led_states)}
        scale = max(float(np.max(np.abs(z))), 1.0)
        if float(np.max(np.abs(A.dot(solution) - z))) > 1e-6 * scale:
            return {'error': _singularity_message(doc, led_states)}

    if not np.all(np.isfinite(solution)):
        return {'error': _singularity_message(doc, led_states)}

    node_voltages = {ground_net: 0.0}
    for net_id in net_data.net_ids():
        node_voltages[net_id] = _net_voltage(net_id, node_index, solution, ground_net)

    part_results = {}
    for part in doc.components:
        # single-pin parts (ground) carry no branch current worth reporting
        if len(part_library.get(part.kind, {}).get('pins', [])) < 2:
            continue
        kind, value = _conducting_stamp(part, led_states)
        net_a = net_data.net_of(part.ref_des, 0)
        net_b = net_data.net_of(part.ref_des, 1)
        v_a = node_voltages.get(net_a, 0.0)
        v_b = node_voltages.get(net_b, 0.0)
        across = v_a - v_b

        if kind == 'resistor':
            current = across / value
        elif kind == 'led_on':
            current = (across - value) / led_series_ohms
        elif kind == 'current_source':
            current = value
        elif kind in ('voltage_source', 'short'):
            # The MNA branch unknown is the current leaving pin 1 into the part;
            # negate it to match the pin 0 -> pin 1 convention used everywhere else.
            current = -float(solution[node_count + source_index[part.ref_des]])
        else:
            current = 0.0

        part_results[part.ref_des] = {
            'voltage': across,
            'current': current,
            'power': abs(across * current),
            'lit': False,
        }

    return {'node_voltages': node_voltages, 'part_results': part_results}


def _reevaluate_leds(doc, built, led_states):
    """
    An LED conducts when current actually flows anode -> cathode. Flip any that
    came out reverse-biased and let the caller re-solve.
    """
    new_states = dict(led_states)
    for part in doc.components:
        if part_library.get(part.kind, {}).get('stamp') != 'led':
            continue
        info = built['part_results'].get(part.ref_des)
        if info is None:
            continue
        if led_states.get(part.ref_des, True):
            # assumed on: keep it on only if forward current is positive
            conducting = info['current'] > 1e-9
        else:
            # assumed off: turn on when the net would forward-bias it past Vf
            forward = info['voltage']
            conducting = forward > (part.value(default=2.0) or 2.0)
        new_states[part.ref_des] = conducting
        info['lit'] = conducting and abs(info['current']) > 1e-6
    return new_states


def _singularity_message(doc, led_states) -> str:
    source_count = sum(1 for part in doc.components
                       if _conducting_stamp(part, led_states)[0] in ('voltage_source', 'short'))
    if source_count > 1:
        return ('The circuit has no unique solution. Check for voltage sources wired in '
                'a loop, or two sources shorted together.')
    return ('The circuit has no unique solution. Check for a source shorted across '
            'itself, or components left unconnected.')


def annotate_lit_parts(doc, result) -> None:
    """
    Mark lamps as lit so the schematic can show them glowing. LEDs are already
    marked by the solver's own iteration.
    """
    for part in doc.components:
        if part.kind != 'lamp':
            continue
        info = result.part_results.get(part.ref_des)
        if info is not None:
            info['lit'] = abs(info.get('current', 0.0)) > 1e-6
