; zx-tang-hd test tape: FLASH, 128K screen paging and ULAplus, with no typing.
;
; Load it from tape (on a 128K: Tape Loader). It loops through three tests
; for ever, each named at the top of the screen; compare the HDMI picture with
; the Spectrum's own display. Reset the Spectrum to stop it.
;
;   1. FLASH (border blue, 10 s): left half steady, right half flashing,
;      upper block BRIGHT 0, lower block BRIGHT 1.
;   2. Paging (128K only, border green): a blue bank 5 screen and a red bank 7
;      screen, swapped every 2 s, three times. Line 21 of the bank 5 screen is
;      written through 0xC000 with bank 5 paged there, the bank 7 screen all
;      through 0xC000 with bank 7 paged there.
;   3. ULAplus (border magenta): palette register read-back (OK or FAIL and
;      the value read), then a 64-cell grid shown with the palette off (3 s),
;      on (8 s: 64 colours, HDMI only) and off again (3 s).
;
; Build: sjasmplus zxhd_test.asm  ->  zxhd_test.tap
; The program never returns to BASIC, so it may use bank 7 and 0xC000 freely.

        DEVICE ZXSPECTRUM48

ROM_FONT    equ 0x3D00
PORT_7FFD   equ 0x7FFD
ULAP_REG    equ 0xBF3B
ULAP_DATA   equ 0xFF3B
P_ROM1      equ 0x10            ; 7FFD: 48 BASIC ROM, bank 0 at 0xC000, screen 5

; ---------------------------------------------------------------------------
; BASIC loader: 10 CLEAR VAL "32767": LOAD ""CODE : RANDOMIZE USR VAL "32768"
        ORG 0x6000
basic:
        db 0, 10                ; line 10
        dw .end - .text
.text:  db 0xFD, 0xB0, '"32767"', ':'           ; CLEAR VAL "32767":
        db 0xEF, '""', 0xAF, ':'                ; LOAD ""CODE :
        db 0xF9, 0xC0, 0xB0, '"32768"', 0x0D    ; RANDOMIZE USR VAL "32768"
.end:
basic_len equ $ - basic

; ---------------------------------------------------------------------------
        ORG 0x8000
start:
        di
        ld sp, 0x7FF0
        ld a, P_ROM1            ; on a 48K this port is ignored (A0 = 1)
        call page

        ; 128K? Bank 7 and bank 0 at 0xC000 differ only on a 128K.
        ld a, P_ROM1 | 7
        call page
        ld a, 0x55
        ld (0xC000), a
        ld a, P_ROM1
        call page
        ld a, 0xAA
        ld (0xC000), a
        ld a, P_ROM1 | 7
        call page
        ld a, (0xC000)
        sub 0x55                ; 0 on a 128K
        ld a, 0
        jr nz, .m48
        inc a
.m48:   ld (is128), a
        ld a, P_ROM1
        call page

        call ulap_off
        im 1                    ; the 48 ROM's interrupt: HALT waits a frame
        ei

main:
        call test_flash
        ld a, (is128)
        or a
        call nz, test_paging
        call test_ulaplus
        jr main

; ---------------------------------------------------------------------------
; Test 1: FLASH
test_flash:
        ld a, 1
        out (0xFE), a
        ld a, 0x40
        ld (scrbase), a
        ld h, 0x40
        ld a, 0x38              ; black on white
        call cls
        ld a, 0x38
        call title
        ld hl, s_t1
        ld bc, 0x0000
        ld a, 0x38
        call print
        ld hl, s_t1b
        ld bc, 0x0200
        ld a, 0x38
        call print
        ld hl, s_br0
        ld bc, 0x0300
        ld a, 0x38
        call print
        ld b, 4
        ld d, 0x00
        call flash_grid
        ld hl, s_br1
        ld bc, 0x0C00
        ld a, 0x38
        call print
        ld b, 13
        ld d, 0x40
        call flash_grid
        ld bc, 500              ; 10 s
        jp wait

