"""3D model of the turned-pin (machined) 1x24 socket strip the Tang Nano sits in: 3 mm tall.

    "C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe" make_socket_model.py

Writes 3d/Socket_Turned_1x24_P2.54mm_H3.0mm.wrl (coloured, for KiCad's 3D view and renders) and
.step (the same shape, for a STEP export of the board, e.g. for the case). In the footprint's
model space: pin 1 at the origin, pin n at y = -(n-1) * 2.54 (KiCad's 3D space has y up), the
body standing on the board from z = 0 to 3.0, the tails 3 mm down through it.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "3d", "Socket_Turned_1x24_P2.54mm_H3.0mm")
N, P, H = 24, 2.54, 3.0
W = 2.54                         # body width
RING, HOLE, TAIL = 0.8, 0.5, 0.25   # radii: the top ring, the hole in it, the tail


def wrl():
    """VRML 2.0 in KiCad's units (0.1 inch)."""
    u = 1 / 2.54

    def mat(rgb, shin=0.3):
        return ("appearance Appearance { material Material { diffuseColor %.3f %.3f %.3f "
                "specularColor 0.5 0.5 0.5 shininess %.2f } }" % (rgb + (shin,)))

    black, gold, dark = (0.08, 0.08, 0.08), (0.85, 0.65, 0.2), (0.02, 0.02, 0.02)
    out = ["#VRML V2.0 utf8"]
    ylen = (N - 1) * P + W
    out.append("Transform { translation 0 %.4f %.4f children Shape { %s geometry Box { size %.4f %.4f %.4f } } }"
               % (-(N - 1) * P / 2 * u, H / 2 * u, mat(black, 0.1), W * u, ylen * u, H * u))
    for n in range(N):
        y = -n * P * u
        for z, r, h, m in ((H + 0.02, RING, 0.04, gold), (H + 0.05, HOLE, 0.02, dark),
                           (-1.5, TAIL, 3.0, gold)):
            out.append("Transform { translation 0 %.4f %.4f rotation 1 0 0 1.5708 children Shape { %s "
                       "geometry Cylinder { radius %.4f height %.4f } } }" % (y, z * u, mat(m), r * u, h * u))
    open(OUT + ".wrl", "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")


def step():
    import FreeCAD
    import Part
    V = FreeCAD.Vector
    ylen = (N - 1) * P + W
    body = Part.makeBox(W, ylen, H, V(-W / 2, -(N - 1) * P - W / 2, 0))
    for n in range(N):
        body = body.cut(Part.makeCylinder(HOLE, H + 1, V(0, -n * P, 0.5)))
    parts = [body]
    for n in range(N):
        ring = Part.makeCylinder(RING, 0.04, V(0, -n * P, H)).cut(Part.makeCylinder(HOLE, 1, V(0, -n * P, H - 0.5)))
        parts += [ring, Part.makeCylinder(TAIL, 3.0, V(0, -n * P, -3.0))]
    Part.makeCompound(parts).exportStep(OUT + ".step")


if __name__ in ("__main__", "make_socket_model"):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    wrl()
    try:
        step()
    except ImportError:
        print("no FreeCAD: wrote the .wrl only")
    print("->", OUT + ".wrl / .step")
