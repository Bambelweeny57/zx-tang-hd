# zx-tang-hd – working notes for Claude

HDMI video and enhanced graphics for the **ZX Spectrum**, from a **Sipeed Tang Nano 9K** FPGA on a
board that plugs into the Spectrum's rear expansion port. The FPGA snoops the Z80 bus, keeps its
own copy of the screen, and draws the picture itself: HDMI out, the ULAplus 64-colour palette, and
later hi-def graphics and colour for existing games. The user's general preferences, machines and
workflow (branch + compare link, commit only when asked, tell before flashing) are in
`~/.claude/CLAUDE.md`.

Status (2026-12-30): the full design (`fpga/zxhd`: bus interface, shadow screen, border, 128K
paging, ULAplus) works on a rev 1 main board (no finger board), seen through the capture card:
- 48K: the (c) message, typing, the border, the lower screen's attributes, Manic Miner (loading
  stripes, title, the demo's levels, frame by frame clean).
- 128K on the user's Harlequin 128K (Amstrad +2 ROM): the menu matches its own display pixel for
  pixel, LED 2 (128K) lights, Marauder's loading screen is right.
- V0.5 (2026-12-30): real HDMI with data islands. The TV's Auto aspect now picks 4:3 from the
  AVI InfoFrame (with V0.4's plain DVI it had to be set to 4:3 by hand); its zoom modes crop,
  Full/16:9/4:3/Auto show everything. The beeper plays over HDMI: BEEP 1,0 on the Harlequin
  measured 265.0 Hz through the capture card (middle C 1.3% sharp, as the 48 ROM's timing on a
  3.5469 MHz 128K gives), key clicks too, peak about 14000.
- V0.8 (2026-12-30): the 128K's AY over HDMI too, in ABC stereo. On the Harlequin
  `PLAY "9c9c9c"` measured 261.2 Hz on the left only, `PLAY "9c","9e","9g"` C left, G right, E
  half on both; Marauder's title music plays. V0.6 had no low-pass and V0.7 one stage at
  8.4 kHz: the user heard the noise as harsh and too forward against the tones (on the
  Harlequin's own little speakers it sits in the background); V0.8's two stages (8.4 + 4.2 kHz)
  sound right to them. They also find the TV bassier than those speakers; that's the speakers.
- V0.9 (2026-12-30): the PC link (see "PC link" below). From the PC: screen grabs, typing,
  and tapes and 48K snapshots loaded through `LOAD ""`: MANIC.TAP on the 48K (191 s),
  Marauder.tzx on the Harlequin (360 s, its countdown loader), MANIC.Z80 on the 48K (255 s).
- `spectrum/zxhd_test.tap` passes on both (2026-12-30, V0.3): FLASH, ULAplus read-back ("OK A5":
  the FPGA driving the data bus for IN 0xFF3B works) and the 64-colour palette, and on the
  Harlequin the bank 5/7 paging incl. writes through 0xC000.
  For paging by hand in 128 BASIC, change only bit 3 and keep BANKM (23388) in step, e.g.
  `POKE 23388,PEEK 23388+8: OUT 32765,PEEK 23388` (and -8 back); a bare `OUT 32765,8` pages
  ROM 0 and bank 0 under 128 BASIC and resets it.
- V1.1 (2026-12-30): HD stage 1, the PSRAM (see "HD" below): `psram test` 0 errors, the test
  card from the PSRAM shown in the screen area, the buttons and `hd on/off` switch it.
- V1.2 (2026-12-30): HD = Scale2x smoothing on the screen (see "HD" below). On the 48K: text,
  CIRCLE and Manic Miner's title (sun, hills, tree, lettering) clearly smoother, colours exact.
- V1.3 (2026-12-31): border and ULAplus palette from an event log, replayed by T-state (see
  "Video output"). On the 48K 3B the Multicolour.tap ULAplus demo's full-screen bands now stand
  still; with V1.2 (palette written at once, our 50.000 Hz picture against the 48K's 50.08 Hz)
  a seam (a solid band and a black strip) rolled up the screen every ~12 s.
V1.3 is in the desk Tang Nano's flash (2026-12-31). Schematic and both PCBs in `hardware/kicad`.

Stray pixels, fixed in V0.3 (2026-12-30): white pixels where black should be (a gap in the
128K menu box's bottom line, specks on Marauder), the same bytes every time, not on the
machine's own screen. The cause was inside the FPGA: `zx_ula.v` set the shadow RAM's write
enable, address and data on the same clock, and one bit's block RAM sometimes still saw the
previous address, so the attribute byte the ROM writes next (0x47) cleared a bit of the bitmap
byte just written. Which bit failed moved with every build (routing), identically on the 48K
and the Harlequin. Fix: address and data a clock before the write enable. Found with the PLOT
tape (`spectrum/zxhd_plot.tap`; 0 errors in 1561 screens on V0.3). Wrong turns worth not
repeating: blaming the Spectrum's bus (late data, weak levels); a diagnostic that armed on
border colour 1 was set off by the tape loader's stripes. V0.2 also reads the data byte first
(see Bus interface); keep that.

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
  They have about ten Tang Nanos; the one on the desk came out of the MSX and may be wiped (it
  now has `zxhd` in flash). Still say before loading or flashing.
- Headers (chip side up, USB-C away from you): J5 on the left, J6 on the right, both with pin 1
  at the USB-C end; rows 22.86 mm apart. J5 pins 1-22 = FPGA 38, 37, 36, 39, 25, 26, 27, 28,
  29, 30, 33, 34, 40, 35, 41, 42, 51, 53, 54, 55, 56, 57; 23/24 = HDMI clock -/+ (leave alone).
  J6: 1 = FPGA 63, 2-9 = 86-79 (1.8 V), 10 = 77, 11 = 76, 12-17 = HDMI D2+/-, D1+/-, D0+/-,
  18 = +5V, 19 = 48, 20 = 49, 21 = 31, 22 = 32, 23 = GND, 24 = +3V3. FPGA 36-39 also go to the
  microSD slot (10k pull-ups): leave it empty.

## Bus interface (see README "Bus interface")
- Four 74LVC245 (DIP-20, socketed) at 3.3 V from the Tang Nano, 5 V tolerant. U4 always on:
  /IORQ, CLK, /RD, /WR, /MREQ, /M1, /INT, /RESET to their own FPGA pins. U1 (A0-A7), U2
  (A8-A15) and U3 (D0-D7) share SB0-SB7 (J5 pins 1-8): /OE each from the FPGA (10k pull-ups),
  U3's DIR too (10k pull-down; high = towards the Spectrum).
- `zx_bus.v` runs at 67.5 MHz: on a write strobe it reads the groups in turn (4 clocks each,
  about 220 ns in all; /WR is low for only 1 T-state, 282-286 ns): data first (read about
  90 ns after /WR falls), then A0-A7, A8-A15, which the Z80 holds for the whole cycle. For IN
  only the address. For IN from `0xFF3B` it turns U3 round, driving only while the raw /IORQ
  and /RD pins are low. Taking the data at the very moment /WR falls (U3 left on while idle)
  was tried: memory writes were fine but OUT data wasn't valid yet (black border), so don't.
- The pins are in `fpga/zxhd/zxhd.cst`; `hardware/kicad/check_netlist.py` checks the board's
  Tang Nano header against it. Change both together.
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
- rPLL 27 -> 135 MHz (IDIV 0, FBDIV 4, ODIV 4: VCO 540 MHz), CLKDIV /5 back to the 27 MHz
  pixel clock so the two are in phase, OSER10 per channel. Channel 0 blue + {vsync, hsync},
  1 green, 2 red. The splash design uses `hdmi_out` (plain DVI); zxhd uses `hdmi_tx` (HDMI).
- `hdmi_tx`: two one-packet data islands in every line's blanking (packet A audio samples,
  packet B: AVI InfoFrame on line 0, Audio InfoFrame on line 1, clock regeneration every 16
  lines, else null), then the video preamble and guard band before active lines. AVI: RGB full
  range, ITU 601, 4:3, VIC 17. Audio 48 kHz from the pixel clock (a tick every 562.5 clocks):
  N = 6144, CTS = 27000 fixed. One packet per island, so the channel 0 bit 3 "first character"
  rule can't be read two ways. ECC as hdl-util/hdmi (checked: valid BCH codewords).
  `tools/sim_hdmi.py` simulates it and decodes every packet; run it after any change there.
- Border and palette timing (V1.3): zx_ula logs every border change and ULAplus palette write
  with its T-state in `evlog` (ram_2c 4096 x 32, two 2048-entry logs, one per Spectrum frame,
  `bord_buf` picks; entry {border?, T 17 bits, entry 6, value 8}). Each log starts with a
  snapshot of the whole palette and the border at T 0. zx_video picks the finished log at
  y = 576, applies the snapshot in the blanking and each entry once the picture's T-state
  reaches it (border into a register, palette into the pal RAM, which only the replay writes,
  on the pixel clock). So changes land on their own line however the two frame rates drift,
  one frame (20 ms) late. `tools/sim_zxhd.py` 48k checks a palette write every line
  ("palette raster: 0 rows wrong"). Its captures run the program two frames first: the picture
  shows the last whole Spectrum frame, picked up to 1.6 ms before its own frame starts.
  `SIM_DEFS=-DSIM_LOG` traces the log writes and the replay (output in `build/sim/*/out.txt`).
  The extra logic pushed zx_psram's write-window compare off timing; it is now a clock ahead.
- `zxhd/zx_audio.v`: beeper (bit 4 of OUT to the ULA) as the fraction of each sample period it
  was high, *24: 0..13500, the same on both sides; plus the AY (A left, C right, B half on
  each) through a two-stage low-pass at 27 MHz (8.4 and 4.2 kHz), averaged over the sample
  period, /512: 0..9900 a side. Each side then high-passed (~30 Hz).
- `zxhd/zx_ay.v`: an AY-3-8912 following the Spectrum's writes (zx_ula decodes 0xFFFD select and
  0xBFFD data, A15/A14/A1 as the 128K, also on a 48K for AY interfaces; each data write crosses
  to the pixel clock as reg + data + toggle). Clock 1.7734 MHz on a 128K, 1.75 MHz on a 48K.
  Tone, noise (17-bit LFSR), envelope and mixer as MAME's ay8910, Ayumi's volume table.
  The 128K's own AY can't be read (no register reads needed: we see every write).
  `tools/sim_ay.py` (testbench `zxhd/sim/tb_ay.v`) checks pitch, stereo, envelopes and noise.
- The capture card's audio is "Digital Audio Interface (USB3 Digital Audio)" (ffmpeg dshow
  `-f dshow -i audio=...`). Record only that, never the laptop's microphone array.

## Code layout
- `fpga/blinky/`: toolchain check, walks a light along the LEDs.
- `fpga/splash/`: the splash on its own: `top.v` (timing, LEDs), `splash.cst` (pins; its
  Spectrum CLK on pin 25 predates the bus pin-out).
- `tools/make_font.py`: writes `font.v` from ASCII-art glyphs (our own bold 8x8 font, only the
  characters the splash uses; add any new character there first).
- `fpga/common/`: shared by the designs (hdmi_out, hdmi_tx, tmds_encoder, splash, font,
  zx_detect; `sim/` has hdmi_tx's test bench).
  `hdmi_clocks` also gives the 67.5 MHz bus clock. The splash shows `VERSION` (4 characters,
  in `splash.v`) bottom right: bump it for every build that goes on a board, so the user can
  see which one is running (V0.1 in flash on 2026-12-21, V0.4 on 2026-12-30).
- `fpga/zxhd/`: the full design. `top.v` (timing, splash/Spectrum switch, LEDs), `zx_core.v`
  (RAMs and clock-domain crossing), `zx_bus.v` (the '245 sequencer), `zx_ula.v` (model
  detection, T-state counter, event log, paging, ULAplus), `zx_video.v` (the picture),
  `ram_2c.v`, `zxhd.cst`, `sim/tb_zxhd.v` (Z80 and '245 models).
- `spectrum/zxhd_test.asm` -> `zxhd_test.tap` (sjasmplus, run in `spectrum/`): a test tape that
  needs no typing. Loops: FLASH (border blue), 128K paging bank 5/7 incl. writes via 0xC000
  (border green, 128K only), ULAplus read-back and palette on/off (border magenta). Checked in
  ZEsarUX (48k and 128k with `--enableulaplus`, screens via ZRCP `save-screen`) 2026-12-29.
- `spectrum/zxhd_plot.asm` -> `zxhd_plot.tap`: fills the bitmap with the 48 ROM's PLOT-SUB,
  pixel by pixel from the top (border blue), holds 2 s (border green), repeats (7 s a screen).
  Every line above the one being drawn must be all white: a black pixel there is a lost bit.
  `spectrum/zxhd_pattern.asm` -> `zxhd_pattern.tap`: writes every bitmap byte with LD (HL),
  LDIR, PUSH and INC (HL) in turn, a new value each pass. Both run on 48K and 128K.
  To check: record the capture card for 2 minutes (ffmpeg dshow, `-c:v ffv1`) and sample each
  Spectrum pixel at x = (104 + 2sx + 1) * 1280/720, y = (96 + 2sy + 1) * 720/576 + 1.
- `spectrum/zxhd_ay.asm` -> `zxhd_ay.tap`: AY test, looping 8 named steps (border colour each):
  440 Hz on A, B, C alone, a C-E-G chord, a scale on A, a noise drum on B (envelope shape 0),
  an envelope buzz on C (triangle, period 16: 216.5 Hz), silence; ~23 s a loop. Pitches for
  1.7734 MHz; on a 48K (no AY needed: the FPGA's AY follows the OUTs) all 1.3% lower.
  Checked in ZEsarUX 48k and 128k (screens) and on the 48K over HDMI (2026-12-30): every step
  as expected (434 Hz tones, left/middle/right, chord 258/325.5/386.5, buzz 213.5 Hz).
- `zx_psram.v`, `zx_hd.v`: HD (see "HD" below).
- `tools/sim_zxhd.py [48k] [128k]`: runs the testbench and writes `build/sim/*.png`. It forces
  the PC link into control with two keys held and checks IN from even ports gives them.
- `tools/build.sh <design> [--load | --flash]`: yosys, nextpnr-himbaechel, gowin_pack into
  `build/` (git-ignored); `--load` puts it in SRAM, `--flash` in flash. A design's
  `clocks.py` (nextpnr `--pre-pack`) gives each clock net its real frequency: nextpnr doesn't
  carry the crystal's through the rPLL, and without it times everything against 12 MHz.
  Yosys may name a clock net after a port inside a module (the pixel clock became
  `audio.clk`), so `clocks.py` lists the names a clock may get and constrains the one present.
  Some placements route clk_ser into the CLKDIV off its dedicated path (warning "Failed to
  route net 'clk_ser'"), which can skew the pixel clock: build.sh then retries with the next
  seed (1-10). The same warning for `detect.zx_clk` is always there and harmless.
- `tools/render_splash.py [out.png]`: simulates `splash.v` in iverilog and writes one frame to
  `docs/splash.png` (standard library only). Use it to check picture changes before loading.
- `tools/make_banner.py`: draws `docs/banner.png` (1280 x 440, README banner) from
  `docs/splash.png`. Needs Pillow: `pip install --target` into the scratch folder and set
  PYTHONPATH. Re-run both after changing the splash.

## PCB (`hardware/kicad`, KiCad 10, adapted from vgm-soundcard's scripts)
- Decided with the user 2026-12-20: 2-layer, all through-hole. The main board (75 x 72 mm)
  stands upright behind the Spectrum; the user's 2x28 through-hole edge socket (same family as
  the ZXEightyZON's 23-way one: rows 5.08 mm apart, 1.0 mm holes, body 72.64 x 9.4 mm, but with
  longer tails) goes through it, mouth to the Spectrum, along the bottom. All parts on the back
  (F.Cu in KiCad = the side facing away from the Spectrum): Tang Nano across the top (J5 row
  lower, USB-C left, HDMI right as seen from behind), '245s below, low parts (R1-R4, D1, C5)
  under the Tang Nano. Seen from behind, edge position 1 is on the right, row b on top.
- The socket's tails are bent onto a separate finger board (71 x 32 mm; b row on top, a row
  underneath, slot at 5) that passes every pin on behind, deep enough to clear a case.
- Power: Spectrum +5V (edge a3) through a 1N5817 to Tang J6 pin 18; the '245s from J6 pin 24.
- Scripts: `gen_schematic.py` (any Python) -> `check_netlist.py` -> `gen_pcb.py` ->
  `route_pcb.py` (Freerouting, Java 25 in `D:/Github/Tools`) -> `gen_fingers.py` ->
  `export_fab.py`; all but the first two with KiCad's Python. They overwrite: once the user
  edits in KiCad by hand, stop running them.
- To check before ordering: the finger board's width (71 mm) against a peripheral's socket.
- Ordering (decided 2026-12-21): both boards go in one order with the vgm-soundcard PCB, in the
  new year. Rev 1 is also the test bed: problems found on it go into rev 2.
- Signature on the side facing the Spectrum (2026-12-21, user's wish, as on the ZXEightyZON):
  the Submeson Brain logo (footprint SBCLogo, copied from zxeightyzon/src/SBCLogo.pretty,
  silkscreen) and "ZX-TANG-HD rev 1.0 / Designed by Bambelweeny57 / for Submeson Brain
  Corporation", in one row with the name and link (`BACK_TEXT`, `SIGN_AT`, `LOGO_AT` in
  gen_pcb.py). `gen_pcb.py --signature` lays that side out on the routed board, clears stitching
  vias from under the signature and refills (route_pcb.py leaves that area clear). Removing
  items through KiCad 10's Python binding breaks it for the rest of the run (types lost, crashes
  on board.Zones()): update items in place, and refill with kicad-cli
  (`pcb drc --refill-zones --save-board`).
- Rev 1 bring-up (2026-12-29): boards here. Built without the finger board (the long-tail
  sockets are kept for later), '245s not fitted yet. No shorts; on USB the splash shows
  (3.3V on the sockets, D1 blocks USB from the Spectrum: 4.7V there is leakage, 0V into 10k).
  From the Spectrum the Tang Nano often fails to start (3.3V at 0V, no LEDs, the USB chip's
  orange LED off) until its button is pressed, and plugging HDMI in can crash it. Likely
  cause: the 8.5 mm sockets are loose (the Tang has popped out under the HDMI cable's weight)
  and J6 pin 23 is the Tang's only GND pin (3.3V read 3.47V against our GND under load). The
  Tang's buttons only go to FPGA pins 3/4 and its TMI7003C regulators' EN pins are tied to
  +5V (Sipeed schematic 3674), so the button can only help by moving the board. Fixed by
  round-pin female headers to match this Tang's round pins (same day; about 10 mm still clear
  above C5, the tallest part): now it starts every time. That is a BOM change only
  (J5/J6 value "Tang J5/J6: 1x24 round-pin strip"); the board stays rev 1. Ideas only if a later
  revision is ever needed for other reasons: a second GND to the Tang, support for the HDMI end.
- The capture card ("USB3 Video") passes the picture to the TV; grab frames with ffmpeg dshow
  (imageio-ffmpeg in the scratch folder, 1280x720). Only the card, never the laptop's camera or
  microphone. A powered HDMI input back-feeds an unpowered Tang Nano (faint LEDs).
- The Tang's header 5V is the same net as its USB VBUS. If the Spectrum powered it first, its
  USB chip doesn't enumerate when USB is plugged in: Spectrum off, unplug HDMI too (the capture
  card back-feeds) so it discharges, then plug USB in (it shows as COM7). On USB power the Tang
  keeps an SRAM build while the Spectrum is switched off, reset or swapped for another.

## Case (rev 1, started 2026-12-31: `hardware/case/zxhd_case.py`)
- A clamshell since 2027-01-01 (user's wish, instead of a plate and a box cover with closed
  windows): the halves meet parallel to the board through the middle of the HDMI plug's opening
  (SPLIT_Y, y -11.7), so each has U cut-outs for HDMI and USB-C; the front's walls carry a lip
  (inner half of the wall, 1.5 mm) into a rebate in the back's (0.2 mm clear). Front = the plate
  (bosses, socket window, wall by the board, inlays) + walls, printed face down; back = back wall
  + walls + insert posts + button tubes + finger slot, printed on its back. Assembly: back on its
  back, plungers in, board components down onto the posts, front on, screws from the front.
- Run with freecadcmd from the repo root (2.5 min). Writes `hardware/case/zxhd-case/` (back,
  front, front-test, front inlays per colour, plunger STLs turned for printing; an assembled STEP),
  `preview/*.png` (matplotlib: its depth sorting leaves streaks and see-through "holes"), and
  `build/` (git-ignored: an FCStd with the board, its parts and Sipeed's Tang model).
  It checks every case part against the board, its KiCad parts (C5's 6.7 mm disc model left out),
  the sockets, the finger board and the Tang: "clashes: 0". The socket window comes from J1's
  model (below) but is never smaller than the measured 74 x 9.6 (+0.5 all round: 75 x 10.6).
- J1's 3D model (2027-01-01, user's wish): `hardware/kicad/make_edge_model.py` (freecadcmd) builds
  `3d/Spectrum_Edge_2x28.wrl/.step` (and the same in rev2/3d) from the ZXEightyZON's ZX81 socket
  STEP (zxeightyzon/footprints/zx81 edge connector): body redrawn from its profile (black),
  one contact pair copied to all 27 positions (gold), the key where the ZX81's was (2 positions
  added past it, 3 at the long end), slot open through both ends (cut back, as the user does),
  body 3 mm off the solder side. DEF/USE in the .wrl, App::Link in the STEP (123 / 489 KB; a
  link's placement replaces its object's, so the two are multiplied). In both boards' J1.
- Rev 1's U1-U4: leaf-type DIP-20 sockets (`make_dip_socket_model.py`, freecadcmd ->
  `3d/DIP-20_W7.62mm_Socket_Leaf.wrl/.step`, 3.3 tall) with KiCad's DIP-20 chip model on top
  (offset z 3.3), as built (user, 2027-01-01); the case takes both from the board.
