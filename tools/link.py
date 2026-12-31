#!/usr/bin/env python3
"""Talk to zx-tang-hd over the Tang Nano's USB serial port (fpga/zxhd/zx_link.v).
Any number of commands, done in order:

    ~/.platformio/penv/Scripts/python.exe tools/link.py status screen shot.png
    ~/.platformio/penv/Scripts/python.exe tools/link.py load "MANIC.TAP" wait 5 screen manic.png

    status              model, paging, border, ULAplus, tape
    screen FILE         the Spectrum's screen as .png (from the FPGA's shadow copy,
                        the bank on show, ULAplus colours if on; the border is
                        the current border colour)
    key KEYS            press them together for 10 frames: "ENTER", "CAPS+1", "SYM+P"
    type KEYS           one after another: "J SYM+P SYM+P ENTER"
    load FILE           a .tap or .tzx tape: types LOAD "" (48K: J SYM+P SYM+P
                        ENTER; 128K: ENTER, for Tape Loader on the menu), then
                        plays the tape in real time through the EAR bit.
                        Or a 48K .sna or .z80 snapshot, turned into a tape first
                        (see snapshot_tape): 48K only, about 5 minutes
    play FILE           the same without the typing
    play FILE from N [to M]   only blocks N to M of a .tap (see blocks): for
                        multi-part programs that load their next part later,
                        where you would stop the tape in between
    blocks FILE         list a .tap's blocks, numbered
    tap FILE OUT.tap    write the tape a snapshot is turned into (no link needed)
    wait SECONDS

    hd on | off         HD (Scale2x smoothing) on or off; either button on the
                        Tang does the same. Off at power-up
    hd image [FILE]     put a 256 x 192 picture in the PSRAM and show it over the
                        screen area: FILE (any size, needs Pillow) or a built-in
                        test card
    hd noimage          back to the Spectrum's screen
    psram id            the PSRAM's ID and configuration registers, both dies
    psram test          write and read back 2048 words, report any errors
    psram lat N         the PSRAM write latency: CK cycles from command to data

While the PC types or plays a tape it is "in control": the FPGA answers the
Spectrum's keyboard reads (IN from even ports) itself, so the real keyboard
is ignored until the command ends. That is safe on the 48K, the 128K and the
Harlequin (the ULA sits behind 470 ohm resistors on the data bus), not on a
+2A/+2B/+3: never use key, type, load or play on one of those.

The port is the Tang Nano's (USB 0403:6010), or PORT from the environment.
Needs pyserial (PlatformIO's Python has it).
"""
import os
import struct
import sys
import time
import zlib

import serial
import serial.tools.list_ports

ROWS = ["CAPS Z X C V", "A S D F G", "Q W E R T", "1 2 3 4 5", "0 9 8 7 6", "P O I U Y",
        "ENTER L K J H", "SPACE SYM M N B"]
KEYS = {name: (row, bit) for row, names in enumerate(ROWS) for bit, name in enumerate(names.split())}
FRAME = 0.02


