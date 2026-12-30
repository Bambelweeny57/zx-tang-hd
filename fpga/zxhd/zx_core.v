// Everything between the Spectrum's bus and the picture, without the
// Gowin-specific clock and HDMI parts, so it can be simulated as it is.
//
// Bus side on clk_bus (67.5 MHz), picture side on clk_pix (27 MHz).
// The picture is three clocks behind x and y.
module zx_core (
    input        clk_bus,
    input        clk_pix,
    // bus pins
    inout  [7:0] sb,
    output       oe_al_n, oe_ah_n, oe_d_n, dir_d,
    input        iorq_n, rd_n, wr_n, mreq_n, m1_n, int_n, reset_n,
    // picture
    input  [9:0] x,
    input  [9:0] y,
    output [7:0] r, g, b,
    // status, in the pixel clock domain
    output       model128_px,
    output       ulaplus_px,
    output       driving,
    // sound, in the bus clock domain
    output       beeper,
    output       ay_wr,           // toggles once per AY data write
    output [3:0] ay_reg,
    output [7:0] ay_data,
    output       ay_reset
);
    // ---- bus side
    wire        ev_memw, ev_iow;
    wire [15:0] ev_addr;
    wire  [7:0] ev_data, rd_value;

    zx_bus bus (
        .clk(clk_bus), .sb(sb),
        .oe_al_n(oe_al_n), .oe_ah_n(oe_ah_n), .oe_d_n(oe_d_n), .dir_d(dir_d),
        .iorq_n(iorq_n), .rd_n(rd_n), .wr_n(wr_n), .mreq_n(mreq_n), .m1_n(m1_n),
        .ev_memw(ev_memw), .ev_iow(ev_iow), .ev_addr(ev_addr), .ev_data(ev_data),
        .rd_value(rd_value), .driving(driving)
    );

    wire        vram_we, pal_we;
    wire [13:0] vram_waddr;
    wire  [7:0] vram_wdata, pal_wdata;
    wire [15:0] bord_waddr;
    wire        bord_buf;
    wire  [2:0] bord_wdata;
    wire  [5:0] pal_waddr, page;
    wire        model128, ulaplus_on, flash;

    zx_ula ula (
        .clk(clk_bus), .int_n(int_n), .reset_n(reset_n),
        .ev_memw(ev_memw), .ev_iow(ev_iow), .ev_addr(ev_addr), .ev_data(ev_data),
        .rd_value(rd_value),
        .vram_we(vram_we), .vram_addr(vram_waddr), .vram_data(vram_wdata),
        .bord_addr(bord_waddr), .bord_data(bord_wdata), .bord_buf(bord_buf),
        .pal_we(pal_we), .pal_addr(pal_waddr), .pal_data(pal_wdata),
        .model128(model128), .page(page), .ulaplus_on(ulaplus_on), .flash(flash),
        .beeper(beeper), .ay_wr(ay_wr), .ay_reg(ay_reg), .ay_data(ay_data),
        .ay_reset(ay_reset)
    );

    // ---- settings into the pixel clock domain (they change rarely)
    reg [1:0] s_model = 0, s_screen7 = 0, s_plus = 0, s_flash = 0, s_buf = 0;
    always @(posedge clk_pix) begin
        s_buf     <= {s_buf[0],     bord_buf};
        s_model   <= {s_model[0],   model128};
        s_screen7 <= {s_screen7[0], page[3]};
        s_plus    <= {s_plus[0],    ulaplus_on};
        s_flash   <= {s_flash[0],   flash};
    end
    assign model128_px = s_model[1];
    assign ulaplus_px  = s_plus[1];

    // ---- RAMs: written by the bus side, read by the picture side
    wire [13:0] vram_raddr;
    wire  [7:0] vram_q;
    ram_2c #(.AW(14), .DW(8)) vram (
        .wclk(clk_bus), .we(vram_we), .waddr(vram_waddr), .wdata(vram_wdata),
        .rclk(clk_pix), .raddr(vram_raddr), .rdata(vram_q)
    );

    wire [15:0] bord_raddr;
    wire  [2:0] bord_q;
    ram_2c #(.AW(16), .DW(3)) bord (
        .wclk(clk_bus), .we(1'b1), .waddr(bord_waddr), .wdata(bord_wdata),
        .rclk(clk_pix), .raddr(bord_raddr), .rdata(bord_q)
    );

    wire [5:0] pal_raddr;
    wire [7:0] pal_q;
    ram_2c #(.AW(6), .DW(8)) pal (
        .wclk(clk_bus), .we(pal_we), .waddr(pal_waddr), .wdata(pal_wdata),
        .rclk(clk_pix), .raddr(pal_raddr), .rdata(pal_q)
    );

    // ---- picture
    zx_video video (
        .clk(clk_pix), .x(x), .y(y),
        .model128(s_model[1]), .screen7(s_screen7[1]), .ulaplus_on(s_plus[1]), .flash(s_flash[1]),
        .bord_writing(s_buf[1]),
        .vram_addr(vram_raddr), .vram_q(vram_q),
        .bord_addr(bord_raddr), .bord_q(bord_q),
        .pal_addr(pal_raddr), .pal_q(pal_q),
        .r(r), .g(g), .b(b)
    );
endmodule
