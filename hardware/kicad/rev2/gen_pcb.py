"""Make the rev 2 main board (zx-tang-hd-rev2.kicad_pcb) from the schematic's netlist, with the
parts placed. Same size (75 x 72 mm), edge socket and mounting holes as rev 1; the Tang Nano
on 3 mm turned-pin sockets with its USB-C and microSD end flush with the left edge (HDMI inside
the right edge), SMD '245s in a row below it, U5 above the edge socket, the right-angle RESET
and NMI buttons out of the right edge, J7 right angle out of the left. The footprints carry 3D
models of the sockets and the Tang Nano (see set_models).

    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py

Run with KiCad's own Python (it has the pcbnew module). The netlist is exported from the
schematic with kicad-cli, so the pads' nets always follow the schematic.

The board stands upright behind the Spectrum. Coordinates are as seen from behind, looking at
the back of the board (F.Cu, where every part goes): x from the left edge, y down from the top
edge, which is the top of the board. The 2x28 edge socket (J1) sits on the other side (B), mouth
towards the Spectrum, along the bottom edge; its tails come through to this side and are bent
onto the finger board (gen_fingers.py). Seen from behind, position 1 (A14/A15) is on the right
and row b (the Spectrum's component side) is the upper row.

The Tang Nano 9K lies across the top on two 1x24 sockets, chip side out: its J5 row (the bus)
is the lower one, USB-C out of the left edge and HDMI out of the right edge.

The edge socket's footprint is drawn here and written to the project library zx_tang_hd.pretty.
Writes the board and a picture of it (zx-tang-hd-top.png). Overwrites the board: once routing
starts by hand in KiCad, stop running this.

    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py --signature

only lays out the side facing the Spectrum again on the existing board (name, link and the
signature: the Submeson Brain logo, copied from the ZXEightyZON into zx_tang_hd.pretty, with the
rev and designer), leaving the parts and tracks alone; it clears stitching vias from under the
signature, refills the pours, runs DRC and renders that side (zx-tang-hd-bottom.png).
"""
import os
import subprocess
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexp import parse, find, first, unq  # noqa: E402

NAME = "zx-tang-hd-rev2"
LIB = "zx_tang_hd"
KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
FP_DIR = "C:/Program Files/KiCad/10.0/share/kicad/footprints"
LOCAL_LIB = os.path.join(HERE, LIB + ".pretty")

W, H = 75.0, 72.0           # board size, mm

# The side facing the Spectrum (B), in one row between the Tang Nano's socket rows, read from
# that side as: signature lines, name and link, logo (in board coordinates, mirrored: the lines
# at the right, the logo at the left). No pads there: R1-R8, R11 and D1/C5 stop above y 18.
BACK_TEXT = (("HDMI and ULAplus for the ZX Spectrum. This side faces the Spectrum.", 43.0, 16.0, 1.0),
             ("ZX-TANG-HD", 30.0, 20.4, 2.5), ("github.com/Bambelweeny57/zx-tang-hd", 30.0, 23.8, 1.0))
SIGNATURE = ("ZX-TANG-HD rev 2.0", "Designed by Bambelweeny57", "for Submeson Brain Corporation")
SIGN_AT = (60.5, 18.2)      # the lines' top centre (1 mm text, line 0.15 mm: the board maker's minimum)
LOGO_AT = (6.5, 20.0)       # the logo's centre (10 x 10 mm)
PITCH = 2.54
EDGE_Y = H - 5.5            # J1's centre line: the Spectrum's PCB is level with it

# The edge socket, measured from the ZXEightyZON's 23-way one (same family, 2x28 here): rows
# 5.08 mm apart, 1.0 mm holes, body 2.54 * 28 + 1.52 = 72.64 mm long, 9.4 mm thick, 15.24 mm deep.
EDGE_ROWS = 5.08
EDGE_BODY = (28 * PITCH + 1.52, 9.4)

