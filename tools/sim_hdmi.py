"""Simulate fpga/common/hdmi_tx.v and decode what it sends.

    ~/.platformio/penv/Scripts/python.exe tools/sim_hdmi.py

Runs fpga/common/sim/tb_hdmi_tx.v (two frames of 720x576p50 with a test
tone) in Icarus Verilog, logs every channel's 10-bit character, then:
- shows the blanking of a few lines as character kinds (c = control code,
  t = TERC4 nibble, v = anything else: video or a guard band word),
- reassembles every data-island packet, checks its BCH ECC, and prints the
  InfoFrames and the clock regeneration packet,
- counts the audio samples (960 a frame for 48 kHz) and the block starts.
Needs OSS CAD Suite (iverilog, vvp). Standard library only.
"""
import collections
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMON = ROOT / "fpga" / "common"
OUT = ROOT / "build" / "sim" / "hdmi"
OSS_CAD = Path(os.environ.get("OSS_CAD", "D:/Github/Tools/oss-cad-suite"))

CTL = {0b1101010100: 0, 0b0010101011: 1, 0b0101010100: 2, 0b1010101011: 3}
T4 = [0b1010011100, 0b1001100011, 0b1011100100, 0b1011100010, 0b0101110001, 0b0100011110,
      0b0110001110, 0b0100111100, 0b1011001100, 0b0100111001, 0b0110011100, 0b1011000110,
      0b1010001110, 0b1001110001, 0b0101100011, 0b1011000011]
TER = {v: i for i, v in enumerate(T4)}


def ecc(bits):
    """BCH parity as hdmi_tx computes it (G(x) = 1 + x^6 + x^7 + x^8)."""
    e = 0
    for b in bits:
        e = (e >> 1) ^ (0x83 if ((e & 1) ^ b) else 0)
    return [(e >> j) & 1 for j in range(8)]


def kind(sym):
    if sym in CTL:
        return "c%d" % CTL[sym]
    if sym in TER:
        return "t%X" % TER[sym]
    return "v"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OSS_CAD / "bin"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(exe), str(OSS_CAD / "lib"), env["PATH"]])
    sources = [COMMON / "sim" / "tb_hdmi_tx.v", COMMON / "sim" / "gowin_stubs.v",
               COMMON / "hdmi_tx.v", COMMON / "tmds_encoder.v"]
    subprocess.run([str(exe / "iverilog.exe"), "-g2012", "-o", "tb.vvp"] + [str(s) for s in sources],
                   cwd=OUT, env=env, check=True)
    subprocess.run([str(exe / "vvp.exe"), "-n", "tb.vvp"], cwd=OUT, env=env, check=True,
                   stdout=subprocess.DEVNULL)

    chars = {}
    for ln in open(OUT / "sym.txt"):
        h, v, a, b, c = ln.split()
        chars[(int(v), int(h))] = (int(a, 16), int(b, 16), int(c, 16))

    for v in (0, 100, 583):
        out, prev = [], None
        for h in range(716, 864):
            s = chars.get((v, h))
            if not s:
                continue
            k = "/".join(kind(x) for x in s)
            if k != prev and not (k.startswith("t") and prev and prev.startswith("t")):
                out.append("%d:%s" % (h, k))
            prev = k
        print("line %3d blanking:" % v, " ".join(out))

    def packet(v, h0):
        hdr, sub = [], [[] for _ in range(4)]
        for i in range(32):
            t0, t1, t2 = (TER[x] for x in chars[(v, h0 + i)])
            hdr.append((t0 >> 2) & 1)
            for k in range(4):
                sub[k] += [(t1 >> k) & 1, (t2 >> k) & 1]
        ok = hdr[24:] == ecc(hdr[:24]) and all(s[56:] == ecc(s[:56]) for s in sub)
        hb = [sum(hdr[8 * j + i] << i for i in range(8)) for j in range(3)]
        sb = [[sum(s[8 * j + i] << i for i in range(8)) for j in range(7)] for s in sub]
        return ok, hb, sb

    bad, kinds, samples, blocks, shown = 0, collections.Counter(), 0, 0, set()
    for v in range(625):
        for h0 in (734, 782):
            ok, hb, sb = packet(v, h0)
            bad += not ok
            kinds[hb[0]] += 1
            if hb[0] == 0x02:
                samples += bin(hb[1] & 15).count("1")
                blocks += bin(hb[2] >> 4).count("1")
            elif hb[0] not in shown and hb[0] != 0:
                shown.add(hb[0])
                print("packet %02X on line %d: HB %s  SB0 %s" % (hb[0], v, " ".join("%02X" % x for x in hb),
                                                                 " ".join("%02X" % x for x in sb[0])))
    print("packets with ECC errors:", bad, "of", sum(kinds.values()))
    print("packet types (HB0: count):", {("%02X" % k): n for k, n in sorted(kinds.items())})
    print("audio samples in one frame:", samples, "(960 at 48 kHz), block starts:", blocks)
    return 1 if bad or samples != 960 else 0


if __name__ == "__main__":
    sys.exit(main())
