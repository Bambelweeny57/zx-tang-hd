; zx-tang-hd PLOT test: screen writes made by ROM code, as the ROM's own
; drawing does them (the +2 menu's box lost the last write of its PLOT).
;
; Calls the 48 ROM's PLOT-SUB (0x22E5) for every pixel of the upper screen
; (x 0-255, y 0-175: 45056 read-modify-writes from code in ROM, each followed
; by the ROM's attribute write), then holds the finished screen for 2 s:
; lines 0-175 all white (bright white ink on black paper), lines 176-191
; black. A black pixel in a finished screen is a write we missed. Then it
; clears the screen and starts again. Interrupts on (IM 1), as in BASIC.
; Border: blue while plotting, green while holding. Reset to stop it.
;
; Build: sjasmplus zxhd_plot.asm  ->  zxhd_plot.tap

        DEVICE ZXSPECTRUM48

PLOT_SUB equ 0x22E5             ; 48 ROM: B = y, C = x; uses IY and P-FLAG
ATTR_T   equ 23695
MASK_T   equ 23696
P_FLAG   equ 23697

; BASIC loader: 10 CLEAR VAL "32767": LOAD ""CODE : RANDOMIZE USR VAL "32768"
        ORG 0x6000
basic:
        db 0, 10
        dw .end - .text
.text:  db 0xFD, 0xB0, '"32767"', ':'
        db 0xEF, '""', 0xAF, ':'
        db 0xF9, 0xC0, 0xB0, '"32768"', 0x0D
.end:
basic_len equ $ - basic

        ORG 0x8000
start:
        di
        ld a, 0x10              ; 128K: 48 ROM, bank 0, screen 5 (ignored on a 48K)
        ld bc, 0x7FFD
        out (c), a
        ld iy, 0x5C3A           ; the ROM's system variables
        ld a, 0x47
        ld (ATTR_T), a
        xor a
        ld (MASK_T), a
        ld (P_FLAG), a          ; OVER 0, INVERSE 0
        im 1
        ei

cycle:  ld a, 1
        out (0xFE), a
        ld hl, 0x4000           ; clear the bitmap, attributes 0x47
        ld (hl), 0
        ld de, 0x4001
        ld bc, 6143
        ldir
        ld hl, 0x5800
        ld (hl), 0x47
        ld de, 0x5801
        ld bc, 767
        ldir

        ld b, 175               ; y from the top down
.row:   ld c, 0
.col:   push bc
        call PLOT_SUB
        pop bc
        inc c
        jr nz, .col
        dec b
        ld a, b
        cp 0xFF
        jr nz, .row

        ld a, 4
        out (0xFE), a
        ld b, 100               ; hold 2 s
.hold:  halt
        djnz .hold
        jr cycle
code_end:

        EMPTYTAP "zxhd_plot.tap"
        SAVETAP "zxhd_plot.tap", BASIC, "zxhd plot", basic, basic_len, 10
        SAVETAP "zxhd_plot.tap", CODE, "zxhd pcode", start, code_end - start
