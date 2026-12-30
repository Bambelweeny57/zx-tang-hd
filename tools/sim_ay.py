"""Simulate the AY in fpga/zxhd (zx_ay.v through zx_audio.v) and measure it.

    ~/.platformio/penv/Scripts/python.exe tools/sim_ay.py

Runs fpga/zxhd/sim/tb_ay.v in Icarus Verilog: register writes for tones on
each channel, envelopes, noise and the 48K clock, 40 ms each, logging the
48 kHz stereo samples. For each scenario it prints the pitch (from rising
zero crossings), the peak-to-peak level of each side, and checks them
against what an AY-3-8912 gives. Exits 1 if any check fails.
Needs OSS CAD Suite (iverilog, vvp). Standard library only.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RTL = ROOT / "fpga" / "zxhd"
OUT = ROOT / "build" / "sim" / "ay"
OSS_CAD = Path(os.environ.get("OSS_CAD", "D:/Github/Tools/oss-cad-suite"))

AY128, AY48 = 1773447, 1750000
# scenario: (name, expected Hz or None, left level, right level) as "loud", "half", "off"
EXPECT = {
    0: ("A tone, period 424", AY128 / (16 * 424), "loud", "off"),
    1: ("C tone, period 100", AY128 / (16 * 100), "off", "loud"),
    2: ("B tone, period 212, vol 12", AY128 / (16 * 212), "half", "half"),
    3: ("envelope triangle, period 16", AY128 / (512 * 16), "loud", "off"),
    4: ("envelope sawtooth, period 16", AY128 / (256 * 16), "loud", "off"),
    5: ("envelope one decay, period 16", None, None, "off"),
    6: ("noise on A, period 1", None, "loud", "off"),
    7: ("48K: A tone, period 424", AY48 / (16 * 424), "loud", "off"),
}


def pitch(x):
    ups = [i + (-x[i]) / (x[i + 1] - x[i]) for i in range(len(x) - 1) if x[i] < 0 <= x[i + 1]]
    if len(ups) < 3:
        return None, len(ups)
    return 48000 * (len(ups) - 1) / (ups[-1] - ups[0]), len(ups)


def level(x):
    p2p = max(x) - min(x)
    return "loud" if p2p > 4000 else "half" if p2p > 1000 else "off" if p2p < 50 else "?"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OSS_CAD / "bin"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(exe), str(OSS_CAD / "lib"), env["PATH"]])
    sources = [RTL / "sim" / "tb_ay.v", RTL / "zx_audio.v", RTL / "zx_ay.v"]
    subprocess.run([str(exe / "iverilog.exe"), "-g2012", "-o", "tb.vvp"] + [str(s) for s in sources],
                   cwd=OUT, env=env, check=True)
    subprocess.run([str(exe / "vvp.exe"), "-n", "tb.vvp"], cwd=OUT, env=env, check=True,
                   stdout=subprocess.DEVNULL)

    scen, cur = {}, None
    for ln in open(OUT / "ay.txt"):
        p = ln.split()
        if p[0] == "S":
            cur = scen.setdefault(int(p[1]), ([], []))
        else:
            cur[0].append(int(p[0]))
            cur[1].append(int(p[1]))

    fails = 0
    for n, (name, hz, exp_l, exp_r) in EXPECT.items():
        l, r = scen[n]
        # skip the first 15 ms (the high-pass settling), except for the
        # one-shot decay, whose sound is all at the start
        lw, rw = (l[720:], r[720:]) if n != 5 else (l[200:], r[200:])
        f, crossings = pitch(rw if exp_r == "loud" and exp_l == "off" else lw)
        lev = (level(lw) if exp_l else None, level(rw))
        ok = lev == (exp_l, exp_r)
        if hz is not None:
            ok = ok and f is not None and abs(f / hz - 1) < 0.005
        if n == 6:
            ok = ok and crossings > 100          # noise: lots of crossings
        if n == 5:
            # the decay itself, then only the high-pass settling: no wiggles
            d = [b - a for a, b in zip(lw, lw[1:])]
            ok = ok and level(l[:200]) == "loud" and (all(v >= 0 for v in d) or all(v <= 0 for v in d))
        fails += not ok
        print("%d %-32s %s  pitch %s (want %s)  levels L %5d R %5d p-p" % (
            n, name, "ok  " if ok else "FAIL",
            "%.1f Hz" % f if f else "-", "%.1f" % hz if hz else "-",
            max(lw) - min(lw), max(rw) - min(rw)))
    print("failed:", fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
