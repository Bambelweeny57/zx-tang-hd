![ZX-Tang-HD: HDMI video and ULAplus colour for the ZX Spectrum, from a Tang Nano 9K FPGA on the expansion port](docs/banner.png)

# zx-tang-hd

**HDMI video and enhanced graphics for the ZX Spectrum, from a Tang Nano 9K FPGA on the expansion port.**

> Work in progress: the HDMI output and boot splash work on a standalone Tang Nano 9K. The Spectrum bus interface isn't built yet.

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

`--load` lasts until the board is powered off, and leaves whatever is in its flash alone. On Windows, openFPGALoader needs the Tang Nano's USB interface 0 switched to the WinUSB driver with [Zadig](https://zadig.akeo.ie/) first. `fpga/blinky` is a simpler design for checking the tools and the board.

## Level shifting

The Spectrum's bus is 5 V and the FPGA's I/O is 3.3 V, so four 74LVC245 octal bus transceivers sit between the expansion port and the Tang Nano 9K (the same parts as in an earlier Tang Nano 9K VDP build for an MSX).

- Powered from the Tang Nano's 3.3 V, the 74LVC245's pins accept 5 V, so Spectrum signals can come straight in.
- Its 3.3 V high output is well above the 2.0 V the Spectrum's chips need to read a 1, so it can drive the Spectrum's bus directly.

| Signals | Count | Direction | 74LVC245 |
|---|---|---|---|
| A0-A15 | 16 | Spectrum to FPGA | 2, with DIR and /OE tied |
| D0-D7 | 8 | both ways | 1, with DIR and /OE driven by the FPGA |
| /MREQ, /IORQ, /RD, /WR, /M1, /RFSH, CLK, spare | 8 | Spectrum to FPGA | 1, with DIR and /OE tied |

The data bus has to work both ways because ULAplus software can read the palette back from port `0xFF3B`. Its 74LVC245 is normally switched off (/OE high), and the FPGA turns it on towards the Spectrum only during an I/O read of `0xFF3B` (/IORQ and /RD low), so it never fights the ULA or the Z80 for the bus.

Still to check: that the Tang Nano 9K has enough free pins for all 32 bus signals once HDMI is wired up.

## Planned

- [ ] Expansion-port interface: four 74LVC245s between the 5 V Spectrum bus and the FPGA's 3.3 V I/O (see [Level shifting](#level-shifting))
- [ ] Shadow screen memory, kept up to date by snooping writes to 0x4000-0x5AFF
- [ ] Spectrum frame timing (48K and 128K) and border colour from port 0xFE
- [x] HDMI output at 720 x 576, 50 Hz, with a boot splash
- [ ] Spectrum picture over HDMI, upscaled from the 256 x 192 screen and border
- [ ] ULAplus registers and palette
- [ ] Enhanced graphics modes for existing games
- [ ] PCB (KiCad) and case

## Licence

MIT: see [LICENSE](LICENSE).
