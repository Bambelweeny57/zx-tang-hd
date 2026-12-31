"""Generate the zx-tang-hd rev 2 main board schematic (KiCad 10).

    python gen_schematic.py        (writes zx-tang-hd-rev2.kicad_sch next to this script)

Rev 2 against rev 1 (../gen_schematic.py):
- The '245s are SMD (SOIC-20W); everything else stays through-hole.
- The Tang Nano's own microSD slot is usable: the shared bus moved off FPGA pins 36-39.
- U5, a 74AHCT125 at 5 V, drives ROMCS (high: the Spectrum's ROM off, ours instead), /NMI,
  /RESET and /WAIT for the FPGA: its outputs are off unless the FPGA enables them (10k
  pull-ups on the enables keep them off while the FPGA loads).
- SW1 resets the Spectrum directly; SW2 (NMI) goes to the FPGA, which raises the NMI and pages
  its own ROM in: the menu (SD card file select, PC download).
- J7: spare FPGA pins for bodges.

Adapted from vgm-soundcard's generator. Every pin gets a short wire with a net label, a power
symbol or a no-connect flag, so the connections are all in the tables below (CONNECTIONS) and can
be checked against KiCad's own netlist (check_netlist.py, which also checks the Tang Nano header
against fpga/zxhd/zxhd.cst). Once the schematic is being edited in KiCad, don't run this again:
it would overwrite the edits.

The board stands upright behind the Spectrum. The 2x28 edge socket goes through it, mouth towards
the Spectrum; everything else is on the back. The socket's tails come out of the back and are bent
onto the pass-through finger board (gen_fingers.py), so every Spectrum signal goes on behind.
"""
import copy
import json
import os
import uuid

from sexp import parse, dump, find, first, q, unq

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "zx-tang-hd-rev2"
KICAD_SYMBOLS = "C:/Program Files/KiCad/10.0/share/kicad/symbols/"
PROJECT_LIB = "zx_tang_hd"        # footprints only (gen_pcb.py); no project symbols
U = 2.54  # grid
NS = uuid.UUID("7a42c0e9-15d3-4b8e-a6f1-2c9d8e0b5f72")
ROOT = str(uuid.uuid5(NS, "root"))


def uid(*key):
    return str(uuid.uuid5(NS, "/".join(map(str, key))))


def fmt(v):
    v = round(v, 4)
    return str(int(v)) if v == int(v) else repr(v)


# ---------------------------------------------------------------------------------------------
# Parts: ref -> (lib_id, value, footprint, (x, y) in grid units[, unit])

FP_R = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
FP_C = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"
FP_SO20 = "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm"
FP_SO14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"
FP_SOCK24 = "Connector_PinSocket_2.54mm:PinSocket_1x24_P2.54mm_Vertical"
# Fit machined round-pin socket strips (like a cut IC socket) to suit round-pin Tang headers:
# the tall square-pin sockets were loose and the Tang lost its only GND pin (rev 1, 2026-12-29).
FP_EDGE = PROJECT_LIB + ":Spectrum_Edge_2x28_THT"        # drawn by gen_pcb.py
FP_HOLE = "MountingHole:MountingHole_3.2mm_M3"
# right angle, out of the HDMI-side edge: no pressing them by accident with another interface plugged in
FP_SW = "Button_Switch_THT:SW_Tactile_SPST_Angled_PTS645Vx58-2LFS"
FP_J7 = "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Horizontal"   # right angle, out of the USB end
FP_CAX = "Capacitor_THT:C_Axial_L3.8mm_D2.6mm_P7.50mm_Horizontal"     # lies flat under the Tang
LVC245 = "SN74LVC245ADW"
AHCT125 = "74AHCT125D"

