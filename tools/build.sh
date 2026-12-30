#!/bin/sh
# Build a design for the Tang Nano 9K with the open-source flow (OSS CAD Suite).
#
#   tools/build.sh splash          # or blinky: writes build/<design>.fs
#   tools/build.sh splash --load   # build, then load into the FPGA's SRAM
#   tools/build.sh splash --flash  # build, then write it to the board's flash
#
# --load lasts until power-off: the board's flash (and whatever bitstream is
# in it) is left alone. --flash replaces the bitstream in flash, so the design
# starts at every power-up: only use it on a Tang Nano that is ours to wipe.
#
# Needs OSS CAD Suite in D:/Github/Tools/oss-cad-suite (or set OSS_CAD), and
# for --load the Tang Nano's USB interface 0 on the WinUSB driver (Zadig).
set -e

design=$1
[ -n "$design" ] || { echo "usage: $0 <design> [--load | --flash]"; exit 1; }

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

# The design's own files plus the shared ones in fpga/common (font.v is
# included by splash.v, not compiled on its own).
common="$root/fpga/common"
sources="$(ls *.v | tr '\n' ' ') $(ls "$common"/*.v | grep -v '/font\.v$' | tr '\n' ' ')"

echo "== yosys: synthesis"
yosys -q -l "$out/$design-yosys.log" \
    -p "read_verilog -I. -I$common $sources; synth_gowin -top top -json $out/$design.json"

echo "== nextpnr: place and route"
# A design's clocks.py, if it has one, gives nextpnr the real clock frequencies
clocks=""
[ -f clocks.py ] && clocks="--pre-pack clocks.py"
# Some placements leave the 135 MHz serial clock off the dedicated route into
# the CLKDIV that makes the pixel clock, which can skew the two (warning
# "Failed to route net 'clk_ser' ... using dedicated routing"). Try the next
# seed until it routes properly. A placement can also just miss a clock's
# frequency (nextpnr then fails with "FAIL at"): try the next seed for that too.
seed=1
while :; do
    nextpnr-himbaechel -q -l "$out/$design-pnr.log" \
        --json "$out/$design.json" --write "$out/$design-pnr.json" \
        --device GW1NR-LV9QN88PC6/I5 --vopt family=GW1N-9C --vopt cst="$design.cst" \
        --seed $seed $clocks || true
    if grep -q "FAIL at" "$out/$design-pnr.log"; then
        echo "   seed $seed: $(grep -o "clock *'[^']*': [0-9.]* MHz (FAIL" "$out/$design-pnr.log" | head -1), trying another"
    elif grep -q "Failed to route net 'clk_ser'" "$out/$design-pnr.log"; then
        echo "   seed $seed: clk_ser not on dedicated routing, trying another"
    elif [ -s "$out/$design-pnr.json" ] && grep -q "Max frequency" "$out/$design-pnr.log"; then
        break
    else
        echo "nextpnr failed: see $out/$design-pnr.log"; exit 1
    fi
    seed=$((seed + 1))
    [ $seed -le 10 ] || { echo "no seed in 1-10 met timing and routed clk_ser properly"; exit 1; }
done
echo "   seed $seed"
grep -E "Max frequency for clock|Info: +(LUT4|DFF|OSER10|rPLL)" "$out/$design-pnr.log" | sed 's/^Info: */   /' || true

echo "== gowin_pack: bitstream"
gowin_pack -d GW1N-9C -o "$out/$design.fs" "$out/$design-pnr.json"
echo "   $out/$design.fs"

if [ "$2" = "--load" ]; then
    echo "== openFPGALoader: loading into SRAM (not flash)"
    openFPGALoader -b tangnano9k "$out/$design.fs"
elif [ "$2" = "--flash" ]; then
    echo "== openFPGALoader: writing to flash (replaces what is there)"
    openFPGALoader -b tangnano9k -f "$out/$design.fs"
fi
