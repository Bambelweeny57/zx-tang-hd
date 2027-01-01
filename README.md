![ZX-Tang-HD: HDMI video and ULAplus colour for the ZX Spectrum, from a Tang Nano 9K FPGA on the expansion port](docs/banner.png)

# zx-tang-hd

**HDMI video and enhanced graphics for the ZX Spectrum, from a Tang Nano 9K FPGA on the expansion port.**

> Work in progress: a rev 1 board is built and works on a ZX Spectrum 48K and a Harlequin 128K (Amstrad +2 ROM). Both show a clean HDMI picture, matching the machine's own screen pixel for pixel: the BASIC screens, the 128K menu, tape loading stripes, Manic Miner and Marauder. The test tape's FLASH, 128K screen paging (banks 5 and 7) and ULAplus tests (palette read-back and 64 colours) pass on both machines. The pass-through finger board hasn't been built.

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
sh tools/build.sh zxhd --flash    # the full design, into the Tang Nano's flash
```

The splash shows the build's version in its bottom right corner, so you can see which one is running.

The picture is 720 x 576 at 50 Hz over HDMI, with an AVI InfoFrame that tells the TV it's 4:3, so a TV on Auto aspect shows it the shape of the Spectrum's own PAL picture. The Spectrum's sound comes over HDMI too: the beeper, and the 128K's AY chip in ABC stereo (channel A left, C right, B in the middle). The FPGA has its own AY, which follows every write to the real one, with a gentle low-pass so its noise sits behind the tones as it does through a real 128K. `tools/sim_ay.py` checks it in simulation. `tools/sim_hdmi.py` simulates the HDMI transmitter and decodes every packet it sends.

## PC link

The Tang Nano's USB socket also carries a serial port, and `tools/link.py` uses it to control the Spectrum from a PC:

```
python tools/link.py screen shot.png          # the Spectrum's screen, read from the FPGA's copy
python tools/link.py type "J SYM+P SYM+P"     # type on the Spectrum's keyboard
python tools/link.py load MANIC.TAP           # LOAD "" and play a .tap or .tzx from the PC
python tools/link.py load MANIC.Z80           # a 48K .z80 or .sna snapshot, turned into a tape
python tools/link.py tap MANIC.SNA manic.tap  # write that tape, e.g. for a tape player
```

The FPGA can't take over the Spectrum's bus on this board. Instead, while `link.py` types or plays a tape, the FPGA answers the Spectrum's keyboard reads itself, with the keys it is told and the tape's signal on the EAR bit. The Spectrum's own ROM loads the tape, at normal tape speed, and custom loaders work too (Marauder's countdown loader did). A snapshot becomes a tape that loads with `LOAD ""` like any other, then puts back the game's registers and carries on where it left off.

That only works because the ULA sits behind resistors on the data bus on the 48K and the 128K (and the Harlequin clone), so the FPGA's answer wins without harm. **Don't use `key`, `type`, `load` or `play` on a +2A, +2B or +3**: there the gate array drives the bus directly.

## HD

HD smooths every game's graphics as it runs, with nothing to set up per game: the Spectrum's pixels are drawn at 2 x 2 with Scale2x (EPX), so staircase edges on text, sprites and loading screens become smooth diagonals and curves, in the game's own colours. HD is off at power-up; either button on the Tang Nano turns it on (LED 0 lights) and off, and so does the PC:

```
python tools/link.py hd on         # or hd off
python tools/link.py hd image      # a test card from the PSRAM over the screen (hd noimage: back)
python tools/link.py psram test    # write and read back 2048 words of the 8 MB PSRAM
```

`tools/sim_video.py` checks the picture against a Scale2x written in Python, pixel for pixel; `tools/sim_psram.py` simulates the PSRAM path against a model of its two HyperRAM dies.

## Test tapes

Three test programs in `spectrum/`, each a `.tap` that loads and runs with no typing (`LOAD ""`). They're assembled with [sjasmplus](https://github.com/z00m128/sjasmplus), run in that folder:

| Tape | Tests |
|---|---|
| `zxhd_test.tap` | FLASH, 128K screen paging (bank 5 and 7, including writes through 0xC000), ULAplus palette read-back and the palette on and off |
| `zxhd_plot.tap` | fills the screen pixel by pixel with the ROM's PLOT routine, top to bottom, again and again. Every line above the one being drawn must be solid: a missing pixel is a write the FPGA got wrong |
| `zxhd_pattern.tap` | writes every screen byte with a new value each pass, using four ways the Z80 can write (LD, LDIR, PUSH, INC) |
| `zxhd_ay.tap` | the AY sound: a tone on each channel alone (left, middle, right), a chord, a scale, a noise drum and an envelope buzz, each step named on the screen. Works on a 48K too: the FPGA's AY follows the program's OUTs, so it plays over HDMI with no AY fitted |

![The test tape's ULAplus test on the Harlequin 128K, captured from the HDMI output: 64 palette colours in four rows, and "READ-BACK OK A5"](docs/ulaplus-hdmi.png)

The ULAplus test on the Harlequin 128K, captured from the HDMI output. The palette is on, so the grid shows 64 colours (the Spectrum's own screen still shows its normal 8). "READ-BACK OK A5" means the Spectrum read palette entry 5 back from the FPGA.

The PLOT tape found the one real bug so far. A stray white pixel sometimes showed where black belonged, at the same place every time, on both machines. The shadow screen's block RAM was given its write strobe on the same clock as a new address. Sometimes one bit's RAM still saw the previous address, so the attribute byte the ROM writes next cleared a bit of the pixel byte just written. V0.3 sets the address and data a clock before the strobe; since then, thousands of PLOT screens on each machine have come out clean.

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

When the Z80 strobes a memory or I/O write, the FPGA (at 67.5 MHz) reads the three groups in turn, about 220 ns in all. It reads the data first, about 90 ns after /WR falls, because the Z80 only holds it while /WR is low (one T-state, about 282 ns on a 128K). Then it reads the address, which stays put for the whole cycle. For an `IN` from `0xFF3B` (ULAplus can read the palette back) it turns U3 round towards the Spectrum, and drives it only while /IORQ and /RD are low, so it never fights the ULA or the Z80. The pin assignments are in [`fpga/zxhd/zxhd.cst`](fpga/zxhd/zxhd.cst).

## Hardware

![The rev 1 main board from behind, as built: the Tang Nano 9K on turned-pin sockets across the top, the four 74LVC245s' DIP sockets, the edge socket along the bottom](hardware/kicad/zx-tang-hd-top.png)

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

Rev 1 of the main board is built and working, so far without the finger board. Fit the Tang Nano with round-pin female headers that match its pins. The first socket strips tried (8.5 mm tall) held it too loosely: it often failed to start, and could pop out under the HDMI cable's weight.

### Rev 2 (designed, not made)

![The rev 2 main board in KiCad's 3D view: the Tang Nano on its turned-pin sockets, USB-C at the left edge, four SMD '245s and U5 below it, the right-angle RESET and NMI buttons out of the right edge, J7 out of the left](hardware/kicad/rev2/zx-tang-hd-rev2-3d.png)

`hardware/kicad/rev2` has the same scripts for a rev 2 main board, the same size with the same edge socket, mounting holes and finger board:

- The Tang Nano sits on 3 mm turned-pin sockets with its USB-C end (and its microSD slot, underneath) flush with the left edge, so HDMI is inside the board. Its size and pin positions come from Sipeed's drawing and 3D model, which KiCad's 3D view shows on the board (`get_tang_model.py` fetches the model and repaints it in the real board's colours: black board and chips, metal connectors). Both boards show it, and the edge socket's model (`make_edge_model.py`, from the ZXEightyZON's ZX81 socket model with its ends cut open).
- The bus moves off FPGA pins 36-39, so the Tang Nano's own microSD slot can be used (pins in `fpga/zxhd/zxhd_rev2.cst`).
- The '245s are SMD (SOIC-20); everything else is still through-hole.
- A 74AHCT125 (U5, SOIC-14) lets the FPGA drive ROMCS, /NMI, /RESET and /WAIT. Taking ROMCS high turns the Spectrum's ROM off, so the FPGA can answer with its own ROM, DivMMC style: an NMI menu to load from the SD card or download from the PC.
- Right-angle RESET and NMI buttons poking out of the HDMI side, so nothing plugged in behind presses them, and a right-angle J7 with spare FPGA pins out of the USB side.

The firmware for the new features isn't written yet.

## Planned

- [x] HDMI output at 720 x 576, 50 Hz, with a boot splash
- [x] Expansion-port interface: four 74LVC245s, three of them sharing eight FPGA pins (see [Bus interface](#bus-interface)); simulated
- [x] Shadow screen memory, kept up to date by snooping writes to 0x4000-0x5AFF (and banks 5 and 7 on a 128K); simulated
- [x] Spectrum frame timing (48K and 128K) and border colour from port 0xFE; simulated
- [x] Spectrum picture over HDMI, 256 x 192 doubled to 512 x 384, with the border; simulated
- [x] ULAplus registers and palette, with read-back; simulated
- [x] PCBs (KiCad): main board and pass-through finger board
- [x] Build the main board and try it on a 48K and a 128K (Harlequin)
- [x] Test tapes, and the stray-pixel fix they found (V0.3)
- [x] FLASH, screen paging and ULAplus on real hardware (`zxhd_test.tap`)
- [x] +2A/+2B/+3: 0x7FFD decoded as those machines do, so their 0x1FFD port doesn't page (V0.4; simulated)
- [ ] Try it on a +2A/+2B
- [ ] Build the finger board
- [ ] Case
- [x] HDMI with an AVI InfoFrame (4:3 flag) and the beeper's sound (V0.5)
- [x] The 128K's AY sound chip over HDMI, in stereo (V0.8)
- [x] PC link over USB: screen grabs, typing, tapes and 48K snapshots loaded from the PC (V0.9)
- [ ] 128K snapshots through the PC link
- [x] PSRAM, and a full-colour picture from it over HDMI, switched by button or PC (V1.1)
- [x] HD: Scale2x smoothing for every game, switched by button or PC (V1.2)
- [x] Border and ULAplus palette changes replayed at their exact T-state, so raster colour effects stand still (V1.3)
- [ ] More HD: colour clash correction, 1280x720 with Scale3x

## Licence

MIT: see [LICENSE](LICENSE).