# Tang Nano 9K, from Sipeed's drawing and 3D model (Tang_Nano_9K_3672): 70.04 x 26.02 mm, rows
# 22.86 mm apart, 1.56 mm in from the long sides; pin 1 2.53 mm from the USB-C end, pin 24 9.1 mm
# from the HDMI end. USB-C sticks out 1.9 mm past its end, HDMI 3.5 mm.
TANG_ROW_J6, TANG_ROW_J5 = 3.5, 3.5 + 22.86
TANG_PIN1_X = 2.54          # rev 2: its USB-C end flush with the board's left edge
TANG_SIZE = (70.04, 26.02)
TANG_END = (2.53, 1.56)     # pin 1 to the USB end, the J6 row to the board's top side
# It sits on 3 mm turned-pin sockets, its own header plastic (2.54 mm) on top of them: its PCB
# 5.54 mm up. Its underside parts hang 2.55 mm below that (3.0 mm above this board) in the first
# 23 mm from the USB end, the microSD slot among them; elsewhere it's clear down to its PCB, so
# only low parts (axial, lying flat) go under it, at x 24-61.
SOCKET_H = 3.0
TANG_UP = SOCKET_H + 2.54

CHIP_Y = 36.5               # the SMD '245s' centre line (pins 1-10, the Tang side, on top)
CAP_Y = 39.0                # their 100n caps: pad 1 (+3V3), pad 2 (GND) 5 mm above
LOW_Y = 52.0                # the lower band: U5, R9, R10
CHIP_X = {"U2": 9.5, "U1": 26.5, "U4": 43.5, "U3": 60.5}
SW_X = W - 2.64             # the angled switches' body front flush with the right (HDMI side) edge
J7_AT = (4.09, 60.6)        # the angled header's body flush with the left (USB) edge, pin 1 lowest
R_X = [24.0, 33.75, 43.5, 53.25]          # the resistors under the Tang, lying along x
ROW_Y = [6.9, 10.2, 13.6]

# reference labels moved from where the footprint puts them: (x, y) on the board, mm
REF_AT = {"J5": (TANG_PIN1_X + 1.2, TANG_ROW_J5 - 2.2), "J6": (TANG_PIN1_X + 1.2, TANG_ROW_J6 + 2.2),
          "U5": (25.0, LOW_Y + 5.0), "C1": (35.0, CAP_Y + 2.4), "C2": (18.0, CAP_Y + 2.4),
          "C3": (63.5, 47.4), "C4": (52.0, CAP_Y + 2.4), "C6": (32.5, LOW_Y + 4.5),
          "R10": (46.6, LOW_Y + 0.8), "J7": (8.0, 51.1)}
REF_AT |= {u: (x, CHIP_Y + 7.6) for u, x in CHIP_X.items()}
REF_AT["U3"] = (55.6, CHIP_Y + 7.6)
RES = {"R1": (0, 0), "R2": (1, 0), "R3": (2, 0), "R4": (3, 0),
       "R5": (0, 1), "R6": (1, 1), "R7": (2, 1), "R8": (3, 1), "R11": (0, 2)}
REF_AT |= {r: (R_X[i] + 3.81, ROW_Y[j]) for r, (i, j) in RES.items()}
REF_AT |= {"C5": (37.75, ROW_Y[2]), "D1": (49.08, ROW_Y[2])}

# ref -> (x, y, rotation in degrees) of the footprint's origin (pin 1 for THT parts and
# headers, the centre for the SOICs)
PLACE = {
    "J1": (W / 2, EDGE_Y, 0),
    # Tang Nano sockets: rotated so pin 1 is on the left and the pins run to the right
    "J6": (TANG_PIN1_X, TANG_ROW_J6, 90),
    "J5": (TANG_PIN1_X, TANG_ROW_J5, 90),
    # their 100n caps, upright beside each chip's VCC pin (bottom right); U3's below it
    "C2": (18.0, CAP_Y, 90), "C1": (35.0, CAP_Y, 90), "C4": (52.0, CAP_Y, 90), "C3": (61.0, 45.2, 0),
    # under the Tang Nano: lying flat
    "C5": (34.0, ROW_Y[2], 0), "D1": (44.0, ROW_Y[2], 0),
    "H1": (4.5, 46.0, 0), "H2": (W - 4.5, 46.0, 0),
    # the lower band: U5 and the /RESET resistors
    "U5": (25.0, LOW_Y, 270), "C6": (32.5, LOW_Y + 2.5, 90),
    "R9": (36.0, LOW_Y - 4.0, 270), "R10": (50.0, LOW_Y - 3.0, 270),
    # right angle, out of the HDMI-side edge: RESET above H2, NMI below it
    "SW1": (SW_X, 30.5, 270), "SW2": (SW_X, 52.1, 270),
    # right angle, out of the USB-side edge, below H1 and clear of J1's body on the other side
    "J7": (J7_AT[0], J7_AT[1], 180),
}
# the '245s across, pins 1-10 (A side, to the Tang) on top, 11-20 (B, the Spectrum) below
PLACE |= {u: (x, CHIP_Y, 270) for u, x in CHIP_X.items()}
PLACE |= {r: (R_X[i], ROW_Y[j], 0) for r, (i, j) in RES.items()}