class Link:
    def __init__(self, port=None):
        port = port or os.environ.get("PORT") or self.find()
        self.s = serial.Serial(port, 115200, timeout=1)
        self.s.reset_input_buffer()
        if self.ask(b"H", 4) != b"ZXHD":
            sys.exit(f"no zx-tang-hd on {port}")

    @staticmethod
    def find():
        for p in serial.tools.list_ports.comports():
            if p.vid == 0x0403 and p.pid == 0x6010:
                return p.device
        sys.exit("no Tang Nano serial port found (set PORT)")

    def ask(self, data, n):
        self.s.write(data)
        got = self.s.read(n)
        if len(got) != n:
            raise TimeoutError(f"wanted {n} bytes, got {len(got)} after {data[:1]!r}")
        return got

    def status(self):
        b = self.ask(b"S", 8)
        return {"model128": b[1], "page": b[2], "border": b[3], "umode": b[4],
                "control": b[5] & 1, "ear": (b[5] >> 1) & 1, "playing": (b[5] >> 2) & 1,
                "free": b[6] | b[7] << 8, "hd": (b[5] >> 3) & 1,
                "psram_ready": (b[5] >> 4) & 1, "psram_timeout": (b[5] >> 5) & 1,
                "psram_lat2x": (b[5] >> 6) & 1, "image": (b[5] >> 7) & 1}

    def read(self, addr, n):
        return self.ask(b"R" + struct.pack("<HH", addr, n), n)

    def palette(self):
        return self.ask(b"P", 64)

    def keys(self, names=()):
        rows = [0] * 8
        for name in names:
            r, bit = KEYS[name.upper()]
            rows[r] |= 1 << bit
        self.ask(b"K" + bytes(rows), 1)

    def control(self, on):
        self.ask(b"O" + bytes([1 if on else 0]), 1)

    def tape_clear(self, level=0):
        self.ask(b"E" + bytes([level]), 1)

    def hd(self, smooth=None, image=None):
        st = self.status()
        smooth = st["hd"] if smooth is None else smooth
        image = st["image"] if image is None else image
        self.ask(b"D" + bytes([(1 if smooth else 0) | (2 if image else 0)]), 1)

    def psram_lat(self, n):
        self.ask(b"L" + bytes([n & 31]), 1)

    def psram_write(self, addr, words):
        """Write words (a multiple of 2, at most 16) from die address addr; or a
        list of such (addr, words) chunks, sent back to back and acknowledged
        together."""
        chunks = [(addr, words)] if words is not None else addr
        out = b"".join(b"W" + struct.pack("<I", a)[:3] + bytes([len(w) // 2 & 7])
                       + struct.pack(f"<{len(w)}H", *w) for a, w in chunks)
        if self.ask(out, len(chunks)) != b"W" * len(chunks):
            raise IOError("PSRAM write not acknowledged")

    def psram_read(self, addr, pairs, regs=False):
        a = addr | (0x800000 if regs else 0)
        b = self.ask(b"Q" + struct.pack("<I", a)[:3] + bytes([pairs & 7]), 4 * pairs)
        return list(struct.unpack(f"<{2 * pairs}H", b))

    def push(self, words):
        b = self.ask(b"T" + bytes([len(words)]) + struct.pack(f"<{len(words)}H", *words), 3)
        return b[1] | b[2] << 8


# ---- pictures
STD = [(0, 0, 0), (0, 0, 1), (1, 0, 0), (1, 0, 1), (0, 1, 0), (0, 1, 1), (1, 1, 0), (1, 1, 1)]


def std_colour(c, bright):
    v = 0xFF if bright else 0xD7
    return tuple(v * x for x in STD[c])


def plus_colour(p):
    g, r, b2 = p >> 5, (p >> 2) & 7, p & 3
    b = (b2 << 1) | (1 if b2 else 0)
    w = lambda v: (v << 5) | (v << 2) | (v >> 1)
    return (w(r), w(g), w(b))


def write_png(path, w, h, rgb):
    raw = b"".join(b"\0" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def screen(link, path):
    st = link.status()
    base = 0x2000 if (st["model128"] and st["page"] & 8) else 0
    data = link.read(base, 6912)
    plus = st["umode"] & 1
    pal = [plus_colour(p) for p in link.palette()] if plus else None
    B = 32
    w, h = 256 + 2 * B, 192 + 2 * B
    border = pal[8 + st["border"]] if plus else std_colour(st["border"], 0)
    img = bytearray(bytes(border) * (w * h))
    for y in range(192):
        row = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
        for cx in range(32):
            bits = data[row + cx]
            a = data[6144 + (y >> 3) * 32 + cx]
            fl, br, paper, ink = a >> 7, (a >> 6) & 1, (a >> 3) & 7, a & 7
            if plus:
                ci, cp = pal[(fl * 2 + br) * 16 + ink], pal[(fl * 2 + br) * 16 + 8 + paper]
            else:
                ci, cp = std_colour(ink, br), std_colour(paper, br)
            for bit in range(8):
                o = ((y + B) * w + B + cx * 8 + bit) * 3
                img[o:o + 3] = bytes(ci if bits & (0x80 >> bit) else cp)
    write_png(path, w, h, bytes(img))
    print(f"wrote {path}")


# ---- keys
def press(link, names, frames=10):
    link.keys(names)
    time.sleep(frames * FRAME)
    link.keys()
    time.sleep(5 * FRAME)


def type_keys(link, text):
    for k in text.split():
        press(link, k.split("+"))


# ---- tapes: lists of pulse lengths (T-states at 3.5 MHz), pauses as ("pause", ms)
def standard_block(data, pilot=2168, sync1=667, sync2=735, zero=855, one=1710, pilot_n=None,
                   last_bits=8, pause=1000):
    out = []
    if pilot_n is None:
        pilot_n = 8063 if data and data[0] < 0x80 else 3223
    out += [pilot] * pilot_n
    if sync1:
        out += [sync1, sync2]
    out += data_pulses(data, zero, one, last_bits)
    if pause:
        out.append(("pause", pause))
    return out


def data_pulses(data, zero, one, last_bits=8):
    out = []
    for i, byte in enumerate(data):
        nbits = last_bits if i == len(data) - 1 else 8
        for bit in range(nbits):
            p = one if byte & (0x80 >> bit) else zero
            out += [p, p]
    return out


def tap_blocks(blob):
    """A .tap's blocks (flag byte first, checksum last)."""
    out, i = [], 0
    while i + 2 <= len(blob):
        n = blob[i] | blob[i + 1] << 8
        out.append(blob[i + 2:i + 2 + n])
        i += 2 + n
    return out


def read_tap(blob, first=0, last=None):
    out = []
    for b in tap_blocks(blob)[first:None if last is None else last + 1]:
        out += standard_block(b)
    return out


def list_blocks(path):
    for k, b in enumerate(tap_blocks(open(path, "rb").read())):
        if b[0] == 0 and len(b) == 19:
            kind = ("Program", "Number array", "Character array", "Bytes")[b[1] & 3]
            print(f"{k:3}  header  {kind:15} {b[2:12].decode('latin1')!r}  "
                  f"length {b[12] | b[13] << 8}, start {b[14] | b[15] << 8}")
        else:
            print(f"{k:3}  data    {len(b) - 2} bytes")


def read_tzx(blob):
    if blob[:8] != b"ZXTape!\x1a":
        sys.exit("not a TZX file")
    out, i, loops = [], 10, []
    w = lambda o: blob[o] | blob[o + 1] << 8
    w3 = lambda o: blob[o] | blob[o + 1] << 8 | blob[o + 2] << 16
    blocks = []
    while i < len(blob):
        blocks.append(i)
        bid = blob[i]
        i += 1
        if bid == 0x10:
            n = w(i + 2); i += 4 + n
        elif bid == 0x11:
            n = w3(i + 15); i += 18 + n
        elif bid == 0x12:
            i += 4
        elif bid == 0x13:
            i += 1 + 2 * blob[i]
        elif bid == 0x14:
            n = w3(i + 7); i += 10 + n
        elif bid == 0x15:
            n = w3(i + 5); i += 8 + n
        elif bid in (0x18, 0x19):
            i += 4 + struct.unpack_from("<I", blob, i)[0]
        elif bid == 0x20 or bid == 0x23 or bid == 0x24:
            i += 2
        elif bid == 0x21:
            i += 1 + blob[i]
        elif bid in (0x22, 0x25, 0x27):
            pass
        elif bid == 0x26:
            i += 2 + 2 * w(i)
        elif bid == 0x28 or bid == 0x32:
            i += 2 + w(i)
        elif bid == 0x2A:
            i += 4
        elif bid == 0x2B:
            i += 5
        elif bid == 0x30:
            i += 1 + blob[i]
        elif bid == 0x31:
            i += 2 + blob[i + 1]
        elif bid == 0x33:
            i += 1 + 3 * blob[i]
        elif bid == 0x35:
            i += 20 + struct.unpack_from("<I", blob, i + 16)[0]
        elif bid == 0x5A:
            i += 9
        else:
            i += 4 + struct.unpack_from("<I", blob, i)[0]   # extension rule
    k = 0
    while k < len(blocks):
        o = blocks[k]
        bid, b = blob[o], o + 1
        if bid == 0x10:
            pause, n = w(b), w(b + 2)
            out += standard_block(blob[b + 4:b + 4 + n], pause=pause)
        elif bid == 0x11:
            pilot, s1, s2, zero, one, pn = (w(b + j) for j in range(0, 12, 2))
            last, pause, n = blob[b + 12], w(b + 13), w3(b + 15)
            out += standard_block(blob[b + 18:b + 18 + n], pilot, s1, s2, zero, one, pn, last, pause)
        elif bid == 0x12:
            out += [w(b)] * w(b + 2)
        elif bid == 0x13:
            out += [w(b + 1 + 2 * j) for j in range(blob[b])]
        elif bid == 0x14:
            zero, one, last, pause, n = w(b), w(b + 2), blob[b + 4], w(b + 5), w3(b + 7)
            out += data_pulses(blob[b + 10:b + 10 + n], zero, one, last)
            if pause:
                out.append(("pause", pause))
        elif bid == 0x15:
            tps, pause, last, n = w(b), w(b + 2), blob[b + 4], w3(b + 5)
            level, run = None, 0
            for j in range(n):
                byte = blob[b + 8 + j]
                for bit in range(last if j == n - 1 else 8):
                    v = (byte >> (7 - bit)) & 1
                    if level is None or v == level:
                        run += tps
                    else:
                        out.append(run); run = tps
                    level = v
            if run:
                out.append(run)
            if pause:
                out.append(("pause", pause))
        elif bid == 0x20:
            out.append(("pause", w(b)) if w(b) else ("stop",))
        elif bid == 0x24:
            loops.append([k, w(b)])
        elif bid == 0x25 and loops:
            loops[-1][1] -= 1
            if loops[-1][1] > 0:
                k = loops[-1][0]
            else:
                loops.pop()
        elif bid in (0x18, 0x19):
            sys.exit(f"TZX block 0x{bid:02X} isn't supported")
        k += 1
    return out


# ---- snapshots as tapes
def read_sna(blob):
    """A 48K .sna: registers and RAM 0x4000-0xFFFF. PC is on its stack."""
    if len(blob) != 49179:
        sys.exit("only 48K .sna files (49179 bytes)")
    h = blob[:27]
    w = lambda o: h[o] | h[o + 1] << 8
    ram = bytearray(blob[27:])
    sp = w(23)
    pc = ram[sp - 0x4000] | ram[sp - 0x4000 + 1] << 8
    return ram, dict(i=h[0], hl_=w(1), de_=w(3), bc_=w(5), af_=w(7), hl=w(9), de=w(11), bc=w(13),
                     iy=w(15), ix=w(17), iff=(h[19] >> 2) & 1, r=h[20], af=w(21), sp=sp + 2, im=h[25] & 3,
                     border=h[26] & 7, pc=pc)


def z80_unpack(data, size=None):
    out, i = bytearray(), 0
    while i < len(data) and (size is None or len(out) < size):
        if data[i] == 0xED and i + 1 < len(data) and data[i + 1] == 0xED:
            out += bytes([data[i + 3]]) * data[i + 2]
            i += 4
        else:
            out.append(data[i])
            i += 1
    return out


def read_z80(blob):
    """A 48K .z80 (versions 1, 2 and 3)."""
    h = blob
    w = lambda o: h[o] | h[o + 1] << 8
    f1 = h[12] if h[12] != 255 else 1
    regs = dict(af=h[0] << 8 | h[1], bc=w(2), hl=w(4), pc=w(6), sp=w(8), i=h[10],
                r=(h[11] & 0x7F) | ((f1 & 1) << 7), border=(f1 >> 1) & 7, de=w(13), bc_=w(15), de_=w(17),
                hl_=w(19), af_=h[21] << 8 | h[22], iy=w(23), ix=w(25), iff=h[27] & 1, im=h[29] & 3)
    if regs["pc"]:                                     # version 1: one 48K block
        data = blob[30:]
        ram = z80_unpack(data[:-4] if f1 & 0x20 else data, 49152) if f1 & 0x20 else bytearray(data[:49152])
    else:
        extra = w(30)
        regs["pc"] = w(32)
        hw = h[34]
        if (extra == 23 and hw not in (0, 1)) or (extra > 23 and hw not in (0, 1, 3)):
            sys.exit("only 48K .z80 snapshots")
        ram = bytearray(49152)
        i = 32 + extra
        while i + 3 <= len(blob):
            n, page = w(i), blob[i + 2]
            i += 3
            raw = blob[i:i + (16384 if n == 0xFFFF else n)]
            i += 16384 if n == 0xFFFF else n
            mem = bytes(raw) if n == 0xFFFF else z80_unpack(raw, 16384)
            at = {8: 0x0000, 4: 0x4000, 5: 0x8000}.get(page)
            if at is not None:
                ram[at:at + 16384] = mem[:16384]
    if len(ram) != 49152:
        sys.exit("couldn't unpack the .z80's memory")
    return ram, regs


def tap_block(data):
    data = bytes(data)
    x = 0
    for b in data:
        x ^= b
    return struct.pack("<H", len(data) + 1) + data + bytes([x])


def tap_header(kind, name, length, p1, p2):
    return tap_block(bytes([0, kind]) + name.encode()[:10].ljust(10) + struct.pack("<HHH", length, p1, p2))


def snapshot_tape(ram, g):
    """A 48K snapshot as a .tap that LOAD "" loads with the ROM's own loader:
       1. BASIC: 10 LOAD ""CODE : RANDOMIZE USR VAL "16384"
       2. CODE at 16384 (in the screen, which comes last): sets SP in the
          screen, loads 0x5B00-0xFFFF with LD-BYTES, copies the stub just below
          the snapshot's SP (its free stack area) and jumps to it
       3. 0x5B00-0xFFFF, headerless
       4. the screen, headerless: loaded by the stub, which then puts back
          every register, the border, IM and IFF, and returns to PC through
          AF and PC words it keeps just below SP."""
    w = lambda v: [v & 0xFF, v >> 8]
    sp = g["sp"] or 0x10000
    im = {0: [0xED, 0x46], 1: [0xED, 0x56], 2: [0xED, 0x5E]}[min(g["im"], 2)]
    def stub_at(S):
        c = [0x31] + w(S)                                  # ld sp,S
        c += [0xDD, 0x21] + w(0x4000) + [0x11] + w(6912)   # ld ix,0x4000; ld de,6912
        c += [0x3E, 0xFF, 0x37, 0xCD, 0x56, 0x05]          # ld a,0xFF; scf; call LD-BYTES
        c += [0xF3, 0xD2, 0x00, 0x00]                      # di; jp nc,0
        c += [0x01] + w(g["bc_"]) + [0x11] + w(g["de_"]) + [0x21] + w(g["hl_"]) + [0xD9]
        c += [0x31] + w(sp - 6) + [0xF1, 0x08]             # ld sp,AF' word; pop af; ex af,af'
        c += [0x01] + w(g["bc"]) + [0x11] + w(g["de"]) + [0x21] + w(g["hl"])
        c += [0xDD, 0x21] + w(g["ix"]) + [0xFD, 0x21] + w(g["iy"])
        c += [0x3E, g["i"], 0xED, 0x47]                    # ld i,a
        c += [0x3E, g["border"], 0xD3, 0xFE]               # border
        c += im
        c += [0x3E, (g["r"] - 2) & 0xFF, 0xED, 0x4F]       # ld r,a (close enough)
        c += [0xF1] + ([0xFB] if g["iff"] else []) + [0xC9]   # pop af; [ei]; ret -> PC
        return c + w(g["af_"]) + w(g["af"]) + w(g["pc"])
    n = len(stub_at(0))
    S = sp - n
    if S < 0x5B00 + 32 or sp > 0x10000:
        sys.exit(f"the snapshot's SP (0x{sp & 0xFFFF:04X}) leaves no room for the loader's stub")
    stub = stub_at(S)
    L = 0x4000
    code = [0xF3, 0x31] + w(0x4800)                        # di; ld sp,0x4800 (in the screen)
    code += [0xDD, 0x21] + w(0x5B00) + [0x11] + w(0xA500)
    code += [0x3E, 0xFF, 0x37, 0xCD, 0x56, 0x05, 0xF3, 0xD2, 0x00, 0x00]
    src = L + len(code) + 14
    code += [0x21] + w(src) + [0x11] + w(S) + [0x01] + w(n) + [0xED, 0xB0] + [0xC3] + w(S)
    assert L + len(code) == src
    code += stub
    line = bytes([0xEF, 0x22, 0x22, 0xAF, 0x3A, 0xF9, 0xC0, 0xB0]) + b'"16384"' + b"\r"
    prog = struct.pack(">H", 10) + struct.pack("<H", len(line)) + line
    tap = tap_header(0, "snapshot", len(prog), 10, len(prog)) + tap_block(b"\xff" + prog)
    tap += tap_header(3, "loader", len(code), 0x4000, 32768) + tap_block(b"\xff" + bytes(code))
    tap += tap_block(b"\xff" + bytes(ram[0x1B00:]))
    tap += tap_block(b"\xff" + bytes(ram[:0x1B00]))
    return tap


def snapshot_file(path):
    blob = open(path, "rb").read()
    ram, regs = read_sna(blob) if path.lower().endswith(".sna") else read_z80(blob)
    print(f"{path}: PC 0x{regs['pc']:04X} SP 0x{regs['sp'] & 0xFFFF:04X} IM {regs['im']} "
          f"interrupts {'on' if regs['iff'] else 'off'}")
    return snapshot_tape(ram, regs)


def to_words(pulses):
    """Pulses (and pauses) as FIFO words: 15-bit lengths, bit 15 = keep the level."""
    words = []
    for p in pulses:
        if isinstance(p, tuple):
            if p[0] == "pause":
                t = p[1] * 3500
                while t > 0:
                    words.append(0x8000 | min(t, 0x7FFF))
                    t -= 0x7FFF
            continue                                   # "stop": just carry on
        while p > 0x7FFF:
            words.append(0x8000 | 0x7FFF)
            p -= 0x7FFF
        words.append(max(p, 1))
    return words


def play(link, path, first=0, last=None):
    low = path.lower()
    if low.endswith((".sna", ".z80")):
        pulses = read_tap(snapshot_file(path))
    else:
        blob = open(path, "rb").read()
        if low.endswith(".tzx"):
            if first or last is not None:
                sys.exit("from/to: .tap files only")
            pulses = read_tzx(blob)
        else:
            pulses = read_tap(blob, first, last)
            if first or last is not None:
                print(f"blocks {first} to {last if last is not None else 'the end'}")
    words = to_words(pulses)
    total = sum(w & 0x7FFF for w in words) / 3.5e6
    print(f"{path}: {len(words)} pulses, {total:.0f} s at tape speed")
    link.tape_clear(0)
    i, free, start, shown, dry = 0, 2048, time.monotonic(), -1, 0
    while i < len(words):
        if free >= 64:
            n = min(255, free - 8, len(words) - i)
            free = link.push(words[i:i + n])
            if i and free + n >= 2048:                 # it ran dry before this push
                dry += 1
                print(f"  warning: the tape FIFO ran empty at {time.monotonic() - start:.0f} s", flush=True)
            i += n
        else:
            time.sleep(0.02)
            free = link.status()["free"]
        done = int(100 * i / len(words))
        if done // 10 != shown:
            shown = done // 10
            print(f"  {done}%  {time.monotonic() - start:.0f} s", flush=True)
    while True:                                        # let the FIFO run out
        st = link.status()
        if st["free"] == 2048 and not st["playing"]:
            break
        time.sleep(0.1)
    print(f"  played in {time.monotonic() - start:.0f} s" + (f", ran dry {dry} times" if dry else ""))


# ---- HD and the PSRAM
def rgb565(r, g, b):
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


def test_card():
    """256 x 192: colour bars, red/green/blue/grey ramps, a grid on the 8 x 8
    cells and a white frame, as RGB565 words, line by line."""
    bars = [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0),
            (255, 0, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0)]
    out = []
    for y in range(192):
        for x in range(256):
            if x in (0, 255) or y in (0, 191):
                c = (255, 255, 255)
            elif y < 96:
                c = bars[x // 32]
                if (x % 8 == 0 or y % 8 == 0) and y >= 64:
                    c = (128, 128, 128)
            else:
                c = [(x, 0, 0), (0, x, 0), (0, 0, x), (x, x, x)][(y - 96) // 24]
            out.append(rgb565(*c))
    return out


def picture(path):
    from PIL import Image
    im = Image.open(path).convert("RGB").resize((256, 192), Image.LANCZOS)
    return [rgb565(*im.getpixel((x, y))) for y in range(192) for x in range(256)]


def hd_image(link, words):
    """Line t at die address t * 128 (256 words); 8 pairs a command."""
    t0 = time.time()
    chunks = [(i // 2, words[i:i + 16]) for i in range(0, len(words), 16)]
    for k in range(0, len(chunks), 32):
        link.psram_write(chunks[k:k + 32], None)
        print(f"\r{k * 16 * 100 // len(words)}%", end="", flush=True)
    print(f"\r{len(words)} words in {time.time() - t0:.1f} s")


def psram_id(link):
    names = [("ID0", 0x000000), ("ID1", 0x000001), ("CR0", 0x000800), ("CR1", 0x000801)]
    for name, a in names:
        w = link.psram_read(a, 1, regs=True)
        # each die gives its 16-bit register high byte first: die 0 on the
        # low byte of each word, die 1 on the high byte
        d0 = (w[0] & 0xFF) << 8 | (w[1] & 0xFF)
        d1 = (w[0] >> 8) << 8 | (w[1] >> 8)
        print(f"{name}: die 0 {d0:04X}, die 1 {d1:04X}")
    print(link.status())


def psram_test(link, base=0x100000, n=2048):
    import random
    words = [random.randrange(65536) for _ in range(n)]
    link.psram_write([(base + i // 2, words[i:i + 16]) for i in range(0, n, 16)], None)
    got = []
    for i in range(0, n, 16):
        got += link.psram_read(base + i // 2, 8)
    bad = [i for i in range(n) if got[i] != words[i]]
    print(f"{n} words, {len(bad)} wrong")
    if bad:
        for i in bad[:8]:
            print(f"  word {i}: wrote {words[i]:04X}, read {got[i]:04X}")
        # data written too early or too late lands shifted: look for it
        for sh in range(-8, 9):
            if sh and sum(got[i + sh] == words[i] for i in range(16, n - 16)) > n // 4:
                # +2: the PSRAM took data one CK cycle before it was sent
                print(f"  the data reads back {sh:+d} words out: try 'psram lat' {-sh // 2:+d} cycles"
                      " from the current one (11 at power-up)")
    st = link.status()
    if st["psram_timeout"]:
        print("  a read timed out (no RWDS from the PSRAM)")
    return not bad


def main(args):
    if args[0] == "tap":
        open(args[2], "wb").write(snapshot_file(args[1]))
        print(f"wrote {args[2]}")
        return
    if args[0] == "blocks":                            # no link needed
        list_blocks(args[1])
        return
    link = Link()
    try:
        while args:
            cmd = args.pop(0)
            if cmd == "status":
                print(link.status())
            elif cmd == "screen":
                screen(link, args.pop(0))
            elif cmd in ("key", "type"):
                text = args.pop(0)
                link.control(True)
                if cmd == "key":
                    press(link, text.split("+"))
                else:
                    type_keys(link, text)
            elif cmd in ("load", "play"):
                path = args.pop(0)
                if path.lower().endswith((".sna", ".z80")) and link.status()["model128"]:
                    sys.exit("snapshots are 48K only for now: on a 128K the Tape Loader runs 128 BASIC")
                link.control(True)
                if cmd == "load":
                    type_keys(link, "ENTER" if link.status()["model128"] else "J SYM+P SYM+P ENTER")
                first, last = 0, None
                if args[:1] == ["from"]:
                    args.pop(0); first = int(args.pop(0))
                if args[:1] == ["to"]:
                    args.pop(0); last = int(args.pop(0))
                play(link, path, first, last)
            elif cmd == "blocks":
                list_blocks(args.pop(0))
            elif cmd == "wait":
                time.sleep(float(args.pop(0)))
            elif cmd == "hd":
                sub = args.pop(0)
                if sub in ("on", "off"):
                    link.hd(smooth=sub == "on")
                elif sub == "image":
                    path = args.pop(0) if args and os.path.exists(args[0]) else None
                    hd_image(link, picture(path) if path else test_card())
                    link.hd(image=True)
                elif sub == "noimage":
                    link.hd(image=False)
                else:
                    sys.exit("hd on, hd off, hd image [FILE] or hd noimage")
            elif cmd == "psram":
                sub = args.pop(0)
                if sub == "id":
                    psram_id(link)
                elif sub == "test":
                    psram_test(link)
                elif sub == "lat":
                    link.psram_lat(int(args.pop(0)))
                else:
                    sys.exit("psram id, psram test or psram lat N")
            else:
                sys.exit(f"unknown command {cmd!r}: see the help (python tools/link.py)")
            link.control(False)
    finally:
        try:
            link.keys()
            link.control(False)
        except Exception:
            pass


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
    else:
        main(sys.argv[1:])