PARTS = {
    "J1": ("Connector_Generic:Conn_02x28_Row_Letter_First", "Spectrum edge", FP_EDGE, (22, 52)),
    "U1": ("74xx:74LS245", LVC245, FP_SO20, (76, 22)),      # A0-A7
    "U2": ("74xx:74LS245", LVC245, FP_SO20, (108, 22)),     # A8-A15
    "U3": ("74xx:74LS245", LVC245, FP_SO20, (76, 58)),      # D0-D7, both ways
    "U4": ("74xx:74LS245", LVC245, FP_SO20, (108, 58)),     # strobes, CLK
    "U5.1": ("74xx:74AHCT125", AHCT125, FP_SO14, (52, 14), 1),   # ROMCS
    "U5.2": ("74xx:74AHCT125", AHCT125, FP_SO14, (52, 26), 2),   # /NMI
    "U5.3": ("74xx:74AHCT125", AHCT125, FP_SO14, (52, 38), 3),   # /RESET
    "U5.4": ("74xx:74AHCT125", AHCT125, FP_SO14, (52, 50), 4),   # /WAIT
    "U5.5": ("74xx:74AHCT125", AHCT125, FP_SO14, (52, 64), 5),   # power
    "J5": ("Connector_Generic:Conn_01x24", "Tang J5: 1x24 round-pin strip", FP_SOCK24, (146, 26)),
    "J6": ("Connector_Generic:Conn_01x24", "Tang J6: 1x24 round-pin strip", FP_SOCK24, (146, 70)),
    "J7": ("Connector_Generic:Conn_01x04", "spare FPGA pins", FP_J7, (100, 84)),
    "SW1": ("Switch:SW_Push", "RESET (PTS645VL58)", FP_SW, (44, 82)),
    "SW2": ("Switch:SW_Push", "NMI (PTS645VL58)", FP_SW, (44, 90)),
    "D1": ("Diode:1N5817", "1N5817", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", (56, 100)),
    "R1": ("Device:R", "10k", FP_R, (64, 100)),
    "R2": ("Device:R", "10k", FP_R, (68, 100)),
    "R3": ("Device:R", "10k", FP_R, (72, 100)),
    "R4": ("Device:R", "10k", FP_R, (76, 100)),
    "R5": ("Device:R", "10k", FP_R, (82, 100)),
    "R6": ("Device:R", "10k", FP_R, (86, 100)),
    "R7": ("Device:R", "10k", FP_R, (90, 100)),
    "R8": ("Device:R", "10k", FP_R, (94, 100)),
    "R9": ("Device:R", "100R", FP_R, (100, 100)),
    "R10": ("Device:R", "100R", FP_R, (104, 100)),
    "R11": ("Device:R", "1k", FP_R, (108, 100)),
    "C1": ("Device:C", "100n", FP_C, (114, 100)),
    "C2": ("Device:C", "100n", FP_C, (118, 100)),
    "C3": ("Device:C", "100n", FP_C, (122, 100)),
    "C4": ("Device:C", "100n", FP_C, (126, 100)),
    "C5": ("Device:C", "100n axial", FP_CAX, (130, 100)),
    "C6": ("Device:C", "100n", FP_C, (134, 100)),
    "H1": ("Mechanical:MountingHole", "M3", FP_HOLE, (30, 100)),
    "H2": ("Mechanical:MountingHole", "M3", FP_HOLE, (36, 100)),
}

# ---------------------------------------------------------------------------------------------
# Connections: ref -> {pin: net}. "NC" = no-connect flag. +5V, +3V3, GND are power symbols.

NC = "NC"

# The Spectrum's edge connector, a = underside, b = component side; position 5 is the key.
# Every position goes on through the finger board; this board uses the ones named here.
# ROMCS is active high: pulled high, it turns the Spectrum's ROM off.
EDGE = {
    "a1": "A14", "a2": "A12", "a3": "+5V", "a4": "+9V", "a6": "GND", "a7": "GND", "a8": "CLK",
    "a9": "A0", "a10": "A1", "a11": "A2", "a12": "A3", "a13": "~{IORQULA}", "a14": "GND",
    "a15": "VIDEO", "a16": "~{Y}", "a17": "V", "a18": "U", "a19": "~{BUSRQ}", "a20": "~{RESET}",
    "a21": "A7", "a22": "A6", "a23": "A5", "a24": "A4", "a25": "ROMCS", "a26": "~{BUSACK}",
    "a27": "A9", "a28": "A11",
    "b1": "A15", "b2": "A13", "b3": "D7", "b4": None, "b6": "D0", "b7": "D1", "b8": "D2",
    "b9": "D6", "b10": "D5", "b11": "D3", "b12": "D4", "b13": "~{INT}", "b14": "~{NMI}",
    "b15": "~{HALT}", "b16": "~{MREQ}", "b17": "~{IORQ}", "b18": "~{RD}", "b19": "~{WR}",
    "b20": "-5V", "b21": "~{WAIT}", "b22": "+12V", "b23": "12VAC", "b24": "~{M1}",
    "b25": "~{RFSH}", "b26": "A8", "b27": "A10", "b28": None,
}
USED = {f"A{i}" for i in range(16)} | {f"D{i}" for i in range(8)} | {
    "+5V", "GND", "CLK", "~{RESET}", "~{INT}", "~{MREQ}", "~{IORQ}", "~{RD}", "~{WR}", "~{M1}",
    "ROMCS", "~{NMI}", "~{WAIT}"}
J1 = {f"{r}5": NC for r in "ab"}
J1.update({p: (n if n in USED else NC) for p, n in EDGE.items()})

# The strobes, in the order they go to the Tang Nano (J5 pins 13-20) and through U4 (bits 0-7)
STROBES = ["~{IORQ}", "CLK", "~{RD}", "~{WR}", "~{MREQ}", "~{M1}", "~{INT}", "~{RESET}"]


def lvc245(b_nets, a_nets, dir_net, oe_net):
    """74LVC245: A side (pins 2-9) to the Tang Nano, B side (pins 18-11) to the Spectrum.
    DIR high = A to B."""
    c = {"1": dir_net, "19": oe_net, "10": "GND", "20": "+3V3"}
    for i in range(8):
        c[str(2 + i)] = a_nets[i]
        c[str(18 - i)] = b_nets[i]
    return c


SB = [f"SB{i}" for i in range(8)]
# Tang J5: pins 1-4 (FPGA 38, 37, 36, 39) are left to the Tang's own microSD slot.
TANG_J5 = [NC] * 4 + SB + ["L_" + s for s in STROBES] + ["~{OE_AL}", "~{OE_AH}"] + [NC] * 2
# Tang J6: 1 = FPGA 63, 2-9 = 86-79 (1.8 V bank), 10 = 77, 11 = 76, 12-17 HDMI, 18 = +5V,
# 19 = 48, 20 = 49, 21 = 31, 22 = 32, 23 = GND, 24 = +3V3
TANG_J6 = {str(n): NC for n in range(1, 25)} | {
    "1": "~{DRV_ROMCS}", "2": "~{BTN_NMI}", "3": "SPARE_85",
    "10": "~{DRV_RESET}", "11": "SPARE_76",
    "18": "TANG_5V", "19": "~{OE_D}", "20": "DIR_D", "21": "~{DRV_NMI}", "22": "~{DRV_WAIT}",
    "23": "GND", "24": "+3V3"}

CONNECTIONS = {
    "J1": J1,
    "U1": lvc245([f"A{i}" for i in range(8)], SB, "GND", "~{OE_AL}"),
    "U2": lvc245([f"A{i}" for i in range(8, 16)], SB, "GND", "~{OE_AH}"),
    "U3": lvc245([f"D{i}" for i in range(8)], SB, "DIR_D", "~{OE_D}"),
    "U4": lvc245(STROBES, ["L_" + s for s in STROBES], "GND", "GND"),
    # 74AHCT125: ~OE, A, Y per gate. A tied high (ROMCS) or low (the open-drain-like lines):
    # an enabled gate drives its line, a disabled one leaves it alone.
    "U5": {"1": "~{DRV_ROMCS}", "2": "+5V", "3": "ROMCS",
           "4": "~{DRV_NMI}", "5": "GND", "6": "~{NMI}",
           "10": "~{DRV_RESET}", "9": "GND", "8": "RESET_OUT",
           "13": "~{DRV_WAIT}", "12": "GND", "11": "~{WAIT}",
           "7": "GND", "14": "+5V"},
    "J5": {str(i + 1): n for i, n in enumerate(TANG_J5)},
    "J6": TANG_J6,
    "J7": {"1": "GND", "2": "+3V3", "3": "SPARE_76", "4": "SPARE_85"},
    "SW1": {"1": "RESET_SW", "2": "GND"},
    "SW2": {"1": "NMI_SW", "2": "GND"},
    "D1": {"A": "+5V", "K": "TANG_5V"},
    "R1": {"1": "+3V3", "2": "~{OE_AL}"},
    "R2": {"1": "+3V3", "2": "~{OE_AH}"},
    "R3": {"1": "+3V3", "2": "~{OE_D}"},
    "R4": {"1": "DIR_D", "2": "GND"},
    "R5": {"1": "+3V3", "2": "~{DRV_ROMCS}"},
    "R6": {"1": "+3V3", "2": "~{DRV_NMI}"},
    "R7": {"1": "+3V3", "2": "~{DRV_RESET}"},
    "R8": {"1": "+3V3", "2": "~{DRV_WAIT}"},
    "R9": {"1": "RESET_OUT", "2": "~{RESET}"},
    "R10": {"1": "~{RESET}", "2": "RESET_SW"},
    "R11": {"1": "~{BTN_NMI}", "2": "NMI_SW"},
    "C1": {"1": "+3V3", "2": "GND"}, "C2": {"1": "+3V3", "2": "GND"},
    "C3": {"1": "+3V3", "2": "GND"}, "C4": {"1": "+3V3", "2": "GND"},
    "C5": {"1": "TANG_5V", "2": "GND"}, "C6": {"1": "+5V", "2": "GND"},
    "H1": {}, "H2": {},
}
POWER = {"+5V": "power:+5V", "+3V3": "power:+3V3", "GND": "power:GND"}
PWR_FLAGS = [("+5V", (6, 108)), ("GND", (16, 108)), ("+3V3", (26, 108))]

NOTES = [
    ((6, 6), "zx-tang-hd main board rev 2 (generated by hardware/kicad/rev2/gen_schematic.py). "
             "FPGA side: fpga/zxhd (pins in zxhd_rev2.cst)."),
    ((6, 8), "J1: through-hole 2x28 edge socket, 2.54 mm, key at position 5 (a = Spectrum underside, "
             "b = component side). Its tails are bent onto the finger board, which carries every pin on."),
    ((40, 74), "U5 (5 V): the FPGA's outputs to the Spectrum. Each gate drives only while the FPGA holds "
               "its ~OE low (R5-R8 keep them off while it loads): ROMCS high turns the Spectrum's ROM off "
               "(the FPGA's own ROM answers instead), /NMI, /RESET (through R9) and /WAIT low."),
    ((40, 76), "SW1 resets the Spectrum. SW2 goes to the FPGA (1.8 V pin, its own pull-up): the menu, "
               "via /NMI and the FPGA's ROM."),
    ((62, 92), "U1, U2, U4: Spectrum to FPGA only (DIR low). U3 (data) turns round for IN the FPGA "
               "answers and for reads of its ROM. U1-U3 share SB0-SB7: the FPGA enables one at a time."),
    ((62, 94), "J5, J6: sockets for the Tang Nano 9K. Its J5 pins 1-4 (FPGA 36-39) are left to its own "
               "microSD slot. It runs from the Spectrum's 5 V through D1 and powers the '245s from its 3.3 V."),
    ((92, 78), "J7: spare FPGA pins. 3 = FPGA 76 (3.3 V); 4 = FPGA 85: 1.8 V ONLY."),
]
POWER_EXTRA = ["TANG_5V"]       # power nets that are labels, for the PCB's net classes

# Symbols

_libs = {}


def lib_symbol(lib_id):
    """The library symbol for lib_id, flattened if it extends another, named lib_id."""
    lib, name = lib_id.split(":")
    if True:
        if lib not in _libs:
            top = parse(open(KICAD_SYMBOLS + lib + ".kicad_sym", encoding="utf-8").read())[0]
            _libs[lib] = {unq(e[1]): e for e in find(top, "symbol")}
        syms = _libs[lib]
        s = copy.deepcopy(syms[name])
        ext = first(s, "extends")
        if ext:
            parent = copy.deepcopy(syms[unq(ext[1])])
            pname = unq(ext[1])
            body = [e for e in parent[2:] if isinstance(e, list) and e[0] == "symbol"]
            for b in body:
                b[1] = q(name + unq(b[1])[len(pname):])
            own = [e for e in s[2:] if not (isinstance(e, list) and e[0] == "extends")]
            flags = [e for e in parent[2:] if isinstance(e, list) and e[0] in
                     ("pin_numbers", "pin_names", "exclude_from_sim", "in_bom", "on_board", "power")]
            ownkeys = {e[0] for e in own if isinstance(e, list)}
            ownprops = {unq(e[1]) for e in own if isinstance(e, list) and e[0] == "property"}
            inherited = [e for e in parent[2:] if isinstance(e, list) and e[0] == "property"
                         and unq(e[1]) not in ownprops]
            s = ["symbol", s[1]] + [f for f in flags if f[0] not in ownkeys] + own + inherited + body
    s = copy.deepcopy(s)
    s[1] = q(lib_id)
    return s


def symbol_pins(sym, unit):
    """{number: (x, y, angle, type)} for one unit (0 = all units)."""
    pins = {}
    for sub in find(sym, "symbol"):
        parts = unq(sub[1]).rsplit("_", 2)
        u = int(parts[-2])
        if unit and u not in (0, unit):
            continue
        for p in find(sub, "pin"):
            at = first(p, "at")
            pins[unq(first(p, "number")[1])] = (float(at[1]), float(at[2]), int(float(at[3])), p[1])
    return pins


# ---------------------------------------------------------------------------------------------
# Schematic items

def effects(size=1.27, justify=None, hide=False):
    e = ["effects", ["font", ["size", fmt(size), fmt(size)]]]
    if justify:
        e.append(["justify"] + justify.split())
    if hide:
        e.append(["hide", "yes"])
    return e


def wire(x1, y1, x2, y2):
    return ["wire", ["pts", ["xy", fmt(x1), fmt(y1)], ["xy", fmt(x2), fmt(y2)]],
            ["stroke", ["width", "0"], ["type", "default"]], ["uuid", q(uid("w", x1, y1, x2, y2))]]


def label(net, x, y, d):
    ang, just = {(-1, 0): (180, "right bottom"), (1, 0): (0, "left bottom"),
                 (0, -1): (90, "left bottom"), (0, 1): (270, "right bottom")}[d]
    return ["label", q(net), ["at", fmt(x), fmt(y), str(ang)], effects(justify=just),
            ["uuid", q(uid("l", net, x, y))]]


def no_connect(x, y):
    return ["no_connect", ["at", fmt(x), fmt(y)], ["uuid", q(uid("nc", x, y))]]


def text(x, y, s):
    return ["text", q(s), ["exclude_from_sim", "no"], ["at", fmt(x), fmt(y), "0"],
            effects(justify="left bottom"), ["uuid", q(uid("t", s))]]


_pwr_count = [0]


def place(lib_id, sym, ref, value, footprint, x, y, unit=1, rot=0, moved=None):
    """A placed symbol instance. moved: {property: (x, y, justify) relative to the symbol, or
    None to hide it}."""
    moved = moved or {}
    props = []
    for p in find(sym, "property"):
        key = unq(p[1])
        if key.startswith("ki_"):
            continue
        val = {"Reference": ref, "Value": value, "Footprint": footprint}.get(key, unq(p[2]))
        at = first(p, "at")
        px, py = float(at[1]), float(at[2])
        ang = int(float(at[3])) if len(at) > 3 else 0
        for _ in range(rot // 90):  # rotate the text position with the symbol (counter-clockwise)
            px, py = -py, px
        hidden = first(p, "hide") is not None or key not in ("Reference", "Value")
        if lib_id.startswith("power:") and key == "Reference":
            hidden = True
        e = copy.deepcopy(first(p, "effects")) or effects()
        if key in moved:
            if moved[key] is None:
                hidden = True
            else:
                px, py, just = moved[key]
                ang = 0
                e = effects(justify=just)
        props.append(["property", q(key), q(val), ["at", fmt(x + px), fmt(y - py), str(ang)]]
                     + ([["hide", "yes"]] if hidden else []) + [e])
    pins = symbol_pins(sym, unit)
    return (["symbol", ["lib_id", q(lib_id)], ["at", fmt(x), fmt(y), str(rot)], ["unit", str(unit)],
             ["exclude_from_sim", "no"], ["in_bom", "no" if lib_id.startswith("power:") else "yes"],
             ["on_board", "yes"], ["dnp", "no"], ["uuid", q(uid("s", ref, unit))]]
            + props
            + [["pin", q(n), ["uuid", q(uid("p", ref, unit, n))]] for n in pins]
            + [["instances", ["project", q(NAME), ["path", q("/" + ROOT), ["reference", q(ref)],
                                                     ["unit", str(unit)]]]]])


def power(net, x, y, d, syms, items):
    """A power symbol at (x, y), pointing in direction d."""
    lib_id = POWER[net]
    up = {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[d]
    rot = up if net != "GND" else (up + 180) % 360
    _pwr_count[0] += 1
    ref = f"#PWR{_pwr_count[0]:03d}"
    items.append(place(lib_id, syms[lib_id], ref, net, "", x, y, 1, rot))


def place_power(ends, stubs, syms, items):
    """Power symbols on the pin wires. Pins out to the side: neighbouring pins on the same supply
    share a wire and one upright symbol; a single one gets an upright symbol if there is room,
    else one pointing outwards. Pins out of the top or bottom: one pointing outwards."""
    def blocked(x, y, v):
        yy = y + v * U
        return any(abs(a[1] - yy) < 0.01 and abs(a[3] - yy) < 0.01
                   and min(a[0], a[2]) - 0.01 <= x <= max(a[0], a[2]) + 0.01 for a in stubs)

    side = {}
    for net, x, y, d in ends:
        if d[1]:
            power(net, x, y, d, syms, items)
        else:
            side.setdefault((net, round(x, 3), d), []).append(y)
    for (net, x, d), ys in side.items():
        ys.sort()
        runs = [[ys[0]]]
        for y in ys[1:]:
            if abs(y - runs[-1][-1] - U) < 0.01:
                runs[-1].append(y)
            else:
                runs.append([y])
        v = 1 if net == "GND" else -1  # GND points down, the supplies up
        for run in runs:
            for a, b in zip(run, run[1:]):
                items.append(wire(x, a, x, b))
            end = run[-1] if v > 0 else run[0]
            if len(run) > 1 or not blocked(x, end, v):
                power(net, x, end, (0, v), syms, items)
            else:
                power(net, x, end, d, syms, items)


def main():
    syms = {}
    for part in PARTS.values():
        syms.setdefault(part[0], lib_symbol(part[0]))
    for lib_id in list(POWER.values()) + ["power:PWR_FLAG"]:
        syms.setdefault(lib_id, lib_symbol(lib_id))

    items = []
    used = {}         # net -> number of pins on it
    seen = {}         # ref -> set of pins placed
    stubs = []        # every pin's wire
    power_ends = []   # (net, x, y, direction) for the power pins
    for key, part in PARTS.items():
        lib_id, value, fp, (gx, gy) = part[:4]
        unit = part[4] if len(part) > 4 else 1
        ref = key.split(".")[0]
        X, Y = gx * U, gy * U
        sym = syms[lib_id]
        moved = None
        items.append(place(lib_id, sym, ref, value, fp, X, Y, unit, moved=moved))
        conns = CONNECTIONS[ref]
        named = {}
        for p in find(sym, "symbol"):
            for pin in find(p, "pin"):
                named[unq(first(pin, "name")[1])] = unq(first(pin, "number")[1])
        for num, (px, py, ang, kind) in symbol_pins(sym, unit).items():
            net = conns.get(num)
            if net is None:  # transistor and diode tables use pin names (B, C, E, A, K)
                for nm, n in named.items():
                    if n == num and nm in conns:
                        net = conns[nm]
            if net is None:
                raise SystemExit(f"{ref} pin {num} has no connection in the table")
            seen.setdefault(ref, set()).add(num)
            x0, y0 = X + px, Y - py
            d = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[ang]
            if net == NC:
                items.append(no_connect(x0, y0))
                continue
            x1, y1 = x0 + d[0] * U, y0 + d[1] * U
            items.append(wire(x0, y0, x1, y1))
            stubs.append((x0, y0, x1, y1))
            if net in POWER:
                power_ends.append((net, x1, y1, d))
            else:
                items.append(label(net, x1, y1, d))
            used[net] = used.get(net, 0) + 1
    for ref, conns in CONNECTIONS.items():
        missing = set(conns) - seen.get(ref, set())
        names_ok = {"B", "C", "E", "A", "K"}
        if missing - names_ok:
            raise SystemExit(f"{ref}: table pins not on the symbol: {sorted(missing - names_ok)}")
    lonely = [n for n, c in used.items() if c < 2 and n not in POWER]
    if lonely:
        raise SystemExit(f"nets with only one pin: {lonely}")

    place_power(power_ends, stubs, syms, items)

    # power flags: PWR_FLAG and the power symbol on the ends of a short wire
    for i, (net, (gx, gy)) in enumerate(PWR_FLAGS):
        x, y = gx * U, gy * U
        items.append(wire(x, y, x + 2 * U, y))
        items.append(place("power:PWR_FLAG", syms["power:PWR_FLAG"], f"#FLG{i + 1:02d}", "PWR_FLAG", "",
                           x, y))
        power(net, x + 2 * U, y, (0, -1) if net != "GND" else (0, 1), syms, items)

    for (gx, gy), s in NOTES:
        items.append(text(gx * U, gy * U, s))

    sch = ["kicad_sch", ["version", "20260306"], ["generator", q("eeschema")],
           ["generator_version", q("10.0")], ["uuid", q(ROOT)], ["paper", q("A3")],
           ["title_block", ["title", q("zx-tang-hd rev 2: Tang Nano 9K on the Spectrum bus")], ["date", q("2026-12-31")],
            ["rev", q("2.0")], ["company", q("Submeson Brain Corporation")]],
           ["lib_symbols"] + list(syms.values())] + items + [
        ["sheet_instances", ["path", q("/"), ["page", q("1")]]], ["embedded_fonts", "no"]]
    with open(os.path.join(HERE, NAME + ".kicad_sch"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(sch) + "\n")

    pro = os.path.join(HERE, NAME + ".kicad_pro")
    if not os.path.exists(pro):
        with open(pro, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"meta": {"filename": NAME + ".kicad_pro", "version": 3}}, f, indent=2)
    print(f"{len(PARTS)} symbols placed, {len(used)} nets")


if __name__ == "__main__":
    main()
