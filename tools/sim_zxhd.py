"""Simulates fpga/zxhd against a modelled Spectrum (fpga/zxhd/sim/tb_zxhd.v)
and writes the captured HDMI frames as PNGs in build/sim/.

    ~/.platformio/penv/Scripts/python.exe tools/sim_zxhd.py [48k] [128k]

48k:  model detection, a screen with text, colour bars and FLASH, border
      stripes changed mid-frame (top) and mid-line (bottom), writes that must
      be ignored (0xC000 on a 48K, 0x5B00), then the ULAplus palette: writes,
      reads back through IN 0xFF3B, and a frame drawn with it.
128k: model detection, both screens (bank 5 at 0x4000, bank 7 paged in at
      0xC000), port 0x7FFD screen switching, writes to other banks ignored,
      an OUT to the +2A's 0x1FFD ignored,
      and the paging lock.

Each run takes a few minutes (about 60 ms of Spectrum time at picosecond
resolution). Needs OSS CAD Suite (iverilog, vvp).
"""

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_font import GLYPHS                     # noqa: E402
from render_splash import write_png              # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RTL = ROOT / "fpga" / "zxhd"
COMMON = ROOT / "fpga" / "common"
OUT = ROOT / "build" / "sim"
OSS_CAD = Path(os.environ.get("OSS_CAD", "D:/Github/Tools/oss-cad-suite"))

MEMW, OUT_, IN_, CAPTURE, WAIT_T, WAIT_CAP, CHECK_128, CHECK_PLUS = range(8)


class Ops(list):
    def add(self, kind, addr=0, data=0):
        self.append((kind << 28) | ((addr & 0xFFFFF) << 8) | (data & 0xFF))

    def write_text(self, base, col, row, text, attr=None):
        """Text in our 8x8 font, at character cell (col, row) of the screen at base."""
        for i, ch in enumerate(text):
            rows = GLYPHS[ch] + ["......."]
            for line, bits in enumerate(rows):
                byte = int(bits.replace("#", "1").replace(".", "0") + "0", 2)
                if byte:
                    self.add(MEMW, base + bitmap_offset(col + i, row * 8 + line), byte)
            if attr is not None:
                self.add(MEMW, base + 0x1800 + row * 32 + col + i, attr)


def bitmap_offset(col, y):
    return ((y & 0xC0) << 5) | ((y & 0x07) << 8) | ((y & 0x38) << 2) | col


def two_frames(ops):
    """Wait until we are well into a new frame twice: the model detection
    needs two /INTs."""
    for t in (100, 200, 100, 200):
        ops.add(WAIT_T, t)


def border_program(ops, line_t):
    """One frame of border changes: stripes every 3 lines in the top border,
    blue through the screen, then fast loading-style stripes (a change every
    40 T-states, about 80 pixels) in the bottom border."""
    colour = 1
    for line in range(16, 64, 3):
        ops.add(WAIT_T, line * line_t)
        ops.add(OUT_, 0x00FE, colour)
        colour = colour % 7 + 1
    ops.add(WAIT_T, 64 * line_t)
    ops.add(OUT_, 0x00FE, 1)
    t = 258 * line_t
    flip = False
    while t < 300 * line_t:
        ops.add(WAIT_T, t)
        ops.add(OUT_, 0x00FE, 2 if flip else 6)
        flip = not flip
        t += 40
    ops.add(WAIT_T, 302 * line_t)
    ops.add(OUT_, 0x00FE, 1)


def raster_value(line):
    """The ULAplus colour the raster test gives the border on a line."""
    return (line * 37 + 11) & 0xFF


def raster_program(ops, line_t):
    """One frame of a ULAplus raster effect: border colour 0 is palette
    entry 8, rewritten at the start of every line 16-299."""
    for line in range(16, 300):
        ops.add(WAIT_T, line * line_t + 10)
        ops.add(OUT_, 0xFF3B, raster_value(line))


