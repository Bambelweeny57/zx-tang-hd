"""zx-tang-hd case for the rev 1 main board (FreeCAD script).

Run with FreeCAD's command-line interpreter (FreeCAD 1.0), from the repo root:
    "C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe" hardware/case/zxhd_case.py

Needs hardware/kicad/rev2/3d/Tang_Nano_9K_3672.step (Sipeed's model, git-ignored: fetch it with
hardware/kicad/rev2/get_tang_model.py) and KiCad 10 (kicad-cli exports the board's parts).

Writes:
  hardware/case/zxhd-case/   the parts to print: <part>.stl already turned the right way up for
                             printing, and zxhd-case.step (all parts, assembled)
  hardware/case/preview/     PNG renders (matplotlib)
  hardware/case/build/       (git-ignored) zxhd-case-assembly.FCStd: the case with the board, its
                             parts and the Tang Nano, to look at in FreeCAD

A clamshell (user, 2027-01-01), meeting in a plane parallel to the board through the middle of
the HDMI plug's opening (SPLIT_Y), so each half has a U-shaped cut-out for HDMI and for USB-C:
  front   the plate between the board's solder side and the Spectrum, with a window for the edge
          socket, bosses onto the board at H1/H2 and a wall along the board's right edge, and the
          side walls up to the split with a lip. The part of the plate above the Spectrum's back
          can be seen from the keyboard: "HD" and the four Spectrum stripes go there, as 0.6 mm
          inlays (front-inlay-*.stl, one per colour: load them with front.stl as parts of one
          object). front-test.stl is the front in one colour, without them.
  back    the back wall and side walls, a rebate for the lip, a slot for the finger board, posts
          for the inserts, guide tubes over the Tang's two buttons (either toggles HD), wedge strips
          underneath (the front has their first part).
  plunger two pins in those tubes onto the Tang's buttons (a collar keeps each in its tube).
Putting it together: the back on its back wall, the plungers into the tubes, the board in
components down (it rests on the posts), the front on top, then two M3 pan-head screws from the
front through the board's mounting holes (H1/H2) into M3 heat-set inserts in the back's posts.

Coordinates (mm), assembled, right-handed: x along the board as seen from behind (0 = the board's
left edge, the USB end, as in KiCad: board x); z up from the desk; y towards the Spectrum
(0 = the board's solder side; the component side is at -BOARD_T, the back reaches back to
about -21). A board point (bx, by) in KiCad is at x = bx, z = BOARD_Z + 72 - by.
"""
import os
import subprocess
import sys

import FreeCAD as App
import Part
import Mesh
import MeshPart
from FreeCAD import Vector as V

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "zxhd-case")
PREVIEW = os.path.join(HERE, "preview")
BUILD = os.path.join(HERE, "build")
TANG_STEP = os.path.join(REPO, "hardware", "kicad", "rev2", "3d", "Tang_Nano_9K_3672.step")
BOARD_PCB = os.path.join(REPO, "hardware", "kicad", "zx-tang-hd.kicad_pcb")
KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
FONT = "C:/Windows/Fonts/arialbd.ttf"

# ---------------------------------------------------------------- measurements still to take
# Placeholders (2026-12-31) until the user measures with calipers: each marked TODO.
DESK_TO_EDGE = 3.0 + 5.5   # desk -> the edge connector's centre line: the board's bottom edge is about
                           # 3 mm off the desk on all three Spectrums tried (user, 2026-12-31)
SOLDER_GAP = 5.5      # TODO Spectrum's back face -> our board's solder side, plugged in
SOCKET_PROUD = 3.0    # the edge socket's body off the solder side (user; built into J1's model, make_edge_model.py)
TAILS = 2.0           # TODO cut legs and solder joints on the solder side, tallest
TANG_SOCKET_H = 3.0   # turned-pin sockets, 3 mm (user, 2026-12-31: as on rev 2; low-profile caps
                      # under the Tang, so KiCad's 6.7 mm disc model of C5 is left out below)
SPECTRUM_TOP = 30.0   # TODO desk -> top of the Spectrum at its back face (the logo goes above this)
INSERT_D = 4.4        # heat-set insert outside diameter (user's, 2026-12-29)
INSERT_L = 5.7        # TODO the insert length used (user has three lengths)

