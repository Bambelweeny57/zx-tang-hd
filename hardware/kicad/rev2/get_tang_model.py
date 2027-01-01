"""Fetch Sipeed's 3D model of the Tang Nano 9K into 3d/Tang_Nano_9K_3672.step (git-ignored).

    python get_tang_model.py

The model (85 MB unpacked, Sipeed's, not ours to redistribute) comes from Sipeed's download
site, folder TANG/Nano 9K/5_3D_file, as a RAR: 7-Zip unpacks it. The board's footprint for J5
shows it at that path (gen_pcb.py); without it KiCad shows the sockets only.

Sipeed's colours are a mint board with pale grey parts; the real one is black. recolour() repaints
it in the STEP itself (every solid's and face's style, by part: black board, black chips, tan
capacitors, silver connector shells, gold contacts) and marks the file so it is done only once:
    python get_tang_model.py            fetch if missing, then recolour
"""
import collections
import os
import re
import subprocess
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://dl.sipeed.com/fileList/TANG/Nano%209K/5_3D_file/Tang_Nano_9K_3672_step.rar"
OUT = os.path.join(HERE, "3d", "Tang_Nano_9K_3672.step")
SEVENZIP = "C:/Program Files/7-Zip/7z.exe"


MARK = "/* recoloured by get_tang_model.py */"
BOARD = (0.06, 0.06, 0.07)
CHIP = (0.12, 0.12, 0.13)
RES = (0.16, 0.16, 0.17)
CAP = (0.74, 0.60, 0.40)
CREAM = (0.88, 0.82, 0.66)
IND = (0.33, 0.33, 0.35)
PLASTIC = (0.09, 0.09, 0.10)
SILVER = (0.62, 0.63, 0.66)
GOLD = (0.90, 0.72, 0.25)


def near(c, ref, tol=0.06):
    return all(abs(a - b) <= tol for a, b in zip(c, ref))


def is_gold(c):
    return near(c, (1.0, 0.87, 0.18)) or near(c, (0.87, 0.63, 0.17)) or near(c, (0.5, 0.5, 0.0))


def pick(prod, solid_name, c, biggest):
    """The new colour for a solid or face of product `prod` now coloured c (None: keep)."""
    ref = re.sub(r"_.*", "", prod)
    white = min(c) > 0.97
    if prod.startswith("Pcb"):
        return BOARD if near(c, (0.49, 0.80, 0.67)) else None
    if ref == "U5":                                    # the FPGA: black body, its pin 1 mark kept
        return CHIP if solid_name == "shell_1" else None
    if ref in ("J1", "1", "1020"):                     # USB-C; HDMI's shell (parts 1 and 1020)
        return SILVER
    if re.fullmatch(r"10(0\d|1\d)", ref):              # HDMI's 19 contacts
        return GOLD
    if ref == "J3":                                    # microSD: shell and lid silver, contacts gold
        return SILVER if biggest else GOLD
    if ref == "J4":                                    # the 40-way LCD FPC connector: cream (its
        return CREAM                                   # locking bar and contacts: fpc_faces())
    if ref in ("J5", "J6", "P2"):                      # header strips, the small FPC connector
        return PLASTIC
    if ref in ("U16", "U31"):                          # crystals
        return SILVER
    if ref == "Document":
        return SILVER
    if is_gold(c):
        return GOLD
    if white:
        return None
    if re.fullmatch(r"C\d+", ref):
        return CAP
    if re.fullmatch(r"(R|FB|IC)\d+", ref):
        return RES
    if re.fullmatch(r"L\d+", ref):
        return IND
    if re.fullmatch(r"(U|D)\d+", ref):
        return CHIP if not near(c, (1.0, 1.0, 0.0)) else None
    return None


