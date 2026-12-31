"""Gerber and drill files for the board maker, zipped: hardware/kicad/rev2/fab/<board>-gerbers.zip

    "C:/Program Files/KiCad/10.0/bin/python.exe" export_fab.py

Run after route_pcb.py. Two layers; the SMD '245s and U5 are on F, so F.Paste goes in too
(for a stencil, if one is wanted). The finger board is unchanged from rev 1
(../fab/zx-tang-hd-fingers). The zones are checked and refilled first.
"""
import glob
import os
import sys
import subprocess
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
LAYERS = "F.Cu,B.Cu,F.Paste,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts"


def export(NAME):
    pcb = os.path.join(HERE, NAME + ".kicad_pcb")
    out = os.path.join(HERE, "fab", NAME)
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "*")):
        os.remove(f)
    subprocess.run([KICAD_CLI, "pcb", "export", "gerbers", "--layers", LAYERS, "--check-zones",
                    "--subtract-soldermask", "-o", out + "/", pcb], check=True, capture_output=True)
    subprocess.run([KICAD_CLI, "pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th",
                    "--generate-map", "--map-format", "gerberx2", "-o", out + "/", pcb],
                   check=True, capture_output=True)
    files = sorted(f for f in glob.glob(os.path.join(out, "*")) if not f.endswith(".zip"))
    zpath = os.path.join(out, NAME + "-gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, os.path.basename(f))
    for f in files:
        print("  ", os.path.basename(f))
    print("->", zpath)


def main():
    for name in sys.argv[1:] or ["zx-tang-hd-rev2"]:
        export(name)


if __name__ == "__main__":
    main()
