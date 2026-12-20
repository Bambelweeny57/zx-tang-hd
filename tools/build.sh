#!/bin/sh
# Build a design for the Tang Nano 9K with the open-source flow (OSS CAD Suite).
#
#   tools/build.sh splash          # or blinky: writes build/<design>.fs
#   tools/build.sh splash --load   # build, then load into the FPGA's SRAM
#
# --load lasts until power-off: the board's flash (and whatever bitstream is
# in it) is left alone. Flash writes are deliberately not offered here.
#
# Needs OSS CAD Suite in D:/Github/Tools/oss-cad-suite (or set OSS_CAD), and
# for --load the Tang Nano's USB interface 0 on the WinUSB driver (Zadig).
set -e

design=$1
[ -n "$design" ] || { echo "usage: $0 blinky|splash [--load]"; exit 1; }

root=$(cd "$(dirname "$0")/.." && pwd)
# The tools are Windows programs: give them D:/... paths, not Git Bash /d/...
command -v cygpath >/dev/null && root=$(cygpath -m "$root")
src="$root/fpga/$design"
out="$root/build"
[ -d "$src" ] || { echo "no design at fpga/$design"; exit 1; }

OSS_CAD=${OSS_CAD:-/d/Github/Tools/oss-cad-suite}
export PATH="$OSS_CAD/bin:$OSS_CAD/lib:$PATH"
# apicula (gowin_pack) warns about optional Python speed-ups it can't find
export PYTHONWARNINGS=ignore

mkdir -p "$out"
cd "$src"

echo "== yosys: synthesis"
yosys -q -l "$out/$design-yosys.log" \
    -p "read_verilog -I. $(ls *.v | grep -v '^font\.v$' | tr '\n' ' '); synth_gowin -top top -json $out/$design.json"

echo "== nextpnr: place and route"
nextpnr-himbaechel -q -l "$out/$design-pnr.log" \
    --json "$out/$design.json" --write "$out/$design-pnr.json" \
    --device GW1NR-LV9QN88PC6/I5 --vopt family=GW1N-9C --vopt cst="$design.cst"
grep -E "Max frequency for clock|Info: +(LUT4|DFF|OSER10|rPLL)" "$out/$design-pnr.log" | sed 's/^Info: */   /' || true

echo "== gowin_pack: bitstream"
gowin_pack -d GW1N-9C -o "$out/$design.fs" "$out/$design-pnr.json"
echo "   $out/$design.fs"

if [ "$2" = "--load" ]; then
    echo "== openFPGALoader: loading into SRAM (not flash)"
    openFPGALoader -b tangnano9k "$out/$design.fs"
fi
