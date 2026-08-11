from toolkit.workbench.library import part_library

# Connectivity extraction.
#
# Everything that shares a grid point is one net: wire vertices, wire segment ends
# and component pins. A union-find over rounded coordinates does the merging, then
# a flood fill from ground decides which nets actually have a return path.


class _union_find:
    def __init__(self):
        self.parent = {}

    def find(self, key):
        self.parent.setdefault(key, key)
        root = key
        while self.parent[root] != root:
            root = self.parent[root]
        # path compression
        while self.parent[key] != root:
            self.parent[key], key = root, self.parent[key]
        return root

    def union(self, a, b):
        root_a, root_b = self.find(a), self.find(b)
        if root_a != root_b:
            self.parent[root_b] = root_a


def _key(x, y):
    # Grid coordinates are whole numbers in practice; rounding guards float drift.
    return (round(float(x), 3), round(float(y), 3))


class netlist:
    """
    The result of analysing a document.

    pin_nets   {(ref_des, pin_index): net_id}
    nets       {net_id: set of (ref_des, pin_index)}
    ground_net net id tied to ground, or None
    warnings   human-readable connectivity problems
    """

    def __init__(self):
        self.pin_nets = {}
        self.nets = {}
        self.ground_net = None
        self.warnings = []

    def net_of(self, ref_des, pin_index):
        return self.pin_nets.get((ref_des, pin_index))

    def net_ids(self):
        return sorted(self.nets.keys())

    def __repr__(self):
        return f'<netlist {len(self.nets)} nets, ground={self.ground_net}, {len(self.warnings)} warnings>'


def build_netlist(doc) -> netlist:
    groups = _union_find()

    # wires: every vertex of a polyline is the same net
    for wire_item in doc.wires:
        if not wire_item.points:
            continue
        first = _key(*wire_item.points[0])
        for point in wire_item.points:
            groups.union(first, _key(*point))

    # component pins join whatever sits at their coordinate
    pin_keys = {}
    for part in doc.components:
        for pin_index, (px, py) in enumerate(part.pin_positions()):
            key = _key(px, py)
            pin_keys[(part.ref_des, pin_index)] = key
            groups.find(key)

    # assign compact net ids
    result = netlist()
    root_to_net = {}
    for pin, key in pin_keys.items():
        root = groups.find(key)
        if root not in root_to_net:
            root_to_net[root] = len(root_to_net) + 1
        net_id = root_to_net[root]
        result.pin_nets[pin] = net_id
        result.nets.setdefault(net_id, set()).add(pin)

    # ground pins collapse onto a single reference net
    ground_nets = set()
    for part in doc.components:
        if part_library.get(part.kind, {}).get('stamp') == 'ground':
            net_id = result.pin_nets.get((part.ref_des, 0))
            if net_id is not None:
                ground_nets.add(net_id)

    if ground_nets:
        keep = min(ground_nets)
        if len(ground_nets) > 1:
            # several ground symbols: merge their nets into one reference
            for net_id in ground_nets:
                if net_id == keep:
                    continue
                for pin in result.nets.pop(net_id, set()):
                    result.pin_nets[pin] = keep
                    result.nets[keep].add(pin)
        result.ground_net = keep
    else:
        result.warnings.append('No ground in the circuit: add a ground symbol to set the 0 V reference.')

    _add_connectivity_warnings(doc, result)
    return result


def _add_connectivity_warnings(doc, result) -> None:
    # a pin alone on its net is dangling
    for part in doc.components:
        pin_count = len(part_library.get(part.kind, {}).get('pins', []))
        for pin_index in range(pin_count):
            net_id = result.pin_nets.get((part.ref_des, pin_index))
            if net_id is None:
                continue
            others = result.nets.get(net_id, set()) - {(part.ref_des, pin_index)}
            if not others and not _net_touches_wire(doc, part, pin_index):
                result.warnings.append(f'{part.ref_des} pin {pin_index + 1} is not connected to anything.')

    if result.ground_net is not None:
        floating = find_floating_nets(doc, result)
        for net_id in sorted(floating):
            members = ', '.join(sorted(f'{ref}.{idx + 1}' for ref, idx in result.nets.get(net_id, set())))
            result.warnings.append(f'Net {net_id} ({members}) has no DC path to ground.')


def _net_touches_wire(doc, part, pin_index) -> bool:
    target = _key(*part.pin_positions()[pin_index])
    for wire_item in doc.wires:
        for point in wire_item.points:
            if _key(*point) == target:
                return True
    return False


def find_floating_nets(doc, result):
    """
    Nets with no conductive path to ground. The solver adds a tiny conductance to
    ground for these so the matrix stays non-singular, and the UI warns about them.
    """
    if result.ground_net is None:
        return set()

    # adjacency across every part that conducts at DC
    adjacency = {net_id: set() for net_id in result.nets}
    for part in doc.components:
        stamp = part_library.get(part.kind, {}).get('stamp')
        if stamp in ('open', 'ground'):
            continue
        if stamp == 'switch':
            from toolkit.workbench.library import is_switch_closed
            if not is_switch_closed(part):
                continue
        net_a = result.pin_nets.get((part.ref_des, 0))
        net_b = result.pin_nets.get((part.ref_des, 1))
        if net_a is None or net_b is None or net_a == net_b:
            continue
        adjacency.setdefault(net_a, set()).add(net_b)
        adjacency.setdefault(net_b, set()).add(net_a)

    reached = {result.ground_net}
    queue = [result.ground_net]
    while queue:
        net_id = queue.pop()
        for neighbour in adjacency.get(net_id, ()):
            if neighbour not in reached:
                reached.add(neighbour)
                queue.append(neighbour)

    return set(result.nets) - reached
