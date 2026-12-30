// The Spectrum's sound as 48 kHz stereo samples for HDMI.
//
// Beeper: bit 4 of OUT to the ULA, the same on both sides. AY (zx_ay): ABC
// stereo, channel A left, C right, B half on each.
//
// The AY first goes through a low-pass, two one-pole stages run at 27 MHz
// (y += (x - y) / 2^n), at 8.4 and 4.2 kHz: about 3.5 kHz at -3 dB, then
// 12 dB an octave. The real chip's output and the 128K's sound circuit round
// off its edges; without it fast noise sounds harsh (one stage at 8.4 kHz
// still did, 2026-12-30) and folds back as aliases. The beeper is left as it was.
//
// Each sample is the average over its 1/48000 s (a box filter, so fast
// tones don't alias badly): the beeper as the clocks it was high * 24
// (0..13500), the AY as the sum of its levels over the period / 512
// (0..9900 a side). Then a high-pass filter (about 30 Hz) on each side takes
// the DC out, so silence is 0 whatever level things rest at.
//
// 48 kHz exactly from the 27 MHz pixel clock: a tick every 562.5 clocks.
module zx_audio (
    input             clk,          // pixel clock, 27 MHz
    input             enable,       // a Spectrum is there
    input             model128,     // pixel clock domain
    // bus clock domain
    input             beeper,
    input             ay_wr,        // toggles once per AY data write
    input       [3:0] ay_reg,
    input       [7:0] ay_data,
    input             ay_reset,
    output reg [15:0] left = 0,     // signed
    output reg [15:0] right = 0,
    output reg        tick = 1'b0
);
    reg [1:0] s_beep = 0;
    always @(posedge clk) s_beep <= {s_beep[0], beeper};

    wire [12:0] a, b, c;
    zx_ay ay (.clk(clk), .model128(model128), .wr_toggle(ay_wr), .wr_reg(ay_reg),
              .wr_data(ay_data), .reset_bus(ay_reset), .a(a), .b(b), .c(c));
    wire [13:0] mix_l = a + b[12:1];
    wire [13:0] mix_r = c + b[12:1];

    localparam LP1 = 9, LP2 = 10;          // fc = 27 MHz / (2 pi 2^n): 8.4, 4.2 kHz
    reg [13+LP1:0] lp1_l = 0, lp1_r = 0;   // the filtered level * 2^n
    reg [13+LP2:0] lp2_l = 0, lp2_r = 0;
    wire [13:0] mid_l = lp1_l[13+LP1:LP1];
    wire [13:0] mid_r = lp1_r[13+LP1:LP1];
    always @(posedge clk) begin
        lp1_l <= lp1_l + mix_l - (lp1_l >> LP1);
        lp1_r <= lp1_r + mix_r - (lp1_r >> LP1);
        lp2_l <= lp2_l + mid_l - (lp2_l >> LP2);
        lp2_r <= lp2_r + mid_r - (lp2_r >> LP2);
    end
    wire [13:0] lev_l = lp2_l[13+LP2:LP2];
    wire [13:0] lev_r = lp2_r[13+LP2:LP2];

    reg [10:0] phase = 0;           // + 2 per clock, a tick at 1125
    reg  [9:0] high  = 0;           // clocks with the beeper high in this sample
    reg [22:0] acc_l = 0, acc_r = 0;
    reg signed [18:0] xl_prev = 0, xr_prev = 0, yl = 0, yr = 0;

    wire [10:0] phase_next = phase + 11'd2;
    wire signed [18:0] beep = $signed({1'b0, high, 4'b0}) + $signed({2'b0, high, 3'b0}); // high * 24
    wire signed [18:0] xl = beep + $signed({5'b0, acc_l[22:9]});
    wire signed [18:0] xr = beep + $signed({5'b0, acc_r[22:9]});
    wire signed [18:0] yl_next = xl - xl_prev + yl - (yl >>> 8);
    wire signed [18:0] yr_next = xr - xr_prev + yr - (yr >>> 8);

    function [15:0] clamp(input signed [18:0] v);
        clamp = (v > 19'sd32767) ? 16'h7FFF : (v < -19'sd32768) ? 16'h8000 : v[15:0];
    endfunction

    always @(posedge clk) begin
        tick <= 1'b0;
        if (phase_next >= 11'd1125) begin
            phase   <= phase_next - 11'd1125;
            tick    <= 1'b1;
            xl_prev <= xl;
            xr_prev <= xr;
            yl      <= enable ? yl_next : 19'sd0;
            yr      <= enable ? yr_next : 19'sd0;
            left    <= enable ? clamp(yl_next) : 16'd0;
            right   <= enable ? clamp(yr_next) : 16'd0;
            high    <= {9'd0, s_beep[1]};
            acc_l   <= {9'd0, lev_l};
            acc_r   <= {9'd0, lev_r};
        end else begin
            phase <= phase_next;
            if (s_beep[1]) high <= high + 1'b1;
            acc_l <= acc_l + lev_l;
            acc_r <= acc_r + lev_r;
        end
    end
endmodule
