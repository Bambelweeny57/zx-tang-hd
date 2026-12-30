; zx-tang-hd pattern test: finds screen writes we miss or read wrong.
;
; Every pass writes a new value into all 6144 bitmap bytes (value + 1 each
; pass, so every byte changes every time), then waits 3 frames so a capture
; of the HDMI picture sees a still screen. A byte we missed keeps the old
; value; a bit we read wrong shows up as a third value. The four ways of
; writing take turns:
;   0  LD (HL),E in a loop
;   1  LDIR
;   2  PUSH (two writes 3 T apart, interrupts off while SP is in the screen)
;   3  INC (HL): read-modify-write, like the ROM's PLOT
; Interrupts are on (IM 1) apart from the PUSH fill, like normal programs.
; Attributes: bright white ink on black paper (0x47), rewritten every pass.
; The border shows the value's low 3 bits. Reset the Spectrum to stop it.
;
; Build: sjasmplus zxhd_pattern.asm  ->  zxhd_pattern.tap

        DEVICE ZXSPECTRUM48

PAUSE   equ 3                   ; frames of still screen after each pass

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
        ld sp, 0x7FF0
        ld a, 0x10              ; 128K: 48 ROM (its IM 1 handler), bank 0, screen 5
        ld bc, 0x7FFD
        out (c), a
        xor a
        ld (pat), a
        call fill_ldir          ; start from a known screen: all 0x00
        call attrs
        im 1
        ei

pass:   ld a, (pat)
        inc a
        ld (pat), a
        and 7
        out (0xFE), a
        ld a, (pat)
        and 3
        jr z, .ld
        dec a
        jr z, .ldir
        dec a
        jr z, .push
        call fill_inc
        jr .attr
.ld:    call fill_ld
        jr .attr
.ldir:  call fill_ldir
        jr .attr
.push:  call fill_push
.attr:  call attrs
        ld b, PAUSE
.wait:  halt
        djnz .wait
        jr pass

; LD (HL),E over the bitmap
fill_ld:
        ld a, (pat)
        ld e, a
        ld hl, 0x4000
        ld bc, 6144
.l:     ld (hl), e
        inc hl
        dec bc
        ld a, b
        or c
        jr nz, .l
        ret

; LDIR: the first byte, then copied along
fill_ldir:
        ld a, (pat)
        ld hl, 0x4000
        ld (hl), a
        ld de, 0x4001
        ld bc, 6143
        ldir
        ret

; PUSH: 3072 pushes down from 0x5800, interrupts off meanwhile
fill_push:
        ld a, (pat)
        ld h, a
        ld l, a
        di
        ld (savesp), sp
        ld sp, 0x5800
        ld b, 192               ; 192 x 16 pushes = 3072
.p:     push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        djnz .p
        ld sp, (savesp)
        ei
        ret

; INC (HL) over the bitmap: each byte goes from the last value to this one
fill_inc:
        ld hl, 0x4000
        ld bc, 6144
.i:     inc (hl)
        inc hl
        dec bc
        ld a, b
        or c
        jr nz, .i
        ret

; attributes: 0x47 everywhere, with LDIR
attrs:
        ld hl, 0x5800
        ld (hl), 0x47
        ld de, 0x5801
        ld bc, 767
        ldir
        ret

pat:    db 0
savesp: dw 0
code_end:

        EMPTYTAP "zxhd_pattern.tap"
        SAVETAP "zxhd_pattern.tap", BASIC, "zxhd patt", basic, basic_len, 10
        SAVETAP "zxhd_pattern.tap", CODE, "zxhd pcode", start, code_end - start
