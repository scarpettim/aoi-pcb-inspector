"""Design Rule Check (DRC) and analytical verification for the PP-UM2 v4 circuit.

Encodes the exact through-hole component placement, 2D physical body footprints,
bottom-layer copper tracks (2 bare-copper power rails + 22 bent-lead tracks),
and 10 orthogonal insulated jumpers of the half-size ``PP-UM2`` perfboard
(``28.0 x 73.5 mm``, ``10 x 27`` grid at ``2.54 mm`` pitch) used for the
analog IR optical-barrier front-end and status LED driver.

Provides:

1. Topological and geometric DRC (:func:`run_drc`):

   - Pin grid-coordinate uniqueness, board bounds, and M3 mounting-hole clearance.
   - Pairwise 2D physical component body overlap verification (in millimeters).
   - Bottom-layer copper short-circuit detection across different electrical nets.
   - Graph-based electrical continuity verification across all 19 nets.

2. Closed-form analytical equations for the 3.3 V single-supply front-end:

   - IR LED forward current :math:`I_F` (:func:`ir_led_current`),
   - TIA virtual-ground bias :math:`V_{\\text{bias}}` (:func:`vbias_voltage`),
   - TIA output voltage :math:`V_{\\text{OUT1}}` (:func:`tia_output_voltage`),
   - RC low-pass cutoff :math:`f_c` and 100 Hz rejection (:func:`rc_cutoff_frequency`,
     :func:`rc_attenuation_db`),
   - Inverting Schmitt trigger thresholds :math:`V_{\\text{TL}}`, :math:`V_{\\text{TH}}`,
     and hysteresis :math:`\\Delta V_H` (:func:`schmitt_thresholds`),
   - Status LED currents :math:`I_{\\text{LED,G}}`, :math:`I_{\\text{LED,R}}`
     (:func:`status_led_current`).

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import collections
import math
from dataclasses import dataclass
from typing import Any

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

# ==============================================================================
# 1. PHYSICAL PERFBOARD GEOMETRY (HALF PP-UM2: 28.0 x 73.5 mm, 2.54 mm PITCH)
# ==============================================================================
PITCH_MM: float = 2.54
BOARD_W_MM: float = 28.0
BOARD_L_MM: float = 73.5
GRID_COLS: int = 10
GRID_ROWS: int = 27
M3_HOLES_GRID: tuple[tuple[float, float], ...] = ((4.5, 0.5), (4.5, 25.5))
M3_KEEP_OUT_MM: float = 2.65  # M3 copper ring outer radius (mm)


def grid_to_mm(col: float, row: float) -> tuple[float, float]:
    """Convert perfboard ``(col, row)`` indices to board-centered ``(x, y)`` mm."""
    x = (col - (GRID_COLS - 1) / 2.0) * PITCH_MM
    y = (row - (GRID_ROWS - 1) / 2.0) * PITCH_MM
    return x, y


# ==============================================================================
# 2. EXACT PP-UM2 v4 COMPONENT PINS, BODY FOOTPRINTS, TRACKS, AND JUMPERS
# ==============================================================================
@dataclass(frozen=True, slots=True)
class PinSpec:
    """Single through-hole component pin located on the perfboard grid."""

    component: str
    pin_name: str
    col: int
    row: int
    net: str


@dataclass(frozen=True, slots=True)
class BodyBox:
    """Axis-aligned 2D physical body bounding box on the component side (mm)."""

    component: str
    x0: float
    y0: float
    x1: float
    y1: float


def _rect_centered(
    name: str, col: float, row: float, width_mm: float, height_mm: float
) -> BodyBox:
    """Create a centered :class:`BodyBox` at perfboard coordinates ``(col, row)``."""
    cx, cy = grid_to_mm(col, row)
    return BodyBox(
        component=name,
        x0=cx - width_mm / 2.0,
        y0=cy - height_mm / 2.0,
        x1=cx + width_mm / 2.0,
        y1=cy + height_mm / 2.0,
    )


def _resistor_body(name: str, c1: int, r1: int, c2: int, r2: int) -> BodyBox:
    """Build the 1/4 W axial resistor body box (5.4 x 2.05 mm) between two pins."""
    mc, mr = 0.5 * (c1 + c2), 0.5 * (r1 + r2)
    if r1 == r2:
        return _rect_centered(name, mc, mr, width_mm=5.4, height_mm=2.05)
    return _rect_centered(name, mc, mr, width_mm=2.05, height_mm=5.4)


def get_components_v4() -> tuple[list[PinSpec], list[BodyBox]]:
    """Return the exact 60 pins and physical 2D component bodies of PP-UM2 v4.

    Returns
    -------
    tuple of (list of PinSpec, list of BodyBox)
        All 60 populated through-hole pins with their assigned electrical nets,
        and all physical component body rectangles in millimeters.
    """
    pins: list[PinSpec] = [
        # J1: Grove shield interface header (5 pins)
        PinSpec("J1", "3V3", 0, 2, "VDD"),
        PinSpec("J1", "A6", 1, 2, "NET_A6"),
        PinSpec("J1", "A7", 2, 2, "NET_A7"),
        PinSpec("J1", "D11", 7, 2, "NET_OUT2"),
        PinSpec("J1", "GND", 9, 2, "GND"),
        # J2: Vishay TCST1103 optical fork header (3 pins)
        PinSpec("J2", "IR+", 3, 4, "NET_IR_ANODE"),
        PinSpec("J2", "COLL", 4, 4, "NET_IN1_M"),
        PinSpec("J2", "GND", 5, 4, "GND"),
        # J3: External 5 mm status LEDs header (3 pins)
        PinSpec("J3", "LED_G", 7, 25, "NET_LED_G"),
        PinSpec("J3", "LED_R", 8, 25, "NET_LED_R"),
        PinSpec("J3", "GND", 9, 25, "GND"),
        # U1: Microchip MCP6002-I/P Dual RRIO Op-Amp (DIP-8 socket)
        PinSpec("U1", "P1_OUT1", 3, 10, "NET_OUT1"),
        PinSpec("U1", "P2_IN1M", 3, 11, "NET_IN1_M"),
        PinSpec("U1", "P3_IN1P", 3, 12, "NET_VBIAS"),
        PinSpec("U1", "P4_VSS", 3, 13, "GND"),
        PinSpec("U1", "P8_VDD", 6, 10, "VDD"),
        PinSpec("U1", "P7_OUT2", 6, 11, "NET_OUT2"),
        PinSpec("U1", "P6_IN2M", 6, 12, "NET_VFILT"),
        PinSpec("U1", "P5_IN2P", 6, 13, "NET_IN2_P"),
        # 14 THT 1/4W Resistors (only 3 stock values: 220R, 1k, 10k)
        PinSpec("R_IR", "1", 0, 5, "VDD"),
        PinSpec("R_IR", "2", 3, 5, "NET_IR_ANODE"),
        PinSpec("R_f", "1", 4, 6, "NET_IN1_M"),
        PinSpec("R_f", "2", 4, 9, "NET_OUT1"),
        PinSpec("R_vb1", "1", 1, 6, "VDD"),
        PinSpec("R_vb1", "2", 1, 9, "NET_VB1"),
        PinSpec("R_vb2", "1", 2, 9, "NET_VB1"),
        PinSpec("R_vb2", "2", 2, 12, "NET_VB2"),
        PinSpec("R_vb3", "1", 1, 12, "NET_VB2"),
        PinSpec("R_vb3", "2", 1, 15, "NET_VBIAS"),
        PinSpec("R_b4", "1", 2, 15, "NET_VBIAS"),
        PinSpec("R_b4", "2", 2, 18, "GND"),
        PinSpec("R_filt", "1", 4, 14, "NET_OUT1"),
        PinSpec("R_filt", "2", 4, 17, "NET_VFILT"),
        PinSpec("R_h1", "1", 7, 8, "NET_OUT2"),
        PinSpec("R_h1", "2", 7, 11, "NET_RH1"),
        PinSpec("R_h2", "1", 8, 10, "NET_RH1"),
        PinSpec("R_h2", "2", 8, 13, "NET_RH2"),
        PinSpec("R_h3", "1", 7, 12, "NET_RH2"),
        PinSpec("R_h3", "2", 7, 15, "NET_IN2_P"),
        PinSpec("R_lg1", "1", 1, 21, "NET_A6"),
        PinSpec("R_lg1", "2", 4, 21, "NET_LG_MID"),
        PinSpec("R_lg2", "1", 4, 22, "NET_LG_MID"),
        PinSpec("R_lg2", "2", 7, 22, "NET_LED_G"),
        PinSpec("R_lr1", "1", 2, 23, "NET_A7"),
        PinSpec("R_lr1", "2", 5, 23, "NET_LR_MID"),
        PinSpec("R_lr2", "1", 5, 24, "NET_LR_MID"),
        PinSpec("R_lr2", "2", 8, 24, "NET_LED_R"),
        # 2 Ceramic 100 nF MLCC capacitors
        PinSpec("C_dec", "1", 6, 7, "VDD"),
        PinSpec("C_dec", "2", 8, 7, "GND"),
        PinSpec("C_bias", "1", 3, 15, "NET_VBIAS"),
        PinSpec("C_bias", "2", 3, 17, "GND"),
        # 1 Non-polarized 1 uF MLCC capacitor (FG28X5R1H105KRT06, 5.0 mm pitch)
        PinSpec("C_filt", "1", 7, 17, "NET_VFILT"),
        PinSpec("C_filt", "2", 9, 17, "GND"),
        # Horizontal 10 kOhm trimmer RKT6V-10K (triangular 5 x 5 mm footprint)
        PinSpec("TRIM", "VDD", 5, 19, "VDD"),
        PinSpec("TRIM", "WIPER", 7, 20, "NET_IN2_P"),
        PinSpec("TRIM", "GND", 5, 21, "GND"),
        # 4 Gold test points (TP1..TP4)
        PinSpec("TP1", "OUT1", 5, 8, "NET_OUT1"),
        PinSpec("TP2", "VFILT", 5, 16, "NET_VFILT"),
        PinSpec("TP3", "D11", 8, 5, "NET_OUT2"),
        PinSpec("TP4", "GND", 9, 21, "GND"),
    ]

    bodies: list[BodyBox] = [
        # Header blocks (each pin plastic housing 2.36 x 2.36 mm)
        *[_rect_centered(f"J1_{c}", c, 2, 2.36, 2.36) for c in (0, 1, 2, 7, 9)],
        *[_rect_centered(f"J2_{c}", c, 4, 2.36, 2.36) for c in (3, 4, 5)],
        *[_rect_centered(f"J3_{c}", c, 25, 2.36, 2.36) for c in (7, 8, 9)],
        # DIP-8 socket for U1 (8.2 x 10.2 mm)
        _rect_centered("U1_DIP8", 4.5, 11.5, 8.2, 10.2),
        # 14 Axial 1/4W resistors (5.4 x 2.05 mm body)
        _resistor_body("R_IR", 0, 5, 3, 5),
        _resistor_body("R_f", 4, 6, 4, 9),
        _resistor_body("R_vb1", 1, 6, 1, 9),
        _resistor_body("R_vb2", 2, 9, 2, 12),
        _resistor_body("R_vb3", 1, 12, 1, 15),
        _resistor_body("R_b4", 2, 15, 2, 18),
        _resistor_body("R_filt", 4, 14, 4, 17),
        _resistor_body("R_h1", 7, 8, 7, 11),
        _resistor_body("R_h2", 8, 10, 8, 13),
        _resistor_body("R_h3", 7, 12, 7, 15),
        _resistor_body("R_lg1", 1, 21, 4, 21),
        _resistor_body("R_lg2", 4, 22, 7, 22),
        _resistor_body("R_lr1", 2, 23, 5, 23),
        _resistor_body("R_lr2", 5, 24, 8, 24),
        # Ceramic 100 nF capacitors (4.4 x 2.0 mm)
        _rect_centered("C_dec", 7.0, 7.0, 4.4, 2.0),
        _rect_centered("C_bias", 3.0, 16.0, 2.0, 4.4),
        # 1 uF MLCC capacitor (5.5 x 3.0 mm)
        _rect_centered("C_filt", 8.0, 17.0, 5.5, 3.0),
        # RKT6V-10K trimmer (6.5 x 6.8 mm)
        _rect_centered("TRIM_RKT6V", 6.0, 20.0, 6.5, 6.8),
        # Test point plastic bases (2.2 x 2.2 mm)
        _rect_centered("TP1", 5, 8, 2.2, 2.2),
        _rect_centered("TP2", 5, 16, 2.2, 2.2),
        _rect_centered("TP3", 8, 5, 2.2, 2.2),
        _rect_centered("TP4", 9, 21, 2.2, 2.2),
    ]
    return pins, bodies


# 24 Bottom-layer copper tracks: 2 bare-copper rails + 22 bent-lead solder tracks
BOTTOM_TRACKS: tuple[tuple[str, str, str, tuple[tuple[int, int], ...]], ...] = (
    ("PWR", "rail", "VDD", ((0, 2), (0, 19))),
    ("PWR", "solder", "VDD", ((0, 6), (1, 6))),
    ("PWR", "solder", "VDD", ((6, 7), (6, 10))),
    ("PWR", "rail", "GND", ((9, 2), (9, 25))),
    ("PWR", "solder", "GND", ((8, 7), (9, 7))),
    ("PWR", "solder", "GND", ((3, 17), (3, 18), (2, 18), (2, 20), (5, 20), (5, 21), (9, 21))),
    ("TIA", "solder", "NET_IR_ANODE", ((3, 4), (3, 5))),
    ("TIA", "solder", "NET_IN1_M", ((4, 4), (4, 6))),
    ("TIA", "solder", "NET_OUT1", ((3, 10), (4, 10), (4, 9), (5, 9), (5, 8))),
    ("TIA", "solder", "NET_OUT1", ((4, 10), (4, 14))),
    ("TIA", "solder", "NET_VB1", ((1, 9), (2, 9))),
    ("TIA", "solder", "NET_VB2", ((2, 12), (1, 12))),
    ("TIA", "solder", "NET_VBIAS", ((1, 15), (3, 15))),
    ("RC", "solder", "NET_VFILT", ((4, 17), (5, 17), (5, 16), (5, 12), (6, 12))),
    ("RC", "solder", "NET_VFILT", ((5, 17), (7, 17))),
    ("SCHMITT", "solder", "NET_OUT2", ((7, 2), (7, 5), (8, 5))),
    ("SCHMITT", "solder", "NET_OUT2", ((7, 5), (7, 8))),
    ("SCHMITT", "solder", "NET_RH1", ((7, 11), (7, 10), (8, 10))),
    ("SCHMITT", "solder", "NET_RH2", ((8, 13), (8, 12), (7, 12))),
    ("SCHMITT", "solder", "NET_IN2_P", ((6, 13), (6, 15), (7, 15))),
    ("LEDS", "solder", "NET_LG_MID", ((4, 21), (4, 22))),
    ("LEDS", "solder", "NET_LED_G", ((7, 22), (7, 25))),
    ("LEDS", "solder", "NET_LR_MID", ((5, 23), (5, 24))),
    ("LEDS", "solder", "NET_LED_R", ((8, 24), (8, 25))),
)

# 10 Insulated orthogonal jumpers (electrically connect start hole to end hole only)
JUMPERS: tuple[tuple[str, str, tuple[tuple[int, int], ...]], ...] = (
    ("PWR", "VDD", ((0, 7), (6, 7))),
    ("PWR", "VDD", ((0, 19), (5, 19))),
    ("PWR", "GND", ((5, 4), (9, 4))),
    ("PWR", "GND", ((3, 13), (3, 17))),
    ("TIA", "NET_IN1_M", ((4, 6), (3, 6), (3, 11))),
    ("TIA", "NET_VBIAS", ((3, 12), (3, 15))),
    ("SCHMITT", "NET_OUT2", ((6, 11), (6, 8), (7, 8))),
    ("SCHMITT", "NET_IN2_P", ((7, 15), (7, 20))),
    ("LEDS", "NET_A6", ((1, 2), (1, 21))),
    ("LEDS", "NET_A7", ((2, 2), (2, 23))),
)


# ==============================================================================
# 3. DESIGN RULE CHECK (DRC) ENGINE
# ==============================================================================
@dataclass(slots=True)
class DRCReport:
    """Comprehensive Design Rule Check report for the PP-UM2 v4 layout."""

    pin_count: int
    net_count: int
    connected_nets: int
    pin_collisions: list[str]
    body_overlaps: list[str]
    short_circuits: list[str]
    disconnected_nets: list[str]

    @property
    def passed(self) -> bool:
        """Return ``True`` iff all geometric and electrical DRC rules pass."""
        return (
            not self.pin_collisions
            and not self.body_overlaps
            and not self.short_circuits
            and not self.disconnected_nets
            and self.connected_nets == self.net_count
        )


def _expand_orthogonal_segment(
    p0: tuple[int, int], p1: tuple[int, int]
) -> list[tuple[int, int]]:
    """Return every integer grid coordinate along an orthogonal segment ``p0 -> p1``."""
    c0, r0 = p0
    c1, r1 = p1
    if c0 != c1 and r0 != r1:
        raise ValueError(f"Non-orthogonal bottom track segment: {p0} -> {p1}")
    cells: list[tuple[int, int]] = [(c0, r0)]
    dc = 0 if c0 == c1 else (1 if c1 > c0 else -1)
    dr = 0 if r0 == r1 else (1 if r1 > r0 else -1)
    c, r = c0, r0
    while (c, r) != (c1, r1):
        c += dc
        r += dr
        cells.append((c, r))
    return cells


def _boxes_overlap(a: BodyBox, b: BodyBox, tol_mm: float = 1e-6) -> bool:
    """Return ``True`` if two 2D physical component boxes strictly overlap."""
    return (
        a.x0 < b.x1 - tol_mm
        and a.x1 > b.x0 + tol_mm
        and a.y0 < b.y1 - tol_mm
        and a.y1 > b.y0 + tol_mm
    )


def _check_pin_placement(
    pins: list[PinSpec],
) -> tuple[dict[tuple[int, int], PinSpec], list[str]]:
    """Validate pin bounds, hole uniqueness, and M3 mounting-hole clearance."""
    collisions: list[str] = []
    pin_by_hole: dict[tuple[int, int], PinSpec] = {}
    for pin in pins:
        hole = (pin.col, pin.row)
        if not (0 <= pin.col < GRID_COLS and 0 <= pin.row < GRID_ROWS):
            collisions.append(f"Out-of-bounds pin {pin.component}.{pin.pin_name} at {hole}")
        if hole in pin_by_hole:
            other = pin_by_hole[hole]
            collisions.append(
                f"Hole collision at {hole}: {other.component}.{other.pin_name} vs "
                f"{pin.component}.{pin.pin_name}"
            )
        else:
            pin_by_hole[hole] = pin

        px, py = grid_to_mm(pin.col, pin.row)
        for mc, mr in M3_HOLES_GRID:
            mx, my = grid_to_mm(mc, mr)
            if math.hypot(px - mx, py - my) < M3_KEEP_OUT_MM:
                collisions.append(
                    f"M3 keep-out violation: {pin.component}.{pin.pin_name} at {hole}"
                )
    return pin_by_hole, collisions


def _check_body_overlaps(bodies: list[BodyBox]) -> list[str]:
    """Check all unordered pairs of 2D physical component footprints for overlap."""
    overlaps: list[str] = []
    for i, body_a in enumerate(bodies):
        for body_b in bodies[i + 1 :]:
            if _boxes_overlap(body_a, body_b):
                overlaps.append(f"Body overlap: {body_a.component} vs {body_b.component}")
    return overlaps


def _claim_cell_net(
    cell_net: dict[tuple[int, int], str],
    cell: tuple[int, int],
    net: str,
    context: str,
    shorts: list[str],
) -> None:
    """Assign a lattice cell to ``net``, recording a short if owned by another net."""
    existing = cell_net.get(cell)
    if existing is not None and existing != net:
        shorts.append(f"{context} short at {cell}: net '{existing}' vs '{net}'")
    cell_net[cell] = net


def _build_copper_graph(
    pin_by_hole: dict[tuple[int, int], PinSpec],
) -> tuple[dict[tuple[int, int], set[tuple[int, int]]], list[str]]:
    """Expand bottom copper tracks and jumpers into an undirected connectivity graph."""
    shorts: list[str] = []
    cell_net: dict[tuple[int, int], str] = {}
    graph: dict[tuple[int, int], set[tuple[int, int]]] = collections.defaultdict(set)

    for hole, pin in pin_by_hole.items():
        cell_net[hole] = pin.net
        graph[hole]

    for _, _, net, waypoints in BOTTOM_TRACKS:
        for seg_idx in range(len(waypoints) - 1):
            cells = _expand_orthogonal_segment(waypoints[seg_idx], waypoints[seg_idx + 1])
            for idx_c, cell in enumerate(cells):
                _claim_cell_net(cell_net, cell, net, "Bottom copper", shorts)
                if idx_c > 0:
                    prev = cells[idx_c - 1]
                    graph[prev].add(cell)
                    graph[cell].add(prev)

    for _, net, waypoints in JUMPERS:
        start_hole, end_hole = waypoints[0], waypoints[-1]
        _claim_cell_net(cell_net, start_hole, net, "Jumper endpoint", shorts)
        _claim_cell_net(cell_net, end_hole, net, "Jumper endpoint", shorts)
        graph[start_hole].add(end_hole)
        graph[end_hole].add(start_hole)

    return graph, shorts


def _bfs_reachable(
    graph: dict[tuple[int, int], set[tuple[int, int]]], start: tuple[int, int]
) -> set[tuple[int, int]]:
    """Return all lattice coordinates reachable from ``start`` in ``graph``."""
    visited: set[tuple[int, int]] = {start}
    queue: collections.deque[tuple[int, int]] = collections.deque([start])
    while queue:
        cur = queue.popleft()
        for nxt in graph[cur]:
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return visited


def _check_net_continuity(
    pins: list[PinSpec],
    pin_by_hole: dict[tuple[int, int], PinSpec],
    graph: dict[tuple[int, int], set[tuple[int, int]]],
    shorts: list[str],
) -> tuple[int, int, list[str]]:
    """Verify every electrical net is fully connected and isolated from other nets."""
    pins_by_net: dict[str, list[tuple[int, int]]] = collections.defaultdict(list)
    for pin in pins:
        pins_by_net[pin.net].append((pin.col, pin.row))

    disconnected: list[str] = []
    connected_count = 0

    for net, net_holes in sorted(pins_by_net.items()):
        visited = _bfs_reachable(graph, net_holes[0])
        missing = [h for h in net_holes if h not in visited]
        if missing:
            disconnected.append(f"{net}: unreachable pins {missing}")
        else:
            connected_count += 1

        foreign = [
            f"{pin_by_hole[h].component}.{pin_by_hole[h].pin_name}({pin_by_hole[h].net})@{h}"
            for h in visited
            if h in pin_by_hole and pin_by_hole[h].net != net
        ]
        if foreign:
            shorts.append(f"Cross-net bridge from '{net}' to {foreign}")

    return len(pins_by_net), connected_count, disconnected


def run_drc() -> DRCReport:
    """Execute full geometric and electrical DRC on the PP-UM2 v4 layout.

    Verifies:

    1. All 60 component pins occupy unique in-bounds perfboard holes clear of
       the two M3 mounting holes.
    2. Zero physical 2D body overlaps among all mounted through-hole parts.
    3. Zero bottom-layer copper short circuits between distinct electrical nets.
    4. Full electrical continuity for all 19/19 nets across bottom tracks and
       insulated jumpers.

    Returns
    -------
    DRCReport
        Structured verification report with detailed violation lists (empty
        when valid).
    """
    pins, bodies = get_components_v4()
    pin_by_hole, pin_collisions = _check_pin_placement(pins)
    body_overlaps = _check_body_overlaps(bodies)
    graph, short_circuits = _build_copper_graph(pin_by_hole)
    net_count, connected_count, disconnected_nets = _check_net_continuity(
        pins, pin_by_hole, graph, short_circuits
    )

    return DRCReport(
        pin_count=len(pins),
        net_count=net_count,
        connected_nets=connected_count,
        pin_collisions=pin_collisions,
        body_overlaps=body_overlaps,
        short_circuits=short_circuits,
        disconnected_nets=disconnected_nets,
    )


# ==============================================================================
# 4. ANALYTICAL EQUATIONS FOR THE 3.3 V ANALOG IR FRONT-END
# ==============================================================================
def ir_led_current(vdd: float = 3.30, vf: float = 1.10, r_ir: float = 220.0) -> float:
    """Compute the TCST1103 IR emitter forward current :math:`I_F` in Amperes.

    .. math:: I_F = \\frac{V_{\\text{DD}} - V_F}{R_{\\text{IR}}}

    Parameters
    ----------
    vdd : float, optional
        Supply rail voltage in Volts (default ``3.30``).
    vf : float, optional
        Typical IR LED forward drop in Volts (default ``1.10``).
    r_ir : float, optional
        Series current-limiting resistor in Ohms (default ``220.0``).

    Returns
    -------
    float
        Forward current in Amperes (nominal ``0.010`` A = ``10.0 mA``).
    """
    return (vdd - vf) / r_ir


def vbias_voltage(
    vdd: float = 3.30, r_top: float = 30_000.0, r_bot: float = 10_000.0
) -> float:
    """Compute the TIA non-inverting bias voltage :math:`V_{\\text{bias}}` in Volts.

    .. math:: V_{\\text{bias}} = V_{\\text{DD}} \\frac{R_{\\text{bot}}}{R_{\\text{top}} + R_{\\text{bot}}}
    """
    return vdd * r_bot / (r_top + r_bot)


def tia_output_voltage(
    v_bias: float = 0.825,
    ic_amp: float = 0.0019,
    r_f: float = 1_000.0,
    v_ol: float = 0.02,
    v_oh: float = 3.28,
) -> float:
    """Compute the MCP6002-A TIA output voltage :math:`V_{\\text{OUT1}}` in Volts.

    .. math:: V_{\\text{OUT1}} = \\operatorname{clip}(V_{\\text{bias}} + I_C R_f, V_{\\text{OL}}, V_{\\text{OH}})
    """
    raw = v_bias + ic_amp * r_f
    return min(v_oh, max(v_ol, raw))


def rc_cutoff_frequency(r_filt: float = 10_000.0, c_filt: float = 1.0e-6) -> float:
    """Compute the first-order RC low-pass cutoff frequency :math:`f_c` in Hz.

    .. math:: f_c = \\frac{1}{2\\pi R_{\\text{filt}} C_{\\text{filt}}}
    """
    return 1.0 / (2.0 * math.pi * r_filt * c_filt)


def rc_attenuation_db(freq_hz: float, fc_hz: float) -> float:
    """Compute the magnitude gain (dB) of a first-order RC filter at ``freq_hz``.

    .. math:: |H(j 2\\pi f)|_{\\text{dB}} = -10 \\log_{10}\\!\\left(1 + (f/f_c)^2\\right)
    """
    gain = 1.0 / math.sqrt(1.0 + (freq_hz / fc_hz) ** 2)
    return 20.0 * math.log10(gain)


def schmitt_thresholds(
    v_ref: float = 1.80,
    vdd: float = 3.30,
    r_pot: float = 10_000.0,
    r_h: float = 30_000.0,
    v_ol: float = 0.02,
    v_oh: float = 3.28,
) -> tuple[float, float, float]:
    """Compute inverting Schmitt trigger thresholds ``(V_TL, V_TH, delta_V_H)`` in Volts.

    Uses the Thévenin equivalent of the 10 kOhm trimmer
    (:math:`\\alpha = V_{\\text{ref}} / V_{\\text{DD}}`,
    :math:`R_{\\text{th}} = R_{\\text{pot}} \\alpha (1 - \\alpha)`) with positive
    feedback resistor :math:`R_h = 30\\,\\text{k}\\Omega`.

    Returns
    -------
    tuple of (float, float, float)
        ``(v_tl, v_th, delta_vh)`` in Volts.
    """
    alpha = v_ref / vdd
    r_th = r_pot * alpha * (1.0 - alpha)
    inv_sum = (1.0 / r_th) + (1.0 / r_h)
    v_tl = (v_ref / r_th + v_ol / r_h) / inv_sum
    v_th = (v_ref / r_th + v_oh / r_h) / inv_sum
    delta_vh = v_th - v_tl
    return v_tl, v_th, delta_vh


def status_led_current(vdd: float = 3.30, vf: float = 2.10, r_led: float = 440.0) -> float:
    """Compute the external 5 mm status LED current in Amperes."""
    return (vdd - vf) / r_led


def compute_nominal_electrical_summary() -> dict[str, Any]:
    """Return a dictionary of all nominal analytical parameters for the v4 circuit."""
    i_f = ir_led_current()
    v_bias = vbias_voltage()
    v_out1_dark = tia_output_voltage(v_bias=v_bias, ic_amp=0.0)
    v_out1_light_typ = tia_output_voltage(v_bias=v_bias, ic_amp=i_f * 0.19)
    fc = rc_cutoff_frequency()
    atten_100 = rc_attenuation_db(100.0, fc)
    v_tl, v_th, dvh = schmitt_thresholds()
    i_led_g = status_led_current(vf=2.10)
    i_led_r = status_led_current(vf=1.90)
    return {
        "i_f_ma": round(i_f * 1e3, 3),
        "v_bias_v": round(v_bias, 4),
        "v_out1_dark_v": round(v_out1_dark, 4),
        "v_out1_light_typ_v": round(v_out1_light_typ, 4),
        "fc_hz": round(fc, 3),
        "attenuation_100hz_db": round(atten_100, 2),
        "v_tl_v": round(v_tl, 4),
        "v_th_v": round(v_th, 4),
        "delta_vh_mv": round(dvh * 1e3, 2),
        "i_led_green_ma": round(i_led_g * 1e3, 3),
        "i_led_red_ma": round(i_led_r * 1e3, 3),
    }


if __name__ == "__main__":
    rep = run_drc()
    elec = compute_nominal_electrical_summary()
    print(
        f"DRC {'PASS' if rep.passed else 'FAIL'} | "
        f"pins={rep.pin_count} | nets={rep.connected_nets}/{rep.net_count} | "
        f"pin_collisions={len(rep.pin_collisions)} | "
        f"body_overlaps={len(rep.body_overlaps)} | shorts={len(rep.short_circuits)}"
    )
    if not rep.passed:
        for item in rep.pin_collisions + rep.body_overlaps + rep.short_circuits + rep.disconnected_nets:
            print("  [VIOLATION]", item)
    print("Nominal electrical summary:", elec)
    raise SystemExit(0 if rep.passed else 1)
