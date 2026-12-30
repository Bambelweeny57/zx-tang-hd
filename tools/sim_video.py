"""Simulate the picture (fpga/zxhd/zx_video.v) with and without smoothing,
and check every pixel of the screen area against a Scale2x written here.

    ~/.platformio/penv/Scripts/python.exe tools/sim_video.py

Makes a test screen (text-like shapes, diagonals, curves, colour changes at
cell edges, bright and normal black side by side), runs fpga/zxhd/sim/tb_video.v
in Icarus Verilog once with SMOOTH=0 and once with SMOOTH=1, and compares the
frames. Writes build/sim/video/smooth0.png and smooth1.png. Exits 1 on any
difference. Needs OSS CAD Suite (iverilog, vvp). Standard library only.
"""
import os
import random
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RTL = ROOT / "fpga" / "zxhd"
OUT = ROOT / "build" / "sim" / "video"
OSS_CAD = Path(os.environ.get("OSS_CAD", "D:/Github/Tools/oss-cad-suite"))


def make_screen():
    rnd = random.Random(42)
    bmp = [[0] * 256 for _ in range(192)]       # 1 = ink
    for y in range(192):
        for x in range(256):
            cx, cy = x % 64, y % 48
            bmp[y][x] = int(
                (abs(cx - cy) < 2) or                        # diagonals
                ((cx - 40) ** 2 + (cy - 24) ** 2 < 120 and (cx - 40) ** 2 + (cy - 24) ** 2 > 50) or
                (x > 200 and rnd.random() < 0.3))            # noise
    attrs = []
    for row in range(24):
        for col in range(32):
            ink, paper = rnd.randrange(8), rnd.randrange(8)
            bright = rnd.randrange(2)
            if row == 5:                                     # black ink, bright and not
                ink, paper = 0, 7
            attrs.append(bright << 6 | paper << 3 | ink)
    mem = bytearray(16384)
    for y in range(192):
        for c in range(32):
            v = 0
            for b in range(8):
                v = v << 1 | bmp[y][c * 8 + b]
            off = (y >> 6) << 11 | (y & 7) << 8 | ((y >> 3) & 7) << 5 | c
            mem[off] = v
    for i, a in enumerate(attrs):
        mem[0x1800 + i] = a
    return bmp, attrs, mem


def colour(bmp, attrs, x, y):
    a = attrs[(y // 8) * 32 + x // 8]
    grb = (a & 7) if bmp[y][x] else (a >> 3) & 7
    lvl = 0xFF if a & 0x40 else 0xD7
    return ((grb >> 1 & 1) * lvl, (grb >> 2 & 1) * lvl, (grb & 1) * lvl)


def expected(bmp, attrs, smooth):
    c = lambda x, y: colour(bmp, attrs, x, y) if 0 <= x < 256 and 0 <= y < 192 else ("out", x, y)
    img = [[None] * 512 for _ in range(384)]
    for y in range(192):
        for x in range(256):
            E, B, D, F, H = c(x, y), c(x, y - 1), c(x - 1, y), c(x + 1, y), c(x, y + 1)
            e0 = e1 = e2 = e3 = E
            if smooth:
                if D == B and B != F and D != H: e0 = D
                if B == F and B != D and F != H: e1 = F
                if D == H and D != B and H != F: e2 = D
                if H == F and D != H and B != F: e3 = F
            img[2 * y][2 * x], img[2 * y][2 * x + 1] = e0, e1
            img[2 * y + 1][2 * x], img[2 * y + 1][2 * x + 1] = e2, e3
    return img


def write_png(path, w, h, rows):
    raw = b"".join(b"\0" + bytes(v for p in row for v in p) for row in rows)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OSS_CAD / "bin"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(exe), str(OSS_CAD / "lib"), env["PATH"]])
    bmp, attrs, mem = make_screen()
    (OUT / "vram.hex").write_text("\n".join(f"{b:02x}" for b in mem) + "\n")
    ok = True
    for smooth in (0, 1):
        sources = [RTL / "sim" / "tb_video.v", RTL / "zx_video.v"]
        subprocess.run([str(exe / "iverilog.exe"), "-g2012", f"-Ptb.SMOOTH={smooth}", "-o", "tb.vvp"]
                       + [str(s) for s in sources], cwd=OUT, env=env, check=True)
        subprocess.run([str(exe / "vvp.exe"), "-n", "tb.vvp"], cwd=OUT, env=env, check=True,
                       capture_output=True)
        vals = (OUT / "frame.hex").read_text().split()
        got = [[tuple(bytes.fromhex(vals[y * 512 + x])) for x in range(512)] for y in range(384)]
        want = expected(bmp, attrs, smooth)
        bad = [(x, y) for y in range(384) for x in range(512) if got[y][x] != want[y][x]]
        plain = expected(bmp, attrs, 0)
        changed = sum(1 for y in range(384) for x in range(512) if want[y][x] != plain[y][x])
        write_png(OUT / f"smooth{smooth}.png", 512, 384, got)
        print(f"smooth {smooth}: {len(bad)} pixels wrong of {512 * 384}"
              + (f" ({changed} changed by Scale2x)" if smooth else ""))
        for x, y in bad[:5]:
            print(f"  FAIL at {x},{y}: {got[y][x]} want {want[y][x]}")
        ok &= not bad
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