# ---------------------------------------------------------------- the rev 1 board (gen_pcb.py)
W, H = 75.0, 72.0
BOARD_T = 1.6
PITCH = 2.54
EDGE_BY = H - 5.5                       # J1 centre line, board y
EDGE_BODY = (74.0, 9.6)                # the edge socket's body at its widest, along x and z (user, 2027-01-01)
EDGE_DEPTH = 15.24                      # its height off the board (towards the Spectrum)
HOLES = [(4.5, 46.0), (W - 4.5, 46.0)]  # H1, H2 (board x, y), M3
TANG_PIN1_X = W / 2 - 11.5 * PITCH      # 8.29
TANG_ROWS_BY = (3.5, 3.5 + 22.86)       # J6, J5
FINGER = (71.0, 32.0, 1.6)              # the finger board: width, depth behind the board, thickness

# ---------------------------------------------------------------- the Tang Nano 9K (Sipeed's model)
# In the model's own frame: pins along x, pin n at x = -62.48 + (n-1)*2.54, J5 row y -1.77,
# J6 row y 21.09, its PCB's top surface z 0, the header plastic z -4.13..-1.59 (sits on our socket).
TANG_PIN1_NATIVE = (-62.48, -1.77)
TANG_HEADER = 4.13                       # PCB top -> bottom of its header plastic
TANG_TOP_PART = 7.03                     # HDMI connector's top above its PCB
HDMI_FACE_N, HDMI_YC_N, HDMI_ZC_N = 8.58, 9.645, 3.0   # receptacle face (x), centre across, height
USB_END_N, USB_YC_N, USB_ZC_N = -66.89, 9.655, 1.2
BUTTONS_N = [(-61.475, 17.82), (-61.475, 1.61)]        # its two push buttons (pins 3/4)
BUTTON_TOP_N = 3.10

# ---------------------------------------------------------------- printing / fit
FIT = 0.35            # clearance around fitted parts (TouchDuino's case: 0.2 printed far too tight)
SLIDE = 0.5           # board edge -> cover's inside
CUT_FIT = 0.5         # around the edge socket's body (the first print bound: the body was taken as 72.64 x 9.4)
CLEAR = 1.0           # tallest part -> cover's back wall
WALL = 1.8
PLATE_T = 2.0
FRAME_W = 1.2         # the plate's wall along the board's right edge, FIT clear of it: the cover
FRAME_OVER = 0.8      # leaves 4.65 mm there for rev 1's HDMI, but its own walls locate the left and
                      # top edges (SLIDE). The wall comes up this far past the solder side.
M3_HOLE = 3.4
INSERT_HOLE = 4.0     # TODO for a 4.4 mm insert (check the insert maker's figure)
POST_D = 7.0
CB_D, CB_DEPTH = 6.4, 2.6   # the pan head's counterbore in the plate (head 5.6 x 2.4)
BRIDGE_LAYER = 0.3    # the counterbore opens onto the bed: above it a slot, then a square, one layer
                      # each, so its roof bridges without support (sacrificial bridging)
BOSS_D = 10.0         # around the 6.4 counterbore, which runs 0.6 into it: 7.0 left a 0.3 wall and the
                      # printed boss broke off (2027-01-01)
BOSS_X_MAX = 8.8      # but H1's trimmed here: U1's pin at board (10, 45.9), level with it on the solder side
HDMI_PLUG = (22.0, 12.0)    # HDMI plug overmould, along z and y, with room
USB_PLUG = (14.0, 8.5)      # USB-C plug overmould
# The real Tang sits further back (away from the Spectrum) than the model: the solder on its
# header pins and the gap between pins and sockets lift it (first clamshell print, 2027-01-01).
# So the USB-C window is this much further back (the plug needed 2 mm more below the Tang's SD
# card), and the HDMI window is all in the back half, from the split to the back wall's inside.
USB_BACK = 2.0
# The Tang's buttons are nearer the back wall for the same reason: the first plungers' guide tubes
# sat on the buttons (user, 2027-01-02, "at least 1.5 mm"; 2 mm still pressed them when screwed
# together, the Tang pushing the back out: 1 mm more). Tubes and plungers this much shorter.
BUTTON_BACK = 3.0
FINGER_SLOT_H = FINGER[2] + 2 * 0.5
BUTTON_HOLE = 3.0 + 2 * FIT
PLUNGER_D, COLLAR_D, COLLAR_T = 3.0, 5.0, 1.0
PLUNGER_OUT = 1.0     # the plungers stick out of the back this far
TUBE_D = 6.5          # guide tubes from the back wall towards the buttons, around the plungers
TRAVEL = 0.8          # the collar's play between the tube's end and the button
# Wedge strips under the cover, front to back (user, 2026-12-31): with the board 3 mm off the desk
# the cover's bottom is 0.7 mm above it; the strips fill that at the back face (resting on the
# desk there, against the HDMI cable's pull) and taper to nothing at the Spectrum end.
FOOT_W = 5.0
FOOT_X = [6.0, W / 2, W - 6.0]
INLAY = 0.6
LOGO_TEXT, LOGO_SIZE = "HD", 22.0
STRIPES = [("red", (0.85, 0.1, 0.1)), ("yellow", (0.95, 0.8, 0.1)),
           ("green", (0.1, 0.7, 0.2)), ("cyan", (0.1, 0.7, 0.85))]