def check_raster(frame, line_t):
    """In the captured frame, the right border (x 700, T = line start + 149)
    of Spectrum line L is output rows 2L - 32 and 2L - 31: each must show the
    colour written at the start of line L."""
    w = lambda v: (v << 5) | (v << 2) | (v >> 1)
    bad = 0
    for line in range(20, 290):
        v = raster_value(line)
        b3 = ((v & 3) << 1) | (1 if v & 3 else 0)
        want = bytes((w((v >> 2) & 7), w(v >> 5), w(b3)))
        for y in (2 * line - 32, 2 * line - 31):
            got = frame[(y * 720 + 700) * 3:(y * 720 + 700) * 3 + 3]
            if got != want:
                if bad < 5:
                    print(f"FAIL raster line {line} (row {y}): {got.hex()} want {want.hex()}")
                bad += 1
    print(f"palette raster: {bad} rows wrong of {2 * 270}")
    return bad == 0


def capture(ops, number, line_t, program=None):
    """Capture the next whole output frame while the border program runs. The
    picture shows the border and palette of the last whole Spectrum frame,
    chosen up to 1.6 ms before its own frame starts, so two frames of the
    program run first: then whatever the phase, it shows a program frame."""
    for _ in range(2):
        (program or border_program)(ops, line_t)
    ops.add(CAPTURE, 0, number)
    for _ in range(3):
        (program or border_program)(ops, line_t)
    ops.add(WAIT_CAP)


def keys_in(ops):
    """IN from even ports with the PC link in control (the test bench holds
    ENTER and SYMBOL SHIFT): bits 0-4 the keys of the half-rows asked for,
    bit 6 EAR (0), bits 5 and 7 high."""
    ops.add(IN_, 0xBFFE, 0xBE)   # half-row 6: ENTER
    ops.add(IN_, 0x7FFE, 0xBD)   # half-row 7: SYMBOL SHIFT
    ops.add(IN_, 0x3FFE, 0xBC)   # both
    ops.add(IN_, 0xFEFE, 0xBF)   # half-row 0: nothing
    ops.add(IN_, 0x00FE, 0xBC)   # all half-rows


