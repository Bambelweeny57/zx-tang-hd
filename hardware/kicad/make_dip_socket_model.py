"""3D model of a leaf-type (stamped, dual-wipe) DIP-20 socket, 7.62 mm rows, for rev 1's '245s.

    "C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe" make_dip_socket_model.py

Writes 3d/DIP-20_W7.62mm_Socket_Leaf.wrl (coloured, for KiCad's 3D view and renders) and .step.
In the footprint's model space (KiCad's DIP footprints): pin 1 at the origin, pins 1-10 at
y = -(n-1) * 2.54, pins 11-20 on x = 7.62; the body from z = 0 to SOCKET_H, the flat tails 3 mm
down through the board. A black frame (two rails, the ends with pin 1's notch, a bar across the
middle), a slot over each contact with its silver leaf inside. The chip (KiCad's own
DIP-20_W7.62mm model) goes on the footprint as a second model, lifted by SOCKET_H.
"""
import os

import FreeCAD
import Part
from FreeCAD import Vector as V

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "3d", "DIP-20_W7.62mm_Socket_Leaf")
N, P, ROW = 10, 2.54, 7.62
SOCKET_H = 3.3                    # the chip's seating plane on the socket
RAIL_W = 2.5                      # each contact rail, centred on its row
END = 1.6                         # the frame past the outer pins
SLOT = (0.9, 1.6)                 # the opening over each contact: x, y
LEAF_T = 0.25
PLASTIC = (0.08, 0.08, 0.09)
SILVER = (0.78, 0.79, 0.82)


def frame():
    y0, y1 = -(N - 1) * P - END, END
    f = Part.makeBox(ROW + RAIL_W, y1 - y0, SOCKET_H, V(-RAIL_W / 2, y0, 0))
    # the open middle, with a bar across it
    mid = -(N - 1) * P / 2
    inner = Part.makeBox(ROW - RAIL_W, y1 - y0 - 2 * 1.2, SOCKET_H + 2, V(RAIL_W / 2, y0 + 1.2, -1))
    f = f.cut(inner.cut(Part.makeBox(ROW, 1.2, SOCKET_H + 4, V(0, mid - 0.6, -2))))
    # pin 1's notch in the end
    f = f.cut(Part.makeCylinder(0.8, SOCKET_H + 2, V(ROW / 2, y1, -1)))
    # the underside between the standoffs, and a slot over each contact
    for x in (0.0, ROW):
        for n in range(N):
            y = -n * P
            f = f.cut(Part.makeBox(SLOT[0], SLOT[1], SOCKET_H, V(x - SLOT[0] / 2, y - SLOT[1] / 2, 0.8)))
    return f.removeSplitter()


def contact():
    """One leaf contact at the origin: two leaves either side of the chip's pin, the tail."""
    parts = []
    for sx in (-1, 1):
        parts.append(Part.makeBox(LEAF_T, SLOT[1] - 0.5, SOCKET_H - 1.3,
                                  V(sx * (SLOT[0] / 2 - 0.08) - (LEAF_T if sx > 0 else 0), -(SLOT[1] - 0.5) / 2, 0.8)))
    parts.append(Part.makeBox(SLOT[0] - 0.1, SLOT[1] - 0.5, 0.3, V(-(SLOT[0] - 0.1) / 2, -(SLOT[1] - 0.5) / 2, 0.8)))
    parts.append(Part.makeBox(0.5, 0.25, 3.8, V(-0.25, -0.125, -3.0)))
    c = parts[0]
    for p in parts[1:]:
        c = c.fuse(p)
    return c.removeSplitter()


def positions():
    return [(0.0, -n * P) for n in range(N)] + [(ROW, -n * P) for n in range(N)]


def write_wrl(path, f, c):
    u = 1 / 2.54

    def shape(s, rgb, spec, shin):
        v, t = s.tessellate(0.03)
        return ("Shape { appearance Appearance { material Material { diffuseColor %.3f %.3f %.3f "
                "specularColor %.3f %.3f %.3f shininess %.2f } }\n"
                " geometry IndexedFaceSet { creaseAngle 0.5 coord Coordinate { point [%s] }\n"
                " coordIndex [%s] } }"
                % (rgb + spec + (shin, ",".join("%.4f %.4f %.4f" % (q.x * u, q.y * u, q.z * u) for q in v),
                                  ",".join("%d,%d,%d,-1" % k for k in t))))
    out = ["#VRML V2.0 utf8", shape(f, PLASTIC, (0.25, 0.25, 0.25), 0.15)]
    for i, (x, y) in enumerate(positions()):
        tr = "Transform { translation %.4f %.4f 0 children [ " % (x * u, y * u)
        if i == 0:
            out.append(tr + "DEF LEAF Group { children [ " + shape(c, SILVER, (0.9, 0.9, 0.9), 0.7) + " ] } ] }")
        else:
            out.append(tr + "USE LEAF ] }")
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")


def write_step(path, f, c):
    import Import
    doc = FreeCAD.newDocument("dip")
    objs = [doc.addObject("Part::Feature", "frame")]
    objs[0].Shape = f
    base = doc.addObject("Part::Feature", "leaf")
    base.Shape = c
    base.Visibility = False
    for i, (x, y) in enumerate(positions()):
        link = doc.addObject("App::Link", "leaf%d" % (i + 1))
        link.LinkedObject = base
        # a link's placement replaces its object's
        link.Placement = FreeCAD.Placement(V(x, y, 0), FreeCAD.Rotation()).multiply(c.Placement)
        objs.append(link)
    doc.recompute()
    Import.export(objs, path)


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    f, c = frame(), contact()
    write_wrl(OUT + ".wrl", f, c)
    write_step(OUT + ".step", f, c)
    print("->", OUT + ".wrl / .step", "%d / %d KB" % (os.path.getsize(OUT + ".wrl") // 1024,
                                                       os.path.getsize(OUT + ".step") // 1024))


main()