def recolour(path):
    txt = open(path, encoding="latin-1").read()
    if MARK in txt[:2000]:
        print("already recoloured:", path)
        return
    ents = {}
    for m in re.finditer(r"#(\d+)\s*=\s*([A-Z_0-9]*)\s*\((.*?)\)\s*;", txt, re.S):
        ents[int(m.group(1))] = (m.group(2), m.group(3))
    refs = lambda a: [int(x) for x in re.findall(r"#(\d+)", a)]
    first = lambda a: re.match(r"'([^']*)'", a).group(1)
    # product of each representation, then of each solid and face
    name = {i: first(a) for i, (t, a) in ents.items() if t == "PRODUCT"}
    pdf = {i: refs(a)[0] for i, (t, a) in ents.items() if t.startswith("PRODUCT_DEFINITION_FORMATION")}
    pd = {i: refs(a)[0] for i, (t, a) in ents.items() if t == "PRODUCT_DEFINITION"}
    pds = {i: refs(a)[0] for i, (t, a) in ents.items() if t == "PRODUCT_DEFINITION_SHAPE"}
    rep_prod = {}
    for i, (t, a) in ents.items():
        if t == "SHAPE_DEFINITION_REPRESENTATION":
            d, r = refs(a)[:2]
            if d in pds and pds[d] in pd:
                rep_prod[r] = name.get(pdf.get(pd[pds[d]])) or "?"
    for m in re.finditer(r"SHAPE_REPRESENTATION_RELATIONSHIP\s*\('[^']*','[^']*',#(\d+),#(\d+)\)", txt):
        a, b = int(m.group(1)), int(m.group(2))
        if a in rep_prod and b not in rep_prod:
            rep_prod[b] = rep_prod[a]
        if b in rep_prod and a not in rep_prod:
            rep_prod[a] = rep_prod[b]
    solid_of = {}                                      # solid or face -> solid
    prod_of = {}                                       # solid -> product
    for r, prod in rep_prod.items():
        for x in refs(ents.get(r, ("", ""))[1]):
            if x in ents and ents[x][0] in ("MANIFOLD_SOLID_BREP", "SHELL_BASED_SURFACE_MODEL"):
                prod_of[x] = prod
                solid_of[x] = x
                for sh in refs(ents[x][1]):
                    if sh in ents and ents[sh][0].endswith("_SHELL"):
                        for f in refs(ents[sh][1]):
                            solid_of[f] = x

    def colour(i, depth=0):
        t, a = ents[i]
        if t == "COLOUR_RGB":
            return tuple(float(v) for v in a.split(",")[1:4])
        for r in refs(a):
            if r in ents and depth < 8:
                c = colour(r, depth + 1)
                if c:
                    return c

    def box(i):                                        # bounding box of a solid or face
        seen, st, pts = set(), [i], []
        while st:
            j = st.pop()
            if j in seen or j not in ents:
                continue
            seen.add(j)
            t, a = ents[j]
            if t == "CARTESIAN_POINT":
                v = [float(v) for v in re.findall(r"[-0-9.E+]+", a.split("(", 1)[1])]
                if len(v) == 3:
                    pts.append(v)
                continue
            if t not in ("AXIS2_PLACEMENT_3D", "DIRECTION"):
                st += refs(a)
        return [min(v) for v in zip(*pts)], [max(v) for v in zip(*pts)]

    def size(i):
        lo, hi = box(i)
        return (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2])

    j3 = [s for s, p in prod_of.items() if p.startswith("J3_")]
    j3_size = {s: size(s) for s in j3}
    j3_big = {s for s in j3 if j3_size[s] >= 0.5 * max(j3_size.values())}
    new_psa = {}                                       # colour -> new style assignment id
    nxt = [max(ents) + 1]
    extra = []

    def style(c):
        if c not in new_psa:
            n = nxt[0]
            extra.extend([
                "#%d=COLOUR_RGB('',%.4f,%.4f,%.4f);" % ((n,) + c),
                "#%d=FILL_AREA_STYLE_COLOUR('',#%d);" % (n + 1, n),
                "#%d=FILL_AREA_STYLE('',(#%d));" % (n + 2, n + 1),
                "#%d=SURFACE_STYLE_FILL_AREA(#%d);" % (n + 3, n + 2),
                "#%d=SURFACE_SIDE_STYLE('',(#%d));" % (n + 4, n + 3),
                "#%d=SURFACE_STYLE_USAGE(.BOTH.,#%d);" % (n + 5, n + 4),
                "#%d=PRESENTATION_STYLE_ASSIGNMENT((#%d));" % (n + 6, n + 5)])
            new_psa[c] = n + 6
            nxt[0] += 7
        return new_psa[c]

    counts = collections.Counter()

    def restyle(m):
        sid, psa, item = int(m.group(1)), int(m.group(3)), int(m.group(4))
        solid = solid_of.get(item)
        if solid is None:
            return m.group(0)
        old = colour(psa)
        c = old and pick(prod_of[solid], first(ents[solid][1]), old, solid in j3_big)
        if not c:
            return m.group(0)
        counts[c] += 1
        return "#%d=STYLED_ITEM('%s',(#%d),#%d);" % (sid, m.group(2), style(c), item)

    txt = re.sub(r"#(\d+)=STYLED_ITEM\('([^']*)',\(#(\d+)\),#(\d+)\);", restyle, txt)
    # J4 is one solid: its flip-lock bar (the faces reaching past the housing's back, y 1.3, to
    # 2.0 in its own frame) black and its 40 contacts (faces under 1 mm across) gold, as face
    # styles over the cream solid
    faces = []
    for solid, prod in prod_of.items():
        if prod.startswith("J4_"):
            for f in [f for f, s in solid_of.items() if s == solid and f != solid]:
                lo, hi = box(f)
                c = PLASTIC if hi[1] > 1.6 else GOLD if hi[0] - lo[0] < 1.0 else None
                if c:
                    psa = style(c)                     # may take ids itself: first
                    faces.append("#%d=STYLED_ITEM('',(#%d),#%d);" % (nxt[0], psa, f))
                    counts[c] += 1
                    nxt[0] += 1
    extra.extend(faces)
    # J5/J6, the Tang's header strips, come out: they have square pins and stop on top of the
    # sockets; the real ones are turned pins that go down into them (make_socket_model.py draws
    # those, on the board's J5/J6). Each strip's solid leaves its representation's item list, and
    # its style the presentation's list (and both a layer's).
    gone = {solid for solid, prod in prod_of.items() if prod.startswith(("J5_", "J6_"))}
    assert len(gone) == 2, gone
    gone_styles = set()
    for m in re.finditer(r"#(\d+)=STYLED_ITEM\('[^']*',\(#\d+\),#(\d+)\);", txt):
        if int(m.group(2)) in gone:
            gone_styles.add(int(m.group(1)))
    def drop(m):
        body = m.group(2)
        for i in gone | gone_styles:
            body = re.sub(r"#%d\s*,\s*|,\s*#%d(?=\s*\))" % (i, i), "", body)
        return m.group(1) + body
    txt = re.sub(r"(=\s*(?:[A-Z_]*SHAPE_REPRESENTATION|MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION|PRESENTATION_LAYER_ASSIGNMENT)\s*\((?:'[^']*',)+)(\([^;]*?\))", drop, txt, flags=re.S)
    for i in gone:                                     # a layer holding only the strip goes
        txt = re.sub(r"^#\d+=PRESENTATION_LAYER_ASSIGNMENT\((?:'[^']*',)+\(#%d\)\);\r?\n" % i, "", txt, flags=re.M)
    for i in gone:                                     # left: its own styled item only
        users = re.findall(r"^#\d+=([A-Z_]*)\([^;]*#%d\b[^0-9]" % i, txt, re.M)
        assert users == ["STYLED_ITEM"], (i, users)
    new_items = [re.match(r"#(\d+)", f).group(1) for f in faces]
    if new_items:
        key = "MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',("
        assert txt.count(key) == 1
        txt = txt.replace(key, key + "".join("#%s," % n for n in new_items))
    end = txt.rindex("ENDSEC;")
    txt = txt[:end] + "\n".join(extra) + "\n" + txt[end:]
    txt = txt.replace("ISO-10303-21;", "ISO-10303-21;\n" + MARK, 1)
    with open(path, "w", encoding="latin-1", newline="") as f:
        f.write(txt)
    for c, n in counts.most_common():
        print("  %-22s %6d items" % (c, n))
    print("recoloured:", path)


def main():
    if os.path.exists(OUT):
        print("already there:", OUT)
        recolour(OUT)
        return
    tmp = tempfile.mkdtemp()
    rar = os.path.join(tmp, "tang.rar")
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(rar, "wb") as f:
        f.write(r.read())
    subprocess.run([SEVENZIP, "e", "-y", "-o" + os.path.dirname(OUT), rar, "Tang_Nano_9K_3672.step"],
                   check=True, capture_output=True)
    print("->", OUT, os.path.getsize(OUT), "bytes")
    recolour(OUT)


if __name__ == "__main__":
    main()