; 8 rows from row b: paper = row (0-7), ink = 7 - row, right half FLASH 1.
; d = 0x00 or 0x40 (BRIGHT).
flash_grid:
        ld e, 0
.row:   ld c, 0
.col:   ld a, e
        rlca
        rlca
        rlca
        ld l, a                 ; paper
        ld a, 7
        sub e
        or l
        or d
        ld l, a
        ld a, c
        cp 16
        ld a, l
        jr c, .steady
        or 0x80
.steady:
        push bc
        push de
        ld e, 0xF0              ; left half of each cell ink, right half paper
        call cell
        pop de
        pop bc
        inc c
        ld a, c
        cp 32
        jr nz, .col
        inc b
        inc e
        ld a, e
        cp 8
        jr nz, .row
        ret

; ---------------------------------------------------------------------------
; Test 2: screen paging (128K)
test_paging:
        ld a, 4
        out (0xFE), a

        ; bank 5 screen, through 0x4000: white on blue, checkerboard
        ld a, 0x40
        ld (scrbase), a
        ld h, 0x40
        ld a, 0x0F
        call cls
        ld a, 0x0F
        call title
        ld hl, s_t2
        ld bc, 0x0000
        ld a, 0x0F
        call print
        ld hl, s_b5
        ld bc, 0x0200
        ld a, 0x4F
        call print
        ld hl, s_swap
        ld bc, 0x0300
        ld a, 0x0F
        call print
        ld e, 0x55
        ld a, 0x0E              ; yellow on blue
        call pattern
        ; line 21 through 0xC000, bank 5 paged there
        ld a, P_ROM1 | 5
        call page
        ld a, 0xC0
        ld (scrbase), a
        ld hl, s_viac
        ld bc, 0x1400
        ld a, 0x0F
        call print
        ld a, P_ROM1
        call page

        ; bank 7 screen, all through 0xC000: white on red, stripes
        ld a, P_ROM1 | 7
        call page
        ld a, 0xC0
        ld (scrbase), a
        ld h, 0xC0
        ld a, 0x17
        call cls
        ld a, 0x17
        call title
        ld hl, s_t2
        ld bc, 0x0000
        ld a, 0x17
        call print
        ld hl, s_b7
        ld bc, 0x0200
        ld a, 0x57
        call print
        ld hl, s_swap
        ld bc, 0x0300
        ld a, 0x17
        call print
        ld e, 0x0F
        ld a, 0x16              ; yellow on red
        call pattern
        ld hl, s_viac7
        ld bc, 0x1400
        ld a, 0x17
        call print
        ld a, P_ROM1
        call page
        ld a, 0x40
        ld (scrbase), a

        ld d, 3
.flip:  push de
        ld a, P_ROM1 | 8        ; show bank 7
        call page
        ld bc, 100
        call wait
        ld a, P_ROM1            ; show bank 5
        call page
        ld bc, 100
        call wait
        pop de
        dec d
        jr nz, .flip
        ret

; rows 6-17, every cell pattern e, attribute a
pattern:
        ld b, 6
.row:   ld c, 0
.col:   push af
        push bc
        push de
        call cell
        pop de
        pop bc
        pop af
        inc c
        bit 5, c
        jr z, .col
        inc b
        push af
        ld a, b
        cp 18
        jr z, .done
        pop af
        jr .row
.done:  pop af
        ret

; ---------------------------------------------------------------------------
; Test 3: ULAplus
test_ulaplus:
        ld a, 3
        out (0xFE), a
        ld a, 0x40
        ld (scrbase), a
        ld h, 0x40
        ld a, 0x38
        call cls
        ld a, 0x38
        call title
        ld hl, s_t3
        ld bc, 0x0000
        ld a, 0x38
        call print

        ; read-back: palette entry 5 = 0xA5, then read it
        ld bc, ULAP_REG
        ld a, 5
        out (c), a
        ld b, high ULAP_DATA
        ld a, 0xA5
        out (c), a
        ld b, high ULAP_REG
        ld a, 5
        out (c), a
        ld b, high ULAP_DATA
        in a, (c)
        push af
        ld hl, s_rb
        ld bc, 0x1600
        ld a, 0x38
        call print              ; c ends after the text
        pop af
        push af
        cp 0xA5
        ld hl, s_ok
        jr z, .rb
        ld hl, s_fail