# silkscreen notes on this side: (text, x, y, size, angle)
NOTES = [("SW1 RESET", 71.0, 39.4, 0.8, 0), ("SW2 NMI", 71.0, 60.3, 0.8, 0)]
NOTES += [(t, 7.0 + 0.3 * len(t), J7_AT[1] - 2.54 * i, 0.8, 0)
          for i, t in enumerate(("GND", "3V3", "P76", "P85 1V8"))]


def mm(v):
    return pcbnew.FromMM(v)


# 3D: the turned-pin sockets (make_socket_model.py) on J5 and J6, and Sipeed's model of the Tang
# Nano (get_tang_model.py) on J5. In J5's model space pin n is at (0, -(n-1) * 2.54) and the J6
# row at x = +22.86 (the footprint is turned 90 degrees on the board). Sipeed's model has the pins
# along x (pin 1 at -62.48, the J5 row at y = -1.77, J6 at 21.09), the PCB's top at z = 0 and the
# header plastic's bottom at z = -4.13: so turn it -90 degrees about z and lift its plastic onto
# the sockets.
SOCKET_MODEL = "${KIPRJMOD}/3d/Socket_Turned_1x24_P2.54mm_H3.0mm.wrl"
HEADER_MODEL = "${KIPRJMOD}/3d/Header_Turned_1x24_P2.54mm_Tang.wrl"   # make_socket_model.py
TANG_MODEL = "${KIPRJMOD}/3d/Tang_Nano_9K_3672.step"
TANG_MODEL_AT = ((1.77, -62.48, SOCKET_H + 4.13), (0, 0, 90))   # KiCad turns the model the other way: +90 here


def set_models(fp, with_tang):
    ms = fp.Models()
    ms.clear()
    for path in (SOCKET_MODEL, HEADER_MODEL):          # the socket, the Tang's round-pin strip in it
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = path
        ms.push_back(m)
    if with_tang:
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = TANG_MODEL
        (ox, oy, oz), (rx, ry, rz) = TANG_MODEL_AT
        m.m_Offset = pcbnew.VECTOR3D(ox, oy, oz)
        m.m_Rotation = pcbnew.VECTOR3D(rx, ry, rz)
        ms.push_back(m)


def netlist():
    """-> components {ref: (footprint, value, symbol uuid, {field: text})}, nets {name: [(ref, pin)]}"""
    out = os.path.join(tempfile.gettempdir(), NAME + "-pcb.net")
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out,
                    os.path.join(HERE, NAME + ".kicad_sch")], check=True, capture_output=True)
    root = parse(open(out, encoding="utf-8").read())[0]
    comps = {}
    for c in find(first(root, "components"), "comp"):
        ref = unq(first(c, "ref")[1])
        fp = first(c, "footprint")
        fields = {}
        for f in find(first(c, "fields") or [], "field"):
            fields[unq(first(f, "name")[1])] = unq(f[2]) if len(f) > 2 else ""
        comps[ref] = (unq(fp[1]) if fp else "", unq(first(c, "value")[1]),
                      unq(first(c, "tstamps")[1]), fields)
    nets = {}
    for n in find(first(root, "nets"), "net"):
        name = unq(first(n, "name")[1])        # label nets keep the schematic's "/" prefix
        nets[name] = [(unq(first(nd, "ref")[1]), unq(first(nd, "pin")[1])) for nd in find(n, "node")]
    return comps, nets


