# zx-tang-hd – working notes for Claude

HDMI video and enhanced graphics for the **ZX Spectrum**, from a **Sipeed Tang Nano 9K** FPGA on a
board that plugs into the Spectrum's rear expansion port. The FPGA snoops the Z80 bus, keeps its
own copy of the screen, and draws the picture itself: HDMI out, the ULAplus 64-colour palette, and
later hi-def graphics and colour for existing games. The user's general preferences, machines and
workflow (branch + compare link, commit only when asked, tell before flashing) are in
`~/.claude/CLAUDE.md`.

Status (2026-12-20): open-source toolchain installed; the HDMI boot splash (`fpga/splash`,
720x576p50) works on the user's TV, loaded into SRAM from a standalone Tang Nano 9K. Spectrum
detection is untested (no bus interface yet). No schematic yet.

## Target hardware
- The user's ZX Spectrum 48K and 128K, PAL 50 Hz.
- Tang Nano 9K: Gowin GW1NR-9 (GW1NR-LV9QN88PC6/I5, nextpnr family GW1N-9C), 27 MHz crystal
  (pin 52), on-board HDMI connector, 64 Mbit PSRAM in the package, USB-JTAG (an FT2232-style
  BL702, VID:PID 0403:6010) for programming.
- Pins: LEDs 10, 11, 13-16 (active low) and the two buttons are in bank 3, which is **1.8 V**
  (`IO_TYPE=LVCMOS18`); the header and HDMI pins are 3.3 V. HDMI pairs (p,n): clock 69,68,
  D0 71,70, D1 73,72, D2 75,74. They only support emulated LVDS: `ELVDS_OBUF`, not `TLVDS_OBUF`
  (gowin_pack rejects that).
- The user built a Tang Nano 9K VDP for the JFF MSX1 before (TN-VDP), with the same 74LVC245s.
  The board's flash still holds the TN-VDP bitstream: load ours into SRAM only, never flash,
  unless the user asks. Where the TN-VDP files are is not known yet: ask before redoing pin
  assignments or bus wiring from scratch.

## Bus interface (see README "Level shifting")
- Four 74LVC245 at 3.3 V (5 V tolerant): 2 for A0-A15 and 1 for /MREQ, /IORQ, /RD, /WR, /M1,
  /RFSH, CLK + spare, all in only. 1 for D0-D7, both ways: /OE high by default, driven towards
  the Spectrum only during an I/O read of the ULAplus data port (`0xFF3B`), so it never fights
  the ULA or the Z80.
- Open question: whether the Tang Nano 9K has enough free pins for 32 bus signals plus HDMI.
- On the 48K the edge connector carries the CPU side of the data bus. The ULA's own screen fetches
  happen behind the isolating resistors and can't be seen there, so the screen has to be rebuilt
  from CPU writes, not by watching the ULA.

## Spectrum video facts
- Screen: bitmap `0x4000-0x57FF` (6144 bytes, the interleaved thirds/rows layout), attributes
  `0x5800-0x5AFF` (768 bytes: FLASH bit 7, BRIGHT bit 6, PAPER bits 5-3, INK bits 2-0).
- Snoop memory writes: /MREQ and /WR low, address in the screen range; data is valid while /WR is
  low.
- Border: bits 0-2 of an OUT to any even port (ULA decodes A0 = 0, usually `0xFE`).
- 48K: 3.5 MHz, 224 T-states x 312 lines = 69888 T per frame. 128K: 3.5469 MHz,
  228 T x 311 lines = 70908 T. FLASH swaps ink and paper every 16 frames.
- 128K paging: port `0x7FFD` (decoded A15 = 0, A1 = 0). Bits 0-2 RAM bank at `0xC000`, bit 3
  shows bank 7 instead of bank 5, bit 5 locks paging until reset. Bank 5 is always at `0x4000`,
  so the shadow copy must hold banks 5 and 7 and follow `0x7FFD` writes to know when writes to
  `0xC000-0xDAFF` land in a screen bank.
- The shadow screen starts empty; the ROM clears the screen at reset, and tape loads (including
  from TouchDuino) all go through CPU writes, so it stays in step.