- Rev 1's J5/J6 show rev 2's turned-pin socket model and J5 the Tang (paths `${KIPRJMOD}/rev2/3d/`,
  in the .kicad_pcb and gen_pcb.py), so its renders look as built (README's zx-tang-hd-top.png).
- Rev 1's Tang sits in 3 mm turned-pin sockets too (user, 2026-12-31; its caps are low ones).
- First clamshell print (2027-01-01): fits on three Spectrums incl. an original 48K, wedge feet
  right on the desk. But the real Tang sits further back (away from the Spectrum) than the model
  (solder on its header pins, a gap between pins and sockets): USB-C window moved 2 mm back
  (USB_BACK; the plug needed 2 mm more below the SD card), HDMI window now all in the back half,
  from the split to the back wall's inside (the front's part filled). The model's Tang stays put
  (moving it would move the back wall, which fits).
- First plungers (2027-01-02): the guide tubes sat on the Tang's buttons (the same cause): tubes
  and plungers 2 mm shorter (BUTTON_BACK; the user asked for at least 1.5). Screwed together
  those still pressed the buttons (the Tang's top pushes the back out; the case stays as it is):
  now 3 mm shorter, plungers 6.9 long (4 mm was too much).
  The test front + back fit; the colour front is being printed.
- First plate print (2027-01-01): the boss broke off with the slicer's support (7 mm boss round a
  6.4 counterbore that runs 0.6 into it: 0.3 wall); the walls (a rim for the cover) didn't fit
  the board; the socket notch bound (body taken as 72.64 x 9.4; measured 74 x 9.6 at its widest).
  Now: 10 mm bosses (H1's trimmed at x 8.8 for U1's pin), bridging layers over the counterbores
  (no supports), a closed socket window (0.5 mm round), one wall along the board's right edge
  (the cover's own walls locate the left and top: it was kept as the user printed it), and
  `plate-test.stl` (one colour, no inlays) for a fit test.
- Placeholders marked TODO in the script wait for the user's measurements (below).
- The user sets the edge socket's legs about 3 mm proud of the board, so the board's solder side
  is about 5-6 mm from the Spectrum's back; they will do the same on a second board with the
  long-tail sockets and the finger board, so one case fits both (makers can leave the finger
  board out).
- About 3 mm from the board's bottom edge to the desk on all three Spectrums tried (user,
  2026-12-31; 8 mm was an earlier guess), so the cover's bottom is 0.7 mm up and its strips are
  wedges 0.7 mm deep at the back face, 0 at the Spectrum end. The Tang button plungers run in
  guide tubes (user's idea), a collar under each tube's end. Design: a flat bottom plate over the
  solder side with a rectangular cut-out for the edge socket, thin strips underneath that taper
  towards the Spectrum (slight tilt, like an old joystick interface); a box cover sliding over
  the back with a slot; HDMI cut-out on the side away from the Spectrum's power socket; M3 pan
  head screws (user has 6-40 mm) through the board's two mounting holes into M3 heat-set inserts
  (4.4 mm OD, three lengths). "HD" logo and the Spectrum stripes on the plate over the
  Spectrum's body. FreeCAD script with named dimensions, like TouchDuino's `tools/*_case.py`.
- Measurements still needed from the user: desk to edge-connector centre on each machine (48K,
  Harlequin, +2, +2B), Spectrum back to solder side, component side to the top of the Tang with
  USB-C and HDMI plugged in, room beside the board each side, the insert lengths.

## +2A/+2B/+3 (decode done in V0.4, not tried on one)
- The user has a grey +2 (same as the 128K) and a black +2B (+2A design) in the loft, if they
  still work, but not to hand (2026-12-30).
- V0.4: `zx_ula.v` decodes 0x7FFD as A15 = 0, A14 = 1, A1 = 0, as the +2A does, so the +2A's
  0x1FFD writes (the ROM writes it at boot) no longer page. Checked in simulation
  (`tools/sim_zxhd.py 128k` OUTs to 0x1FFD: `build/sim/128k-frame1.png` must show "SCREEN FIVE";
  the error count doesn't catch it) and on the Harlequin (menu exact, test tape paging right).
- Still open, for the +2B test: whether its edge connector carries what we need; its frame
  timing should match the 128K's (228 x 311); the +2A special all-RAM paging modes (0x1FFD bit
  0) aren't handled: banks 5/7 could then sit at other addresses.

## PC link (V0.9, 2026-12-30)
- The Tang's USB chip has a serial port next to its JTAG (COM7 here, 0403:6010), on FPGA pins
  17 (TX) and 18 (RX), LVCMOS33. `zx_link.v` (pixel clock, 115200 8N1) and `tools/link.py`
  (pyserial, in PlatformIO's Python; `python tools/link.py` lists the commands, as zx-touch7's
  link.py). The protocol is in zx_link.v's header. `tools/sim_link.py` checks it.
- Read-only: status, `screen FILE.png` (from the shadow screen; the link borrows the screen and
  palette RAMs' read ports during horizontal blanking, x 724-855).
- "PC in control" (only while link.py types or plays a tape, then off): zx_bus answers every
  IN from an even port, as the ULA, with link.py's keys and the tape's EAR in bit 6 (bits 5, 7
  high); the real keyboard is ignored meanwhile. Safe because the ULA is behind 470 R resistors
  on the data bus: R1-R8 on the 48K (issue 3B netlist), R66-R73 on the Harlequin 128 (Superfo
  Issue 4B schematic: keyboard/EAR through a 74HC541 onto that side). NOT on a +2A/+3 (gate
  array on the CPU bus). Not checked yet: an original 128K / grey +2.
- The Harlequin has its own Kempston port (74HC540 straight onto D0-D7 for INs with A5 low), so
  the FPGA must never answer Kempston reads there. A PC-gamepad Kempston was dropped (user).
- Tapes: link.py turns .tap/.tzx into pulse lengths (3.5 MHz T-states), streamed into a
  2048-word FIFO in the FPGA (15-bit length, bit 15 = keep the level), played in real time.
  TZX blocks 10-15, 20-25, info blocks; not 18/19. Load = type `LOAD ""` (48K: J SYM+P SYM+P
  ENTER; 128K: ENTER on the menu for Tape Loader), then play.
  Multi-part tapes (a loader that runs each part, then LOADs the next) can't be played
  straight through: `link.py blocks FILE` lists the blocks, `play FILE from N [to M]` plays
  some (.tap only); feed each part when the last one waits in LOAD. play warns if the FIFO
  runs dry. CR_ERROR.TAP (48K AY demo, 2026-12-31): parts 1-3 ran fed like that; the last
  (blocks 14-15) gives "R Tape loading error" after them, but loads and runs after a reset.
- Snapshots (48K .sna, .z80 v1-3): turned into a tape (no helper loaded by hand: the user
  wanted only LOAD ""): BASIC `LOAD ""CODE: RANDOMIZE USR 16384`, a loader in the screen that
  loads 0x5B00-0xFFFF with the ROM's LD-BYTES, then copies a ~75-byte stub just below the
  snapshot's SP and jumps to it; the stub loads the screen and restores every register, IM,
  IFF, border, then pops AF and returns to PC from words below SP. `link.py tap X.sna out.tap`
  writes the tape (ZEsarUX-checked; also for TouchDuino). 48K only: on a 128K the Tape Loader
  is 128 BASIC. The ROM's ISR can run for a moment after each LD-BYTES (it re-enables
  interrupts): it may touch a few system variables of the snapshot.

## Rev 2 board (`hardware/kicad/rev2`, designed 2026-12-31; PCBs and chips ordered 2026-12-31)
- The user's brief: Tang moved towards the power end (left seen from behind, the Spectrum's
  power socket side) so USB-C and the microSD slot sit at that edge and HDMI comes further in;
  SMD '245s, every other discrete part through-hole (any GAL/PLD through-hole too); same board
  size; hooks for downloading software to RAM from the PC, loading from SD through a file
  select menu, reset and NMI.