def line(fp, layer, x1, y1, x2, y2, w=0.12):
    s = pcbnew.PCB_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    s.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    s.SetLayer(layer)
    s.SetWidth(mm(w))
    fp.Add(s)


def rect(fp, layer, x1, y1, x2, y2, w=0.12):
    r = pcbnew.PCB_SHAPE(fp)
    r.SetShape(pcbnew.SHAPE_T_RECT)
    r.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    r.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    r.SetLayer(layer)
    r.SetWidth(mm(w))
    fp.Add(r)


def text(parent, s, x, y, size=0.8, layer=pcbnew.F_SilkS, angle=0, mirror=False):
    t = pcbnew.PCB_TEXT(parent)
    t.SetText(s)
    t.SetLayer(layer)
    t.SetTextAngleDegrees(angle)
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(size * 0.15))
    t.SetMirrored(mirror)
    t.SetKeepUpright(True)
    parent.Add(t)
    return t


def edge_x(i):
    """x of edge position i (1-28) from the socket's centre, seen from behind: 1 on the right."""
    return -(i - 14.5) * PITCH


def edge_footprint(board):
    """Through-hole 2x28 edge socket, key at position 5 (no pins there). Body on the back (B)."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID(LIB, "Spectrum_Edge_2x28_THT"))
    fp.SetLibDescription("ZX Spectrum expansion socket, 2x28 2.54 mm through-hole, key at 5, "
                         "body on the back of the board")
    for row, y in (("b", -EDGE_ROWS / 2), ("a", EDGE_ROWS / 2)):
        for i in range(1, 29):
            if i == 5:
                continue
            pad = pcbnew.PAD(fp)
            pad.SetNumber(f"{row}{i}")
            pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
            pad.SetShape(pcbnew.PAD_SHAPE_RECT if i == 1 else pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(pcbnew.VECTOR2I(mm(1.7), mm(1.7)))
            pad.SetDrillSize(pcbnew.VECTOR2I(mm(1.0), mm(1.0)))
            pad.SetLayerSet(pad.PTHMask())
            pad.SetPosition(pcbnew.VECTOR2I(mm(edge_x(i)), mm(y)))
            fp.Add(pad)
    bw, bh = EDGE_BODY
    rect(fp, pcbnew.B_Fab, -bw / 2, -bh / 2, bw / 2, bh / 2, w=0.1)
    rect(fp, pcbnew.B_SilkS, -bw / 2 - 0.1, -bh / 2 - 0.1, bw / 2 + 0.1, bh / 2 + 0.1)
    rect(fp, pcbnew.B_CrtYd, -bw / 2 - 0.3, -bh / 2 - 0.3, bw / 2 + 0.3, bh / 2 + 0.3, w=0.05)
    # the key: a bar across position 5 on the body's side, KEY on the tails' side
    line(fp, pcbnew.B_SilkS, edge_x(5), -1.6, edge_x(5), 1.6, w=0.3)
    # row letters and the end numbers, on this side (the tails' side)
    text(fp, "b", edge_x(1) + 1.9, -EDGE_ROWS / 2, size=1.0)
    text(fp, "a", edge_x(1) + 1.9, EDGE_ROWS / 2, size=1.0)
    text(fp, "1", edge_x(1), 0, size=0.8)
    text(fp, "28", edge_x(28), 0, size=0.8)
    text(fp, "KEY", edge_x(5), 0, size=0.8, angle=90)
    fp.Reference().SetVisible(False)
    fp.Value().SetLayer(pcbnew.B_Fab)
    fp.Value().SetMirrored(True)
    return fp


def write_library():
    io = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)
    os.makedirs(LOCAL_LIB, exist_ok=True)   # (FootprintLibCreate is broken in the KiCad 10 binding)
    io.FootprintSave(LOCAL_LIB, edge_footprint(pcbnew.BOARD()))


def outline(board, x1, y1, x2, y2):
    pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(pcbnew.VECTOR2I(mm(ax), mm(ay)))
        seg.SetEnd(pcbnew.VECTOR2I(mm(bx), mm(by)))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(mm(0.1))
        board.Add(seg)


def back_side(board):
    """The front (towards the Spectrum), behind the Tang Nano where there are few tracks: name,
    link and signature. Items already there are moved, not replaced (removing items makes the
    KiCad 10 Python binding lose track of types)."""
    have = {d.GetText(): d for d in board.GetDrawings() if isinstance(d, pcbnew.PCB_TEXT)}
    sig = "\n".join(SIGNATURE)
    for s, x, y, size in BACK_TEXT + ((sig, SIGN_AT[0], SIGN_AT[1], 1.0),):
        t = have.get(s) or text(board, s, x, y, size=size, layer=pcbnew.B_SilkS, mirror=True)
        t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        if s == sig:
            t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_TOP)
    fp = next((f for f in board.GetFootprints() if f.GetFPID().GetLibItemName() == "SBCLogo"), None)
    if fp is None:
        fp = pcbnew.FootprintLoad(LOCAL_LIB, "SBCLogo")
        fp.SetFPID(pcbnew.LIB_ID(LIB, "SBCLogo"))
        fp.SetReference("G1")
        board.Add(fp)
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetPosition(pcbnew.VECTOR2I(mm(LOGO_AT[0]), mm(LOGO_AT[1])))


def signature_boxes(board, margin=0.6):
    """Where the signature is (logo and lines, with a margin), as (x1, y1, x2, y2) in mm: kept
    clear of stitching vias, which would show through the silkscreen as bumps."""
    boxes = []
    items = [fp for fp in board.GetFootprints() if fp.GetFPID().GetLibItemName() == "SBCLogo"]
    items += [d for d in board.GetDrawings() if isinstance(d, pcbnew.PCB_TEXT) and "Submeson" in d.GetText()]
    for it in items:
        bb = it.GetBoundingBox(False) if isinstance(it, pcbnew.FOOTPRINT) else it.GetBoundingBox()
        boxes.append((bb.GetLeft() / 1e6 - margin, bb.GetTop() / 1e6 - margin,
                      bb.GetRight() / 1e6 + margin, bb.GetBottom() / 1e6 + margin))
    return boxes


def in_boxes(boxes, x, y):
    return any(x1 <= x <= x2 and y1 <= y <= y2 for x1, y1, x2, y2 in boxes)


def clear_stitching(board):
    """Removes the GND stitching vias (no track ends on them) under the signature."""
    boxes = signature_boxes(board)
    ends = {(p.x, p.y) for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" for p in (t.GetStart(), t.GetEnd())}
    gone = [v for v in board.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetname() == "GND"
            and (v.GetPosition().x, v.GetPosition().y) not in ends
            and in_boxes(boxes, v.GetPosition().x / 1e6, v.GetPosition().y / 1e6)]
    for v in gone:
        board.Remove(v)
    return len(gone)


def signature_only():
    path = os.path.join(HERE, NAME + ".kicad_pcb")
    board = pcbnew.LoadBoard(path)
    back_side(board)
    for x1, y1, x2, y2 in signature_boxes(board):
        print(f"signature x {x1:.1f}..{x2:.1f}, y {y1:.1f}..{y2:.1f} (with margin)")
    print("stitching vias removed from under it:", clear_stitching(board))
    board.Save(path)
    # refill the GND pours where the vias were, and check: by kicad-cli (after Remove() the
    # binding crashes on board.Zones())
    drc = os.path.join(HERE, NAME + "-drc.txt")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--refill-zones", "--save-board", "--schematic-parity",
                    "-o", drc, path], check=True, capture_output=True)
    png = os.path.join(HERE, NAME + "-bottom.png")
    subprocess.run([KICAD_CLI, "pcb", "render", "--side", "bottom", "--width", "1400", "--height", "1400",
                    "--quality", "basic", "-o", png, path], check=True, capture_output=True)
    print("DRC:", drc, "\npicture:", png)


def main():
    write_library()
    comps, nets = netlist()
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    netinfo = {}
    for name in sorted(nets):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pad_net = {(r, p): n for n, nodes in nets.items() for r, p in nodes}

    for ref, (fpname, value, uuid, fields) in sorted(comps.items()):
        lib, name = fpname.split(":")
        path = LOCAL_LIB if lib == LIB else os.path.join(FP_DIR, lib + ".pretty")
        fp = pcbnew.FootprintLoad(path, name)
        if fp is None:
            raise SystemExit(f"{ref}: footprint {fpname} not found")
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetPath(pcbnew.KIID_PATH("/" + uuid))     # links the part to its schematic symbol
        for fname, ftext in fields.items():
            if fname == "Description":
                fp.SetLibDescription(ftext)
                fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(ftext)
            elif fname == "Datasheet":
                fp.GetField(pcbnew.FIELD_T_DATASHEET).SetText(ftext)
            elif fname not in ("Reference", "Value", "Footprint"):
                fp.SetField(fname, ftext)
                fp.GetField(fname).SetVisible(False)
        if ref in ("J5", "J6"):
            set_models(fp, ref == "J5")
        x, y, rot = PLACE[ref]
        fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        fp.SetOrientationDegrees(rot)
        fp.SetReference(ref)
        if ref in REF_AT:
            fp.Reference().SetTextAngleDegrees(0)
            fp.Reference().SetPosition(pcbnew.VECTOR2I(mm(REF_AT[ref][0]), mm(REF_AT[ref][1])))
        if ref.startswith("H") or ref.startswith("SW"):
            fp.Reference().SetVisible(False)
        fp.SetValue(value)
        board.Add(fp)
        for pad in fp.Pads():
            n = pad_net.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(netinfo[n])

    # the Tang Nano sockets must run left to right from pin 1
    for ref in ("J5", "J6"):
        fp = board.FindFootprintByReference(ref)
        p1 = fp.FindPadByNumber("1").GetPosition()
        p24 = fp.FindPadByNumber("24").GetPosition()
        if not (p24.x > p1.x and p24.y == p1.y):
            raise SystemExit(f"{ref} runs the wrong way: pin 1 {p1}, pin 24 {p24}")

    # the '245s: A side (pin 2) above the B side (pin 18)
    for ref in ("U1", "U2", "U3", "U4"):
        fp = board.FindFootprintByReference(ref)
        if not fp.FindPadByNumber("2").GetPosition().y < fp.FindPadByNumber("18").GetPosition().y:
            raise SystemExit(f"{ref} is upside down")

    outline(board, 0, 0, W, H)

    # the Tang Nano's outline and which way round it goes
    tx1, ty1 = TANG_PIN1_X - TANG_END[0], TANG_ROW_J6 - TANG_END[1]
    tx2, ty2 = tx1 + TANG_SIZE[0], ty1 + TANG_SIZE[1]
    r = pcbnew.PCB_SHAPE(board)
    r.SetShape(pcbnew.SHAPE_T_RECT)
    r.SetStart(pcbnew.VECTOR2I(mm(max(tx1, 0.3)), mm(ty1 - 0.6)))     # silk clear of the edge
    r.SetEnd(pcbnew.VECTOR2I(mm(tx2), mm(ty2 + 0.6)))
    r.SetLayer(pcbnew.F_SilkS)
    r.SetWidth(mm(0.15))
    board.Add(r)
    mid = (ty1 + ty2) / 2
    text(board, "USB-C", tx1 + 2.2, mid, size=1.2, angle=90)
    text(board, "HDMI", tx2 - 2.0, mid, size=1.2, angle=90)
    text(board, "TANG NANO 9K, CHIP SIDE OUT", tx1 + TANG_SIZE[0] / 2, 21.5, size=1.0)
    for s_, x_, y_, size_, ang_ in NOTES:
        text(board, s_, x_, y_, size=size_, angle=ang_)

    back_side(board)

    have = {(fp.GetReference(), p.GetNumber()) for fp in board.GetFootprints() for p in fp.Pads()}
    missing = [rp for rp, n in pad_net.items() if rp not in have and not n.startswith("unconnected-")]
    if missing:
        raise SystemExit(f"pins with no pad: {missing}")

    path = os.path.join(HERE, NAME + ".kicad_pcb")
    board.Save(path)
    print(f"{len(comps)} parts, {len(nets)} nets -> {path}")
    png = os.path.join(HERE, NAME + "-top.png")
    subprocess.run([KICAD_CLI, "pcb", "render", "--side", "top", "--width", "1400", "--height", "1400",
                    "--quality", "basic", "-o", png, path], check=True, capture_output=True)
    print("picture:", png)


if __name__ == "__main__":
    signature_only() if "--signature" in sys.argv else main()
