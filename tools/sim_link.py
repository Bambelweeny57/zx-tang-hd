"""Simulate the PC link (fpga/zxhd/zx_link.v) and check it.

    ~/.platformio/penv/Scripts/python.exe tools/sim_link.py

Runs fpga/zxhd/sim/tb_link.v in Icarus Verilog: commands over the serial
line as tools/link.py sends them, checking the replies, a screen and palette
read, the key matrix and the tape pulses on EAR. Exits 1 if anything fails.
Needs OSS CAD Suite (iverilog, vvp). Standard library only.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RTL = ROOT / "fpga" / "zxhd"
OUT = ROOT / "build" / "sim" / "link"
OSS_CAD = Path(os.environ.get("OSS_CAD", "D:/Github/Tools/oss-cad-suite"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OSS_CAD / "bin"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(exe), str(OSS_CAD / "lib"), env["PATH"]])
    sources = [RTL / "sim" / "tb_link.v", RTL / "zx_link.v", RTL / "ram_2c.v"]
    subprocess.run([str(exe / "iverilog.exe"), "-g2012", "-o", "tb.vvp"] + [str(s) for s in sources],
                   cwd=OUT, env=env, check=True)
    out = subprocess.run([str(exe / "vvp.exe"), "-n", "tb.vvp"], cwd=OUT, env=env, check=True,
                         capture_output=True, text=True).stdout
    print(out.strip())
    return 0 if "PASS" in out and "FAIL" not in out else 1


if __name__ == "__main__":
    sys.exit(main())