STRIPE_W, STRIPE_ANGLE = 4.0, 60.0

# ---------------------------------------------------------------- derived layout
BOARD_Z = DESK_TO_EDGE - (H - EDGE_BY)          # the board's bottom edge above the desk
EDGE_Z = DESK_TO_EDGE


def bz(by):
    """Board y (KiCad, down) -> z (up from the desk)."""
    return BOARD_Z + H - by


TANG_DX = TANG_PIN1_X - TANG_PIN1_NATIVE[0]                    # native x -> x
TANG_DZ = bz(TANG_ROWS_BY[1]) - TANG_PIN1_NATIVE[1]            # native y -> z
TANG_DY = -(BOARD_T + TANG_SOCKET_H + TANG_HEADER)             # native z -> -y, plus this


def tang_pt(xn, yn, zn):
    return V(xn + TANG_DX, TANG_DY - zn, yn + TANG_DZ)


HDMI = tang_pt(HDMI_FACE_N, HDMI_YC_N, HDMI_ZC_N)
USB = tang_pt(USB_END_N, USB_YC_N, USB_ZC_N)

# cover inside
IX0 = min(0.0, USB.x) - SLIDE
IX1 = max(W + SLIDE, HDMI.x + 0.3)            # rev 1's HDMI overhangs the board's right edge by 4.3
IZ0 = BOARD_Z - SLIDE
IZ1 = BOARD_Z + H + SLIDE
TOP_PART_Y = TANG_DY - TANG_TOP_PART
IY_BACK = min(TOP_PART_Y - CLEAR, HDMI.y - HDMI_PLUG[1] / 2 - 1.5, USB.y - USB_PLUG[1] / 2 - 1.5)
IY_FRONT = TAILS                                # the cover's open edge meets the plate here
# outside
OX0, OX1, OZ0, OZ1 = IX0 - WALL, IX1 + WALL, IZ0 - WALL, IZ1 + WALL
OY_BACK = IY_BACK - WALL
PLATE_Y0, PLATE_Y1 = TAILS, TAILS + PLATE_T
TUBE_END_Y = TANG_DY - BUTTON_TOP_N - COLLAR_T - TRAVEL - BUTTON_BACK  # the guide tubes end here, over the buttons
# A clamshell (user, 2027-01-01): the halves meet in a plane parallel to the board through the middle
# of the HDMI plug's opening, so each half has a U-shaped cut-out for HDMI and one for USB-C.
SPLIT_Y = HDMI.y
JOINT_H = 1.5         # the front half's walls carry a lip, their inner half, this far past the split,
JOINT_FIT = 0.2       # into a rebate in the back half's walls, this much clear each way


