"""Renders one frame of the splash screen to docs/splash.png by simulating
fpga/splash/splash.v in Icarus Verilog (from OSS CAD Suite).

    ~/.platformio/penv/Scripts/python.exe tools/render_splash.py [out.png]

Use it to check a change to the picture before loading it on the board.
Needs only the standard library (the PNG is written by hand).
"""

import os
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

W, H = 720, 576
ROOT = Path(__file__).resolve().parent.parent
SPLASH = ROOT / "fpga" / "splash"
OSS_CAD = Path(os.environ.get("OSS_CAD", "D:/Github/Tools/oss-cad-suite"))

TESTBENCH = """
module tb;
  reg clk = 0; reg [9:0] x = 0, y = 0;
  wire [7:0] r, g, b;
  splash dut(.clk(clk), .x(x), .y(y), .r(r), .g(g), .b(b));
  integer f, i, j;
  initial begin
    f = $fopen("%(raw)s", "wb");
    for (j = 0; j < %(h)d; j = j + 1)
      for (i = 0; i < %(w)d; i = i + 1) begin
        x = i; y = j; #1 clk = 1; #1 clk = 0;
        $fwrite(f, "%%c%%c%%c", r, g, b);
      end
    $fclose(f); $finish;
  end
endmodule
"""


def write_png(path, w, h, rgb):
    rows = b"".join(b"\0" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b""))


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "splash.png"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(OSS_CAD / "bin"), str(OSS_CAD / "lib"), env["PATH"]])

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        raw = tmp / "frame.rgb"
        (tmp / "tb.v").write_text(TESTBENCH % {"raw": raw.as_posix(), "w": W, "h": H})
        subprocess.run([str(OSS_CAD / "bin" / "iverilog.exe"), "-g2012", "-I", str(SPLASH), "-o", str(tmp / "tb.vvp"),
                        str(tmp / "tb.v"), str(SPLASH / "splash.v")], check=True, env=env)
        subprocess.run([str(OSS_CAD / "bin" / "vvp.exe"), "-n", str(tmp / "tb.vvp")], check=True, env=env,
                       stdout=subprocess.DEVNULL)
        rgb = raw.read_bytes()

    assert len(rgb) == W * H * 3, len(rgb)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_png(out, W, H, rgb)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
