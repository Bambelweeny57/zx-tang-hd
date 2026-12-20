# zx-tang-hd

**HDMI video and enhanced graphics for the ZX Spectrum, from a Tang Nano 9K FPGA on the expansion port.**

> Work in progress: nothing to build yet.

## The idea

A small board that plugs into the Spectrum's rear expansion port and carries a Sipeed Tang Nano 9K (Gowin GW1NR-9). The FPGA watches the Z80 bus, keeps its own copy of the screen as the CPU writes it, and draws the picture itself:

- **HDMI out:** a clean digital picture on a modern TV or monitor, instead of the RF or composite signal.
- **ULAplus palette:** 64 colours from a 256-colour range, programmed through ports `0xBF3B` (register select) and `0xFF3B` (data), so existing ULAplus software and patched games show more colour.
- **Hi-def graphics:** new screen modes and higher-resolution, higher-colour graphics that can be added to existing games.

## Planned

- [ ] Expansion-port interface: level shifting from the 5 V Spectrum bus to the FPGA's 3.3 V I/O
- [ ] Shadow screen memory, kept up to date by snooping writes to 0x4000-0x5AFF
- [ ] Spectrum frame timing (48K and 128K) and border colour from port 0xFE
- [ ] HDMI output, upscaled from the 256 x 192 screen and border
- [ ] ULAplus registers and palette
- [ ] Enhanced graphics modes for existing games
- [ ] PCB (KiCad) and case

## Licence

MIT: see [LICENSE](LICENSE).
