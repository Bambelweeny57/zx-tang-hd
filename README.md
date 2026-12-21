![ZX-Tang-HD: HDMI video and ULAplus colour for the ZX Spectrum, from a Tang Nano 9K FPGA on the expansion port](docs/banner.png)

# zx-tang-hd

**HDMI video and enhanced graphics for the ZX Spectrum, from a Tang Nano 9K FPGA on the expansion port.**

> Work in progress: the HDMI output and boot splash work on a standalone Tang Nano 9K. The Spectrum bus interface (`fpga/zxhd`) is written and passes simulation, and the PCBs are laid out, but none of it has been built or tried on a Spectrum yet.

## The idea

A small board that plugs into the Spectrum's rear expansion port and carries a Sipeed Tang Nano 9K (Gowin GW1NR-9). The FPGA watches the Z80 bus, keeps its own copy of the screen as the CPU writes it, and draws the picture itself:

- **HDMI out:** a clean digital picture on a modern TV or monitor, instead of the RF or composite signal.
- **ULAplus palette:** 64 colours from a 256-colour range, programmed through ports `0xBF3B` (register select) and `0xFF3B` (data), so existing ULAplus software and patched games show more colour.
- **Hi-def graphics:** new screen modes and higher-resolution, higher-colour graphics that can be added to existing games.

## Boot splash

![The boot splash: ZX-TANG-HD in white, a cyan subtitle and the Spectrum stripes on black](docs/splash.png)

The first design on the Tang Nano 9K. It sends 720 x 576 at 50 Hz (the PAL-rate HDMI mode, a good match for the Spectrum's 50 Hz) and shows this splash until it sees the Spectrum's clock on the expansion port. The picture is drawn from the beam position as it goes, with no frame buffer, in a bold 8x8 font of our own.

The image above is a frame rendered by simulating the design (`tools/render_splash.py`); it looks the same on the TV.

## Building

Uses the open-source FPGA tools from [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) (Yosys, nextpnr-himbaechel, gowin_pack and openFPGALoader), from Git Bash:

```sh
sh tools/build.sh splash          # writes build/splash.fs
sh tools/build.sh splash --load   # and loads it into the FPGA's SRAM
```

`--load` lasts until the board is powered off, and leaves whatever is in its flash alone; `--flash` writes it to the flash instead, so it starts at power-on. On Windows, openFPGALoader needs the Tang Nano's USB interface 0 switched to the WinUSB driver with [Zadig](https://zadig.akeo.ie/) first. `fpga/blinky` is a simpler design for checking the tools and the board.

`fpga/zxhd` is the full design: the bus interface, the shadow screen, border and ULAplus, and the Spectrum picture over HDMI (with the splash until a Spectrum is seen). `tools/sim_zxhd.py` runs it in Icarus Verilog against a model Z80 and the '245s, for a 48K and a 128K, and writes the frames it draws to `build/sim/*.png`:

```sh
python tools/sim_zxhd.py 48k 128k
```

## Bus interface

The Spectrum's bus is 5 V and the FPGA's I/O is 3.3 V, so four 74LVC245 octal bus transceivers sit between the expansion port and the Tang Nano 9K (the same parts as in an earlier Tang Nano 9K VDP build for an MSX).

- Powered from the Tang Nano's 3.3 V, the 74LVC245's pins accept 5 V, so Spectrum signals can come straight in.
- Its 3.3 V high output is well above the 2.0 V the Spectrum's chips need to read a 1, so it can drive the Spectrum's bus directly.

The Tang Nano doesn't have 32 spare 3.3 V pins next to its HDMI, so the address and data '245s share eight FPGA pins (SB0-SB7) and are switched on one at a time:

| Signals | 74LVC245 | FPGA side |
|---|---|---|
| /IORQ, /RD, /WR, /MREQ, /M1, /INT, /RESET, CLK | U4, always on | 8 pins of their own |
| A0-A7 | U1, /OE from the FPGA | SB0-SB7 |
| A8-A15 | U2, /OE from the FPGA | SB0-SB7 |
| D0-D7 | U3, /OE and DIR from the FPGA | SB0-SB7 |

When the Z80 strobes a memory or I/O write, the FPGA (at 67.5 MHz) reads the three groups in turn, about 220 ns in all, well inside the Z80's write strobe (at least 286 ns). For an `IN` from `0xFF3B` (ULAplus can read the palette back) it turns U3 round towards the Spectrum, and drives it only while /IORQ and /RD are low, so it never fights the ULA or the Z80. The pin assignments are in [`fpga/zxhd/zxhd.cst`](fpga/zxhd/zxhd.cst).

## Hardware

![The main board from behind: the Tang Nano 9K's sockets across the top, four 74LVC245s, the edge socket along the bottom](hardware/kicad/zx-tang-hd-top.png)

Two 2-layer boards, all through-hole, in `hardware/kicad` (KiCad 10):

- **Main board** (75 x 72 mm) stands upright behind the Spectrum. A through-hole 2x28 edge socket goes through it, mouth towards the Spectrum; everything else is on the back: the Tang Nano 9K across the top on two 1x24 sockets (chip side out, USB-C out of one side, HDMI the other), the four '245s in DIP-20 sockets, and a 1N5817 that feeds the Tang Nano from the Spectrum's 5 V. The '245s run from the Tang Nano's 3.3 V.
- **Pass-through finger board** (71 x 32 mm): the edge socket's tails come out of the back of the main board and are bent onto pads on this board, one row on each side. It carries every pin of the Spectrum's edge straight on to its own fingers (slot at position 5), far enough back to clear a case, for whatever else plugs into the Spectrum.

The boards are made by scripts, so the netlist, the FPGA pins and the layout stay in step:

| Script | Does |
|---|---|
| `gen_schematic.py` | the schematic, from its connection table |
| `check_netlist.py` | checks KiCad's netlist against the table, and the Tang Nano header against `zxhd.cst` |
| `gen_pcb.py` | places the main board's parts (and draws the edge socket's footprint); `--signature` only lays out the name, link and Submeson Brain logo on the side facing the Spectrum |
| `route_pcb.py` | routes it with [Freerouting](https://github.com/freerouting/freerouting), pours ground, runs DRC |
| `gen_fingers.py` | draws the finger board |
| `export_fab.py` | Gerbers and drill files for both boards, in `fab/` |

`gen_schematic.py` and `check_netlist.py` run in any Python; the others need KiCad's own (`C:/Program Files/KiCad/10.0/bin/python.exe`). Both boards pass KiCad's DRC.

## Planned

- [x] HDMI output at 720 x 576, 50 Hz, with a boot splash
- [x] Expansion-port interface: four 74LVC245s, three of them sharing eight FPGA pins (see [Bus interface](#bus-interface)); simulated
- [x] Shadow screen memory, kept up to date by snooping writes to 0x4000-0x5AFF (and banks 5 and 7 on a 128K); simulated
- [x] Spectrum frame timing (48K and 128K) and border colour from port 0xFE; simulated
- [x] Spectrum picture over HDMI, 256 x 192 doubled to 512 x 384, with the border; simulated
- [x] ULAplus registers and palette, with read-back; simulated
- [x] PCBs (KiCad): main board and pass-through finger board
- [ ] Build the boards and try it on a 48K and a 128K
- [ ] Case
- [ ] Enhanced graphics modes for existing games

## Licence

MIT: see [LICENSE](LICENSE).