## ULAplus
- Register select: `OUT (0xBF3B)`. Data: `OUT/IN (0xFF3B)` (readable, hence the bidirectional
  data '245).
- Register value: bits 7-6 group (00 = palette, 01 = mode), bits 5-0 the palette entry (0-63).
  Mode group data bit 0 turns the ULAplus palette on (0 = normal Spectrum colours).
- Palette entry: GRB 3-3-2 (G bits 7-5, R bits 4-2, B bits 1-0). Check the ULAplus spec for
  how the 2-bit blue is widened before writing the HDMI colour mapping.
- With the palette on, FLASH and BRIGHT pick one of four 16-entry CLUTs: ink =
  `(FLASH*2 + BRIGHT)*16 + INK`, paper = the same `+ 8 + PAPER`. There is no flashing. The border
  uses the CLUT 0 paper entries (`8 + border colour`).

## Video output
- The Spectrum is 50 Hz, so a 50 Hz HDMI mode avoids judder. The splash uses 720x576p50
  (CEA-861 mode 17: 864 x 625 total, H 12/64/68, V 5/5/39, both syncs negative), whose 27 MHz
  pixel clock matches the crystal. 1280x720p50 (74.25 MHz pixels) is still an option for later.
- Plain DVI (no data islands). rPLL 27 -> 135 MHz (IDIV 0, FBDIV 4, ODIV 4: VCO 540 MHz),
  CLKDIV /5 back to the 27 MHz pixel clock so the two are in phase, OSER10 per channel.
  Channel 0 blue + {vsync, hsync}, 1 green, 2 red.

## Code layout
- `fpga/blinky/`: toolchain check, walks a light along the LEDs.
- `fpga/splash/`: `top.v` (timing, LEDs), `hdmi_out.v` (clocks, serialisers), `tmds_encoder.v`,
  `splash.v` (the picture, drawn from the beam position), `zx_detect.v` (Spectrum CLK present?),
  `font.v` (generated), `splash.cst` (pins). Spectrum CLK is on pin 25 for now: provisional
  until the bus pin-out is decided.
- `tools/make_font.py`: writes `font.v` from ASCII-art glyphs (our own bold 8x8 font, only the
  characters the splash uses; add any new character there first).
- `tools/build.sh <design> [--load]`: yosys, nextpnr-himbaechel, gowin_pack into `build/`
  (git-ignored); `--load` puts it in SRAM with openFPGALoader.
- `tools/render_splash.py [out.png]`: simulates `splash.v` in iverilog and writes one frame to
  `docs/splash.png` (standard library only). Use it to check picture changes before loading.
- `tools/make_banner.py`: draws `docs/banner.png` (1280 x 440, README banner) from
  `docs/splash.png`. Needs Pillow: `pip install --target` into the scratch folder and set
  PYTHONPATH. Re-run both after changing the splash.

## Hi-def graphics (later, approach not decided)
- Aim: better graphics and colour for existing games without changing them, e.g. by recognising
  what a game writes to the screen and substituting replacement art from the PSRAM or flash.

## Tools
- Open-source flow, chosen 2026-12-20 (not Gowin EDA): OSS CAD Suite 2026-12-20 in
  `D:/Github/Tools/oss-cad-suite` (Yosys 0.72, nextpnr-himbaechel, gowin_pack, openFPGALoader
  1.2.0, iverilog, verilator, gtkwave). In bash put its `bin` and `lib` on PATH; the tools are
  Windows programs, so paths inside yosys scripts must be `D:/...`, not `/d/...` (`cygpath -m`).
  Downloads go in `D:/Github/Tools/_dl`.
- openFPGALoader needs the Tang Nano's USB interface 0 on the WinUSB driver (Zadig); with the
  stock FTDI driver it fails with "unable to open ftdi device".
- Programming the Tang Nano (SRAM or flash) is writing to hardware: tell the user first.
- KiCad for the PCB; FreeCAD for any case (see `~/.claude/CLAUDE.md`).
- No system Python: `~/.platformio/penv/Scripts/python.exe` for any helper scripts.
