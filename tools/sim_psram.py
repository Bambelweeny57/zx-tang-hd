"""Simulate the PSRAM path (zx_link, zx_hd, zx_psram) and check it.

    ~/.platformio/penv/Scripts/python.exe tools/sim_psram.py

Runs fpga/zxhd/sim/tb_psram.v in Icarus Verilog against a model of the two
HyperRAM dies: PSRAM writes and reads over the serial line as tools/link.py
sends them, a configuration register read, then HD on and every pixel of the
test image drawn from the PSRAM. Exits 1 if anything fails.
Needs OSS CAD Suite (iverilog, vvp). Standard library only.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RTL = ROOT / "fpga" / "zxhd"
OUT = ROOT / "build" / "sim" / "psram"
OSS_CAD = Path(os.environ.get("OSS_CAD", "D:/Github/Tools/oss-cad-suite"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OSS_CAD / "bin"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(exe), str(OSS_CAD / "lib"), env["PATH"]])
    sources = [RTL / "sim" / "tb_psram.v", RTL / "zx_link.v", RTL / "zx_hd.v", RTL / "zx_psram.v",
               RTL / "ram_2c.v"]
    subprocess.run([str(exe / "iverilog.exe"), "-g2012", "-o", "tb.vvp"] + [str(s) for s in sources],
                   cwd=OUT, env=env, check=True)
    out = subprocess.run([str(exe / "vvp.exe"), "-n", "tb.vvp"], cwd=OUT, env=env, check=True,
                         capture_output=True, text=True).stdout
    print(out.strip())
    return 0 if "PASS" in out and "FAIL" not in out else 1


if __name__ == "__main__":
    sys.exit(main())
