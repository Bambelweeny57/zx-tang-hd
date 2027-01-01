"""3D model of the 2x28 Spectrum edge socket (J1), from the ZXEightyZON's ZX81 one (FreeCAD script).

    "C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe" hardware/kicad/make_edge_model.py

The ZX81 socket's model (zxeightyzon, footprints/zx81 edge connector/ZX81 Connector.stp, 5.7 MB)
is 44 gold contacts (proper solids) in a black body that is a triangle mesh saved as STEP (5660
flat faces: most of the file). Here the body is drawn again as solids with the same profile, 28
ways long, and the contacts are copied to the Spectrum's 27 positions: the key stays where it is
(position 5 here, with 2 more contacts past it than on the ZX81, and 3 more at the long end). The
tails are made longer: the body stands SOCKET_PROUD off the solder side, and they go through the
board and out of the component side.

Writes Spectrum_Edge_2x28.wrl (coloured, for KiCad's 3D view and renders) and .step (for a STEP
export of the board, and the case) into 3d/ and rev2/3d/. In the footprint's model space (origin
at the footprint's centre, KiCad 3D: y up the board, z out of the component side): position n at
x = 34.29 - (n - 1) * 2.54, row a at y = -2.54 and b at +2.54 (as the pads), the body from
z = -(BOARD_T + SOCKET_PROUD) down to its mouth 15.24 further, towards the Spectrum.
"""
import os

import FreeCAD
import Part
from FreeCAD import Vector as V

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "D:/Github/Repos/zxeightyzon/footprints/zx81 edge connector/ZX81 Connector.stp"
OUTS = [os.path.join(HERE, "3d", "Spectrum_Edge_2x28"), os.path.join(HERE, "rev2", "3d", "Spectrum_Edge_2x28")]

P = 2.54
WAYS, KEY = 28, 5                 # Spectrum: positions 1-28, the key at 5
BOARD_T = 1.6
SOCKET_PROUD = 3.0                # the body's back (its bottom rib) off the solder side (user)
TAIL_OUT = 1.5                    # the tails out of the component side

# The ZX81 model's own frame: x along (contact k at 11.8745 + (k-1) * 2.54, the key at k = 21),
# y up from the body's bottom (0) to its mouth (15.24), z across (-9.4..0, the rows at z -7.239
# and -2.159, the slot centred at -4.70).
ZX_K1, ZX_KEY = 11.8745, 21
END = 2.0325                      # body end -> the outermost contact's centre
H, T, ZC = 15.24, 9.4, -4.70
RIB = (1.27, -5.59, -3.81)        # the rib along the bottom: height, z from, z to
SLOT = (2.38, 8.0)                # the card slot: width, depth from the mouth
LEAD = 1.04                       # the lead-in chamfer, 45 degrees, at the mouth
SLOT_END = -1.0                   # the slot runs out through both ends (cut back, as the user
                                  # does to the ZXEightyZON's socket): open-ended
KEY_W = 1.6                       # the key in the slot
TAIL_CUT = -3.0                   # the ZX81 tails (taper from -3.0 to -3.48) are cut here and lengthened


def zx_x(k):
    return ZX_K1 + (k - 1) * P


def to_kicad(s):
    """ZX81 frame -> the footprint's model space: key to position 5, z across -> y, y up -> -z."""
    s = s.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), -90)            # (x, y, z) -> (x, z, -y)
    s.translate(V((34.29 - (KEY - 1) * P) - zx_x(ZX_KEY), -ZC, -(BOARD_T + SOCKET_PROUD)))
    return s


def body():
    # positions in the ZX81 frame: k = ZX_KEY - (KEY - 1) .. ZX_KEY + (WAYS - KEY)... along +x
    # is towards position 1 (the key has 4 positions that side on the Spectrum, 2 on the ZX81)
    k_lo = ZX_KEY - (WAYS - KEY)      # the long end (position 28)
    k_hi = ZX_KEY + (KEY - 1)         # position 1
    x0, x1 = zx_x(k_lo) - END, zx_x(k_hi) + END
    b = Part.makeBox(x1 - x0, H - RIB[0], T, V(x0, RIB[0], -T))
    b = b.fuse(Part.makeBox(x1 - x0, RIB[0], RIB[2] - RIB[1], V(x0, 0, RIB[1])))
    w, depth = SLOT
    b = b.cut(Part.makeBox(x1 - x0 - 2 * SLOT_END, depth + 1, w, V(x0 + SLOT_END, H - depth, ZC - w / 2)))
    pts = [V(0, H - LEAD, ZC - w / 2), V(0, H + 0.01, ZC - w / 2 - LEAD - 0.01),
           V(0, H + 0.01, ZC + w / 2 + LEAD + 0.01), V(0, H - LEAD, ZC + w / 2), V(0, H - LEAD, ZC - w / 2)]
    lead = Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0 - 2 * SLOT_END, 0, 0))
    lead.translate(V(x0 + SLOT_END, 0, 0))
    b = b.cut(lead)
    kx = zx_x(ZX_KEY)
    b = b.fuse(Part.makeBox(KEY_W, depth, w, V(kx - KEY_W / 2, H - depth, ZC - w / 2)))
    return b.removeSplitter(), (k_lo, k_hi)


