// DVI output over the Tang Nano 9K's HDMI connector. Plain DVI (no audio or
// info packets): every HDMI TV accepts it. The Tang Nano 9K's HDMI pins only
// support emulated LVDS (ELVDS_OBUF), not true LVDS.
//
// Clocks: the rPLL multiplies the 27 MHz crystal to 135 MHz (VCO 540 MHz),
// the serialisers' fast clock. CLKDIV divides that by 5 back to 27 MHz for
// the pixel clock, so the two stay in phase. OSER10 sends 10 bits per pixel
// on both edges of the 135 MHz clock: 270 Mbit/s per channel.
module hdmi_clocks (
    input  clk27,
    output clk_pix,      // 27 MHz
    output clk_ser,      // 135 MHz
    output clk_bus,      // 67.5 MHz, for the Spectrum bus logic
    output locked
);
    rPLL #(
        .FCLKIN("27"),
        .DEVICE("GW1NR-9C"),
        .IDIV_SEL(0),      // /1
        .FBDIV_SEL(4),     // x5   -> 135 MHz
        .ODIV_SEL(4),      // VCO = 135 x 4 = 540 MHz
        .DYN_SDIV_SEL(2)   // CLKOUTD = 135 / 2 = 67.5 MHz
    ) pll (
        .CLKIN(clk27),
        .CLKOUT(clk_ser),
        .LOCK(locked),
        .CLKOUTP(),
        .CLKOUTD(clk_bus),
        .CLKOUTD3(),
        .RESET(1'b0),
        .RESET_P(1'b0),
        .CLKFB(1'b0),
        .FBDSEL(6'b0),
        .IDSEL(6'b0),
        .ODSEL(6'b0),
        .PSDA(4'b0),
        .DUTYDA(4'b0),
        .FDLY(4'b0)
    );

    CLKDIV #(
        .DIV_MODE("5")
    ) div (
        .HCLKIN(clk_ser),
        .RESETN(locked),
        .CALIB(1'b0),
        .CLKOUT(clk_pix)
    );
endmodule

module hdmi_out (
    input        clk_pix,
    input        clk_ser,
    input        reset,
    input  [7:0] r, g, b,
    input        de,
    input        hsync,
    input        vsync,
    output       tmds_clk_p, tmds_clk_n,
    output [2:0] tmds_d_p, tmds_d_n
);
    wire [9:0] sym [0:2];

    // Channel 0 is blue and carries the sync signals; 1 is green, 2 red.
    tmds_encoder enc_b (.clk(clk_pix), .d(b), .c({vsync, hsync}), .de(de), .q(sym[0]),
                        .mode(2'd1), .t(4'h0), .gw(10'h0));
    tmds_encoder enc_g (.clk(clk_pix), .d(g), .c(2'b00),          .de(de), .q(sym[1]),
                        .mode(2'd1), .t(4'h0), .gw(10'h0));
    tmds_encoder enc_r (.clk(clk_pix), .d(r), .c(2'b00),          .de(de), .q(sym[2]),
                        .mode(2'd1), .t(4'h0), .gw(10'h0));

    genvar i;
    generate
        for (i = 0; i < 3; i = i + 1) begin : g_ch
            wire ser;
            OSER10 #(.GSREN("false"), .LSREN("true")) oser (
                .Q(ser),
                .D0(sym[i][0]), .D1(sym[i][1]), .D2(sym[i][2]), .D3(sym[i][3]), .D4(sym[i][4]),
                .D5(sym[i][5]), .D6(sym[i][6]), .D7(sym[i][7]), .D8(sym[i][8]), .D9(sym[i][9]),
                .PCLK(clk_pix),
                .FCLK(clk_ser),
                .RESET(reset)
            );
            ELVDS_OBUF obuf (.I(ser), .O(tmds_d_p[i]), .OB(tmds_d_n[i]));
        end
    endgenerate

    // The TMDS clock is the pixel clock: five ones then five zeros per pixel.
    wire ser_clk;
    OSER10 #(.GSREN("false"), .LSREN("true")) oser_clk (
        .Q(ser_clk),
        .D0(1'b1), .D1(1'b1), .D2(1'b1), .D3(1'b1), .D4(1'b1),
        .D5(1'b0), .D6(1'b0), .D7(1'b0), .D8(1'b0), .D9(1'b0),
        .PCLK(clk_pix),
        .FCLK(clk_ser),
        .RESET(reset)
    );
    ELVDS_OBUF obuf_clk (.I(ser_clk), .O(tmds_clk_p), .OB(tmds_clk_n));
endmodule
