// Draws the Spectrum picture at 720 x 576 (27 MHz pixel clock).
//
// Every Spectrum pixel is 2 x 2 output pixels, so the 720 x 576 frame shows
// 360 x 288 Spectrum pixels: the 256 x 192 screen with 52 pixels of border
// left and right and 48 lines above and below (about what a TV shows).
//
//   output x:   0 ..103 | 104 .. 615 | 616 .. 719
//   output y:   0 .. 95 |  96 .. 479 | 480 .. 575
//
// The screen comes from the shadow RAM (bank 5 or 7). The bitmap and
// attribute bytes for each 8-pixel cell (16 output pixels) are fetched one
// cell ahead, in the cell's first two clocks.
//
// The border and the ULAplus palette come from the event log of the last
// whole Spectrum frame: each output pixel is mapped to the Spectrum T-state
// at which the TV beam would draw it, and every border change and palette
// write logged up to that T-state has been applied, so loading stripes and
// raster colour effects land where they did on the Spectrum (the picture's
// 50 Hz and the Spectrum's 50.08 Hz don't drift them apart). The log starts
// with the whole palette and border, applied in the vertical blanking.
// First screen pixel: T 14336 (48K, 224 T a line) or 14361 (128K, 228 T).
//
// Colours: the Spectrum's 15 (normal D7, bright FF) or, with ULAplus on, the
// 64-entry palette. Three clocks from x, y in to colour out.
//
// Smoothing (smooth = 1, HD on): Scale2x (EPX) on the screen. Each Spectrum
// pixel E becomes 2 x 2 output pixels, each either E or one of its
// neighbours across the edge it touches, by the comparisons of
// scale2x.it: with B above, D left, F right, H below,
//   top left     = D if D == B, B != F, D != H, else E
//   top right    = F if B == F, B != D, F != H
//   bottom left  = D if D == H, D != B, H != F
//   bottom right = F if H == F, D != H, B != F
// Pixels compare by the colour shown (FLASH included). Neighbours outside
// the screen (the border) never compare equal, so the edges stay square.
// For that the rows above and below each cell are fetched as well.
module zx_video (
    input             clk,          // 27 MHz
    input       [9:0] x,
    input       [9:0] y,
    // settings from the bus side (already in this clock domain)
    input             model128,
    input             screen7,      // show bank 7 (128K port 0x7FFD bit 3)
    input             ulaplus_on,
    input             flash,
    input             bord_writing, // which event log the Spectrum is filling
    input             smooth,       // Scale2x on the screen
    // shadow screen RAM read port
    output     [13:0] vram_addr,
    input       [7:0] vram_q,       // one clock after the address
    // event log read port, and the counts of the two logs (bus clock domain)
    output     [11:0] log_addr,
    input      [31:0] log_q,        // one clock after the address
    input      [11:0] log_cnt0,
    input      [11:0] log_cnt1,
    // palette RAM: written here from the log, read for each pixel
    output reg        pal_we = 1'b0,
    output reg  [5:0] pal_waddr = 0,
    output reg  [7:0] pal_wdata = 0,
    output      [5:0] pal_addr,
    input       [7:0] pal_q,
    output reg  [7:0] r = 0,
    output reg  [7:0] g = 0,
    output reg  [7:0] b = 0
);
    localparam PAPER_X0 = 104, PAPER_Y0 = 96;

    // ---- paper: fetch each cell's bytes in the 16 clocks before it
    // Fetch window for cell c is x = 88 + 16c .. 103 + 16c: bitmap and
    // attribute of this row at phases 0, 1, the row above at 2, 3 and the row
    // below at 4, 5 (each arrives a clock later).
    wire [9:0] fx    = x - (PAPER_X0 - 16);
    wire [4:0] fcell = fx[8:4];
    wire [3:0] fpha  = fx[3:0];
    wire       fetching = x >= PAPER_X0 - 16 && x < PAPER_X0 + 512 - 16;

    wire [9:0] yy = y - PAPER_Y0;
    wire [7:0] py = yy[8:1];                               // 0..191 in the paper
    wire       paper_line = y >= PAPER_Y0 && y < PAPER_Y0 + 384;

    // Spectrum screen layout: bitmap 010 y7 y6 y2 y1 y0 y5 y4 y3 x4..x0,
    // attributes 0x1800 + (y / 8) * 32 + x
    wire [7:0]  fy = (fpha[2:1] == 2'd1) ? py - 1'b1 : (fpha[2:1] == 2'd2) ? py + 1'b1 : py;
    wire [12:0] bitmap_off = {fy[7:6], fy[2:0], fy[5:3], fcell};
    wire [12:0] attr_off   = {3'b110, fy[7:3], fcell};
    assign vram_addr = {screen7, fpha[0] ? attr_off : bitmap_off};

    reg [7:0] next_bitmap = 0, next_attr = 0, next_bu = 0, next_au = 0, next_bd = 0, next_ad = 0;
    reg [7:0] cur_bitmap = 0,  cur_attr = 0,  cur_bu = 0,  cur_au = 0,  cur_bd = 0,  cur_ad = 0;
    reg [7:0] prev_bitmap = 0, prev_attr = 0;
    always @(posedge clk) begin
        if (fetching) case (fpha)
            4'd1: next_bitmap <= vram_q;      // asked for at phase 0
            4'd2: next_attr   <= vram_q;
            4'd3: next_bu     <= vram_q;      // the row above
            4'd4: next_au     <= vram_q;
            4'd5: next_bd     <= vram_q;      // the row below
            4'd6: next_ad     <= vram_q;
            default: ;
        endcase
        if (fetching && fpha == 4'd15) begin  // the cell starts next clock
            prev_bitmap <= cur_bitmap;  prev_attr <= cur_attr;
            cur_bitmap  <= next_bitmap; cur_attr  <= next_attr;
            cur_bu      <= next_bu;     cur_au    <= next_au;
            cur_bd      <= next_bd;     cur_ad    <= next_ad;
        end
    end

    wire [9:0] px_out = x - PAPER_X0;
    wire       in_paper = paper_line && x >= PAPER_X0 && x < PAPER_X0 + 512;
    // ---- Scale2x: the colour each neighbour shows, as a key that compares
    // equal only for the same colour; bit 7 = outside the screen
    wire [2:0] j  = px_out[3:1];                 // pixel in the cell
    wire [7:0] sx = px_out[8:1];                 // Spectrum x 0..255
    function [7:0] key(input [7:0] bm, input [7:0] at, input [2:0] bit_n);
        reg ink;
        reg [2:0] grb;
        begin
            if (ulaplus_on) begin
                ink = bm[3'd7 - bit_n];
                key = {2'b00, at[7:6], ink, ink ? at[2:0] : at[5:3]};
            end else begin
                ink = bm[3'd7 - bit_n] ^ (at[7] && flash);
                grb = ink ? at[2:0] : at[5:3];
                key = {4'b0100, at[6] && grb != 0, grb};
            end
        end
    endfunction
    wire [7:0] kE = key(cur_bitmap, cur_attr, j);
    wire [7:0] kB = (py == 8'd0)   ? 8'h80 : key(cur_bu, cur_au, j);
    wire [7:0] kH = (py == 8'd191) ? 8'h81 : key(cur_bd, cur_ad, j);
    wire [7:0] kD = (sx == 8'd0)   ? 8'h82 : (j == 3'd0) ? key(prev_bitmap, prev_attr, 3'd7)
                                                         : key(cur_bitmap, cur_attr, j - 1'b1);
    wire [7:0] kF = (sx == 8'd255) ? 8'h83 : (j == 3'd7) ? key(next_bitmap, next_attr, 3'd0)
                                                         : key(cur_bitmap, cur_attr, j + 1'b1);
    wire eDB = kD == kB, eBF = kB == kF, eDH = kD == kH, eHF = kH == kF;
    wire right = px_out[0], lower = yy[0];
    wire pick_d = smooth && !right && (lower ? (eDH && !eDB && !eHF) : (eDB && !eBF && !eDH));
    wire pick_f = smooth &&  right && (lower ? (eHF && !eDH && !eBF) : (eBF && !eDB && !eHF));

    // the pixel whose colour is shown: its ink bit and attribute
    wire       ink_e = cur_bitmap[3'd7 - j];
    wire       ink_d = (j == 3'd0) ? prev_bitmap[0] : cur_bitmap[3'd7 - (j - 1'b1)];
    wire       ink_f = (j == 3'd7) ? next_bitmap[7] : cur_bitmap[3'd7 - (j + 1'b1)];
    wire [7:0] attr_d = (j == 3'd0) ? prev_attr : cur_attr;
    wire [7:0] attr_f = (j == 3'd7) ? next_attr : cur_attr;
    wire       ink_pixel = pick_d ? ink_d : pick_f ? ink_f : ink_e;
    wire [7:0] pix_attr  = pick_d ? attr_d : pick_f ? attr_f : cur_attr;

    // ---- border: output pixel -> Spectrum T-state -> 4 T-state slot
    // T = BASE - 26 - 48 * L + (y / 2) * L + x / 4, L = T-states per line.
    // y / 2 * 224 = (y/2) * (128 + 64 + 32); * 228 adds (y/2) * 4.
    wire [8:0]  line  = y[9:1];
    wire [16:0] l224  = ({8'd0, line} << 7) + ({8'd0, line} << 6) + ({8'd0, line} << 5);
    wire [16:0] lmul  = model128 ? l224 + ({8'd0, line} << 2) : l224;
    wire [16:0] tbase = model128 ? 17'd3391 : 17'd3558;   // BASE - 26 - 48 L
    wire [16:0] tpix  = tbase + lmul + {9'd0, x[9:2]};

    // ---- replay the last whole frame's log: chosen at the start of the
    // vertical blanking, its snapshot (time 0) and anything before the first
    // pixel applied in the blanking, then each entry once the picture's
    // T-state reaches it (one entry every two clocks at most)
    reg  [11:0] s_cnt0a = 0, s_cnt0 = 0, s_cnt1a = 0, s_cnt1 = 0;
    reg         log_show = 1'b0, qv = 1'b0;
    reg  [10:0] ptr = 0;
    reg   [2:0] bcol = 3'd7;
    wire [11:0] limit = log_show ? s_cnt1 : s_cnt0;
    wire [16:0] rt = (y >= 10'd576) ? tbase : tpix;
    assign log_addr = {log_show, ptr};
    always @(posedge clk) begin
        s_cnt0a <= log_cnt0; s_cnt0 <= s_cnt0a;
        s_cnt1a <= log_cnt1; s_cnt1 <= s_cnt1a;
        pal_we  <= 1'b0;
        qv      <= 1'b1;
        if (x == 0 && y == 10'd576) begin
            log_show <= !bord_writing;
            ptr      <= 0;
            qv       <= 1'b0;
        end else if (qv && {1'b0, ptr} < limit && log_q[30:14] <= rt) begin
            if (log_q[31])
                bcol <= log_q[2:0];
            else begin
                pal_we    <= 1'b1;
                pal_waddr <= log_q[13:8];
                pal_wdata <= log_q[7:0];
            end
            ptr <= ptr + 1'b1;
            qv  <= 1'b0;                    // the next entry is out a clock later
        end
`ifdef SIM_LOG
        if (x == 0 && y == 10'd576) $display("REPLAY start buf %0d cnt %0d/%0d", !bord_writing, s_cnt0, s_cnt1);
        if (qv && {1'b0, ptr} < limit && log_q[30:14] <= rt && y < 80)
            $display("REPLAY y %0d x %0d rt %0d ptr %0d q %h", y, x, rt, ptr, log_q);
`endif
    end

    // ---- stage 1: paper colour chosen, border colour arrives from its RAM
    reg       s1_paper = 0, s1_ink = 0;
    reg [7:0] s1_attr = 0;
    always @(posedge clk) begin
        s1_paper <= in_paper;
        s1_ink   <= ink_pixel;
        s1_attr  <= pix_attr;
    end

    wire       a_flash  = s1_attr[7];
    wire       a_bright = s1_attr[6];
    wire [2:0] a_paper  = s1_attr[5:3];
    wire [2:0] a_ink    = s1_attr[2:0];
    // Normal colours: FLASH swaps ink and paper every 16 frames
    wire       show_ink = s1_ink ^ (a_flash && flash);
    wire [2:0] std_grb  = !s1_paper ? bcol : (show_ink ? a_ink : a_paper);
    wire       std_bright = s1_paper && a_bright;
    // ULAplus: FLASH and BRIGHT pick the CLUT; the border uses CLUT 0's paper
    assign pal_addr = !s1_paper ? {3'b001, bcol} :
                      s1_ink    ? {a_flash, a_bright, 1'b0, a_ink} :
                                  {a_flash, a_bright, 1'b1, a_paper};

    // ---- stage 2: palette entry arrives; work out the 24-bit colour
    reg [2:0] s2_grb = 0;
    reg       s2_bright = 0, s2_plus = 0;
    always @(posedge clk) begin
        s2_grb    <= std_grb;
        s2_bright <= std_bright;
        s2_plus   <= ulaplus_on;
    end

    wire [7:0] level = s2_bright ? 8'hFF : 8'hD7;
    // ULAplus GRB 3-3-2: 3-bit values become 8 bits as hml hml hm; the 2-bit
    // blue first becomes 3 bits as b1 b0 (b1 | b0), per the spec (v1.1).
    wire [2:0] pg = pal_q[7:5];
    wire [2:0] pr = pal_q[4:2];
    wire [2:0] pb = {pal_q[1:0], pal_q[1] | pal_q[0]};

    always @(posedge clk) begin
        if (s2_plus) begin
            r <= {pr, pr, pr[2:1]};
            g <= {pg, pg, pg[2:1]};
            b <= {pb, pb, pb[2:1]};
        end else begin
            r <= s2_grb[1] ? level : 8'h00;
            g <= s2_grb[2] ? level : 8'h00;
            b <= s2_grb[0] ? level : 8'h00;
        end
    end
endmodule
