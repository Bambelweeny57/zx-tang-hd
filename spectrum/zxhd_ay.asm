; zx-tang-hd AY test tape: tones, stereo, noise and envelopes, with no typing.
;
; Writes the AY-3-8912's registers (OUT 0xFFFD register select, 0xBFFD data),
; as 128K software does. The FPGA's own AY follows these writes, so it plays
; over HDMI on a 48K too, with no AY fitted; on a 128K the real AY plays the
; same through the Spectrum's own sound. Loops for ever, each step named on
; the screen with its own border colour; reset to stop it.
;
;   1. tone on A, left only (border blue, 3 s)
;   2. tone on B, both sides (red, 3 s)
;   3. tone on C, right only (magenta, 3 s)
;   4. chord: C on A (left), E on B (middle), G on C (right) (green, 3 s)
;   5. scale C D E F G A B C on A (cyan, 0.4 s a note)
;   6. drum: noise on B through a decaying envelope, 12 beats (yellow)
;   7. envelope buzz on C: triangle, period 16 (white, 3 s)
;   8. silence (black, 2 s)
;
; Pitches are set for the 128K's AY clock, 1.7734 MHz: tones 1-3 are 440 Hz
; (period 252), the chord and scale start at middle C (period 424, 261.4 Hz),
; the buzz is 216.5 Hz. On a 48K the FPGA's AY runs at 1.75 MHz, as the usual
; 48K AY interfaces do: everything is 1.3% lower (434 Hz, 258.0 Hz).
;
; Build: sjasmplus zxhd_ay.asm  ->  zxhd_ay.tap

        DEVICE ZXSPECTRUM48

ROM_FONT    equ 0x3D00
AY_SEL      equ 0xFFFD
AY_DATA     equ 0xBFFD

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
        ld a, 0x10              ; 128K: 48 ROM, bank 0, screen 5 (ignored on a 48K)
        ld bc, 0x7FFD
        out (c), a
        im 1                    ; the 48 ROM's interrupt: HALT waits a frame
        ei

        ld a, 0x38              ; black on white
        call cls
        ld hl, s_title
        ld bc, 0x0000
        call print
        ld hl, s_sub
        ld bc, 0x0200
        call print

main:
        ; 1-3: 440 Hz on each channel alone
        ld a, 1
        ld hl, s_1
        call step
        ld a, 0
        ld de, 252
        call tone
        ld a, 0x3E              ; tone A only
        call mixer
        ld a, 8
        ld e, 15
        call ay
        ld b, 150
        call wait

        ld a, 2
        ld hl, s_2
        call step
        ld a, 2
        ld de, 252
        call tone
        ld a, 0x3D              ; tone B only
        call mixer
        ld a, 9
        ld e, 15
        call ay
        ld b, 150
        call wait

        ld a, 3
        ld hl, s_3
        call step
        ld a, 4
        ld de, 252
        call tone
        ld a, 0x3B              ; tone C only
        call mixer
        ld a, 10
        ld e, 15
        call ay
        ld b, 150
        call wait

        ; 4: chord
        ld a, 4
        ld hl, s_4
        call step
        ld a, 0
        ld de, 424              ; C
        call tone
        ld a, 2
        ld de, 336              ; E
        call tone
        ld a, 4
        ld de, 283              ; G
        call tone
        ld a, 0x38              ; all three tones
        call mixer
        ld a, 8
        ld e, 13
        call ay
        ld a, 9
        ld e, 13
        call ay
        ld a, 10
        ld e, 13
        call ay
        ld b, 150
        call wait

        ; 5: scale on A
        ld a, 5
        ld hl, s_5
        call step
        ld a, 0x3E
        call mixer
        ld a, 8
        ld e, 15
        call ay
        ld hl, scale
.note:  ld e, (hl)
        inc hl
        ld d, (hl)
        inc hl
        ld a, d
        or e
        jr z, .scaled
        push hl
        ld a, 0
        call tone
        ld b, 20
        call wait
        pop hl
        jr .note
