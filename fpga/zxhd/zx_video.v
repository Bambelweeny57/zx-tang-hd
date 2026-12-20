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
// The border comes from the slot record: each output pixel is mapped to the
// Spectrum T-state at which the TV beam would draw it, and the colour the
// border had in that 4 T-state slot is shown, so loading stripes look right.
// First screen pixel: T 14336 (48K, 224 T a line) or 14361 (128K, 228 T).
//
// Colours: the Spectrum's 15 (normal D7, bright FF) or, with ULAplus on, the
// 64-entry palette. Three clocks from x, y in to colour out.
module zx_video (
    input             clk,          // 27 MHz
    input       [9:0] x,
    input       [9:0] y,
    // settings from the bus side (already in this clock domain)
    input             model128,
    input             screen7,      // show bank 7 (128K port 0x7FFD bit 3)
    input             ulaplus_on,
    input             flash,
    input             bord_writing, // which border record the Spectrum is filling
    // shadow screen RAM read port
    output     [13:0] vram_addr,
    input       [7:0] vram_q,       // one clock after the address
    // border slot RAM read port
    output     [15:0] bord_addr,
    input       [2:0] bord_q,
    // palette RAM read port
    output      [5:0] pal_addr,
    input       [7:0] pal_q,
    output reg  [7:0] r = 0,
    output reg  [7:0] g = 0,
    output reg  [7:0] b = 0
);
    localparam PAPER_X0 = 104, PAPER_Y0 = 96;

    // ---- paper: fetch each cell's bytes in the 16 clocks before it
    // Fetch window for cell c is x = 88 + 16c .. 103 + 16c.
    wire [9:0] fx    = x - (PAPER_X0 - 16);
    wire [4:0] fcell = fx[8:4];
    wire [3:0] fpha  = fx[3:0];
    wire       fetching = x >= PAPER_X0 - 16 && x < PAPER_X0 + 512 - 16;

    wire [9:0] yy = y - PAPER_Y0;
    wire [7:0] py = yy[8:1];                               // 0..191 in the paper
    wire       paper_line = y >= PAPER_Y0 && y < PAPER_Y0 + 384;

    // Spectrum screen layout: bitmap 010 y7 y6 y2 y1 y0 y5 y4 y3 x4..x0,
    // attributes 0x1800 + (y / 8) * 32 + x
    wire [12:0] bitmap_off = {py[7:6], py[2:0], py[5:3], fcell};
    wire [12:0] attr_off   = {3'b110, py[7:3], fcell};
    assign vram_addr = {screen7, (fpha == 4'd1) ? attr_off : bitmap_off};

    reg [7:0] next_bitmap = 0, next_attr = 0;
    reg [7:0] cur_bitmap = 0,  cur_attr = 0;
    always @(posedge clk) begin
        if (fetching && fpha == 4'd1) next_bitmap <= vram_q;    // bitmap asked for at phase 0
        if (fetching && fpha == 4'd2) next_attr   <= vram_q;    // attribute at phase 1
        if (fetching && fpha == 4'd15) begin                    // the cell starts next clock
            cur_bitmap <= next_bitmap;
            cur_attr   <= next_attr;
        end
    end

    wire [9:0] px_out = x - PAPER_X0;
    wire       in_paper = paper_line && x >= PAPER_X0 && x < PAPER_X0 + 512;
    wire       ink_pixel = cur_bitmap[3'd7 - px_out[3:1]];

    // ---- border: output pixel -> Spectrum T-state -> 4 T-state slot
    // T = BASE - 26 - 48 * L + (y / 2) * L + x / 4, L = T-states per line.
    // y / 2 * 224 = (y/2) * (128 + 64 + 32); * 228 adds (y/2) * 4.
    wire [8:0]  line  = y[9:1];
    wire [16:0] l224  = ({8'd0, line} << 7) + ({8'd0, line} << 6) + ({8'd0, line} << 5);
    wire [16:0] lmul  = model128 ? l224 + ({8'd0, line} << 2) : l224;
    wire [16:0] tbase = model128 ? 17'd3391 : 17'd3558;   // BASE - 26 - 48 L
    wire [16:0] tpix  = tbase + lmul + {9'd0, x[9:2]};

    // Show the complete record, chosen once per frame so a frame never mixes two
    reg bord_show = 1'b0;
    always @(posedge clk) if (x == 0 && y == 0) bord_show <= !bord_writing;
    assign bord_addr = {bord_show, tpix[16:2]};

    // ---- stage 1: paper colour chosen, border colour arrives from its RAM
    reg       s1_paper = 0, s1_ink = 0;
    reg [7:0] s1_attr = 0;
    always @(posedge clk) begin
        s1_paper <= in_paper;
        s1_ink   <= ink_pixel;
        s1_attr  <= cur_attr;
    end

    wire       a_flash  = s1_attr[7];
    wire       a_bright = s1_attr[6];
    wire [2:0] a_paper  = s1_attr[5:3];
    wire [2:0] a_ink    = s1_attr[2:0];
    // Normal colours: FLASH swaps ink and paper every 16 frames
    wire       show_ink = s1_ink ^ (a_flash && flash);
    wire [2:0] std_grb  = !s1_paper ? bord_q : (show_ink ? a_ink : a_paper);
    wire       std_bright = s1_paper && a_bright;
    // ULAplus: FLASH and BRIGHT pick the CLUT; the border uses CLUT 0's paper
    assign pal_addr = !s1_paper ? {3'b001, bord_q} :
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
