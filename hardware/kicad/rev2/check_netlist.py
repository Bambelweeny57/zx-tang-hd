"""Check the schematic's netlist (exported by kicad-cli) against the design's connection table,
and the Tang Nano header against the FPGA's pin file.

    python check_netlist.py

Exports the netlist with kicad-cli, then checks every pin of every part: the net it is on, and
that the pins meant to be unconnected are. The table is CONNECTIONS in gen_schematic.py. Then it
checks that every signal on the Tang Nano's J5 and J6 headers lands on the FPGA pin that
fpga/zxhd/zxhd_rev2.cst gives it.
"""
import os
import re
import subprocess
import sys
import tempfile

from sexp import parse, find, first, unq
from gen_schematic import CONNECTIONS, NC, NAME, HERE, STROBES

KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
CST = os.path.join(HERE, "..", "..", "..", "fpga", "zxhd", "zxhd_rev2.cst")

# Tang Nano 9K headers, pins 1-24: the FPGA pin on each (None: HDMI, power)
TANG_FPGA = {
    "J5": [38, 37, 36, 39, 25, 26, 27, 28, 29, 30, 33, 34, 40, 35, 41, 42, 51, 53, 54, 55,
           56, 57, None, None],
    "J6": [63, 86, 85, 84, 83, 82, 81, 80, 79, 77, 76] + [None] * 7 + [48, 49, 31, 32, None, None]}
SPARE = {"SPARE_76", "SPARE_85", "SPARE_84"}      # J7 only: no port in the .cst
# board net -> FPGA port name in the .cst
PORT = {f"SB{i}": f"sb[{i}]" for i in range(8)} | {
    "~{OE_AL}": "oe_al_n", "~{OE_AH}": "oe_ah_n", "~{OE_D}": "oe_d_n", "DIR_D": "dir_d",
    "L_~{IORQ}": "zx_iorq_n", "L_CLK": "zx_clk", "L_~{RD}": "zx_rd_n", "L_~{WR}": "zx_wr_n",
    "L_~{MREQ}": "zx_mreq_n", "L_~{M1}": "zx_m1_n", "L_~{INT}": "zx_int_n",
    "L_~{RESET}": "zx_reset_n",
    "~{DRV_ROMCS}": "drv_romcs_n", "~{DRV_NMI}": "drv_nmi_n", "~{DRV_RESET}": "drv_reset_n",
    "~{DRV_WAIT}": "drv_wait_n", "~{BTN_NMI}": "btn_nmi_n"}


def check_cst(pin_net):
    loc = {m.group(1): int(m.group(2)) for m in
           re.finditer(r'IO_LOC\s+"([^"]+)"\s+(\d+)', open(CST, encoding="utf-8").read())}
    errors = 0
    seen = set()
    for hdr, pins in TANG_FPGA.items():
        for i, fpga in enumerate(pins):
            net = pin_net.get((hdr, str(i + 1)))
            if fpga is None or net is None or net.startswith("unconnected-") or net in SPARE:
                continue
            port = PORT.get(net)
            seen.add(port)
            if port is None or loc.get(port) != fpga:
                errors += 1
                print(f"Tang {hdr} pin {i + 1} (FPGA {fpga}) carries {net}, but the .cst puts "
                      f"{port} on {loc.get(port)}")
    for sd in (38, 37, 36, 39):          # the Tang's own microSD slot: nothing of ours on them
        if any(hdr == "J5" and TANG_FPGA["J5"][int(p) - 1] == sd and not n.startswith("unconnected-")
               for (hdr, p), n in pin_net.items() if p.isdigit()):
            errors += 1
            print(f"FPGA pin {sd} (the Tang's microSD slot) is wired on this board")
    for port in set(PORT.values()) - seen:
        errors += 1
        print(f"{port} is in the .cst but not on the Tang Nano header")
    print(f"{len(seen)} FPGA pins checked against zxhd_rev2.cst, {errors} wrong")
    return errors


def main():
    out = os.path.join(tempfile.gettempdir(), NAME + ".net")
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out,
                    os.path.join(HERE, NAME + ".kicad_sch")], check=True, capture_output=True)
    net = parse(open(out, encoding="utf-8").read())[0]
    pin_net = {}
    for n in find(first(net, "nets"), "net"):
        name = unq(first(n, "name")[1]).lstrip("/")
        for node in find(n, "node"):
            ref = unq(first(node, "ref")[1])
            num = unq(first(node, "pin")[1])
            fn = first(node, "pinfunction")
            pin_net[(ref, num)] = name
            if fn:
                pin_net.setdefault((ref, unq(fn[1]).rsplit("_", 1)[0]), name)
    errors = 0
    checked = 0
    for ref, pins in CONNECTIONS.items():
        for pin, want in pins.items():
            got = pin_net.get((ref, pin))
            checked += 1
            if want == NC:
                ok = got is None or got.startswith("unconnected-")
            else:
                ok = got == want
            if not ok:
                errors += 1
                print(f"{ref} pin {pin}: on {got}, should be {want}")
    refs = {r for r, _ in pin_net}
    for r in sorted(refs - set(CONNECTIONS)):
        if not r.startswith("#"):
            errors += 1
            print(f"{r} is not in the table")
    print(f"{checked} pins checked, {errors} wrong")
    return errors + check_cst(pin_net)


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