def test_48k():
    ops = Ops()
    two_frames(ops)
    ops.add(CHECK_128, 0, 0)
    keys_in(ops)

    # Attributes: white paper, black ink everywhere first
    for i in range(768):
        ops.add(MEMW, 0x5800 + i, 0x38)
    ops.write_text(0x4000, 11, 1, "ZX-TANG-HD", attr=0x0F)           # bright white on blue
    ops.write_text(0x4000, 6, 3, "SPECTRUM SCREEN ON HDMI", attr=0x30)
    # Colour bars: 8 papers across, normal on the left half of each, bright on the right
    for row in range(6, 14):
        for col in range(32):
            paper = col // 4
            bright = 0x40 if col % 4 >= 2 else 0
            ink = 7 - paper
            ops.add(MEMW, 0x5800 + row * 32 + col, bright | (paper << 3) | ink)
    # Diagonal lines in the bars' bitmap, so ink shows too (crosses the
    # screen's thirds: checks the bitmap layout)
    for y in range(48, 112):
        for col in range(32):
            ops.add(MEMW, 0x4000 + bitmap_offset(col, y), 0x80 >> (y % 8))
    ops.write_text(0x4000, 4, 16, "FLASH", attr=0x80 | 0x10 | 0x06)  # flashing yellow on red
    ops.write_text(0x4000, 12, 16, "NO FLASH", attr=0x10 | 0x06)
    ops.write_text(0x4000, 4, 20, "LOWER THIRD", attr=0x28)
    # Writes that must not reach the screen
    ops.add(MEMW, 0x5B00, 0xFF)          # just past the attributes
    for i in range(32):
        ops.add(MEMW, 0xC000 + i, 0xFF)  # 0xC000 on a 48K
        ops.add(MEMW, 0xD800 + i, 0x00)
    capture(ops, 0, 224)

    # ULAplus: palette on, 64 entries, read some back
    ops.add(OUT_, 0xBF3B, 0x40)          # mode group
    ops.add(OUT_, 0xFF3B, 0x01)          # palette on
    ops.add(IN_, 0xFF3B, 0x01)
    palette = []
    for i in range(64):
        clut, n = divmod(i, 16)
        # A rainbow per CLUT: GRB 332 with the CLUT number setting brightness
        g = (n * 3 + clut) % 8
        r = (7 - n // 2) if n < 8 else (n - 8)
        bl = (n + clut) % 4
        value = (g << 5) | (r << 2) | bl
        if n == 8:          # border colour 0 -> palette 8: keep it dark blue
            value = 0x02
        palette.append(value)
        ops.add(OUT_, 0xBF3B, i)
        ops.add(OUT_, 0xFF3B, value)
    for i in (0, 9, 17, 33, 63):
        ops.add(OUT_, 0xBF3B, i)
        ops.add(IN_, 0xFF3B, palette[i])
    ops.add(CHECK_PLUS, 0, 1)
    capture(ops, 1, 224)

    # ULAplus raster: a new border colour every line, which must land on its
    # own line of the picture (the palette writes are logged with their time)
    ops.add(OUT_, 0x00FE, 0)             # border colour 0 = palette entry 8
    ops.add(OUT_, 0xBF3B, 8)
    capture(ops, 2, 224, raster_program)
    return ops


def test_128k():
    ops = Ops()
    two_frames(ops)
    ops.add(CHECK_128, 0, 1)
    keys_in(ops)
    for i in range(768):
        ops.add(MEMW, 0x5800 + i, 0x38)
    ops.write_text(0x4000, 10, 10, "SCREEN FIVE", attr=0x0E)         # yellow on blue
    ops.add(OUT_, 0x7FFD, 0x07)          # bank 7 at 0xC000, still showing bank 5
    for i in range(768):
        ops.add(MEMW, 0xD800 + i, 0x20)  # green paper
    ops.write_text(0xC000, 10, 12, "SCREEN SEVEN", attr=0x22)        # red on green
    ops.add(OUT_, 0x7FFD, 0x0F)          # show bank 7
    capture(ops, 0, 228)
    ops.add(OUT_, 0x7FFD, 0x00)          # bank 0 at 0xC000, show bank 5
    ops.add(OUT_, 0x1FFD, 0x0F)          # +2A's other paging port: must not page
    for i in range(64):
        ops.add(MEMW, 0xC000 + i, 0xFF)  # bank 0: must not appear anywhere
        ops.add(MEMW, 0xD800 + i, 0x00)
    capture(ops, 1, 228)
    ops.add(OUT_, 0x7FFD, 0x20)          # lock paging (bank 5 shown)
    ops.add(OUT_, 0x7FFD, 0x0F)          # ignored: locked
    capture(ops, 2, 228)
    return ops


def run(name, ops, model128):
    work = OUT / name
    work.mkdir(parents=True, exist_ok=True)
    (work / "ops.hex").write_text("\n".join(f"{op:08X}" for op in ops) + "\n")
    sources = [RTL / "sim" / "tb_zxhd.v"] + sorted(p for p in RTL.glob("*.v") if p.name != "top.v")
    exe = OSS_CAD / "bin"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(exe), str(OSS_CAD / "lib"), env["PATH"]])
    subprocess.run([str(exe / "iverilog.exe"), "-g2012"] + os.environ.get("SIM_DEFS", "").split() + [ f"-Ptb.MODEL128={model128}",
                    "-o", str(work / "tb.vvp")] + [str(s) for s in sources], check=True, env=env)
    print(f"== {name}: {len(ops)} operations, simulating...", flush=True)
    result = subprocess.run([str(exe / "vvp.exe"), "-n", "tb.vvp"], cwd=work, env=env,
                            capture_output=True, text=True)
    (work / "out.txt").write_text(result.stdout)
    print("\n".join(l for l in result.stdout.splitlines() if "readmemh" not in l)[-3000:])
    if result.returncode:
        print(result.stderr)
    for raw in sorted(work.glob("frame*.rgb")):
        data = raw.read_bytes()
        if len(data) == 720 * 576 * 3:
            png = OUT / f"{name}-{raw.stem}.png"
            write_png(png, 720, 576, data)
            print(f"wrote {png}")
    ok = "0 errors" in result.stdout
    if name == "48k":
        ok &= check_raster((work / "frame2.rgb").read_bytes(), 224)
    return ok


def main():
    tests = sys.argv[1:] or ["48k", "128k"]
    ok = True
    for t in tests:
        if t == "48k":
            ok &= run("48k", test_48k(), 0)
        elif t == "128k":
            ok &= run("128k", test_128k(), 1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