.rb:    ld a, 0x38
        call print
        pop af
        call hexbyte

        call ulap_grid
        ld hl, s_off
        ld bc, 0x0200
        ld a, 0x38
        call print
        ld bc, 150
        call wait

        call ulap_load
        ld bc, ULAP_REG
        ld a, 0x40              ; mode group
        out (c), a
        ld b, high ULAP_DATA
        ld a, 1                 ; palette on
        out (c), a
        ld hl, s_on
        ld bc, 0x0200
        ld a, 0x38
        call print
        ld bc, 400
        call wait

        call ulap_off
        ld hl, s_again
        ld bc, 0x0200
        ld a, 0x38
        call print
        ld bc, 150
        jp wait

; 4 rows of 16 cells (one per CLUT), each cell 2 columns x 3 rows:
; cells 0-7 solid ink 0-7, cells 8-15 solid paper 0-7.
ulap_grid:
        ld d, 0                 ; CLUT
.clut:  ld e, 0                 ; entry
.ent:   ld a, d
        rrca
        rrca                    ; CLUT << 6 = FLASH, BRIGHT
        ld l, a
        ld a, e
        cp 8
        jr nc, .paper
        or l
        ld h, 0xFF              ; pixels set: ink
        jr .draw
.paper: and 7
        rlca
        rlca
        rlca
        or l
        ld h, 0x00              ; pixels clear: paper
.draw:  ld l, a                 ; l = attr, h = pattern
        ld a, d                 ; row = 5 + CLUT * 4
        add a, a
        add a, a
        add a, 5
        ld b, a
        ld a, e
        add a, a
        ld c, a                 ; col = entry * 2
        ld a, 3
.rows:  push af
        push bc
        push de
        push hl
        ld a, l
        ld e, h
        call cell
        pop hl
        push hl
        inc c
        ld a, l
        ld e, h
        call cell
        pop hl
        pop de
        pop bc
        pop af
        inc b
        dec a
        jr nz, .rows
        inc e
        ld a, e
        cp 16
        jr nz, .ent
        inc d
        ld a, d
        cp 4
        jr nz, .clut
        ret

; palette: entry n = G (n >> 3), R (n & 7), B (n >> 4) & 3; 15 white, 0 black
ulap_load:
        ld e, 0
.ent:   ld bc, ULAP_REG
        ld a, e
        out (c), a
        ld a, e
        and 0x38
        rlca
        rlca
        ld d, a
        ld a, e
        and 7
        rlca
        rlca
        or d
        ld d, a
        ld a, e
        rrca
        rrca
        rrca
        rrca
        and 3
        or d
        ld d, a
        ld a, e
        cp 15
        jr nz, .set
        ld d, 0xFF
.set:   ld b, high ULAP_DATA
        ld a, d
        out (c), a
        inc e
        ld a, e
        cp 64
        jr nz, .ent
        ret

ulap_off:
        ld bc, ULAP_REG
        ld a, 0x40
        out (c), a
        ld b, high ULAP_DATA
        xor a
        out (c), a
        ret

; ---------------------------------------------------------------------------
; Helpers

; a = value for port 0x7FFD
page:
        ld bc, PORT_7FFD
        out (c), a
        ret

; bc = frames
wait:
        halt
        dec bc
        ld a, b
        or c
        jr nz, wait
        ret

; row 1: the machine type this program found; a = attribute
title:
        ld e, a
        ld a, (is128)
        or a
        ld hl, s_48
        jr z, .p
        ld hl, s_128
.p:     ld bc, 0x0100
        ld a, e
        jp print