def box(x0, y0, z0, x1, y1, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_y(x, z, d, y0, y1):
    """A cylinder along y from y0 to y1."""
    lo, hi = min(y0, y1), max(y0, y1)
    return Part.makeCylinder(d / 2, hi - lo, V(x, lo, z), V(0, 1, 0))


# ---------------------------------------------------------------- the walls round the board
def make_cover():
    """The box over the component side, open towards the Spectrum (split into the halves later),
    and what stands inside it off the back wall: the insert posts and the button tubes."""
    c = box(OX0, OY_BACK, OZ0, OX1, IY_FRONT, OZ1).cut(box(IX0, IY_BACK, IZ0, IX1, IY_FRONT + 1, IZ1))
    inside = []
    # posts at H1/H2: from the back wall to the board's component side, an insert in the tip
    for hx, hy in HOLES:
        z = bz(hy)
        post = cyl_y(hx, z, POST_D, IY_BACK - 0.1, -BOARD_T)
        inside.append(post.cut(cyl_y(hx, z, INSERT_HOLE, -BOARD_T + 0.1, -BOARD_T - INSERT_L - 0.5)))
    # USB-C (left wall) and HDMI (right wall) plugs
    uy = USB.y - USB_BACK
    c = c.cut(box(OX0 - 1, uy - USB_PLUG[1] / 2, USB.z - USB_PLUG[0] / 2,
                  IX0 + 0.1, uy + USB_PLUG[1] / 2, USB.z + USB_PLUG[0] / 2))
    c = c.cut(box(IX1 - 0.1, IY_BACK, HDMI.z - HDMI_PLUG[0] / 2,
                  OX1 + 1, SPLIT_Y, HDMI.z + HDMI_PLUG[0] / 2))
    print("USB-C window y %.2f..%.2f, HDMI window y %.2f..%.2f (back wall inside %.2f, split %.2f)"
          % (uy - USB_PLUG[1] / 2, uy + USB_PLUG[1] / 2, IY_BACK, SPLIT_Y, IY_BACK, SPLIT_Y))
    # the finger board's slot in the back wall, on the edge connector's centre line
    c = c.cut(box(W / 2 - FINGER[0] / 2 - 0.5, OY_BACK - 1, EDGE_Z - FINGER_SLOT_H / 2,
                  W / 2 + FINGER[0] / 2 + 0.5, IY_BACK + 0.1, EDGE_Z + FINGER_SLOT_H / 2))
    # holes over the Tang's buttons
    for xn, yn in BUTTONS_N:
        p = tang_pt(xn, yn, 0)
        hole = cyl_y(p.x, p.z, BUTTON_HOLE, OY_BACK - 1, TUBE_END_Y + 0.1)
        inside.append(cyl_y(p.x, p.z, TUBE_D, IY_BACK - 0.1, TUBE_END_Y).cut(hole))
        c = c.cut(hole)
    for fx in FOOT_X:
        x0 = fx - FOOT_W / 2
        pts = [V(x0, OY_BACK, OZ0 + 0.1), V(x0, OY_BACK, 0.0), V(x0, IY_FRONT, OZ0),
               V(x0, IY_FRONT, OZ0 + 0.1), V(x0, OY_BACK, OZ0 + 0.1)]
        c = c.fuse(Part.Face(Part.makePolygon(pts)).extrude(V(FOOT_W, 0, 0)))
    return c.removeSplitter(), inside


def split_case(walls, inside, plate):
    """The front half (the plate and the walls up to the split, with a lip) and the back half (the
    rest of the walls, with a rebate for the lip, and the posts and tubes)."""
    big = 500.0

    def ring(grow, y0):
        outer = box(IX0 - WALL / 2 - grow, -big, IZ0 - WALL / 2 - grow,
                    IX1 + WALL / 2 + grow, big, IZ1 + WALL / 2 + grow)
        ring = outer.cut(box(IX0, -big, IZ0, IX1, big, IZ1))
        return ring.common(box(-big, y0, -big, big, SPLIT_Y + 0.01, big))
    ahead = box(-big, SPLIT_Y, -big, big, big, big)
    front = walls.common(ahead.fuse(ring(0.0, SPLIT_Y - JOINT_H))).fuse(plate)
    back = walls.cut(ahead.fuse(ring(JOINT_FIT, SPLIT_Y - JOINT_H - JOINT_FIT)))
    for s in inside:
        back = back.fuse(s)
    return front.removeSplitter(), back.removeSplitter()


# ---------------------------------------------------------------- the plate and its inlays
def face_map(shape, u0, v0):
    """Lay a shape drawn in (u, v) (u to the right and v up, as seen from the Spectrum's side:
    that is -x and +z) with its w (out of the drawing) along +y, at u0, v0 on the plate's
    outer face (w = 0 is that face)."""
    m = App.Matrix(-1, 0, 0, 0,
                   0, 0, 1, 0,
                   0, 1, 0, 0,
                   0, 0, 0, 1)
    s = shape.copy()
    s.transformShape(m)
    s.translate(V(-u0, PLATE_Y1, v0))
    return s


def logo_solid():
    chars = Part.makeWireString(LOGO_TEXT, FONT, LOGO_SIZE, 1.5)
    faces = [Part.makeFace(ws, "Part::FaceMakerBullseye") for ws in chars if ws]
    f = faces[0].fuse(faces[1:]) if len(faces) > 1 else faces[0]
    b = f.BoundBox
    f.translate(V(-(b.XMin + b.XMax) / 2, -(b.YMin + b.YMax) / 2, 0))
    return f.extrude(V(0, 0, -INLAY))


def stripes_solids(region):
    """The four stripes, rising to the right towards the top right corner (seen from the
    Spectrum), cut to the plate."""
    import math
    t = 1 / math.tan(math.radians(STRIPE_ANGLE))
    u_max, v_min, v_max = region          # the plate's right edge and the stripes' band, in (u, v)
    h = v_max - v_min
    out = []
    for i, (name, rgb) in enumerate(STRIPES):
        u = u_max - 26.0 + i * (STRIPE_W + 0.0)   # bottom left corner of this stripe
        pts = [V(u, v_min, 0), V(u + STRIPE_W, v_min, 0), V(u + STRIPE_W + h * t, v_max, 0),
               V(u + h * t, v_max, 0), V(u, v_min, 0)]
        out.append((name, rgb, Part.Face(Part.makePolygon(pts)).extrude(V(0, 0, -INLAY))))
    return out


def kicad_step(filt, name):
    """Some of the rev 1 board's parts from KiCad, moved into the case's coordinates."""
    step = os.path.join(BUILD, name)
    subprocess.run([KICAD_CLI, "pcb", "export", "step", "--subst-models", "-f", "--no-board-body",
                    "--user-origin", "0x0mm", "--component-filter", filt, "-o", step,
                    BOARD_PCB], check=True, capture_output=True)
    k = Part.Shape()
    k.read(step)
    out = []
    for so in k.Solids:
        s = so.copy()
        s.rotate(V(0, 0, 0), V(1, 0, 0), 90)          # (X, Y, Z) -> (X, -Z, Y)
        s.translate(V(0, 1.51 - BOARD_T, BOARD_Z + H))  # KiCad's board is 1.51 thick
        out.append(s)
    return out


def edge_socket():
    """J1 (hardware/kicad/make_edge_model.py): its body (the biggest solid) and its contacts."""
    solids = kicad_step("J1", "rev1-edge.step")
    body = max(solids, key=lambda s: s.Volume)
    return body, [s for s in solids if s is not body]


def make_plate(edge_body):
    p = box(OX0, PLATE_Y0, OZ0, OX1, PLATE_Y1, OZ1)
    # the wall along the board's right edge (inside the cover, which locates the other edges)
    p = p.fuse(box(W + FIT, -FRAME_OVER, IZ0 + FIT, W + FIT + FRAME_W, PLATE_Y0 + 0.1, IZ1 - FIT))
    # the edge socket: a window, with the plate carrying on below it
    # its outline where it passes the plate, from J1's model, but at least as big as measured
    eb = edge_body.common(box(-10, -FRAME_OVER - 1, -10, W + 10, PLATE_Y1 + 1, 100)).BoundBox
    x0, x1 = min(eb.XMin, W / 2 - EDGE_BODY[0] / 2), max(eb.XMax, W / 2 + EDGE_BODY[0] / 2)
    z0, z1 = min(eb.ZMin, EDGE_Z - EDGE_BODY[1] / 2), max(eb.ZMax, EDGE_Z + EDGE_BODY[1] / 2)
    print("edge socket: model %.2f x %.2f, measured %.2f x %.2f: window %.2f x %.2f"
          % (eb.XLength, eb.ZLength, EDGE_BODY[0], EDGE_BODY[1], x1 - x0 + 2 * CUT_FIT, z1 - z0 + 2 * CUT_FIT))
    p = p.cut(box(x0 - CUT_FIT, -FRAME_OVER - 1, z0 - CUT_FIT, x1 + CUT_FIT, PLATE_Y1 + 1, z1 + CUT_FIT))
    # bosses onto the solder side at H1/H2, screw holes, counterbores for the heads
    for hx, hy in HOLES:
        z = bz(hy)
        boss = cyl_y(hx, z, BOSS_D, 0.0, PLATE_Y0 + 0.1)
        if hx < W / 2:
            boss = boss.common(box(IX0 + FIT, -1, z - BOSS_D, BOSS_X_MAX, PLATE_Y0 + 1, z + BOSS_D))
        p = p.fuse(boss)
        p = p.cut(cyl_y(hx, z, M3_HOLE, -0.1, PLATE_Y1 + 0.1))
        p = p.cut(cyl_y(hx, z, CB_D, PLATE_Y1 - CB_DEPTH, PLATE_Y1 + 0.1))
        roof = PLATE_Y1 - CB_DEPTH
        p = p.cut(box(hx - CB_D / 2, roof - BRIDGE_LAYER, z - M3_HOLE / 2,
                      hx + CB_D / 2, roof + 0.01, z + M3_HOLE / 2))
        p = p.cut(box(hx - M3_HOLE / 2, roof - 2 * BRIDGE_LAYER, z - M3_HOLE / 2,
                      hx + M3_HOLE / 2, roof + 0.01, z + M3_HOLE / 2))
    p = p.removeSplitter()
    # the inlays, in the part of the plate seen above the Spectrum
    # above the Spectrum, and above the screw heads (the stripes run into the corner)
    v_lo = max(SPECTRUM_TOP + 3.0, OZ0 + 3.0, max(bz(hy) for _, hy in HOLES) + CB_D / 2 + 1.5)
    logo = face_map(logo_solid(), -(OX0 + OX1) / 2 - 8.0, (v_lo + OZ1) / 2)
    inlays = [("logo", (1.0, 1.0, 1.0), logo)]
    for name, rgb, s in stripes_solids((-OX0, v_lo, OZ1 + 1.0)):
        s = face_map(s, 0, 0).common(p)
        inlays.append((name, rgb, s))
    plain = p                                    # one colour, no logo: the test plate
    for _, _, s in inlays:
        p = p.cut(s)
    return p.removeSplitter(), inlays, plain


# ---------------------------------------------------------------- the plungers
def make_plunger():
    """A pin through the guide tube, its collar between the tube's end and the button: drop the
    two in with the back half on its back wall before the board goes in."""
    length = (TANG_DY - BUTTON_TOP_N - BUTTON_BACK) - (OY_BACK - PLUNGER_OUT) - 0.3   # button top -> past the back
    s = Part.makeCylinder(COLLAR_D / 2, COLLAR_T)
    s = s.fuse(Part.makeCylinder(PLUNGER_D / 2, length))
    return s.removeSplitter(), length


# ---------------------------------------------------------------- what's in the case
def assembly():
    """The board, its parts, the Tang and its sockets, the edge socket, the finger board."""
    parts = []
    board = box(0, -BOARD_T, BOARD_Z, W, 0, BOARD_Z + H)
    for hx, hy in HOLES:
        board = board.cut(cyl_y(hx, bz(hy), 3.2, -BOARD_T - 1, 1))
    parts.append(("board", (0.1, 0.45, 0.2), board))
    # parts from KiCad (no J1/J5/J6/C5: their models aren't the ones fitted; the '245s are in
    # leaf sockets, both in U1-U4's models)
    step = os.path.join(BUILD, "rev1-parts.step")
    subprocess.run([KICAD_CLI, "pcb", "export", "step", "--subst-models", "-f", "--no-board-body",
                    "--user-origin", "0x0mm", "--component-filter", "U*,C1,C2,C3,C4,R*,D*", "-o", step,
                    BOARD_PCB], check=True, capture_output=True)
    k = Part.Shape()
    k.read(step)
    for so in k.Solids:
        s = so.copy()
        s.rotate(V(0, 0, 0), V(1, 0, 0), 90)          # (X, Y, Z) -> (X, -Z, Y)
        s.translate(V(0, 1.51 - BOARD_T, BOARD_Z + H))  # KiCad's board is 1.51 thick
        parts.append(("part", (0.25, 0.25, 0.25), s))
    # Tang sockets, edge socket, finger board
    for by in TANG_ROWS_BY:
        parts.append(("socket", (0.15, 0.15, 0.15),
                      box(TANG_PIN1_X - PITCH / 2, -BOARD_T - TANG_SOCKET_H, bz(by) - PITCH / 2,
                          TANG_PIN1_X + 23.5 * PITCH, -BOARD_T, bz(by) + PITCH / 2)))
        # the Tang's own strips on them (get_tang_model.py takes Sipeed's out of its model)
        parts.append(("tang header", (0.09, 0.09, 0.1),
                      box(TANG_PIN1_X - PITCH / 2, -BOARD_T - TANG_SOCKET_H - TANG_HEADER, bz(by) - PITCH / 2,
                          TANG_PIN1_X + 23.5 * PITCH, -BOARD_T - TANG_SOCKET_H, bz(by) + PITCH / 2)))
    body, contacts = edge_socket()
    parts.append(("edge", (0.06, 0.06, 0.06), body))
    parts += [("edge pin", (0.83, 0.63, 0.19), c) for c in contacts]
    parts.append(("finger", (0.1, 0.45, 0.2),
                  box(W / 2 - FINGER[0] / 2, -BOARD_T - FINGER[1], EDGE_Z - FINGER[2] / 2,
                      W / 2 + FINGER[0] / 2, -BOARD_T, EDGE_Z + FINGER[2] / 2)))
    t = Part.Shape()
    t.read(TANG_STEP)
    t.rotate(V(0, 0, 0), V(1, 0, 0), 90)
    t.translate(V(TANG_DX, TANG_DY, TANG_DZ))
    return parts, t


def clashes(case_parts, parts, tang):
    """Volume each case part shares with anything in it (should all be 0)."""
    others = [(n, s) for n, _, s in parts] + [("tang", s) for s in tang.Solids]
    bad = []
    for cname, cs in case_parts:
        cb = cs.BoundBox
        for oname, os_ in others:
            if not cb.intersect(os_.BoundBox):
                continue
            v = cs.common(os_).Volume
            if v > 0.01:
                bad.append((cname, oname, v, os_.BoundBox))
    return bad


# ---------------------------------------------------------------- output
def to_print(shape, how):
    s = shape.copy()
    if how == "back down":            # the back half: its back wall on the bed
        s.rotate(V(0, 0, 0), V(1, 0, 0), 90)
    elif how == "face down":          # the front half and inlays: the Spectrum side on the bed
        s.rotate(V(0, 0, 0), V(1, 0, 0), -90)
    b = s.BoundBox
    s.translate(V(-b.XMin, -b.YMin, -b.ZMin))
    return s


def write_stl(shape, path):
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.05, AngularDeflection=0.2, Relative=False)
    m.write(path)


