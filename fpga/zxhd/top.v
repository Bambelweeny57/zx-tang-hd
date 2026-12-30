// zx-tang-hd: Tang Nano 9K on the ZX Spectrum's expansion port.
//
// 720 x 576 at 50 Hz over HDMI, with an AVI InfoFrame (4:3) and the beeper and the
// AY (ABC stereo) as 48 kHz sound. With no Spectrum (no CPU clock on zx_clk) it shows the
// boot splash; with one, the Spectrum's picture rebuilt from its bus: screen
// (48K and 128K, both screens), border with mid-frame changes, FLASH, and
// the ULAplus 64-colour palette.
//
// LEDs (active low): 0 = HD on, 1 = Spectrum detected, 2 = 128K,
// 3 = ULAplus palette on, 4 = answering an IN from 0xFF3B,
// 5 = heartbeat (about once a second while the PLL is locked).
module top (
    input        clk,          // 27 MHz crystal
    // Spectrum bus through the 74LVC245s
    inout  [7:0] sb,           // shared by the A0-A7, A8-A15 and D0-D7 '245s
    output       oe_al_n,
    output       oe_ah_n,
    output       oe_d_n,
    output       dir_d,
    input        zx_iorq_n,
    input        zx_rd_n,
    input        zx_wr_n,
    input        zx_mreq_n,
    input        zx_m1_n,
    input        zx_int_n,
    input        zx_reset_n,
    input        zx_clk,
    output [5:0] led,
    input        uart_rx,      // the PC link, through the Tang's USB chip
    output       uart_tx,
    input  [1:0] btn_n,        // the Tang's two buttons (either turns HD on and off)
    // the in-package PSRAM (these names place the pins themselves)
    output [1:0] O_psram_ck,
    output [1:0] O_psram_ck_n,
    output [1:0] O_psram_cs_n,
    output [1:0] O_psram_reset_n,
    inout  [1:0] IO_psram_rwds,
    inout [15:0] IO_psram_dq,
    output       tmds_clk_p, tmds_clk_n,
    output [2:0] tmds_d_p, tmds_d_n
);
    wire clk_pix, clk_ser, clk_bus, locked;
    hdmi_clocks clocks (.clk27(clk), .clk_pix(clk_pix), .clk_ser(clk_ser),
                        .clk_bus(clk_bus), .locked(locked));

    // 720 x 576p50 timing: 864 x 625 total at 27 MHz, both syncs negative
    localparam H_ACTIVE = 720, H_FP = 12, H_SYNC = 64, H_TOTAL = 864;
    localparam V_ACTIVE = 576, V_FP = 5,  V_SYNC = 5,  V_TOTAL = 625;

    reg [9:0] hx = 0, vy = 0;
    always @(posedge clk_pix) begin
        if (hx == H_TOTAL - 1) begin
            hx <= 0;
            vy <= (vy == V_TOTAL - 1) ? 10'd0 : vy + 1'b1;
        end else
            hx <= hx + 1'b1;
    end

    wire de_0 = hx < H_ACTIVE && vy < V_ACTIVE;
    wire hs_0 = !(hx >= H_ACTIVE + H_FP && hx < H_ACTIVE + H_FP + H_SYNC);
    wire vs_0 = !(vy >= V_ACTIVE + V_FP && vy < V_ACTIVE + V_FP + V_SYNC);

    // Both pictures are 3 clocks behind the counters: delay the syncs to match.
    reg [2:0] de_d = 0, hs_d = 3'b111, vs_d = 3'b111;
    reg [9:0] hx_d [0:2], vy_d [0:2];     // the position, for the HDMI data islands
    always @(posedge clk_pix) begin
        de_d <= {de_d[1:0], de_0};
        hs_d <= {hs_d[1:0], hs_0};
        vs_d <= {vs_d[1:0], vs_0};
        hx_d[0] <= hx; hx_d[1] <= hx_d[0]; hx_d[2] <= hx_d[1];
        vy_d[0] <= vy; vy_d[1] <= vy_d[0]; vy_d[2] <= vy_d[1];
    end

    // ---- the Spectrum picture
    wire [7:0] zx_r, zx_g, zx_b;
    wire       model128, ulaplus, driving, beeper, ay_wr, ay_reset;
    wire [3:0] ay_reg;
    wire [7:0] ay_data;
    zx_core core (
        .clk_bus(clk_bus), .clk_pix(clk_pix),
        .sb(sb), .oe_al_n(oe_al_n), .oe_ah_n(oe_ah_n), .oe_d_n(oe_d_n), .dir_d(dir_d),
        .iorq_n(zx_iorq_n), .rd_n(zx_rd_n), .wr_n(zx_wr_n), .mreq_n(zx_mreq_n),
        .m1_n(zx_m1_n), .int_n(zx_int_n), .reset_n(zx_reset_n),
        .x(hx), .y(vy), .r(zx_r), .g(zx_g), .b(zx_b),
        .model128_px(model128), .ulaplus_px(ulaplus), .driving(driving),
        .beeper(beeper), .ay_wr(ay_wr), .ay_reg(ay_reg), .ay_data(ay_data),
        .ay_reset(ay_reset), .uart_rx(uart_rx), .uart_tx(uart_tx),
        .button(press), .hd_px(hd_on), .hd_show(hd_show), .hd_r(hd_r), .hd_g(hd_g), .hd_b(hd_b),
        .O_psram_ck(O_psram_ck), .O_psram_ck_n(O_psram_ck_n), .O_psram_cs_n(O_psram_cs_n),
        .O_psram_reset_n(O_psram_reset_n), .IO_psram_rwds(IO_psram_rwds), .IO_psram_dq(IO_psram_dq)
    );

    // ---- the buttons: a press is a button held low for 20 ms (debounced)
    wire       hd_on, hd_show;
    wire [7:0] hd_r, hd_g, hd_b;
    reg  [1:0] s_btn0 = 2'b11, s_btn1 = 2'b11;
    reg [19:0] deb = 0;
    reg        held = 1'b0, press = 1'b0;
    always @(posedge clk_pix) begin
        s_btn0 <= btn_n;
        s_btn1 <= s_btn0;
        press  <= 1'b0;
        if ((s_btn1 != 2'b11) == held)
            deb <= 0;
        else if (deb == 20'd540000) begin   // 20 ms at 27 MHz
            held <= !held;
            deb  <= 0;
            if (!held) press <= 1'b1;
        end else
            deb <= deb + 1'b1;
    end

    // ---- the splash (1 clock behind: delay 2 more)
    wire [7:0] sp_r, sp_g, sp_b;
    splash screen (.clk(clk_pix), .x(hx), .y(vy), .r(sp_r), .g(sp_g), .b(sp_b));
    reg [23:0] sp_d1 = 0, sp_d2 = 0;
    always @(posedge clk_pix) begin
        sp_d1 <= {sp_r, sp_g, sp_b};
        sp_d2 <= sp_d1;
    end

    wire spectrum;
    zx_detect detect (.clk(clk_pix), .zx_clk(zx_clk), .present(spectrum));

    wire [7:0] r = hd_show ? hd_r : spectrum ? zx_r : sp_d2[23:16];
    wire [7:0] g = hd_show ? hd_g : spectrum ? zx_g : sp_d2[15:8];
    wire [7:0] b = hd_show ? hd_b : spectrum ? zx_b : sp_d2[7:0];

    // ---- sound
    wire [15:0] aud_l, aud_r;
    wire        aud_tick;
    zx_audio audio (.clk(clk_pix), .enable(spectrum), .model128(model128),
                    .beeper(beeper), .ay_wr(ay_wr), .ay_reg(ay_reg), .ay_data(ay_data),
                    .ay_reset(ay_reset), .left(aud_l), .right(aud_r), .tick(aud_tick));

    hdmi_tx hdmi (
        .clk_pix(clk_pix), .clk_ser(clk_ser), .reset(!locked),
        .r(r), .g(g), .b(b), .de(de_d[2]), .hsync(hs_d[2]), .vsync(vs_d[2]),
        .hx(hx_d[2]), .vy(vy_d[2]),
        .aud_l(aud_l), .aud_r(aud_r), .aud_tick(aud_tick),
        .tmds_clk_p(tmds_clk_p), .tmds_clk_n(tmds_clk_n),
        .tmds_d_p(tmds_d_p), .tmds_d_n(tmds_d_n)
    );

    // ---- LEDs
    reg [24:0] beat = 0;
    always @(posedge clk_pix) beat <= beat + 1'b1;

    // Stretch the short "answering a read" pulses so they can be seen
    reg [2:0] s_drv = 0;
    reg [21:0] drv_led = 0;
    always @(posedge clk_pix) begin
        s_drv <= {s_drv[1:0], driving};
        if (s_drv[1]) drv_led <= 22'h3FFFFF;
        else if (drv_led != 0) drv_led <= drv_led - 1'b1;
    end

    assign led = ~{locked && beat[24], drv_led != 0, ulaplus && spectrum,
                   model128 && spectrum, spectrum, hd_on};
endmodule