- An all-DIP rev 2 would fit (U5 under the Tang, buttons beside the end '245s) but the user
  prefers the SMD layout as neater (2026-12-31): keep SOIC '245s and U5.
- Scripts are rev 1's, copied and adapted (same order: gen_schematic, check_netlist, gen_pcb,
  route_pcb, export_fab); the finger board is unchanged (rev 1's). Rev 1 stays as built.
- The Tang Nano 9K, from Sipeed's drawing and 3D model (dl.sipeed.com, TANG/Nano 9K, folders
  4_Dimensional_drawing, 5_3D_file; the site's file list comes from `/_api/list?path=...`,
  files from `/fileList/...`; copies in `D:/Github/Tools/_dl/tang9k`): PCB 70.04 x 26.02 mm,
  1.6 thick, rows 22.86 apart 1.56 in from the sides, pin 1 2.53 mm from the USB-C end, pin 24
  9.1 mm from the HDMI end; USB-C sticks out 1.9 mm, HDMI 3.5 mm. The microSD slot is on its
  underside at the USB-C end. (Rev 1 took it as 69 mm centred on the pins: there the Tang
  overhangs the right edge by 1 mm.) Its header plastic (2.54 mm) sits on the sockets.
- Rev 2: pin 1 at x 2.54, so the Tang's USB-C end is flush with the left edge, HDMI 1.4 mm in.
  Turned-pin sockets 3 mm tall (user, 2026-12-31): the Tang's PCB 5.54 mm up; its underside parts
  come down to 3.0 mm above our board in the first 23 mm from the USB end (keep that clear),
  elsewhere clear to 5.54 mm, so only flat parts go under it (R1-R8, R11 lying along x, D1, C5 an
  axial 100n: a disc standing up is about 6.5 mm). Edge socket, H1/H2 as rev 1 (one case).