.scaled:

        ; 6: drum, noise on B through envelope shape 0 (one decay)
        ld a, 6
        ld hl, s_6
        call step
        ld a, 6
        ld e, 6                 ; noise period
        call ay
        ld a, 0x2F              ; noise B only, no tones
        call mixer
        ld a, 11
        ld e, 0x00
        call ay
        ld a, 12
        ld e, 0x06              ; envelope period 0x0600: a 0.22 s decay
        call ay
        ld a, 9
        ld e, 0x10              ; B volume from the envelope
        call ay
        ld b, 12
.beat:  push bc
        ld a, 13
        ld e, 0                 ; shape 0: a write restarts the decay
        call ay
        ld b, 12
        call wait
        pop bc
        djnz .beat

        ; 7: envelope buzz on C
        ld a, 7
        ld hl, s_7
        call step
        ld a, 0x3F              ; no tones, no noise: C is the envelope itself
        call mixer
        ld a, 11
        ld e, 16
        call ay
        ld a, 12
        ld e, 0
        call ay
        ld a, 10
        ld e, 0x10
        call ay
        ld a, 13
        ld e, 14                ; triangle
        call ay
        ld b, 150
        call wait

        ; 8: silence
        ld a, 0
        ld hl, s_8
        call step
        ld b, 100
        call wait
        jp main

; ---------------------------------------------------------------------------
; a = border colour, hl = step name: silence the AY, show the step
step:
        out (0xFE), a
        push hl
        ld a, 7
        ld e, 0x3F              ; mixer: everything off
        call ay
        ld a, 8
        ld e, 0
        call ay
        ld a, 9
        ld e, 0
        call ay
        ld a, 10
        ld e, 0
        call ay
        ld hl, s_blank
        ld bc, 0x0A00
        call print
        pop hl
        ld bc, 0x0A00
        jp print

; a = AY register, e = value
ay:
        ld bc, AY_SEL
        out (c), a
        ld b, AY_DATA >> 8
        out (c), e
        ret

; a = tone register (0, 2 or 4), de = period
tone:
        push af
        call ay
        pop af
        inc a
        ld e, d
        jp ay

; a = mixer value (register 7)
mixer:
        ld e, a
        ld a, 7
        jp ay

; b = frames to wait
wait:
        halt
        djnz wait
        ret

; a = attribute: clear the screen
cls:
        push af
        ld hl, 0x4000
        ld de, 0x4001
        ld (hl), 0
        ld bc, 6143
        ldir
        pop af
        ld hl, 0x5800
        ld de, 0x5801
        ld (hl), a
        ld bc, 767
        ldir
        ret

; hl = text (0 at the end), b = row, c = column. Black on white.
print:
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

; a = character, b = row, c = column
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
        ld a, b                 ; hl = the cell's first pixel line
        and 0x18
        or 0x40
        ld h, a
        ld a, b
        and 7
        rrca
        rrca
        rrca
        or c
        ld l, a
        ld b, 8
.line:  ld a, (de)
        ld (hl), a
        inc de
        inc h
        djnz .line
        ret

; ---------------------------------------------------------------------------
scale:  dw 424, 377, 336, 317, 283, 252, 224, 212, 0   ; C4 to C5 at 1.7734 MHz

s_title: db "ZX-TANG-HD AY TEST", 0
s_sub:  db "HDMI: A LEFT, B MIDDLE, C RIGHT", 0
s_blank: db "                                ", 0
s_1:    db "1 TONE ON A: LEFT, 440 HZ", 0
s_2:    db "2 TONE ON B: MIDDLE, 440 HZ", 0
s_3:    db "3 TONE ON C: RIGHT, 440 HZ", 0
s_4:    db "4 CHORD: C LEFT E MID G RIGHT", 0
s_5:    db "5 SCALE ON A: LEFT", 0
s_6:    db "6 NOISE DRUM ON B: MIDDLE", 0
s_7:    db "7 ENVELOPE BUZZ ON C: RIGHT", 0
s_8:    db "8 SILENCE", 0
code_end:

        EMPTYTAP "zxhd_ay.tap"
        SAVETAP "zxhd_ay.tap", BASIC, "zxhd ay", basic, basic_len, 10
        SAVETAP "zxhd_ay.tap", CODE, "zxhd acode", start, code_end - start