def tris(shape, tol=0.2):
    verts, faces = shape.tessellate(tol)
    return [[(verts[i].x, verts[i].y, verts[i].z) for i in f] for f in faces]


def render(scenes, path, elev, azim, size=(9, 7), title=None):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    fig = plt.figure(figsize=size, dpi=110)
    ax = fig.add_subplot(111, projection="3d")
    el, az = np.radians(elev), np.radians(azim)
    view = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    light = view + np.array([0.3, -0.2, 0.6])
    light /= np.linalg.norm(light)
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for tri, rgb in scenes:
        t = np.array(tri)
        if not len(t):
            continue
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
        k = 0.35 + 0.65 * np.abs(n @ light)
        cols = np.clip(np.array(rgb)[None, :] * k[:, None], 0, 1)
        ax.add_collection3d(Poly3DCollection(t, facecolors=cols, edgecolors="none"))
        lo, hi = np.minimum(lo, t.reshape(-1, 3).min(0)), np.maximum(hi, t.reshape(-1, 3).max(0))
    c, r = (lo + hi) / 2, (hi - lo).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    if title:
        ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    for d in (OUT, PREVIEW, BUILD):
        os.makedirs(d, exist_ok=True)
    walls, inside = make_cover()
    plate, inlays, plain = make_plate(edge_socket()[0])
    front, back = split_case(walls, inside, plate)
    front_test, _ = split_case(walls, inside, plain)
    plunger, pl_len = make_plunger()
    parts, tang = assembly()

    print("board's bottom edge %.1f above the desk; case x %.1f..%.1f (board 0..%.0f), z %.1f..%.1f,"
          " y %.1f..%.1f (the front's outer face; the Spectrum at %.1f); halves meet at y %.2f"
          % (BOARD_Z, OX0, OX1, W, OZ0, OZ1, OY_BACK, PLATE_Y1, SOLDER_GAP, SPLIT_Y))
    print("front half %.1f deep, back half %.1f (as printed, without the lip)"
          % (PLATE_Y1 - SPLIT_Y, SPLIT_Y - OY_BACK))
    screw = (PLATE_Y1 - CB_DEPTH) + BOARD_T + INSERT_L - 0.5   # head seat -> 0.5 short of the insert's end
    print("screws: M3 pan head, %.1f mm under the head at most (use the next shorter)" % screw)
    print("plungers: %.1f long" % pl_len)
    print("strips: %.1f mm deep at the back, 0 at the front" % OZ0)

    bad = clashes([("front", front), ("back", back)], parts, tang)
    v = front_test.common(back).Volume
    if v > 0.01:
        bad.append(("front", "back", v, front_test.common(back).BoundBox))
    for cname, oname, v, b in bad:
        print("CLASH %s / %s: %.2f mm3 at x %.1f..%.1f y %.1f..%.1f z %.1f..%.1f"
              % (cname, oname, v, b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin, b.ZMax))
    print("clashes: %d" % len(bad))

    # parts to print: the front face down (the Spectrum side on the bed), the back on its back wall.
    # The inlays keep the front's placing, so they drop into it in the slicer (load them with
    # front.stl as parts of one object).
    write_stl(to_print(back, "back down"), os.path.join(OUT, "back.stl"))
    write_stl(to_print(front, "face down"), os.path.join(OUT, "front.stl"))
    write_stl(to_print(front_test, "face down"), os.path.join(OUT, "front-test.stl"))
    fb = front.copy()
    fb.rotate(V(0, 0, 0), V(1, 0, 0), -90)
    fbb = fb.BoundBox
    for name, _, s in inlays:
        q = s.copy()
        q.rotate(V(0, 0, 0), V(1, 0, 0), -90)
        q.translate(V(-fbb.XMin, -fbb.YMin, -fbb.ZMin))
        write_stl(q, os.path.join(OUT, "front-inlay-%s.stl" % name))
    write_stl(plunger, os.path.join(OUT, "plunger.stl"))
    pl = [plunger.copy(), plunger.copy()]
    for s, (xn, yn) in zip(pl, BUTTONS_N):
        s.rotate(V(0, 0, 0), V(1, 0, 0), 90)            # pointing -y
        p = tang_pt(xn, yn, BUTTON_TOP_N)
        s.translate(V(p.x, p.y - BUTTON_BACK - 0.15, p.z))   # where the real buttons are
    case_parts = [front, back] + [s for _, _, s in inlays] + pl
    Part.makeCompound(case_parts).exportStep(os.path.join(OUT, "zxhd-case.step"))

    doc = App.newDocument("zxhd_case")
    for name, shape in [("front", front), ("back", back)] + [("inlay_" + n, s) for n, _, s in inlays] \
            + [("plunger1", pl[0]), ("plunger2", pl[1])] + [(n, s) for n, _, s in parts] + [("tang", tang)]:
        doc.addObject("Part::Feature", name).Shape = shape
    doc.saveAs(os.path.join(BUILD, "zxhd-case-assembly.FCStd"))

    # previews
    grey, dark = (0.82, 0.82, 0.85), (0.35, 0.35, 0.38)
    tang_tris = []
    for so in tang.Solids:
        if so.Volume > 0.5:
            tang_tris += tris(so, 0.3)
    inside_tris = [(tris(s), rgb) for _, rgb, s in parts] + [(tang_tris, (0.15, 0.3, 0.6))]
    expl = 30.0
    bk = back.copy(); bk.translate(V(0, -expl, 0))
    fr = front.copy(); fr.translate(V(0, expl, 0))
    inl = []
    for _, rgb, s in inlays:
        q = s.copy(); q.translate(V(0, expl, 0)); inl.append((tris(q), rgb))
    render([(tris(bk), grey), (tris(fr), dark)] + inl + inside_tris,
           os.path.join(PREVIEW, "exploded.png"), 18, -120, title="back half, board with Tang, front half")
    render([(tris(back), grey), (tris(front), dark), (tris(pl[0]), dark), (tris(pl[1]), dark)],
           os.path.join(PREVIEW, "back.png"), 22, -125, title="from behind: USB-C left, HDMI right")
    render([(tris(back), grey), (tris(front), dark)] + inside_tris,
           os.path.join(PREVIEW, "hdmi-side.png"), 12, -30, title="the HDMI side: its opening all in the back half")
    render([(tris(front), dark)] + [(tris(s), rgb) for _, rgb, s in inlays],
           os.path.join(PREVIEW, "plate-front.png"), 0, 90, title="the front, from the Spectrum")
    print("done")


main()