- 3D: J5/J6 carry `3d/Socket_Turned_1x24_P2.54mm_H3.0mm.wrl/.step` (make_socket_model.py,
  freecadcmd; black like the Tang's strips with V grooves between pins, silver turned pins, user
  2027-01-01) and `3d/Header_Turned_1x24_P2.54mm_Tang` (same script): the Tang's own strips as
  they really are, round turned pins down into the sockets and 1 mm proud of its PCB. Sipeed's
  model has square pins stopping on the socket: get_tang_model.py removes its J5/J6 (from the
  representation, presentation and layer lists); the case has boxes for them instead. and J5 Sipeed's `3d/Tang_Nano_9K_3672.step` (85 MB, git-ignored: get_tang_model.py
  fetches it). KiCad turns a model the opposite way to the usual sense: +90 in the footprint
  gives (x, y) -> (y, -x). TANG_MODEL_AT in gen_pcb.py.
  get_tang_model.py also repaints it as the real board (black PCB and chips, tan caps, silver
  USB-C/HDMI/microSD shells, gold contacts, the 40-way LCD FPC connector J4 cream with its black
  flip-lock bar as face styles) by rewriting the STEP's styles, marked so it runs once; Sipeed's
  original stays in `D:/Github/Tools/_dl/tang9k/step`. Its part names mislead: J4 is that FPC
  connector, HDMI is parts "1"/"1020" with 1001-1019 its contacts.
