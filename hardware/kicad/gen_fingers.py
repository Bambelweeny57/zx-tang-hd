"""Make the pass-through finger board (zx-tang-hd-fingers.kicad_pcb): the Spectrum's edge again,
behind the main board, for whatever else plugs into the Spectrum.

    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_fingers.py

The board lies level, between the two rows of the edge socket's tails where they come out of
the back of the main board: the b row (the Spectrum's component side) is bent down onto the pads
along the front edge of the top side, the a row up onto those underneath. A straight track runs
from each pad to its finger at the back. Seen from behind, position 1 is on the right, as on the
Spectrum; the slot is at position 5. Every position goes through, including the supplies.

It is deep enough for the fingers to stick out past a case round the main board's parts (the
Tang Nano on its sockets stands about 18 mm off the board).

Coordinates: looking down on the top side, the main board along the top edge (y = 0), the
fingers along the bottom. Writes the board, runs DRC and renders both sides.
"""
import json
import os
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_schematic import EDGE  # noqa: E402  the Spectrum's pin names

NAME = "zx-tang-hd-fingers"
LIB = "zx_tang_hd"
KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
LOCAL_LIB = os.path.join(HERE, LIB + ".pretty")

PITCH = 2.54
W = 71.0             # just under 28 positions, so it fits any 2x28 edge socket
DEPTH = 32.0         # front edge (at the main board) to the fingers' end
FINGER = (1.5, 8.0)  # width, length; they stop 0.5 mm short of the end
TAIL_PAD = (1.5, 5.0)
SLOT = (1.8, 9.0)    # the key slot at position 5: width, depth from the end
TRACK = 1.2
CX = W / 2


def mm(v):
    return pcbnew.FromMM(v)


def edge_x(i):
    """x of position i (1-28), seen from behind: 1 on the right."""
    return CX - (i - 14.5) * PITCH


def net_name(row, i):
    """The pin's net. The three 0V pins get one each: they are joined on the main board and in
    the Spectrum, not here (the a row has no room to cross)."""
    n = EDGE.get(f"{row}{i}")
    if n == "GND":
        return f"GND_{row}{i}"
    return n if n else f"NC_{row}{i}"


