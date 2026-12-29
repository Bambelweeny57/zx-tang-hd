"""Generate the zx-tang-hd main board schematic (KiCad 10).

    python gen_schematic.py        (writes zx-tang-hd.kicad_sch and .kicad_pro next to this script)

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
NAME = "zx-tang-hd"
KICAD_SYMBOLS = "C:/Program Files/KiCad/10.0/share/kicad/symbols/"
PROJECT_LIB = "zx_tang_hd"        # footprints only (gen_pcb.py); no project symbols
U = 2.54  # grid
NS = uuid.UUID("3c1d7e52-8a7b-4f0e-9d0a-5e2b6f1c7a33")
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
FP_DIP20 = "Package_DIP:DIP-20_W7.62mm_Socket_LongPads"
FP_SOCK24 = "Connector_PinSocket_2.54mm:PinSocket_1x24_P2.54mm_Vertical"
# Fit machined round-pin socket strips (like a cut IC socket) to suit round-pin Tang headers:
# the tall square-pin sockets were loose and the Tang lost its only GND pin (rev 1, 2026-12-29).
FP_EDGE = PROJECT_LIB + ":Spectrum_Edge_2x28_THT"        # drawn by gen_pcb.py
FP_HOLE = "MountingHole:MountingHole_3.2mm_M3"
LVC245 = "SN74LVC245A"

PARTS = {
    "J1": ("Connector_Generic:Conn_02x28_Row_Letter_First", "Spectrum edge", FP_EDGE, (22, 52)),
    "U1": ("74xx:74LS245", LVC245, FP_DIP20, (70, 26)),      # A0-A7
    "U2": ("74xx:74LS245", LVC245, FP_DIP20, (104, 26)),     # A8-A15
    "U3": ("74xx:74LS245", LVC245, FP_DIP20, (70, 66)),      # D0-D7, both ways
    "U4": ("74xx:74LS245", LVC245, FP_DIP20, (104, 66)),     # strobes, CLK
    "J5": ("Connector_Generic:Conn_01x24", "Tang J5: 1x24 round-pin strip", FP_SOCK24, (146, 30)),
    "J6": ("Connector_Generic:Conn_01x24", "Tang J6: 1x24 round-pin strip", FP_SOCK24, (146, 76)),
    "D1": ("Diode:1N5817", "1N5817", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", (56, 100)),
    "R1": ("Device:R", "10k", FP_R, (72, 100)),
    "R2": ("Device:R", "10k", FP_R, (78, 100)),
    "R3": ("Device:R", "10k", FP_R, (84, 100)),
    "R4": ("Device:R", "10k", FP_R, (90, 100)),
    "C1": ("Device:C", "100n", FP_C, (98, 100)),
    "C2": ("Device:C", "100n", FP_C, (104, 100)),
    "C3": ("Device:C", "100n", FP_C, (110, 100)),
    "C4": ("Device:C", "100n", FP_C, (116, 100)),
    "C5": ("Device:C", "100n", FP_C, (122, 100)),
    "H1": ("Mechanical:MountingHole", "M3", FP_HOLE, (128, 104)),
    "H2": ("Mechanical:MountingHole", "M3", FP_HOLE, (134, 104)),
}

# ---------------------------------------------------------------------------------------------
# Connections: ref -> {pin: net}. "NC" = no-connect flag. +5V, +3V3, GND are power symbols.

NC = "NC"

# The Spectrum's edge connector, a = underside, b = component side; position 5 is the key.
# Every position goes on through the finger board; this board uses the ones named here.
EDGE = {
    "a1": "A14", "a2": "A12", "a3": "+5V", "a4": "+9V", "a6": "GND", "a7": "GND", "a8": "CLK",
    "a9": "A0", "a10": "A1", "a11": "A2", "a12": "A3", "a13": "~{IORQULA}", "a14": "GND",
    "a15": "VIDEO", "a16": "~{Y}", "a17": "V", "a18": "U", "a19": "~{BUSRQ}", "a20": "~{RESET}",
    "a21": "A7", "a22": "A6", "a23": "A5", "a24": "A4", "a25": "~{ROMCS}", "a26": "~{BUSACK}",
    "a27": "A9", "a28": "A11",
    "b1": "A15", "b2": "A13", "b3": "D7", "b4": None, "b6": "D0", "b7": "D1", "b8": "D2",
    "b9": "D6", "b10": "D5", "b11": "D3", "b12": "D4", "b13": "~{INT}", "b14": "~{NMI}",
    "b15": "~{HALT}", "b16": "~{MREQ}", "b17": "~{IORQ}", "b18": "~{RD}", "b19": "~{WR}",
    "b20": "-5V", "b21": "~{WAIT}", "b22": "+12V", "b23": "12VAC", "b24": "~{M1}",
    "b25": "~{RFSH}", "b26": "A8", "b27": "A10", "b28": None,
}
USED = {f"A{i}" for i in range(16)} | {f"D{i}" for i in range(8)} | {
    "+5V", "GND", "CLK", "~{RESET}", "~{INT}", "~{MREQ}", "~{IORQ}", "~{RD}", "~{WR}", "~{M1}"}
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
TANG_J5 = SB + ["~{OE_AL}", "~{OE_AH}", "~{OE_D}", "DIR_D"] + ["L_" + s for s in STROBES] + [NC] * 4
TANG_J6 = {str(n): NC for n in range(1, 25)} | {"18": "TANG_5V", "23": "GND", "24": "+3V3"}

CONNECTIONS = {
    "J1": J1,
    "U1": lvc245([f"A{i}" for i in range(8)], SB, "GND", "~{OE_AL}"),
    "U2": lvc245([f"A{i}" for i in range(8, 16)], SB, "GND", "~{OE_AH}"),
    "U3": lvc245([f"D{i}" for i in range(8)], SB, "DIR_D", "~{OE_D}"),
    "U4": lvc245(STROBES, ["L_" + s for s in STROBES], "GND", "GND"),
    "J5": {str(i + 1): n for i, n in enumerate(TANG_J5)},
    "J6": TANG_J6,
    "D1": {"A": "+5V", "K": "TANG_5V"},
    "R1": {"1": "+3V3", "2": "~{OE_AL}"},
    "R2": {"1": "+3V3", "2": "~{OE_AH}"},
    "R3": {"1": "+3V3", "2": "~{OE_D}"},
    "R4": {"1": "DIR_D", "2": "GND"},
    "C1": {"1": "+3V3", "2": "GND"}, "C2": {"1": "+3V3", "2": "GND"},
    "C3": {"1": "+3V3", "2": "GND"}, "C4": {"1": "+3V3", "2": "GND"},
    "C5": {"1": "TANG_5V", "2": "GND"},
    "H1": {}, "H2": {},
}
POWER = {"+5V": "power:+5V", "+3V3": "power:+3V3", "GND": "power:GND"}
PWR_FLAGS = [("+5V", (6, 108)), ("GND", (14, 108)), ("+3V3", (22, 108))]

NOTES = [
    ((6, 6), "zx-tang-hd main board (generated by hardware/kicad/gen_schematic.py). "
             "FPGA side: fpga/zxhd (pins in zxhd.cst)."),
    ((6, 8), "J1: through-hole 2x28 edge socket, 2.54 mm, key at position 5 (a = Spectrum underside, "
             "b = component side). Its tails are bent onto the finger board, which carries every pin on."),
    ((44, 92), "U1, U2, U4: Spectrum to FPGA only (DIR low). U3 (data) turns round only for IN from "
               "0xFF3B. U1-U3 share SB0-SB7: the FPGA enables one at a time."),
    ((44, 94), "J5, J6: sockets for the Tang Nano 9K (its own J5, J6 headers). It runs from the Spectrum's 5 V "
               "through D1 and powers the '245s from its own 3.3 V."),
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
           ["title_block", ["title", q("zx-tang-hd: Tang Nano 9K on the Spectrum bus")], ["date", q("2026-12-20")],
            ["rev", q("0.1")], ["company", q("Submeson Brain Corporation")]],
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
