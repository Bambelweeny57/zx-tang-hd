// The boot splash, drawn on the fly from the beam position (no frame buffer).
// 720 x 576, black background:
//
//   - "ZX-TANG-HD" in bright white, 8x8 font at 8x scale (640 x 56)
//   - a subtitle in bright cyan, 2x scale
//   - the four Spectrum stripes (red, yellow, green, cyan) running at 45
//     degrees across the bottom-right corner
//   - "WAITING FOR SPECTRUM" in grey, bottom left
//   - the version in grey, bottom right below the stripes
//
// One clock of delay: x and y in, colour out on the next pixel clock.
module splash (
    input            clk,
    input      [9:0] x,
    input      [9:0] y,
    output reg [7:0] r, g, b
);
    `include "font.v"

    localparam [8*10-1:0] TITLE    = "ZX-TANG-HD";
    localparam [8*40-1:0] SUBTITLE = "HDMI VIDEO + ULAPLUS FOR THE ZX SPECTRUM";
    localparam [8*20-1:0] STATUS   = "WAITING FOR SPECTRUM";
    // Bump this with every build that goes on a board, so the screen shows
    // which one is running. Always 4 characters.
    localparam [8*4-1:0]  VERSION  = "V0.1";

    // Text blocks: all start at x = 40. Scales are powers of two, so the
    // character, column and row are just bit fields of the offset.
    localparam X0       = 40;
    localparam TITLE_Y  = 208;   // 8x: 64 px rows, 7 lit
    localparam SUB_Y    = 304;   // 2x: 16 px rows
    localparam STAT_Y   = 528;   // 2x

    wire [9:0] tx = x - X0;

    // Title: 10 characters of 64 x 64 pixels
    wire [9:0] ty      = y - TITLE_Y;
    wire       in_t    = x >= X0 && x < X0 + 640 && y >= TITLE_Y && y < TITLE_Y + 64;
    wire [7:0] t_ch    = TITLE[8*(9 - tx[9:6]) +: 8];
    wire [63:0] t_gl   = glyph(t_ch);
    wire       t_pix   = in_t && t_gl[63 - {ty[5:3], tx[5:3]}];

    // Subtitle: 40 characters of 16 x 16 pixels
    wire [9:0] sy      = y - SUB_Y;
    wire       in_s    = x >= X0 && x < X0 + 640 && y >= SUB_Y && y < SUB_Y + 16;
    wire [7:0] s_ch    = SUBTITLE[8*(39 - tx[9:4]) +: 8];
    wire [63:0] s_gl   = glyph(s_ch);
    wire       s_pix   = in_s && s_gl[63 - {sy[3:1], tx[3:1]}];

    // Status line: 20 characters of 16 x 16 pixels
    wire [9:0] wy      = y - STAT_Y;
    wire       in_w    = x >= X0 && x < X0 + 320 && y >= STAT_Y && y < STAT_Y + 16;
    wire [7:0] w_ch    = STATUS[8*(19 - tx[8:4]) +: 8];
    wire [63:0] w_gl   = glyph(w_ch);
    wire       w_pix   = in_w && w_gl[63 - {wy[3:1], tx[3:1]}];

    // Version: 4 characters of 16 x 16 pixels, 24 px in from the bottom-right
    // corner (x 632-695, y 536-551), clear of the stripes
    localparam VER_X   = 632;
    localparam VER_Y   = 536;
    wire [9:0] vx      = x - VER_X;
    wire [9:0] vy      = y - VER_Y;
    wire       in_v    = x >= VER_X && x < VER_X + 64 && y >= VER_Y && y < VER_Y + 16;
    wire [7:0] v_ch    = VERSION[8*(3 - vx[5:4]) +: 8];
    wire [63:0] v_gl   = glyph(v_ch);
    wire       v_pix   = in_v && v_gl[63 - {vy[3:1], vx[3:1]}];

    // Stripes: lines of constant x + y run at 45 degrees, up and to the right.
    // Four bands 32 px wide (along x), from the bottom edge to the right edge.
    wire [10:0] diag = x + y;
    localparam STRIPE0 = 1024;
    wire in_stripes = diag >= STRIPE0 && diag < STRIPE0 + 128;
    wire [1:0] stripe = (diag - STRIPE0) >> 5;

    always @(posedge clk) begin
        if (t_pix)
            {r, g, b} <= 24'hFFFFFF;              // bright white
        else if (s_pix)
            {r, g, b} <= 24'h00E0FF;              // bright cyan
        else if (w_pix || v_pix)
            {r, g, b} <= 24'h909090;              // grey
        else if (in_stripes)
            case (stripe)
                2'd0: {r, g, b} <= 24'hFF1A1A;    // red
                2'd1: {r, g, b} <= 24'hFFD800;    // yellow
                2'd2: {r, g, b} <= 24'h1AD81A;    // green
                2'd3: {r, g, b} <= 24'h00C8E8;    // cyan
            endcase
        else
            {r, g, b} <= 24'h000000;
    end
endmodule
