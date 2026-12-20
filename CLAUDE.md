# zx-tang-hd – working notes for Claude

HDMI video and enhanced graphics for the **ZX Spectrum**, from a **Sipeed Tang Nano 9K** FPGA on a
board that plugs into the Spectrum's rear expansion port. The FPGA snoops the Z80 bus, keeps its
own copy of the screen, and draws the picture itself: HDMI out, the ULAplus 64-colour palette, and
later hi-def graphics and colour for existing games. The user's general preferences, machines and
workflow (branch + compare link, commit only when asked, tell before flashing) are in
`~/.claude/CLAUDE.md`.

Status (2026-12-20): placeholder README and MIT licence only. No HDL, schematic or toolchain yet.

## Target hardware
- The user's ZX Spectrum 48K and 128K, PAL 50 Hz.
- Tang Nano 9K: Gowin GW1NR-9 (GW1NR-LV9QN88PC6/I5), 27 MHz crystal, on-board HDMI connector,
  64 Mbit PSRAM in the package, USB-JTAG for programming. 3.3 V I/O.
- The user built a Tang Nano 9K VDP for the JFF MSX1 before, with the same 74LVC245s. Where its
  files are is not known yet: ask before redoing pin assignments or bus wiring from scratch.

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

## Video output (to decide)
- The Spectrum is 50 Hz, so a 50 Hz HDMI mode avoids judder: 720x576p50 has a 27 MHz pixel clock,
  the same as the Tang Nano's crystal. 1280x720p50 (74.25 MHz pixels) is the other candidate.
- The Gowin parts make TMDS with the rPLL and OSER10 serialisers (pixel clock x 5 for DDR).

## Hi-def graphics (later, approach not decided)
- Aim: better graphics and colour for existing games without changing them, e.g. by recognising
  what a game writes to the screen and substituting replacement art from the PSRAM or flash.

## Tools
- No FPGA toolchain installed yet. Options: Gowin EDA (Education edition, the vendor tools) or
  the open-source flow (Yosys + nextpnr-himbaechel + openFPGALoader, e.g. from OSS CAD Suite).
  Ask the user which before installing anything. Downloads go in `D:/Github/Tools/_dl`.
- Programming the Tang Nano (SRAM or flash) is writing to hardware: tell the user first.
- KiCad for the PCB; FreeCAD for any case (see `~/.claude/CLAUDE.md`).
- No system Python: `~/.platformio/penv/Scripts/python.exe` for any helper scripts.