- SB0-SB7 moved off FPGA 36-39 (J5 1-4 left unconnected) so the Tang's own microSD slot works:
  SB on J5 5-12, strobes J5 13-20 (as rev 1), OE_AL/AH J5 21-22, OE_D/DIR_D J6 19-20.
  `fpga/zxhd/zxhd_rev2.cst` (not built yet) and `check_netlist.py` checks J5 and J6 against it.
- U5 74AHCT125 (SOIC-14) at the Spectrum's 5 V, enables from FPGA 63/31/77/32 (10k pull-ups to
  3.3 V, so off while the FPGA loads): ROMCS driven high (Spectrum ROM off: the FPGA's ROM
  answers through U3), /NMI, /RESET (through 100R) and /WAIT low. AHCT: TTL inputs take 3.3 V.
  /WAIT is there in case serving ROM reads through the multiplexed '245s is too slow
  (M1: about 300 ns from /MREQ to data; reading both address groups takes about 120 ns).
- SW1 RESET straight onto /RESET (100R). SW2 NMI to FPGA 86 (1.8 V bank, internal pull-up,
  1k): the firmware raises /NMI and pages its ROM (the menu). Both right-angle PTS645VL58
  (user: out of the HDMI-side edge, so another interface plugged in behind can't press them),
  RESET above H2, NMI below (two don't fit on one side of it). J7 right angle out of the USB
  edge, below H1: GND, 3V3, FPGA 76 (3.3 V), 85 (1.8 V only); four pins, a fifth hits H1.
- Tang's microSD (its schematic 3674): 36 CLK, 37 CMD/MOSI, 38 DAT3/CS, 39 DAT0/MISO. Our extra
  pins (63, 76, 77, 48, 49, 31, 32, 86) only go to its LCD connectors (unused here).
- Still open: the firmware (ROM paging, NMI menu, SD, PC download).

## HD (started 2026-12-30)
- Aim (user): enhance existing games' graphics on the fly, automatically, every game: no
  per-game work. Per-game "HD packs" (tile replacement) were planned first and dropped by the
  user (2026-12-30) because each game needs its own pack.
- Now: Scale2x (EPX) in `zx_video.v` (V1.2): each Spectrum pixel's 2x2 output pixels take a
  neighbour's colour across matching edges. Pixels compare by the colour shown (FLASH included,
  bright and normal black equal, ULAplus by palette entry); the border never matches, so the
  screen's edges stay square. Each cell's rows above and below are fetched too (phases 2-5 of
  the fetch). `tools/sim_video.py` checks a whole frame against a Python Scale2x (0 wrong).
- Switching (user's choice): off at power-up; either Tang button (pins 3/4, LVCMOS18) toggles it,
  and `link.py hd on/off` (link 'D' bit 0); the last one used wins. LED 0 = HD on (it was the
  splash). The PSRAM test card is link 'D' bit 1 (`hd image` / `hd noimage`).
- Ideas the user raised, not started: colour clash correction (paper from neighbouring cells as
  a guess; or remember each cell's background and colour only the changed pixels: needs ~14 KB).
  Others offered: Scale3x/hq-style at 1280x720, palettes, scanlines/CRT look.
- Parked: stage 2 of the packs, a cell matcher (`zx_match.v`: dirty cells, CRC-32 per cell =
  ~zlib.crc32, lookup in a PSRAM table, match map over link 'M'/'Y'/'X'), in
  `git stash` "HD stage 2: cell matcher (zx_match.v), parked 2026-12-30". Its sim matched
  correctly; only the test bench's "finished" check failed. Packs would come from the Tang's
  SPI flash at power-up in the end (the bitstream leaves most of its 4 MB free).
- PSRAM: two x8 HyperRAM dies (W955D8MBYA: ID0 005F, CR0 8F1F = latency 6, fixed so doubled)
  on pins the tools place by name (`O_psram_ck`, `IO_psram_dq`, ...; no IO_LOC). Their pads are
  in banks 0 and 3, all LVCMOS18 (the UART's 17/18 are in bank 2, 3.3 V: unaffected).
- `zx_psram.v`: no DDR primitives. On clk_bus with CK = 1/8 of it (8.4 MHz); both dies in
  parallel as one 16-bit memory (a word per CK edge, 2 words per die address, 8 MB). Reads
  time themselves from RWDS; write latency `wlat` = 11 CK cycles after the command (found on the
  board: 12 put the data 2 words late; settable with `link.py psram lat N`). At most 8 pairs a
  transfer (CS# low under 4 us).
- `zx_hd.v`: shares the PSRAM between the picture's line fetch (16 reads of 16 words, ~46 us of
  each 64 us Spectrum line, into a 2-line buffer) and the link (W/Q/L/D commands, see zx_link.v).
  Test image: RGB565, line t at die address t*128. Uploading 256x192 takes 10 s.
- `tools/sim_psram.py` (`sim/tb_psram.v`, with a HyperRAM model) checks link writes/reads, a
  register read and every pixel of the image. BSRAM 19/26 used (V1.3; 23 with the old border record).
- The shadow screen starts empty after an SRAM load while the Spectrum is on: at the (c) message
  any key (or `link.py key ENTER`) makes the ROM clear the whole screen and fills it. The FPGA
  can't reset the Spectrum on rev 1 (U4 is input-only); a transistor bodge to /RESET (U4 pin 11)
  was offered and declined (2026-12-30). An idea for a rev 2.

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