def pads_footprint(board, name, y1, y2, descr):
    """A row of SMD pads on each side, a1-a28 underneath and b1-b28 on top (none at 5)."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID(LIB, name))
    fp.SetLibDescription(descr)
    for row, cu, mask in (("b", pcbnew.F_Cu, pcbnew.F_Mask), ("a", pcbnew.B_Cu, pcbnew.B_Mask)):
        for i in range(1, 29):
            if i == 5:
                continue
            pad = pcbnew.PAD(fp)
            pad.SetNumber(f"{row}{i}")
            pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            pad.SetShape(pcbnew.PAD_SHAPE_RECT)
            pad.SetSize(pcbnew.VECTOR2I(mm(FINGER[0] if "Finger" in name else TAIL_PAD[0]), mm(y2 - y1)))
            ls = pcbnew.LSET()
            ls.AddLayer(cu)
            ls.AddLayer(mask)
            pad.SetLayerSet(ls)
            pad.SetPosition(pcbnew.VECTOR2I(mm(edge_x(i) - CX), mm((y1 + y2) / 2)))
            fp.Add(pad)
    fp.SetAttributes(pcbnew.FP_SMD | pcbnew.FP_EXCLUDE_FROM_BOM)
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    return fp


def text(board, s, x, y, size, layer, angle=0, mirror=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetLayer(layer)
    t.SetTextAngleDegrees(angle)
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(size * 0.15))
    t.SetMirrored(mirror)
    board.Add(t)


def main():
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)

    nets = {}
    for row in "ab":
        for i in range(1, 29):
            if i == 5:
                continue
            n = net_name(row, i)
            if n not in nets:
                nets[n] = pcbnew.NETINFO_ITEM(board, n)
                board.Add(nets[n])

    f1, f2 = DEPTH - 0.5 - FINGER[1], DEPTH - 0.5
    t1, t2 = 0.5, 0.5 + TAIL_PAD[1]
    parts = [("J1", "Spectrum_Tail_Pads_2x28", t1, t2,
              "Pads for the edge socket's tails, bent onto them: b row on top, a row underneath"),
             ("P1", "Spectrum_Fingers_2x28", f1, f2,
              "ZX Spectrum expansion edge, 2x28 2.54 mm fingers (slot at 5 cut in the board)")]
    lib = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)
    os.makedirs(LOCAL_LIB, exist_ok=True)
    for ref, name, y1, y2, descr in parts:
        lib.FootprintSave(LOCAL_LIB, pads_footprint(pcbnew.BOARD(), name, y1, y2, descr))
        fp = pads_footprint(board, name, y1, y2, descr)
        fp.SetReference(ref)
        fp.SetPosition(pcbnew.VECTOR2I(mm(CX), 0))
        board.Add(fp)
        for pad in fp.Pads():
            num = pad.GetNumber()
            pad.SetNet(nets[net_name(num[0], int(num[1:]))])

    # straight tracks, pad to finger, on the pad's own side
    for row, cu in (("b", pcbnew.F_Cu), ("a", pcbnew.B_Cu)):
        for i in range(1, 29):
            if i == 5:
                continue
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(mm(edge_x(i)), mm((t1 + t2) / 2)))
            t.SetEnd(pcbnew.VECTOR2I(mm(edge_x(i)), mm((f1 + f2) / 2)))
            t.SetWidth(mm(TRACK))
            t.SetLayer(cu)
            t.SetNet(nets[net_name(row, i)])
            board.Add(t)

    # outline, with the key slot at position 5
    sx = edge_x(5)
    pts = [(0, 0), (W, 0), (W, DEPTH), (sx + SLOT[0] / 2, DEPTH), (sx + SLOT[0] / 2, DEPTH - SLOT[1]),
           (sx - SLOT[0] / 2, DEPTH - SLOT[1]), (sx - SLOT[0] / 2, DEPTH), (0, DEPTH)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(pcbnew.VECTOR2I(mm(ax), mm(ay)))
        seg.SetEnd(pcbnew.VECTOR2I(mm(bx), mm(by)))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(mm(0.1))
        board.Add(seg)

    # signal names along the tracks (top: b row, underneath: a row), and what goes where
    for row, layer, mirror in (("b", pcbnew.F_SilkS, False), ("a", pcbnew.B_SilkS, True)):
        for i in range(1, 29):
            if i == 5:
                continue
            n = EDGE.get(f"{row}{i}") or "NC"
            n = n.replace("~{", "/").replace("}", "")
            text(board, n, edge_x(i), 12.0, 0.9, layer, angle=90, mirror=mirror)
    text(board, "MAIN BOARD", CX, 7.0, 1.0, pcbnew.F_SilkS)
    text(board, "ZX-TANG-HD PASS-THROUGH (b: component side, 1 on the right)", CX, 19.0, 1.0,
         pcbnew.F_SilkS)
    text(board, "MAIN BOARD", CX, 7.0, 1.0, pcbnew.B_SilkS, mirror=True)
    text(board, "a: Spectrum underside", CX, 19.0, 1.0, pcbnew.B_SilkS, mirror=True)

    path = os.path.join(HERE, NAME + ".kicad_pcb")
    pcbnew.SaveBoard(path, board)
    # the outer fingers and pads come within 0.46 mm of the sides: allow 0.4 mm copper to edge
    pro = os.path.join(HERE, NAME + ".kicad_pro")
    p = json.load(open(pro, encoding="utf-8"))
    p["board"]["design_settings"]["rules"]["min_copper_edge_clearance"] = 0.4
    json.dump(p, open(pro, "w", encoding="utf-8", newline="\n"), indent=2)
    print(f"{len(nets)} nets -> {path}")

    drc = os.path.join(HERE, NAME + "-drc.txt")
    subprocess.run([KICAD_CLI, "pcb", "drc", "-o", drc, path], capture_output=True)
    counts = {}
    for line in open(drc, encoding="utf-8"):
        if line.startswith("["):
            k = line[1:line.index("]")]
            counts[k] = counts.get(k, 0) + 1
    print("DRC:", counts or "clean")
    for side in ("top", "bottom"):
        png = os.path.join(HERE, f"{NAME}-{side}.png")
        subprocess.run([KICAD_CLI, "pcb", "render", "--side", side, "--width", "1600", "--height", "900",
                        "--quality", "basic", "-o", png, path], check=True, capture_output=True)
        print("picture:", png)


if __name__ == "__main__":
    main()
