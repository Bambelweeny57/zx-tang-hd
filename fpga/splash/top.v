// zx-tang-hd boot splash for the Tang Nano 9K.
//
// Sends 720 x 576 at 50 Hz (CEA-861 mode 17, the PAL-rate HDMI mode) to the
// HDMI connector. With no Spectrum it shows the splash screen, and keeps
// showing it. When the Spectrum's clock appears on zx_clk it switches to a
// placeholder for the Spectrum picture: plain white, the colour of a
// Spectrum's border and paper after reset. The real screen comes once the
// bus interface is built.
//
// LEDs (active low): 0 = showing the splash, 1 = Spectrum detected,
// 5 = heartbeat (blinks about once a second while the PLL is locked).
module top (
    input        clk,          // 27 MHz crystal
    input        zx_clk,       // Spectrum CLK from the expansion port
    output [5:0] led,
    output       tmds_clk_p, tmds_clk_n,
    output [2:0] tmds_d_p, tmds_d_n
);
    wire clk_pix, clk_ser, locked;
    hdmi_clocks clocks (.clk27(clk), .clk_pix(clk_pix), .clk_ser(clk_ser), .clk_bus(), .locked(locked));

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

    // The picture is one clock behind the counters: delay the syncs to match.
    reg de_1 = 0, hs_1 = 1, vs_1 = 1;
    always @(posedge clk_pix) {de_1, hs_1, vs_1} <= {de_0, hs_0, vs_0};

    wire [7:0] sp_r, sp_g, sp_b;
    splash screen (.clk(clk_pix), .x(hx), .y(vy), .r(sp_r), .g(sp_g), .b(sp_b));

    wire spectrum;
    zx_detect detect (.clk(clk_pix), .zx_clk(zx_clk), .present(spectrum));

    // Placeholder Spectrum picture: plain white (CD CD CD, the Spectrum's
    // normal-brightness white).
    wire [7:0] r = spectrum ? 8'hCD : sp_r;
    wire [7:0] g = spectrum ? 8'hCD : sp_g;
    wire [7:0] b = spectrum ? 8'hCD : sp_b;

    hdmi_out hdmi (
        .clk_pix(clk_pix), .clk_ser(clk_ser), .reset(!locked),
        .r(r), .g(g), .b(b), .de(de_1), .hsync(hs_1), .vsync(vs_1),
        .tmds_clk_p(tmds_clk_p), .tmds_clk_n(tmds_clk_n),
        .tmds_d_p(tmds_d_p), .tmds_d_n(tmds_d_n)
    );

    reg [24:0] beat = 0;
    always @(posedge clk_pix) beat <= beat + 1'b1;

    assign led = ~{locked && beat[24], 3'b000, spectrum, !spectrum};
endmodule