; h = screen base high byte (0x40 or 0xC0), a = attribute
cls:
        push af
        ld l, 0
        ld d, h
        ld e, 1
        ld (hl), 0
        ld bc, 6143
        ldir
        pop af
        ex de, hl               ; hl = base + 0x1800
        ld d, h
        ld e, l
        inc de
        ld (hl), a
        ld bc, 767
        ldir
        ret

; hl = text (0 at the end), b = row, c = column, a = attribute.
; Returns c = the column after the text.
print:
        ld (pattr), a
.next:  ld a, (hl)
        or a
        ret z
        push hl
        push bc
        call putchar
        pop bc
        pop hl
        inc hl
        inc c
        jr .next

; a = character, b = row, c = column; attribute from pattr, screen from scrbase
putchar:
        sub 32
        ld l, a
        ld h, 0
        add hl, hl
        add hl, hl
        add hl, hl
        ld de, ROM_FONT
        add hl, de
        ex de, hl               ; de = glyph
        call celladdr
        push hl
        ld b, 8
.line:  ld a, (de)
        ld (hl), a
        inc de
        inc h
        djnz .line
        pop hl
        call attraddr
        ld a, (pattr)
        ld (hl), a
        ret

; b = row, c = column, a = attribute, e = pixel pattern for all 8 lines
cell:
        push af
        call celladdr
        push hl
        ld d, 8
.line:  ld (hl), e
        inc h
        dec d
        jr nz, .line
        pop hl
        call attraddr
        pop af
        ld (hl), a
        ret

; b = row, c = column -> hl = first pixel line of that cell
celladdr:
        ld a, b
        and 0x18
        ld h, a
        ld a, (scrbase)
        or h
        ld h, a
        ld a, b
        and 7
        rrca
        rrca
        rrca
        or c
        ld l, a
        ret

; hl = celladdr result -> hl = the cell's attribute
attraddr:
        ld a, h
        rrca
        rrca
        rrca
        and 3
        ld h, a
        ld a, (scrbase)
        add a, 0x18
        add a, h
        ld h, a
        ret

; a = byte, printed in hex at b, c (c moves on)
hexbyte:
        push af
        rrca
        rrca
        rrca
        rrca
        call .digit
        pop af
.digit: and 15
        add a, '0'
        cp '9' + 1
        jr c, .put
        add a, 'A' - '9' - 1
.put:   push bc
        call putchar
        pop bc
        inc c
        ret

; ---------------------------------------------------------------------------
s_t1:   db "ZX-TANG-HD TEST 1: FLASH", 0
s_t1b:  db "LEFT STEADY     RIGHT FLASHES", 0
s_br0:  db "BRIGHT 0", 0
s_br1:  db "BRIGHT 1", 0
s_t2:   db "ZX-TANG-HD TEST 2: PAGING", 0
s_b5:   db "THIS IS THE BANK 5 SCREEN", 0
s_b7:   db "THIS IS THE BANK 7 SCREEN", 0
s_swap: db "SWAPS EVERY 2 SECONDS", 0
s_viac: db "BANK 5 LINE WRITTEN VIA 0XC000", 0
s_viac7: db "WHOLE BANK 7 WRITTEN VIA 0XC000", 0
s_t3:   db "ZX-TANG-HD TEST 3: ULAPLUS", 0
s_rb:   db "READ-BACK ", 0
s_ok:   db "OK ", 0
s_fail: db "FAIL ", 0
s_off:  db "PALETTE OFF: NORMAL COLOURS ", 0
s_on:   db "PALETTE ON: 64 COLOURS (HDMI)", 0
s_again: db "PALETTE OFF AGAIN            ", 0
s_48:   db "48K", 0
s_128:  db "128K", 0

is128:  db 0
scrbase: db 0x40
pattr:  db 0x38
code_end:

        EMPTYTAP "zxhd_test.tap"
        SAVETAP "zxhd_test.tap", BASIC, "zxhd test", basic, basic_len, 10
        SAVETAP "zxhd_test.tap", CODE, "zxhd code", start, code_end - start