def contacts(src, k_lo, k_hi):
    """The ZX81's first pair, tails lengthened, at every position but the key."""
    pair = [so for so in src.Solids if so.BoundBox.XMax < zx_x(1) + P / 2]
    assert len(pair) == 2, len(pair)
    tail_end = -(SOCKET_PROUD + BOARD_T + TAIL_OUT)
    made = []
    for so in pair:
        keep = so.common(Part.makeBox(10, 50, 20, V(zx_x(1) - 5, TAIL_CUT, -15)))
        sec = so.slice(V(0, 1, 0), TAIL_CUT + 0.5)[0].BoundBox        # the tail's square
        tail = Part.makeBox(sec.XLength, TAIL_CUT - tail_end + 0.01, sec.ZLength,
                            V(sec.XMin, tail_end, sec.ZMin))
        made.append(keep.fuse(tail).removeSplitter())
    made = [to_kicad(so) for so in made]
    return made, [(k - 1) * P for k in range(k_lo, k_hi + 1) if k != ZX_KEY]


def write_wrl(path, body, pair, offsets):
    """VRML 2.0 in KiCad's units (0.1 inch): the body, and the contact pair once (DEF), placed at
    every position (USE)."""
    u = 1 / 2.54

    def shape(shapes, rgb, spec, shin, dx=0.0):
        pts, idx = [], []
        for s in shapes:
            v, f = s.tessellate(0.05)
            base = len(pts)
            pts += v
            idx += [(a + base, b + base, c + base) for a, b, c in f]
        return ("Shape { appearance Appearance { material Material { diffuseColor %.3f %.3f %.3f "
                "specularColor %.3f %.3f %.3f shininess %.2f } }\n"
                " geometry IndexedFaceSet { creaseAngle 0.5 coord Coordinate { point [%s] }\n"
                " coordIndex [%s] } }"
                % (rgb + spec + (shin, ",".join("%.4f %.4f %.4f" % ((p.x - dx) * u, p.y * u, p.z * u) for p in pts),
                                  ",".join("%d,%d,%d,-1" % t for t in idx))))
    out = ["#VRML V2.0 utf8", shape([body], (0.06, 0.06, 0.06), (0.25, 0.25, 0.25), 0.15)]
    gold = ((0.83, 0.63, 0.19), (0.9, 0.8, 0.5), 0.6)
    for i, dx in enumerate(offsets):
        tr = "Transform { translation %.4f 0 0 children [ " % (dx * u)
        if i == 0:
            out.append(tr + "DEF CONTACTS Group { children [ " + shape(pair, *gold) + " ] } ] }")
        else:
            out.append(tr + "USE CONTACTS ] }")
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")


def main():
    src = Part.Shape()
    src.read(SRC)
    b, (k_lo, k_hi) = body()
    pair, offsets = contacts(src, k_lo, k_hi)
    b = to_kicad(b)
    cs = [so.translated(V(dx, 0, 0)) for dx in offsets for so in pair]
    bb = b.BoundBox
    print("body x %.2f..%.2f (%.2f long) y %.2f..%.2f z %.2f..%.2f; %d contacts, x %.2f..%.2f"
          % (bb.XMin, bb.XMax, bb.XLength, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax, len(cs),
             min(c.BoundBox.XMin for c in cs), max(c.BoundBox.XMax for c in cs)))
    # the STEP: the contact pair once, linked at each position (a plain compound writes every
    # copy out in full: 11 MB)
    import Import
    doc = FreeCAD.newDocument("edge")
    objs = [doc.addObject("Part::Feature", "body")]
    objs[0].Shape = b
    for i, so in enumerate(pair):
        base = doc.addObject("Part::Feature", "contact%d" % i)
        base.Shape = so
        base.Visibility = False
        for dx in offsets:
            link = doc.addObject("App::Link", "c%d_%d" % (i, len(objs)))
            link.LinkedObject = base
            # a link's placement replaces its object's (which holds the move into KiCad's space)
            link.Placement = FreeCAD.Placement(V(dx, 0, 0), FreeCAD.Rotation()).multiply(so.Placement)
            objs.append(link)
    doc.recompute()
    for out in OUTS:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        write_wrl(out + ".wrl", b, pair, offsets)
        Import.export(objs, out + ".step")
        print("->", out + ".wrl / .step", "%d / %d KB" % (os.path.getsize(out + ".wrl") // 1024,
                                                           os.path.getsize(out + ".step") // 1024))


main()
