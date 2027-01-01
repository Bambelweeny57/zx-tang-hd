"""3D model of the turned-pin (machined) 1x24 socket strip the Tang Nano sits in: 3 mm tall.

    "C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe" make_socket_model.py

Writes 3d/Socket_Turned_1x24_P2.54mm_H3.0mm.wrl (coloured, for KiCad's 3D view and renders) and
.step (the same shape, for a STEP export of the board, e.g. for the case). In the footprint's
model space: pin 1 at the origin, pin n at y = -(n-1) * 2.54 (KiCad's 3D space has y up), the
body standing on the board from z = 0 to 3.0, the tails 3 mm down through it.
Black like the Tang's own header strips (get_tang_model.py's PLASTIC), with the same V grooves
between the pins (across the top and down both sides), and silver (tinned) turned pins.
Also 3d/Header_Turned_1x24_P2.54mm_Tang: the Tang's own male strips (its pins are round turned
pins, not the square ones in Sipeed's model, which get_tang_model.py takes out): the same black
grooved plastic (2.54 tall) standing on the socket, under the Tang's PCB (5.54..7.14), each pin
down into the socket's hole and up through the Tang, 1 mm proud. Both go on J5 and J6.
Rev 1's board uses these files too (${KIPRJMOD}/rev2/3d/).
"""
import os

import FreeCAD
import Part
from FreeCAD import Vector as V

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "3d", "Socket_Turned_1x24_P2.54mm_H3.0mm")
OUT_HDR = os.path.join(HERE, "3d", "Header_Turned_1x24_P2.54mm_Tang")
HDR_H, TANG_T = 2.54, 1.6         # the Tang's header plastic, its PCB
N, P, H = 24, 2.54, 3.0
W = 2.54                          # body width
GROOVE = (0.45, 0.25)             # the V grooves between pins: width at the surface, depth
RING, HOLE, TAIL = 0.8, 0.5, 0.25  # radii: the sleeve's collar, the hole in it, the tail
COLLAR = 0.0                      # the collar flush with the body (the Tang's header plastic sits on it)
SLEEVE = 0.62                     # the sleeve's radius inside the body (seen in the hole's wall)
PLASTIC = (0.09, 0.09, 0.10)
SILVER = (0.78, 0.79, 0.82)


def body(z0=0.0, h=H, sleeve=True):
    """The strip's plastic from z0 to z0 + h, grooved between pins (the top and both sides)."""
    ylen = (N - 1) * P + W
    b = Part.makeBox(W, ylen, h, V(-W / 2, -(N - 1) * P - W / 2, z0))
    H_ = z0 + h
    gw, gd = GROOVE
    for n in range(N - 1):
        y = -(n + 0.5) * P
        # across the top: a prism along x
        tri = Part.Face(Part.makePolygon([V(-W, y - gw / 2, H_ + 0.01), V(-W, y + gw / 2, H_ + 0.01),
                                          V(-W, y, H_ - gd), V(-W, y - gw / 2, H_ + 0.01)]))
        b = b.cut(tri.extrude(V(2 * W, 0, 0)))
        # down each side: prisms along z
        for sx in (-1, 1):
            x = sx * W / 2
            tri = Part.Face(Part.makePolygon([V(x + sx * 0.01, y - gw / 2, z0 - 1), V(x + sx * 0.01, y + gw / 2, z0 - 1),
                                              V(x - sx * gd, y, z0 - 1), V(x + sx * 0.01, y - gw / 2, z0 - 1)]))
            b = b.cut(tri.extrude(V(0, 0, h + 2)))
    if sleeve:
        for n in range(N):
            b = b.cut(Part.makeCylinder(SLEEVE, H + 1, V(0, -n * P, 0.3)))
    return b.removeSplitter()


