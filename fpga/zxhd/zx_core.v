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
    output       ay_reset,
    // the PC link's serial port
    input        uart_rx,
    output       uart_tx,
    // HD (pixel clock domain): drawn over the picture while hd_show
    input        button,          // a pulse per press of a Tang button
    output       hd_px,           // HD is on
    output       hd_show,
    output [7:0] hd_r, hd_g, hd_b,
    // the PSRAM
    output [1:0] O_psram_ck,
    output [1:0] O_psram_ck_n,
    output [1:0] O_psram_cs_n,
    output [1:0] O_psram_reset_n,
    inout  [1:0] IO_psram_rwds,
    inout [15:0] IO_psram_dq
);
    // ---- bus side
    reg [1:0]  s_control = 0, s_ear = 0;     // from the PC link (see below)
    reg [39:0] s_keys0 = 0, s_keys1 = 0;
    wire        ev_memw, ev_iow;
    wire [15:0] ev_addr;
    wire  [7:0] ev_data, rd_value;

    zx_bus bus (
        .clk(clk_bus), .sb(sb),
        .oe_al_n(oe_al_n), .oe_ah_n(oe_ah_n), .oe_d_n(oe_d_n), .dir_d(dir_d),
        .iorq_n(iorq_n), .rd_n(rd_n), .wr_n(wr_n), .mreq_n(mreq_n), .m1_n(m1_n),
        .ev_memw(ev_memw), .ev_iow(ev_iow), .ev_addr(ev_addr), .ev_data(ev_data),
        .rd_value(rd_value), .driving(driving),
        .ula_control(s_control[1]), .keys(s_keys1), .ear(s_ear[1])
    );

    wire        vram_we, pal_we;
    wire [13:0] vram_waddr;
    wire  [7:0] vram_wdata, pal_wdata;
    wire        bord_buf, log_we;
    wire [11:0] log_waddr, log_cnt0, log_cnt1;
    wire [31:0] log_wdata;
    wire  [5:0] pal_waddr, page;
    wire        model128, ulaplus_on, flash;
    wire  [2:0] border;
    wire  [7:0] umode;

    zx_ula ula (
        .clk(clk_bus), .int_n(int_n), .reset_n(reset_n),
        .ev_memw(ev_memw), .ev_iow(ev_iow), .ev_addr(ev_addr), .ev_data(ev_data),
        .rd_value(rd_value),
        .vram_we(vram_we), .vram_addr(vram_waddr), .vram_data(vram_wdata),
        .bord_buf(bord_buf), .log_we(log_we), .log_addr(log_waddr), .log_data(log_wdata),
        .log_cnt0(log_cnt0), .log_cnt1(log_cnt1),
        .pal_we(pal_we), .pal_addr(pal_waddr), .pal_data(pal_wdata),
        .model128(model128), .page(page), .ulaplus_on(ulaplus_on), .flash(flash),
        .beeper(beeper), .ay_wr(ay_wr), .ay_reg(ay_reg), .ay_data(ay_data),
        .ay_reset(ay_reset), .border_out(border), .umode_out(umode)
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
    // status for the link (multi-bit, but they change rarely and are only read)
    reg [5:0] s_page0 = 0, s_page1 = 0;
    reg [2:0] s_bord0 = 0, s_bord1 = 0;
    reg [7:0] s_umode0 = 0, s_umode1 = 0;
    always @(posedge clk_pix) begin
        s_page0 <= page;   s_page1 <= s_page0;
        s_bord0 <= border; s_bord1 <= s_bord0;
        s_umode0 <= umode; s_umode1 <= s_umode0;
    end
    assign model128_px = s_model[1];
    assign ulaplus_px  = s_plus[1];

    // ---- RAMs: written by the bus side, read by the picture side
    wire [13:0] vram_raddr, video_vram_addr, link_vram_addr;
    wire  [7:0] vram_q;
    ram_2c #(.AW(14), .DW(8)) vram (
        .wclk(clk_bus), .we(vram_we), .waddr(vram_waddr), .wdata(vram_wdata),
        .rclk(clk_pix), .raddr(vram_raddr), .rdata(vram_q)
    );

    // the event log (border changes and palette writes, two frames)
    wire [11:0] log_raddr;
    wire [31:0] log_q;
    ram_2c #(.AW(12), .DW(32)) evlog (
        .wclk(clk_bus), .we(log_we), .waddr(log_waddr), .wdata(log_wdata),
        .rclk(clk_pix), .raddr(log_raddr), .rdata(log_q)
    );

    // the picture's palette, written by its replay of the event log
    wire [5:0] pal_raddr, video_pal_addr, link_pal_addr, vpal_waddr;
    wire [7:0] vpal_wdata;
    wire       vpal_we;
    wire [7:0] pal_q;
    ram_2c #(.AW(6), .DW(8)) pal (
        .wclk(clk_pix), .we(vpal_we), .waddr(vpal_waddr), .wdata(vpal_wdata),
        .rclk(clk_pix), .raddr(pal_raddr), .rdata(pal_q)
    );

    // ---- picture
    zx_video video (
        .clk(clk_pix), .x(x), .y(y),
        .model128(s_model[1]), .screen7(s_screen7[1]), .ulaplus_on(s_plus[1]), .flash(s_flash[1]),
        .bord_writing(s_buf[1]), .smooth(hd_px),
        .vram_addr(video_vram_addr), .vram_q(vram_q),
        .log_addr(log_raddr), .log_q(log_q), .log_cnt0(log_cnt0), .log_cnt1(log_cnt1),
        .pal_we(vpal_we), .pal_waddr(vpal_waddr), .pal_wdata(vpal_wdata),
        .pal_addr(video_pal_addr), .pal_q(pal_q),
        .r(r), .g(g), .b(b)
    );

    // ---- the PC link: borrows the screen and palette read ports in the
    // horizontal blanking; keys, control and EAR go to the bus side.
    wire        borrow, control, ear;
    wire [39:0] keys;
    wire         hd_img;
    wire         ps_req, ps_wr, ps_regs, ps_ack, ps_ready, ps_timeout, ps_lat2x;
    wire  [20:0] ps_addr;
    wire   [2:0] ps_n;
    wire   [4:0] ps_wlat;
    wire [255:0] ps_wbuf, ps_rbuf;
    zx_link link (
        .clk(clk_pix), .rx(uart_rx), .tx(uart_tx), .x(x),
        .model128(s_model[1]), .page(s_page1), .border(s_bord1), .umode(s_umode1),
        .borrow(borrow), .vram_addr(link_vram_addr), .vram_q(vram_q),
        .pal_addr(link_pal_addr), .pal_q(pal_q),
        .keys(keys), .control(control), .ear(ear),
        .button(button), .hd(hd_px), .img(hd_img),
        .ps_req(ps_req), .ps_wr(ps_wr), .ps_regs(ps_regs), .ps_addr(ps_addr), .ps_n(ps_n),
        .ps_wlat(ps_wlat), .ps_wbuf(ps_wbuf), .ps_ack(ps_ack), .ps_rbuf(ps_rbuf),
        .ps_ready(ps_ready), .ps_timeout(ps_timeout), .ps_lat2x(ps_lat2x)
    );

    // ---- HD: the PSRAM and what is drawn from it
    zx_hd hd (
        .clk_bus(clk_bus), .clk_pix(clk_pix), .x(x), .y(y), .hd_on(hd_img),
        .show(hd_show), .r(hd_r), .g(hd_g), .b(hd_b),
        .lk_req(ps_req), .lk_wr(ps_wr), .lk_regs(ps_regs), .lk_addr(ps_addr), .lk_n(ps_n),
        .lk_wlat(ps_wlat), .lk_wbuf(ps_wbuf), .lk_ack(ps_ack), .lk_rbuf(ps_rbuf),
        .ps_ready(ps_ready), .ps_timeout(ps_timeout), .ps_lat2x(ps_lat2x),
        .O_psram_ck(O_psram_ck), .O_psram_ck_n(O_psram_ck_n), .O_psram_cs_n(O_psram_cs_n),
        .O_psram_reset_n(O_psram_reset_n), .IO_psram_rwds(IO_psram_rwds), .IO_psram_dq(IO_psram_dq)
    );
    assign vram_raddr = borrow ? link_vram_addr : video_vram_addr;
    assign pal_raddr  = borrow ? link_pal_addr  : video_pal_addr;

    // into the bus clock domain (the keys change rarely: a key is held for
    // frames, so a half-updated matrix for a clock does no harm)
    always @(posedge clk_bus) begin
        s_control <= {s_control[0], control};
        s_ear     <= {s_ear[0], ear};
        s_keys0   <= keys;
        s_keys1   <= s_keys0;
    end
endmodule