def male_pin():
    """One of the Tang's turned pins: a 0.5 mm tip down into the socket (to 1 mm off our board),
    a 1.0 mm shank through its plastic and PCB, 1 mm proud of the PCB with a rounded end."""
    top = H + HDR_H + TANG_T
    p = Part.makeCylinder(0.25, H - 1.0 + 0.1, V(0, 0, 1.0))
    p = p.fuse(Part.makeCone(0.25, 0.5, 0.2, V(0, 0, H - 0.1)))
    p = p.fuse(Part.makeCylinder(0.5, top + 0.8 - (H + 0.1), V(0, 0, H + 0.1)))
    p = p.fuse(Part.makeSphere(0.5, V(0, 0, top + 0.8)).common(Part.makeCylinder(0.5, 1, V(0, 0, top + 0.8))))
    return p.removeSplitter()


def pin():
    """One turned pin at the origin: collar, sleeve (with its hole) in the body, the tail."""
    collar = Part.makeCylinder(RING, COLLAR + 0.05, V(0, 0, H - 0.05))
    sleeve = Part.makeCylinder(SLEEVE, H - 0.3, V(0, 0, 0.3))
    p = collar.fuse(sleeve).cut(Part.makeCylinder(HOLE, H, V(0, 0, 0.8)))
    p = p.fuse(Part.makeCylinder(TAIL, 3.3, V(0, 0, -3.0)))
    return p.removeSplitter()


def write_wrl(path, b, p):
    """VRML 2.0 in KiCad's units (0.1 inch): the body, the pin once (DEF), placed 24 times (USE)."""
    u = 1 / 2.54

    def shape(s, rgb, spec, shin):
        v, f = s.tessellate(0.03)
        return ("Shape { appearance Appearance { material Material { diffuseColor %.3f %.3f %.3f "
                "specularColor %.3f %.3f %.3f shininess %.2f } }\n"
                " geometry IndexedFaceSet { creaseAngle 0.5 coord Coordinate { point [%s] }\n"
                " coordIndex [%s] } }"
                % (rgb + spec + (shin, ",".join("%.4f %.4f %.4f" % (q.x * u, q.y * u, q.z * u) for q in v),
                                  ",".join("%d,%d,%d,-1" % t for t in f))))
    out = ["#VRML V2.0 utf8", shape(b, PLASTIC, (0.25, 0.25, 0.25), 0.15)]
    for n in range(N):
        tr = "Transform { translation 0 %.4f 0 children [ " % (-n * P * u)
        if n == 0:
            out.append(tr + "DEF PIN Group { children [ " + shape(p, SILVER, (0.9, 0.9, 0.9), 0.7) + " ] } ] }")
        else:
            out.append(tr + "USE PIN ] }")
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")


def write_step(path, b, p):
    """The STEP, coloured: the pin once, linked at each position."""
    import Import
    doc = FreeCAD.newDocument("socket")
    objs = [doc.addObject("Part::Feature", "body")]
    objs[0].Shape = b
    base = doc.addObject("Part::Feature", "pin")
    base.Shape = p
    base.Visibility = False
    for n in range(N):
        link = doc.addObject("App::Link", "pin%d" % (n + 1))
        link.LinkedObject = base
        # a link's placement replaces its object's
        link.Placement = FreeCAD.Placement(V(0, -n * P, 0), FreeCAD.Rotation()).multiply(p.Placement)
        objs.append(link)
    doc.recompute()
    if FreeCAD.GuiUp:
        objs[0].ViewObject.ShapeColor = PLASTIC
        base.ViewObject.ShapeColor = SILVER
    Import.export(objs, path)


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    for out, b, p in ((OUT, body(), pin()),
                      (OUT_HDR, body(H, HDR_H, sleeve=False).cut(
                          Part.makeCompound([Part.makeCylinder(0.5, 5, V(0, -n * P, H - 1)) for n in range(N)])),
                       male_pin())):
        write_wrl(out + ".wrl", b, p)
        write_step(out + ".step", b, p)
        print("->", out + ".wrl / .step", "%d / %d KB" % (os.path.getsize(out + ".wrl") // 1024,
                                                           os.path.getsize(out + ".step") // 1024))


main()
